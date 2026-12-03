"""
CoreStore Support: tenant-aware customer API (v0.7).

Each business's profile and knowledge come from the
database. A request chooses its business with the
X-CoreStore-Business header, or gets the default.
"""

import os

from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

import pytest

from fastapi.testclient import TestClient

os.environ.setdefault("OPENAI_API_KEY", "test-key")
os.environ.setdefault("OPENAI_MODEL", "test-model")

import tenant_service

from conftest import DEFAULT_BUSINESS_ID
from main import app
from schemas import AssistantResponse


BAKERY_ID = str(uuid4())

BAKERY_HEADERS = {"X-CoreStore-Business": BAKERY_ID}


# ==========================================
# FAKE DATABASE (service role)
# ==========================================

def business_row(business_id, name):

    return {
        "id": business_id,
        "name": name,
        "industry": "Food",
        "description": f"{name} description",
        "products_and_services": ["Bread", "Cakes"],
        "business_hours": "7am to 3pm",
        "contact_email": None,
        "website": None,
        "pricing_policy": "Prices are on the menu.",
        "tone": "Warm",
        "escalation_policy": "Ask the manager.",
        "slug": name.lower().replace(" ", "-"),
        "active": True,
        "timezone": "UTC",
        "allowed_origins": [],
    }


def document_row(business_id, ref, status="published"):

    return {
        "business_id": business_id,
        "ref": ref,
        "category": "general",
        "title": f"Document {ref}",
        "keywords": ["bread"],
        "content": f"Content of {ref}.",
        "status": status,
    }


class FakeQuery:

    def __init__(self, database, table):
        self.database = database
        self.table_name = table
        self.filters = {}

    def select(self, *_):
        return self

    def order(self, *_, **__):
        return self

    def limit(self, *_):
        return self

    def eq(self, column, value):
        self.filters[column] = value
        return self

    def execute(self):

        self.database.calls += 1

        if self.database.fail:
            raise RuntimeError("Database offline")

        rows = self.database.rows.get(self.table_name, [])

        return SimpleNamespace(data=[
            row for row in rows
            if all(row.get(k) == v for k, v in self.filters.items())
        ])


class FakeDatabase:

    def __init__(self, rows):
        self.rows = rows
        self.fail = False
        self.calls = 0

    def table(self, table):
        return FakeQuery(self, table)


@pytest.fixture
def database():
    """Two businesses: the default one and a bakery."""

    fake = FakeDatabase({
        "businesses": [
            business_row(DEFAULT_BUSINESS_ID, "Default Business"),
            business_row(BAKERY_ID, "Corner Bakery"),
        ],
        "knowledge_documents": [
            document_row(DEFAULT_BUSINESS_ID, "KB001"),
            document_row(BAKERY_ID, "KB001"),
            document_row(BAKERY_ID, "KB002"),
            document_row(BAKERY_ID, "KB003", status="draft"),
            document_row(BAKERY_ID, "KB004", status="archived"),
        ],
    })

    with patch("tenant_service.get_database", return_value=fake):
        yield fake


@pytest.fixture
def client():

    with TestClient(app) as test_client:
        yield test_client


def answer(**changes):

    return AssistantResponse(**{
        "answer": "Hello.",
        "category": "general",
        "requires_human": False,
        "escalation_reason": "",
        "source_ids": [],
        "knowledge_gap": False,
        **changes,
    })


# ==========================================
# WHICH BUSINESS A REQUEST IS FOR
# ==========================================

def test_default_business_comes_from_the_database(client, database):

    response = client.get("/api/business")

    assert response.status_code == 200

    assert response.json()["business_name"] == "Default Business"


def test_header_selects_another_business(client, database):

    response = client.get("/api/business", headers=BAKERY_HEADERS)

    assert response.status_code == 200

    data = response.json()

    assert data["business_name"] == "Corner Bakery"

    assert data["products_and_services"] == ["Bread", "Cakes"]

    # Private settings are never public
    assert "escalation_policy" not in data

    assert "tone" not in data


def test_invalid_business_header(client, database):

    response = client.get(
        "/api/business",
        headers={"X-CoreStore-Business": "not-a-uuid"}
    )

    assert response.status_code == 400

    assert database.calls == 0


def test_unknown_business_is_not_found(client, database):

    headers = {"X-CoreStore-Business": str(uuid4())}

    first = client.get("/api/business", headers=headers)

    calls = database.calls

    second = client.get("/api/business", headers=headers)

    assert first.status_code == second.status_code == 404

    # The miss is remembered, so repeats don't reach the database
    assert database.calls == calls


def test_missing_default_business_configuration(client, monkeypatch):

    monkeypatch.setenv("CORESTORE_BUSINESS_ID", "not-a-uuid")

    assert client.get("/api/business").status_code == 503

    # The health check still answers
    assert client.get("/health").status_code == 200


# ==========================================
# THE ASSISTANT USES THAT BUSINESS'S KNOWLEDGE
# ==========================================

def test_chat_uses_selected_business(client, database):

    with patch("main.ask_assistant", return_value=answer()) as mock_ai:

        response = client.post(
            "/api/chat",
            json={"question": "Do you sell bread?"},
            headers=BAKERY_HEADERS
        )

    assert response.status_code == 200

    arguments = mock_ai.call_args.kwargs

    assert arguments["business"]["business_name"] == "Corner Bakery"

    assert arguments["business"]["tone"] == "Warm"

    # Only published documents, with refs as source IDs
    assert [
        document["id"]
        for document in arguments["knowledge_base"]["documents"]
    ] == ["KB001", "KB002"]

    assert (
        arguments["knowledge_base"]["business_name"] == "Corner Bakery"
    )


def test_knowledge_gap_is_recorded_for_selected_business(client, database):

    with patch(
        "main.ask_assistant",
        return_value=answer(knowledge_gap=True, category="services")
    ), patch("main.log_knowledge_gap") as mock_log:

        client.post(
            "/api/chat",
            json={"question": "Do you deliver?"},
            headers=BAKERY_HEADERS
        )

    mock_log.assert_called_once_with(
        "Do you deliver?", "services", BAKERY_ID
    )


def test_lead_goes_to_selected_business(client, database):

    record = {"id": str(uuid4()), "status": "new"}

    with patch(
        "business_service.create_lead",
        return_value=record
    ) as mock_create:

        response = client.post(
            "/api/leads",
            json={
                "name": "Ada",
                "email": "ada@example.com",
                "interest": "Catering",
                "consent": True,
            },
            headers=BAKERY_HEADERS
        )

    assert response.status_code == 201

    assert mock_create.call_args.args[1] == BAKERY_ID


def test_lead_for_unknown_business_is_rejected(client, database):

    with patch("business_service.create_lead") as mock_create:

        response = client.post(
            "/api/leads",
            json={
                "name": "Ada",
                "email": "ada@example.com",
                "interest": "Catering",
                "consent": True,
            },
            headers={"X-CoreStore-Business": str(uuid4())}
        )

    assert response.status_code == 404

    mock_create.assert_not_called()


# ==========================================
# CACHE AND RELIABILITY
# ==========================================

def test_business_is_cached_between_requests(client, database):

    client.get("/api/business", headers=BAKERY_HEADERS)

    calls = database.calls

    client.get("/api/business", headers=BAKERY_HEADERS)

    assert database.calls == calls


def test_invalidate_reloads_the_business(client, database):

    client.get("/api/business", headers=BAKERY_HEADERS)

    database.rows["businesses"][1]["name"] = "Renamed Bakery"

    tenant_service.invalidate(BAKERY_ID)

    response = client.get("/api/business", headers=BAKERY_HEADERS)

    assert response.json()["business_name"] == "Renamed Bakery"


def test_cache_expires(client, database):

    client.get("/api/business", headers=BAKERY_HEADERS)

    database.rows["businesses"][1]["name"] = "Renamed Bakery"

    later = tenant_service.time.monotonic() + tenant_service.CACHE_SECONDS + 1

    with patch("tenant_service.time.monotonic", return_value=later):

        response = client.get("/api/business", headers=BAKERY_HEADERS)

    assert response.json()["business_name"] == "Renamed Bakery"


def test_last_good_copy_is_served_when_database_fails(client, database):

    client.get("/api/business", headers=BAKERY_HEADERS)

    database.fail = True

    later = tenant_service.time.monotonic() + tenant_service.CACHE_SECONDS + 1

    with patch("tenant_service.time.monotonic", return_value=later):

        response = client.get("/api/business", headers=BAKERY_HEADERS)

    assert response.status_code == 200

    assert response.json()["business_name"] == "Corner Bakery"


def test_other_business_unavailable_when_database_fails(client, database):

    database.fail = True

    response = client.get("/api/business", headers=BAKERY_HEADERS)

    assert response.status_code == 503

    assert "offline" not in response.text


def test_default_business_falls_back_to_bundled_files(client, database):

    database.fail = True

    response = client.get("/api/business")

    assert response.status_code == 200

    # From business_config.json
    assert response.json()["business_name"] == "CoreStore AI"

    health = client.get("/health").json()

    assert health["knowledge_documents"] > 0
