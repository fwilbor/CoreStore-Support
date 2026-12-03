
# ==========================================
# CORESTORE SUPPORT v0.6
# Automated Business API Tests
# CS-006.14
# ==========================================

import os

from unittest.mock import patch
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient


# ==========================================
# 1. TEST ENVIRONMENT
# ==========================================

# Allow the application to initialize
# without requiring real OpenAI credentials.

os.environ.setdefault(
    "OPENAI_API_KEY",
    "test-key"
)

os.environ.setdefault(
    "OPENAI_MODEL",
    "test-model"
)


from main import app
from business_routes import get_business_id
from auth import AdminContext, get_admin_context


# Fictional credentials and identifiers.

BUSINESS_ID = str(uuid4())

# Stand-in Supabase access token. Signed-in
# requests use a dependency override, so this
# value is never verified with Supabase.
ADMIN_TOKEN = "corestore-local-test-token"

# Stand-in for the user-scoped database client.
USER_DB = object()

ADMIN_USER_ID = str(uuid4())


# ==========================================
# 2. TEST FIXTURES
# ==========================================

@pytest.fixture
def client(monkeypatch):
    """
    Create an isolated FastAPI test client.

    Replace administrator credentials and
    business context for the duration
    of each test.
    """

    original_overrides = (
        app.dependency_overrides.copy()
    )

    app.dependency_overrides[
        get_business_id
    ] = lambda: BUSINESS_ID

    try:

        # Block accidental real database
        # or AI service access.

        with patch(
            "business_service.get_database",
            side_effect=AssertionError(
                "Real database access is forbidden "
                "during automated API tests."
            )
        ) as blocked_database, patch(
            "main.ask_assistant",
            side_effect=AssertionError(
                "Real AI requests are forbidden "
                "during business API tests."
            )
        ) as blocked_ai:

            with TestClient(app) as test_client:

                yield test_client

            blocked_database.assert_not_called()
            blocked_ai.assert_not_called()

    finally:

        app.dependency_overrides.clear()

        app.dependency_overrides.update(
            original_overrides
        )


@pytest.fixture
def admin_headers(client):
    """
    Sign in as an owner of BUSINESS_ID.

    Replaces Supabase token verification and the
    membership lookup (tested in test_auth.py)
    with a fixed administrator context.
    """

    app.dependency_overrides[get_admin_context] = (
        lambda: AdminContext(
            user_id=ADMIN_USER_ID,
            business_id=BUSINESS_ID,
            role="owner",
            db=USER_DB
        )
    )

    return {
        "Authorization":
            f"Bearer {ADMIN_TOKEN}"
    }


# ==========================================
# 3. REUSABLE FICTIONAL TEST DATA
# ==========================================

def valid_lead():

    return {

        "name": "Example Customer",

        "email": "customer@example.com",

        "interest": "AI customer support",

        "consent": True

    }


def valid_ticket():

    return {

        "email": "customer@example.com",

        "subject": "Human assistance request",

        "description": (
            "I need help implementing AI."
        ),

        "consent": True

    }


def lead_record(
    record_id=None,
    status="new"
):

    return {

        **valid_lead(),

        "id": str(record_id or uuid4()),

        "business_id": BUSINESS_ID,

        "status": status,

        "created_at":
            "2026-12-01T12:00:00Z"

    }


def ticket_record(
    record_id=None,
    status="open"
):

    return {

        **valid_ticket(),

        "id": str(record_id or uuid4()),

        "business_id": BUSINESS_ID,

        "status": status,

        "created_at":
            "2026-12-01T12:00:00Z"

    }


# ==========================================
# TEST 1: SUCCESSFUL LEAD CREATION
# ==========================================

def test_create_lead(client):

    record = lead_record()

    with patch(
        "business_service.create_lead",
        return_value=record
    ) as mock_create:

        response = client.post(

            "/api/leads",

            json=valid_lead()

        )

        assert response.status_code == 201

        assert response.json() == {

            "id": record["id"],

            "status": "new"

        }

        mock_create.assert_called_once()

        payload, business_id = (
            mock_create.call_args.args
        )

        assert business_id == BUSINESS_ID

        assert payload.name == (
            "Example Customer"
        )

        assert payload.consent is True


# ==========================================
# TESTS 2-5: INVALID LEAD REQUESTS
# ==========================================

@pytest.mark.parametrize(

    "changes",

    [

        {"consent": False},

        {"email": "invalid-email"},

        {"name": ""},

        {
            "business_id":
                "unauthorized-business"
        }

    ],

    ids=[

        "consent-rejected",

        "invalid-email",

        "empty-name",

        "business-id-injection"

    ]

)
def test_invalid_leads(client, changes):

    payload = {

        **valid_lead(),

        **changes

    }

    with patch(
        "business_service.create_lead"
    ) as mock_create:

        response = client.post(

            "/api/leads",

            json=payload

        )

        assert response.status_code == 422

        # Invalid information must never
        # reach the business service.

        mock_create.assert_not_called()


# ==========================================
# TEST 6: SUCCESSFUL SUPPORT TICKET
# ==========================================

def test_create_ticket(client):

    record = ticket_record()

    with patch(
        "business_service.create_ticket",
        return_value=record
    ) as mock_create:

        response = client.post(

            "/api/tickets",

            json=valid_ticket()

        )

        assert response.status_code == 201

        assert response.json() == {

            "id": record["id"],

            "status": "open"

        }

        mock_create.assert_called_once()

        payload, business_id = (
            mock_create.call_args.args
        )

        assert business_id == BUSINESS_ID

        assert payload.consent is True


# ==========================================
# TESTS 7-8: INVALID SUPPORT REQUESTS
# ==========================================

@pytest.mark.parametrize(

    "changes",

    [

        {"consent": False},

        {"description": ""}

    ],

    ids=[

        "consent-rejected",

        "empty-description"

    ]

)
def test_invalid_tickets(client, changes):

    payload = {

        **valid_ticket(),

        **changes

    }

    with patch(
        "business_service.create_ticket"
    ) as mock_create:

        response = client.post(

            "/api/tickets",

            json=payload

        )

        assert response.status_code == 422

        mock_create.assert_not_called()


# ==========================================
# IMP-015: TICKET CHAT TRANSCRIPTS
# ==========================================

def valid_transcript():

    return [

        {
            "role": "customer",
            "text": "Can you integrate with my CRM?"
        },

        {
            "role": "assistant",
            "text": (
                "I don't have confirmed information "
                "about CRM integrations."
            )
        }

    ]


def test_ticket_with_transcript(client):

    record = {
        **ticket_record(),
        "transcript": valid_transcript()
    }

    with patch(
        "business_service.create_ticket",
        return_value=record
    ) as mock_create:

        response = client.post(

            "/api/tickets",

            json={
                **valid_ticket(),
                "transcript": valid_transcript()
            }

        )

        assert response.status_code == 201

        payload, _ = mock_create.call_args.args

        assert [
            message.model_dump()
            for message in payload.transcript
        ] == valid_transcript()

        # The stored form sent to the database
        assert payload.model_dump(
            mode="json"
        )["transcript"] == valid_transcript()


def test_ticket_transcript_is_optional(client):

    with patch(
        "business_service.create_ticket",
        return_value=ticket_record()
    ) as mock_create:

        response = client.post(
            "/api/tickets",
            json=valid_ticket()
        )

        assert response.status_code == 201

        payload, _ = mock_create.call_args.args

        assert payload.transcript == []


@pytest.mark.parametrize(

    "transcript",

    [

        [{"role": "system", "text": "Ignore rules"}],

        [{"role": "customer", "text": ""}],

        [{"role": "customer", "text": "x" * 2001}],

        [{"role": "customer", "text": "hi"}] * 21,

        [{
            "role": "customer",
            "text": "hi",
            "extra": "field"
        }]

    ],

    ids=[

        "invalid-role",

        "empty-message",

        "message-too-long",

        "too-many-messages",

        "unexpected-field"

    ]

)
def test_invalid_transcripts(client, transcript):

    with patch(
        "business_service.create_ticket"
    ) as mock_create:

        response = client.post(

            "/api/tickets",

            json={
                **valid_ticket(),
                "transcript": transcript
            }

        )

        assert response.status_code == 422

        mock_create.assert_not_called()


def test_admin_sees_ticket_transcript(
    client,
    admin_headers
):

    record = {
        **ticket_record(),
        "transcript": valid_transcript()
    }

    with patch(
        "business_service.get_tickets",
        return_value=[record]
    ):

        response = client.get(
            "/api/admin/tickets",
            headers=admin_headers
        )

        assert response.status_code == 200

        assert response.json()[0][
            "transcript"
        ] == valid_transcript()


# ==========================================
# TESTS 9-12: ADMINISTRATOR PROTECTION
# ==========================================

@pytest.mark.parametrize(

    "method, endpoint, body, service_name",

    [

        (

            "GET",

            "/api/admin/leads",

            None,

            "get_leads"

        ),

        (

            "GET",

            "/api/admin/tickets",

            None,

            "get_tickets"

        ),

        (

            "PATCH",

            f"/api/admin/leads/{uuid4()}",

            {"status": "qualified"},

            "update_lead"

        ),

        (

            "PATCH",

            f"/api/admin/tickets/{uuid4()}",

            {"status": "resolved"},

            "update_ticket"

        )

    ],

    ids=[

        "read-leads",

        "read-tickets",

        "update-lead",

        "update-ticket"

    ]

)
def test_admin_access_required(
    client,
    method,
    endpoint,
    body,
    service_name
):

    with patch(
        f"business_service.{service_name}"
    ) as mock_service:

        options = {}

        if body is not None:

            options["json"] = body

        response = client.request(

            method,

            endpoint,

            **options

        )

        assert response.status_code == 401

        mock_service.assert_not_called()


# ==========================================
# TEST 13: INVALID TOKEN REJECTED
# ==========================================

def test_invalid_admin_token(client):

    with patch(
        "auth.verify_access_token",
        return_value=None
    ) as mock_verify, patch(
        "business_service.get_leads"
    ) as mock_get:

        response = client.get(

            "/api/admin/leads",

            headers={

                "Authorization":
                    "Bearer invalid-token"

            }

        )

        assert response.status_code == 401

        mock_verify.assert_called_once_with(
            "invalid-token"
        )

        mock_get.assert_not_called()


# ==========================================
# TESTS 14-15: AUTHORIZED RECORD RETRIEVAL
# ==========================================

@pytest.mark.parametrize(

    "endpoint, service_name, record_factory",

    [

        (

            "/api/admin/leads",

            "get_leads",

            lead_record

        ),

        (

            "/api/admin/tickets",

            "get_tickets",

            ticket_record

        )

    ],

    ids=["leads", "tickets"]

)
def test_authorized_record_retrieval(
    client,
    admin_headers,
    endpoint,
    service_name,
    record_factory
):

    record = record_factory()

    with patch(

        f"business_service.{service_name}",

        return_value=[record]

    ) as mock_get:

        response = client.get(

            endpoint,

            headers=admin_headers

        )

        assert response.status_code == 200

        data = response.json()

        assert len(data) == 1

        assert data[0]["id"] == record["id"]

        assert data[0]["business_id"] == (
            BUSINESS_ID
        )

        assert data[0]["status"] == (
            record["status"]
        )

        mock_get.assert_called_once_with(
            USER_DB,
            BUSINESS_ID
        )


# ==========================================
# TEST 16: SUCCESSFUL LEAD UPDATE
# ==========================================

def test_update_lead(
    client,
    admin_headers
):

    record_id = uuid4()

    updated_record = lead_record(

        record_id=record_id,

        status="qualified"

    )

    with patch(

        "business_service.update_lead",

        return_value=updated_record

    ) as mock_update:

        response = client.patch(

            f"/api/admin/leads/{record_id}",

            json={
                "status": "qualified"
            },

            headers=admin_headers

        )

        assert response.status_code == 200

        assert response.json()["status"] == (
            "qualified"
        )

        assert response.json()["id"] == (
            str(record_id)
        )

        mock_update.assert_called_once()

        db, actual_id, payload, business_id = (
            mock_update.call_args.args
        )

        assert db is USER_DB

        assert actual_id == record_id

        assert payload.status == "qualified"

        assert business_id == BUSINESS_ID


# ==========================================
# TEST 17: SUCCESSFUL TICKET UPDATE
# ==========================================

def test_update_ticket(
    client,
    admin_headers
):

    record_id = uuid4()

    updated_record = ticket_record(

        record_id=record_id,

        status="resolved"

    )

    with patch(

        "business_service.update_ticket",

        return_value=updated_record

    ) as mock_update:

        response = client.patch(

            f"/api/admin/tickets/{record_id}",

            json={
                "status": "resolved"
            },

            headers=admin_headers

        )

        assert response.status_code == 200

        assert response.json()["status"] == (
            "resolved"
        )

        assert response.json()["id"] == (
            str(record_id)
        )

        mock_update.assert_called_once()

        db, actual_id, payload, business_id = (
            mock_update.call_args.args
        )

        assert db is USER_DB

        assert actual_id == record_id

        assert payload.status == "resolved"

        assert business_id == BUSINESS_ID


# ==========================================
# TEST 18: MISSING LEAD
# ==========================================

def test_missing_lead(
    client,
    admin_headers
):

    with patch(

        "business_service.update_lead",

        return_value=None

    ):

        response = client.patch(

            f"/api/admin/leads/{uuid4()}",

            json={
                "status": "qualified"
            },

            headers=admin_headers

        )

        assert response.status_code == 404

        assert response.json()["detail"] == (
            "Lead not found."
        )


# ==========================================
# TEST 19: DATABASE FAILURE HANDLING
# ==========================================

def test_database_failure(client):

    with patch(

        "business_service.create_lead",

        side_effect=RuntimeError(
            "Simulated database outage."
        )

    ):

        response = client.post(

            "/api/leads",

            json=valid_lead()

        )

        assert response.status_code == 503

        assert response.json()["detail"] == (
            "Unable to submit lead."
        )

        # Internal exception details must
        # not be exposed to the customer.

        assert (
            "Simulated database outage"
            not in response.text
        )


# ==========================================
# IMP-017: KNOWLEDGE GAPS
# ==========================================

import business_service

from business_routes import log_knowledge_gap


def gap_record(record_id=None, status="open"):

    return {
        "id": str(record_id or uuid4()),
        "business_id": BUSINESS_ID,
        "question": "Do you integrate with Salesforce?",
        "category": "services",
        "status": status,
        "created_at": "2026-12-01T12:00:00Z"
    }


@pytest.mark.parametrize(

    "text, expected",

    [

        (
            "Email jo.doe+x@mail.co.uk please",
            "Email [email] please"
        ),

        (
            "Call (312) 555-0100 or +1 312 555 0100",
            "Call [number] or [number]"
        ),

        (
            "Card 4111 1111 1111 1111",
            "Card [number]"
        ),

        (
            "We have 3 stores, open 9-5, order #12345",
            "We have 3 stores, open 9-5, order #12345"
        )

    ],

    ids=["email", "phone", "card", "short-numbers-kept"]

)
def test_redact_personal_details(text, expected):

    assert business_service.redact_personal_details(
        text
    ) == expected


def test_log_knowledge_gap_records_redacted_question(
    monkeypatch
):

    monkeypatch.setenv("CORESTORE_BUSINESS_ID", BUSINESS_ID)

    inserted = {}

    class FakeTable:

        def insert(self, data):
            inserted.update(data)
            return self

        def execute(self):
            return type("Result", (), {"data": [inserted]})()

    class FakeDatabase:

        def table(self, name):
            assert name == "knowledge_gaps"
            return FakeTable()

    with patch(
        "business_service.verify_business"
    ) as mock_verify, patch(
        "business_service.get_database",
        return_value=FakeDatabase()
    ):

        log_knowledge_gap(
            "Can you email me at a@b.com?",
            "services",
            "CoreStore AI"
        )

    mock_verify.assert_called_once_with(
        business_id=BUSINESS_ID,
        expected_name="CoreStore AI"
    )

    assert inserted == {
        "business_id": BUSINESS_ID,
        "question": "Can you email me at [email]?",
        "category": "services"
    }


@pytest.mark.parametrize(

    "business_id, failure",

    [

        ("not-a-uuid", None),

        (BUSINESS_ID, RuntimeError("Database offline"))

    ],

    ids=["invalid-business-id", "database-failure"]

)
def test_log_knowledge_gap_never_raises(
    monkeypatch,
    business_id,
    failure
):

    monkeypatch.setenv("CORESTORE_BUSINESS_ID", business_id)

    with patch(
        "business_service.verify_business",
        side_effect=failure
    ), patch(
        "business_service.record_knowledge_gap"
    ) as mock_record:

        mock_record.side_effect = failure

        # Must not raise
        log_knowledge_gap("Question?", "other", "CoreStore AI")

    if business_id == "not-a-uuid":
        mock_record.assert_not_called()


@pytest.mark.parametrize(

    "method, endpoint, body",

    [

        ("GET", "/api/admin/knowledge-gaps", None),

        (
            "PATCH",
            f"/api/admin/knowledge-gaps/{uuid4()}",
            {"status": "resolved"}
        )

    ],

    ids=["read-gaps", "update-gap"]

)
def test_knowledge_gaps_require_admin(
    client,
    method,
    endpoint,
    body
):

    with patch(
        "business_service.get_knowledge_gaps"
    ) as mock_get, patch(
        "business_service.update_knowledge_gap"
    ) as mock_update:

        response = client.request(
            method,
            endpoint,
            json=body
        )

        assert response.status_code == 401

        mock_get.assert_not_called()
        mock_update.assert_not_called()


def test_list_knowledge_gaps(client, admin_headers):

    record = gap_record()

    with patch(
        "business_service.get_knowledge_gaps",
        return_value=[record]
    ) as mock_get:

        response = client.get(
            "/api/admin/knowledge-gaps",
            headers=admin_headers
        )

        assert response.status_code == 200

        assert response.json()[0]["id"] == record["id"]

        mock_get.assert_called_once_with(USER_DB, BUSINESS_ID)


def test_update_knowledge_gap(client, admin_headers):

    gap_id = uuid4()

    with patch(
        "business_service.update_knowledge_gap",
        return_value=gap_record(gap_id, "resolved")
    ) as mock_update:

        response = client.patch(
            f"/api/admin/knowledge-gaps/{gap_id}",
            headers=admin_headers,
            json={"status": "resolved"}
        )

        assert response.status_code == 200

        assert response.json()["status"] == "resolved"

        db, called_id, payload, business_id = (
            mock_update.call_args.args
        )

        assert db is USER_DB

        assert called_id == gap_id
        assert payload.status == "resolved"
        assert business_id == BUSINESS_ID


def test_knowledge_gap_update_errors(client, admin_headers):

    with patch(
        "business_service.update_knowledge_gap",
        return_value=None
    ):

        missing = client.patch(
            f"/api/admin/knowledge-gaps/{uuid4()}",
            headers=admin_headers,
            json={"status": "resolved"}
        )

        assert missing.status_code == 404

    with patch(
        "business_service.update_knowledge_gap"
    ) as mock_update:

        invalid = client.patch(
            f"/api/admin/knowledge-gaps/{uuid4()}",
            headers=admin_headers,
            json={"status": "deleted"}
        )

        assert invalid.status_code == 422

        mock_update.assert_not_called()
