"""
CoreStore Support: privacy and abuse safeguards (IMP-014).

Rate limits, failed sign-in limits, the production
guard for the development token, allowed websites,
data retention and customer erasure.
"""

import asyncio
import logging
import os

from unittest.mock import patch
from uuid import uuid4

import pytest

from fastapi.testclient import TestClient

os.environ.setdefault("OPENAI_API_KEY", "test-key")
os.environ.setdefault("OPENAI_MODEL", "test-model")

import auth
import business_service
import main
import rate_limit
import retention

from auth import AdminContext, get_admin_context
from main import app
from rate_limit import RateLimiter
from schemas import AssistantResponse


BUSINESS_ID = str(uuid4())

USER_ID = str(uuid4())

USER_DB = object()

HEADERS = {"Authorization": "Bearer test-token"}

LEAD = {
    "name": "Ada",
    "email": "ada@example.com",
    "interest": "Catering",
    "consent": True,
}

TICKET = {
    "email": "ada@example.com",
    "subject": "Help",
    "description": "I need a person.",
    "consent": True,
}

ANSWER = AssistantResponse(
    answer="Hello.",
    category="general",
    requires_human=False,
    escalation_reason="",
    source_ids=[],
    knowledge_gap=False
)


@pytest.fixture
def client():

    with patch(
        "business_service.get_database",
        side_effect=AssertionError("Real database access is forbidden.")
    ), patch(
        "auth.get_database",
        side_effect=AssertionError("Real Supabase access is forbidden.")
    ), TestClient(app) as test_client:

        yield test_client

    app.dependency_overrides.pop(get_admin_context, None)


@pytest.fixture
def sign_in(client):

    def install(role):

        app.dependency_overrides[get_admin_context] = (
            lambda: AdminContext(
                user_id=USER_ID,
                business_id=BUSINESS_ID,
                role=role,
                db=USER_DB
            )
        )

    return install


def ask(client, **kwargs):

    return client.post(
        "/api/chat",
        json={"question": "Hello"},
        **kwargs
    )


# ==========================================
# RATE LIMITER
# ==========================================

def test_limiter_allows_up_to_the_limit_then_refuses():

    limiter = RateLimiter(limit=2, window=60)

    assert limiter.hit("visitor") == 0

    assert limiter.hit("visitor") == 0

    assert 1 <= limiter.hit("visitor") <= 60

    # Other visitors are unaffected
    assert limiter.hit("someone-else") == 0


def test_limiter_allows_again_after_the_window():

    limiter = RateLimiter(limit=1, window=60)

    limiter.hit("visitor")

    later = rate_limit.time.monotonic() + 61

    with patch("rate_limit.time.monotonic", return_value=later):

        assert limiter.hit("visitor") == 0


def test_limiter_memory_is_bounded():

    limiter = RateLimiter(limit=1, window=60)

    with patch("rate_limit.MAX_TRACKED_KEYS", 100):

        for number in range(500):
            limiter.hit(f"visitor-{number}")

    assert len(limiter.events) <= 100


# ==========================================
# CHAT LIMITS
# ==========================================

def test_chat_is_limited_per_visitor(client):

    with patch("main.ask_assistant", return_value=ANSWER) as mock_ai:

        allowed = [
            ask(client).status_code
            for _ in range(rate_limit.chat_limiter.limit)
        ]

        refused = ask(client)

    assert set(allowed) == {200}

    assert refused.status_code == 429

    assert int(refused.headers["Retry-After"]) >= 1

    # No OpenAI request was made for the refused message
    assert mock_ai.call_count == rate_limit.chat_limiter.limit


def test_invalid_messages_count_towards_the_limit(client):

    with patch("main.ask_assistant", return_value=ANSWER):

        for _ in range(rate_limit.chat_limiter.limit):

            client.post("/api/chat", json={"question": ""})

        assert ask(client).status_code == 429


def test_chat_is_limited_per_business(client):

    with patch("main.ask_assistant", return_value=ANSWER), patch.object(
        rate_limit.business_chat_limiter, "limit", 3
    ), patch.object(
        rate_limit.chat_limiter, "limit", 100
    ):

        statuses = [ask(client).status_code for _ in range(4)]

    assert statuses == [200, 200, 200, 429]


def test_forwarded_address_is_ignored_by_default(client):
    """A visitor cannot dodge the limit by inventing addresses."""

    with patch("main.ask_assistant", return_value=ANSWER), patch.object(
        rate_limit.chat_limiter, "limit", 2
    ):

        statuses = [
            ask(
                client,
                headers={"X-Forwarded-For": f"203.0.113.{number}"}
            ).status_code
            for number in range(3)
        ]

    assert statuses == [200, 200, 429]


def test_visitors_are_told_apart_behind_a_trusted_proxy(
    client,
    monkeypatch
):

    monkeypatch.setenv("CORESTORE_TRUSTED_PROXIES", "1")

    def from_address(address):

        # "198.51.100.1" is forged by the visitor; the
        # proxy appends the real address after it.
        return ask(
            client,
            headers={"X-Forwarded-For": f"198.51.100.1, {address}"}
        ).status_code

    with patch("main.ask_assistant", return_value=ANSWER), patch.object(
        rate_limit.chat_limiter, "limit", 1
    ):

        assert from_address("203.0.113.5") == 200

        assert from_address("203.0.113.5") == 429

        assert from_address("203.0.113.6") == 200


# ==========================================
# CONTACT FORM LIMITS
# ==========================================

def test_contact_forms_are_limited_together(client):

    record = {"id": str(uuid4()), "status": "new"}

    limit = rate_limit.submission_limiter.limit

    with patch(
        "business_service.create_lead", return_value=record
    ) as mock_lead, patch(
        "business_service.create_ticket", return_value=record
    ) as mock_ticket:

        statuses = [
            client.post(
                "/api/leads" if number % 2 else "/api/tickets",
                json=LEAD if number % 2 else TICKET
            ).status_code
            for number in range(limit)
        ]

        refused_lead = client.post("/api/leads", json=LEAD)

        refused_ticket = client.post("/api/tickets", json=TICKET)

    assert set(statuses) == {201}

    assert refused_lead.status_code == refused_ticket.status_code == 429

    assert "Retry-After" in refused_lead.headers

    assert mock_lead.call_count + mock_ticket.call_count == limit


def test_chat_and_forms_have_separate_limits(client):

    record = {"id": str(uuid4()), "status": "new"}

    with patch("main.ask_assistant", return_value=ANSWER), patch(
        "business_service.create_lead", return_value=record
    ):

        for _ in range(rate_limit.chat_limiter.limit + 1):
            ask(client)

        # Chat is refused, the form still works
        assert ask(client).status_code == 429

        assert client.post("/api/leads", json=LEAD).status_code == 201


# ==========================================
# FAILED SIGN-IN LIMIT
# ==========================================

def test_repeated_failed_sign_ins_are_blocked(client):

    limit = rate_limit.failed_sign_in_limiter.limit

    with patch(
        "auth.verify_access_token", return_value=None
    ) as mock_verify:

        statuses = [
            client.get(
                "/api/admin/leads",
                headers={"Authorization": f"Bearer guess-{number}"}
            ).status_code
            for number in range(limit + 1)
        ]

    assert statuses == [401] * limit + [429]

    # The blocked attempt was not even checked
    assert mock_verify.call_count == limit


def test_successful_sign_ins_are_never_limited(client, monkeypatch):

    monkeypatch.setenv("CORESTORE_ADMIN_TOKEN", "development-token")

    monkeypatch.setenv("CORESTORE_BUSINESS_ID", BUSINESS_ID)

    with patch("auth.get_database", return_value=object()), patch(
        "business_service.get_leads", return_value=[]
    ):

        statuses = {
            client.get(
                "/api/admin/leads",
                headers={"Authorization": "Bearer development-token"}
            ).status_code
            for _ in range(rate_limit.failed_sign_in_limiter.limit * 3)
        }

    assert statuses == {200}


# ==========================================
# PRODUCTION GUARD FOR THE DEVELOPMENT TOKEN
# ==========================================

def test_development_token_is_refused_in_production(client, monkeypatch):

    monkeypatch.setenv("CORESTORE_ADMIN_TOKEN", "development-token")

    monkeypatch.setenv("CORESTORE_BUSINESS_ID", BUSINESS_ID)

    monkeypatch.setenv("CORESTORE_ENV", "Production")

    assert auth.development_token_blocked() is True

    with patch("auth.verify_access_token", return_value=None):

        response = client.get(
            "/api/admin/leads",
            headers={"Authorization": "Bearer development-token"}
        )

    assert response.status_code == 401


def test_development_token_not_blocked_outside_production(monkeypatch):

    monkeypatch.setenv("CORESTORE_ADMIN_TOKEN", "development-token")

    assert auth.development_token_blocked() is False


# ==========================================
# ALLOWED WEBSITES (CORS)
# ==========================================

def test_allowed_origins_default_to_local_development(monkeypatch):

    monkeypatch.delenv("CORESTORE_ALLOWED_ORIGINS", raising=False)

    assert main.allowed_origins() == main.DEFAULT_ORIGINS


def test_allowed_origins_from_configuration(monkeypatch):

    monkeypatch.setenv(
        "CORESTORE_ALLOWED_ORIGINS",
        " https://app.example.com/ , https://www.example.com "
    )

    assert main.allowed_origins() == [
        "https://app.example.com",
        "https://www.example.com",
    ]


def test_wildcard_origin_is_refused(monkeypatch):

    monkeypatch.setenv("CORESTORE_ALLOWED_ORIGINS", "*")

    assert main.allowed_origins() == main.DEFAULT_ORIGINS


def test_unknown_website_gets_no_cors_permission(client):

    response = client.get(
        "/api/business",
        headers={"Origin": "https://attacker.example"}
    )

    assert "access-control-allow-origin" not in response.headers


# ==========================================
# RETENTION CLEAN-UP
# ==========================================

class FakeRpcDatabase:

    def __init__(self, data):
        self.data = data
        self.calls = []

    def rpc(self, name, parameters=None):
        self.calls.append((name, parameters))
        return self

    def execute(self):
        return type("Result", (), {"data": self.data})()


def test_purge_calls_the_database_clean_up():

    database = FakeRpcDatabase(
        {"leads": 2, "support_tickets": 1, "knowledge_gaps": 0}
    )

    with patch("retention.get_database", return_value=database):

        deleted = retention.purge_expired_records()

    assert deleted == {
        "leads": 2, "support_tickets": 1, "knowledge_gaps": 0
    }

    assert database.calls == [("purge_expired_records", None)]


@pytest.mark.parametrize(
    "value, enabled",
    [("on", True), ("", True), ("off", False), ("FALSE", False), ("0", False)]
)
def test_retention_job_switch(monkeypatch, value, enabled):

    monkeypatch.setenv("CORESTORE_RETENTION_JOB", value)

    assert retention.job_enabled() is enabled


def test_daily_job_survives_a_failed_clean_up():

    runs = []

    def failing_purge():
        runs.append("run")
        raise RuntimeError("Database offline")

    sleeps = []

    async def fake_sleep(seconds):

        sleeps.append(seconds)

        # Stop after the second clean-up has been scheduled
        if len(sleeps) == 3:
            raise asyncio.CancelledError

    with patch(
        "retention.purge_expired_records", failing_purge
    ), patch(
        "retention.purge_expired_conversations", return_value=0
    ), patch("retention.asyncio.sleep", fake_sleep):

        with pytest.raises(asyncio.CancelledError):
            asyncio.run(retention.run_daily())

    # Two clean-ups ran, a day apart, despite both failing
    assert runs == ["run", "run"]

    assert sleeps == [
        retention.FIRST_RUN_DELAY_SECONDS,
        retention.RUN_EVERY_SECONDS,
        retention.RUN_EVERY_SECONDS,
    ]


# ==========================================
# RETENTION PERIOD SETTING
# ==========================================

@pytest.mark.parametrize("role", ["owner", "admin", "agent"])
def test_every_role_can_read_the_retention_period(client, sign_in, role):

    sign_in(role)

    with patch(
        "business_service.get_retention_days", return_value=365
    ) as mock_get:

        response = client.get("/api/admin/privacy", headers=HEADERS)

    assert response.json() == {"retention_days": 365}

    mock_get.assert_called_once_with(USER_DB, BUSINESS_ID)


def test_owner_can_change_the_retention_period(client, sign_in):

    sign_in("owner")

    with patch(
        "business_service.update_retention_days", return_value=90
    ) as mock_update:

        response = client.patch(
            "/api/admin/privacy",
            json={"retention_days": 90},
            headers=HEADERS
        )

    assert response.json() == {"retention_days": 90}

    mock_update.assert_called_once_with(USER_DB, 90, BUSINESS_ID)


@pytest.mark.parametrize(
    "payload",
    [
        {"retention_days": 29},
        {"retention_days": 1096},
        {"retention_days": "forever"},
        {},
        {"retention_days": 90, "business_id": str(uuid4())},
    ]
)
def test_invalid_retention_period(client, sign_in, payload):

    sign_in("owner")

    with patch("business_service.update_retention_days") as mock_update:

        response = client.patch(
            "/api/admin/privacy", json=payload, headers=HEADERS
        )

    assert response.status_code == 422

    mock_update.assert_not_called()


# ==========================================
# CUSTOMER ERASURE
# ==========================================

ERASE = {"email": "Ada@Example.com", "confirm": True}


def test_owner_can_erase_a_customer(client, sign_in, caplog):

    sign_in("owner")

    with patch(
        "business_service.erase_customer_records",
        return_value={"leads": 2, "support_tickets": 1}
    ) as mock_erase, caplog.at_level(logging.INFO, "corestore.privacy"):

        response = client.post(
            "/api/admin/customers/erase", json=ERASE, headers=HEADERS
        )

    assert response.status_code == 200

    assert response.json() == {
        "leads": 2,
        "support_tickets": 1,
        "conversations": 0,
        "alerts_cancelled": 0,
    }

    db, email, business_id = mock_erase.call_args.args

    assert (db, business_id) == (USER_DB, BUSINESS_ID)

    assert email.lower() == "ada@example.com"

    # The erasure is logged without the email address
    assert "Customer records erased" in caplog.text

    assert "ada@example.com" not in caplog.text.lower()


def test_erasure_stays_within_the_business():

    database = FakeRpcDatabase({"leads": 1, "support_tickets": 0})

    business_service.erase_customer_records(
        database, "ada@example.com", BUSINESS_ID
    )

    assert database.calls == [(
        "erase_customer_records",
        {
            "target_business": BUSINESS_ID,
            "target_email": "ada@example.com",
        }
    )]


@pytest.mark.parametrize(
    "method, endpoint, body",
    [
        ("PATCH", "/api/admin/privacy", {"retention_days": 90}),
        ("POST", "/api/admin/customers/erase", ERASE),
    ],
    ids=["retention", "erasure"]
)
def test_agents_cannot_change_privacy(client, sign_in, method, endpoint, body):

    sign_in("agent")

    with patch(
        "business_service.update_retention_days"
    ) as mock_update, patch(
        "business_service.erase_customer_records"
    ) as mock_erase:

        response = client.request(
            method, endpoint, json=body, headers=HEADERS
        )

    assert response.status_code == 403

    mock_update.assert_not_called()

    mock_erase.assert_not_called()


@pytest.mark.parametrize(
    "payload",
    [
        {"email": "ada@example.com"},
        {"email": "ada@example.com", "confirm": False},
        {"email": "not-an-email", "confirm": True},
        {"email": "%@example.com", "confirm": True, "all": True},
        {"confirm": True},
    ]
)
def test_invalid_erasure_request(client, sign_in, payload):

    sign_in("owner")

    with patch("business_service.erase_customer_records") as mock_erase:

        response = client.post(
            "/api/admin/customers/erase", json=payload, headers=HEADERS
        )

    assert response.status_code == 422

    mock_erase.assert_not_called()


@pytest.mark.parametrize(
    "method, endpoint, body",
    [
        ("GET", "/api/admin/privacy", None),
        ("PATCH", "/api/admin/privacy", {"retention_days": 90}),
        ("POST", "/api/admin/customers/erase", ERASE),
    ]
)
def test_privacy_requires_sign_in(client, method, endpoint, body):

    response = client.request(method, endpoint, json=body)

    assert response.status_code == 401
