# ==========================================
# CORESTORE SUPPORT
# IMP-012 / IMP-013: Authentication and
# Tenant Isolation Tests
# ==========================================

import os

from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

import pytest

from fastapi import HTTPException
from fastapi.testclient import TestClient

os.environ.setdefault("OPENAI_API_KEY", "test-key")
os.environ.setdefault("OPENAI_MODEL", "test-model")

import auth

from main import app


USER_ID = str(uuid4())

BUSINESS_A = str(uuid4())

BUSINESS_B = str(uuid4())

TOKEN = "valid-user-access-token"

HEADERS = {"Authorization": f"Bearer {TOKEN}"}


# ==========================================
# FAKE USER-SCOPED DATABASE
# ==========================================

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

        self.database.queries.append(
            (self.table_name, dict(self.filters))
        )

        if self.database.fail:
            raise RuntimeError("Database offline")

        rows = self.database.rows.get(self.table_name, [])

        return SimpleNamespace(data=[
            row for row in rows
            if all(row.get(k) == v for k, v in self.filters.items())
        ])


class FakeDatabase:

    def __init__(self, rows, fail=False):
        self.rows = rows
        self.fail = fail
        self.queries = []
        self.closed = False

    def from_(self, table):
        return FakeQuery(self, table)

    table = from_

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.closed = True


def membership(business_id, role="owner"):

    return {
        "user_id": USER_ID,
        "business_id": business_id,
        "role": role,
    }


def lead(business_id):

    return {
        "id": str(uuid4()),
        "business_id": business_id,
        "name": "Example Customer",
        "email": "customer@example.com",
        "interest": "AI support",
        "consent": True,
        "status": "new",
        "created_at": "2026-12-01T12:00:00Z",
    }


# ==========================================
# FIXTURES
# ==========================================

@pytest.fixture
def client():

    # No real Supabase access during these tests
    with patch(
        "auth.get_database",
        side_effect=AssertionError("Real Supabase access is forbidden.")
    ), patch(
        "business_service.get_database",
        side_effect=AssertionError("Real Supabase access is forbidden.")
    ), TestClient(app) as test_client:

        yield test_client


@pytest.fixture
def signed_in():
    """Accept TOKEN as USER_ID and return the fake database."""

    def install(rows, fail=False):

        database = FakeDatabase(rows, fail=fail)

        patches = [
            patch(
                "auth.verify_access_token",
                side_effect=lambda token: USER_ID if token == TOKEN else None
            ),
            patch("auth.user_database", return_value=database),
        ]

        for item in patches:
            item.start()

        installed.extend(patches)

        return database

    installed = []

    yield install

    for item in installed:
        item.stop()


# ==========================================
# SIGN-IN REQUIRED
# ==========================================

def test_missing_token_is_rejected(client):

    response = client.get("/api/admin/me")

    assert response.status_code == 401

    assert response.headers["www-authenticate"] == "Bearer"


def test_invalid_token_is_rejected(client, signed_in):

    database = signed_in({})

    response = client.get(
        "/api/admin/leads",
        headers={"Authorization": "Bearer forged-token"}
    )

    assert response.status_code == 401

    assert database.queries == []


# ==========================================
# DEVELOPMENT TOKEN (CORESTORE_ADMIN_TOKEN)
# ==========================================

DEV_TOKEN = "development-shared-token"

DEV_HEADERS = {"Authorization": f"Bearer {DEV_TOKEN}"}


@pytest.fixture
def development_token(monkeypatch):
    """Configure the development token; return the secret-key database."""

    monkeypatch.setenv("CORESTORE_ADMIN_TOKEN", DEV_TOKEN)

    monkeypatch.setenv("CORESTORE_BUSINESS_ID", BUSINESS_A)

    database = FakeDatabase({
        "leads": [lead(BUSINESS_A)],
        "businesses": [
            {"id": BUSINESS_A, "name": "Acme", "industry": "Retail"}
        ],
    })

    with patch("auth.get_database", return_value=database), patch(
        "auth.verify_access_token",
        side_effect=AssertionError("Development token sent to Supabase Auth."),
    ):
        yield database


def test_development_token_profile(client, development_token):

    response = client.get("/api/admin/me", headers=DEV_HEADERS)

    assert response.status_code == 200

    assert response.json() == {
        "user_id": None,
        "auth_method": "development_token",
        "role": "owner",
        "business_id": BUSINESS_A,
        "business_name": "Acme",
    }


def test_development_token_lists_configured_business(
    client,
    development_token
):

    response = client.get("/api/admin/leads", headers=DEV_HEADERS)

    assert response.status_code == 200

    assert [row["business_id"] for row in response.json()] == [BUSINESS_A]

    assert development_token.queries[0][1]["business_id"] == BUSINESS_A


def test_development_token_cannot_select_another_business(
    client,
    development_token
):

    response = client.get(
        "/api/admin/leads",
        headers={**DEV_HEADERS, "X-CoreStore-Business": BUSINESS_B}
    )

    assert response.status_code == 403

    assert development_token.queries == []


def test_wrong_development_token_is_rejected(client, signed_in, monkeypatch):

    monkeypatch.setenv("CORESTORE_ADMIN_TOKEN", DEV_TOKEN)

    signed_in({})

    response = client.get(
        "/api/admin/leads",
        headers={"Authorization": "Bearer not-the-token"}
    )

    assert response.status_code == 401


def test_development_token_disabled_when_unset(client, signed_in, monkeypatch):

    monkeypatch.delenv("CORESTORE_ADMIN_TOKEN", raising=False)

    signed_in({})

    response = client.get("/api/admin/leads", headers=DEV_HEADERS)

    assert response.status_code == 401


def test_development_token_needs_business_id(client, monkeypatch):

    monkeypatch.setenv("CORESTORE_ADMIN_TOKEN", DEV_TOKEN)

    monkeypatch.setenv("CORESTORE_BUSINESS_ID", "not-a-uuid")

    response = client.get("/api/admin/leads", headers=DEV_HEADERS)

    assert response.status_code == 503


# ==========================================
# MEMBERSHIP AND ISOLATION
# ==========================================

def test_admin_profile(client, signed_in):

    database = signed_in({
        "business_members": [membership(BUSINESS_A, "admin")],
        "businesses": [
            {"id": BUSINESS_A, "name": "Acme", "industry": "Retail"}
        ],
    })

    response = client.get("/api/admin/me", headers=HEADERS)

    assert response.status_code == 200

    assert response.json() == {
        "user_id": USER_ID,
        "auth_method": "account",
        "role": "admin",
        "business_id": BUSINESS_A,
        "business_name": "Acme",
    }

    # Membership is looked up for the token's user
    assert database.queries[0] == (
        "business_members", {"user_id": USER_ID}
    )

    # The per-request client is closed afterwards
    assert database.closed is True


def test_user_without_membership_is_forbidden(client, signed_in):

    database = signed_in({
        "business_members": [],
        "leads": [lead(BUSINESS_A)],
    })

    response = client.get("/api/admin/leads", headers=HEADERS)

    assert response.status_code == 403

    assert [table for table, _ in database.queries] == [
        "business_members"
    ]


def test_records_are_filtered_to_members_business(client, signed_in):

    own_lead = lead(BUSINESS_A)

    database = signed_in({
        "business_members": [membership(BUSINESS_A)],
        "leads": [own_lead, lead(BUSINESS_B)],
    })

    response = client.get("/api/admin/leads", headers=HEADERS)

    assert response.status_code == 200

    assert [row["id"] for row in response.json()] == [own_lead["id"]]

    assert ("leads", {"business_id": BUSINESS_A}) in database.queries


def test_multi_business_user_must_choose(client, signed_in):

    signed_in({
        "business_members": [
            membership(BUSINESS_A),
            membership(BUSINESS_B),
        ],
    })

    response = client.get("/api/admin/leads", headers=HEADERS)

    assert response.status_code == 400


def test_multi_business_user_can_select_business(client, signed_in):

    database = signed_in({
        "business_members": [
            membership(BUSINESS_A),
            membership(BUSINESS_B, "agent"),
        ],
        "leads": [lead(BUSINESS_A), lead(BUSINESS_B)],
    })

    response = client.get(
        "/api/admin/leads",
        headers={**HEADERS, "X-CoreStore-Business": BUSINESS_B}
    )

    assert response.status_code == 200

    assert {row["business_id"] for row in response.json()} == {BUSINESS_B}

    assert ("leads", {"business_id": BUSINESS_B}) in database.queries


def test_cannot_select_another_business(client, signed_in):

    database = signed_in({
        "business_members": [membership(BUSINESS_A)],
        "leads": [lead(BUSINESS_B)],
    })

    response = client.get(
        "/api/admin/leads",
        headers={**HEADERS, "X-CoreStore-Business": BUSINESS_B}
    )

    assert response.status_code == 403

    assert all(table != "leads" for table, _ in database.queries)


def test_cannot_update_another_business_record(client, signed_in):

    other_lead = lead(BUSINESS_B)

    class UpdatingDatabase(FakeDatabase):
        def from_(self, table):
            query = super().from_(table)
            query.update = lambda data: query
            return query
        table = from_

    database = UpdatingDatabase({
        "business_members": [membership(BUSINESS_A)],
        "leads": [other_lead],
    })

    with patch(
        "auth.verify_access_token", return_value=USER_ID
    ), patch("auth.user_database", return_value=database):

        response = client.patch(
            f"/api/admin/leads/{other_lead['id']}",
            headers=HEADERS,
            json={"status": "qualified"}
        )

    # Filtered by the member's business, so the
    # other business's lead is "not found".
    assert response.status_code == 404

    assert (
        "leads",
        {"id": other_lead["id"], "business_id": BUSINESS_A}
    ) in database.queries


def test_membership_lookup_failure(client, signed_in):

    signed_in({}, fail=True)

    response = client.get("/api/admin/leads", headers=HEADERS)

    assert response.status_code == 503

    assert "Database offline" not in response.text


# ==========================================
# UNIT TESTS
# ==========================================

@pytest.mark.parametrize(
    "memberships, requested, expected",
    [
        ([], None, 403),
        ([membership(BUSINESS_A), membership(BUSINESS_B)], None, 400),
        ([membership(BUSINESS_A)], "not-a-uuid", 400),
        ([membership(BUSINESS_A)], BUSINESS_B, 403),
    ],
    ids=["no-membership", "ambiguous", "invalid-id", "not-a-member"]
)
def test_select_membership_errors(memberships, requested, expected):

    with pytest.raises(HTTPException) as error:
        auth.select_membership(memberships, requested)

    assert error.value.status_code == expected


def test_select_membership_success():

    only = membership(BUSINESS_A)

    assert auth.select_membership([only], None) is only

    assert auth.select_membership(
        [only, membership(BUSINESS_B)], BUSINESS_A.upper()
    ) is only


def test_verify_access_token():

    user = SimpleNamespace(id=USER_ID)

    with patch("auth.get_database") as mock_database:

        mock_database.return_value.auth.get_user.return_value = (
            SimpleNamespace(user=user)
        )

        assert auth.verify_access_token(TOKEN) == USER_ID

        mock_database.return_value.auth.get_user.assert_called_once_with(TOKEN)

        mock_database.return_value.auth.get_user.side_effect = (
            RuntimeError("expired")
        )

        assert auth.verify_access_token(TOKEN) is None


def test_user_database_acts_as_user(monkeypatch):

    monkeypatch.setenv("SUPABASE_URL", "https://example.supabase.co/")
    monkeypatch.setenv("SUPABASE_PUBLISHABLE_KEY", "publishable-key")

    with auth.user_database(TOKEN) as database:

        headers = database.session.headers

        assert headers["apikey"] == "publishable-key"

        assert headers["authorization"] == f"Bearer {TOKEN}"

        assert str(database.session.base_url).startswith(
            "https://example.supabase.co/rest/v1"
        )


def test_user_database_requires_configuration(monkeypatch):

    monkeypatch.delenv("SUPABASE_PUBLISHABLE_KEY", raising=False)

    with pytest.raises(RuntimeError):
        auth.user_database(TOKEN)
