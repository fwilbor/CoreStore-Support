"""
CoreStore Support: owner alerts and follow-up tasks
(v0.7 step 3).

Covers the email itself, how each provider reply is
treated, the worker loop, delivery reports, and the
dashboard routes. No email is sent and no database
is reached: the queue's own rules (leases, limits,
transactions) are tested on a real Postgres in
test_database_security.py.
"""

import base64
import hashlib
import hmac
import json
import os
import time

from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

import httpx
import pytest

from fastapi.testclient import TestClient

os.environ.setdefault("OPENAI_API_KEY", "test-key")

os.environ.setdefault("OPENAI_MODEL", "test-model")

import notification_service
import worker

from auth import AdminContext, get_admin_context
from main import app
from notification_service import SendResult


BUSINESS_ID = str(uuid4())

USER_ID = str(uuid4())

WEBHOOK_SECRET = "whsec_" + base64.b64encode(b"a-test-signing-key").decode()


def job(**changes) -> dict:
    """An alert as claim_notifications hands it out."""

    alert_id = str(uuid4())

    return {
        "id": alert_id,
        "lease_token": str(uuid4()),
        "send_key": f"{alert_id}/0",
        "attempt": 1,
        "max_attempts": 5,
        "event_type": "lead_created",
        "business_id": BUSINESS_ID,
        "business_name": "Harbor & Pine Renovations",
        "timezone": "America/New_York",
        "created_at": "2026-12-04T21:30:00+00:00",
        "due_at": "2026-12-07T14:30:00+00:00",
        "priority": "high",
        "recipients": ["owner@example.com"],
        **changes,
    }


def reply(status: int, body=None) -> httpx.Response:

    return httpx.Response(
        status,
        json=body if body is not None else {},
        request=httpx.Request("POST", notification_service.RESEND_URL)
    )


@pytest.fixture
def configured(monkeypatch):

    monkeypatch.setenv("RESEND_API_KEY", "re_test_key")

    monkeypatch.setenv(
        "CORESTORE_ALERT_FROM", "CoreStore <alerts@example.com>"
    )

    monkeypatch.setenv(
        "CORESTORE_DASHBOARD_URL", "https://app.example.com/admin"
    )


# =========================================
# THE EMAIL
# =========================================

def test_alert_email_has_a_link_and_the_times(configured):

    email = notification_service.build_email(job())

    assert email["subject"] == (
        "New lead (high priority): Harbor & Pine Renovations"
    )

    assert "https://app.example.com/admin" in email["text"]

    # Shown in the business's own timezone.
    assert "Received: Fri 4 Dec, 4:30 PM EST" in email["text"]

    assert "Follow up by: Mon 7 Dec, 9:30 AM EST" in email["text"]

    assert "High priority." in email["text"]

    # The business name is escaped in the HTML version.
    assert "Harbor &amp; Pine Renovations" in email["html"]

    assert 'href="https://app.example.com/admin"' in email["html"]


def test_alert_email_never_carries_customer_details(configured):
    """Even if the queue somehow handed them over."""

    email = notification_service.build_email(job(
        name="Jordan Rivera",
        email="jordan@example.com",
        phone="555 010 9999",
        interest="A secret kitchen",
        service_type="kitchen renovation",
    ))

    everything = json.dumps(email)

    for detail in (
        "Jordan", "jordan@example.com", "555", "secret", "kitchen"
    ):
        assert detail not in everything


def test_ticket_alert_and_missing_details(configured):

    email = notification_service.build_email(job(
        event_type="ticket_created",
        priority=None,
        due_at=None,
        timezone="Not/AZone",
    ))

    assert email["subject"] == (
        "New support request: Harbor & Pine Renovations"
    )

    assert "priority" not in email["text"].lower()

    # An unusable timezone drops the times, not the alert.
    assert "Received" not in email["text"]

    assert "Follow up by" not in email["text"]


def test_dashboard_link_defaults_to_local_development():

    assert notification_service.dashboard_url() == "http://localhost:5173"

    assert notification_service.missing_settings() == [
        "RESEND_API_KEY", "CORESTORE_ALERT_FROM"
    ]


# =========================================
# SENDING
# =========================================

def test_send_uses_resend_with_an_idempotency_key(configured):

    alert = job(recipients=["owner@example.com", "office@example.com"])

    with patch(
        "notification_service.httpx.post",
        return_value=reply(200, {"id": "resend-message-1"})
    ) as post:

        result = notification_service.send_email(alert)

    assert result == SendResult("accepted", provider_id="resend-message-1")

    [url], sent = post.call_args.args, post.call_args.kwargs

    assert url == "https://api.resend.com/emails"

    assert sent["headers"]["Authorization"] == "Bearer re_test_key"

    assert sent["headers"]["Idempotency-Key"] == (
        f"corestore-alert/{alert['send_key']}"
    )

    assert sent["json"]["from"] == "CoreStore <alerts@example.com>"

    assert sent["json"]["to"] == ["owner@example.com", "office@example.com"]

    assert sent["timeout"] == notification_service.SEND_TIMEOUT_SECONDS


def test_same_alert_sent_twice_uses_the_same_key(configured):
    """AT-15: a recovered alert cannot become a second email."""

    alert = job()

    with patch(
        "notification_service.httpx.post",
        return_value=reply(200, {"id": "m"})
    ) as post:

        notification_service.send_email(alert)

        notification_service.send_email({**alert, "attempt": 2})

    first, second = post.call_args_list

    assert (
        first.kwargs["headers"]["Idempotency-Key"]
        == second.kwargs["headers"]["Idempotency-Key"]
    )

    assert first.kwargs["json"] == second.kwargs["json"]


@pytest.mark.parametrize("status, body, expected", [
    # Fixable without changing the alert: try again.
    (401, {"name": "missing_api_key"},
     SendResult("retry", error="missing_api_key")),
    (403, {"name": "invalid_api_key"},
     SendResult("retry", error="invalid_api_key")),
    (429, {"name": "rate_limit_exceeded"},
     SendResult("retry", error="rate_limit_exceeded")),
    (500, {"name": "internal_server_error"},
     SendResult("retry", error="internal_server_error")),
    (503, None, SendResult("retry", error="http_503")),
    # May already have been sent.
    (409, {"name": "concurrent_idempotent_requests"},
     SendResult("retry_ambiguous", error="concurrent_idempotent_requests")),
    # Will never work: AT-16.
    (422, {"name": "validation_error", "message": "to jordan@example.com"},
     SendResult("failed", error="validation_error")),
    (400, {"name": "invalid idempotency key!"},
     SendResult("failed", error="http_400")),
])
def test_provider_replies(configured, status, body, expected):

    with patch(
        "notification_service.httpx.post",
        return_value=reply(status, body)
    ):

        assert notification_service.send_email(job()) == expected


def test_timeout_is_ambiguous_and_unreachable_is_not(configured):

    with patch(
        "notification_service.httpx.post",
        side_effect=httpx.ReadTimeout("slow")
    ):

        assert notification_service.send_email(job()) == SendResult(
            "retry_ambiguous", error="provider_timeout"
        )

    with patch(
        "notification_service.httpx.post",
        side_effect=httpx.ConnectError("down")
    ):

        assert notification_service.send_email(job()) == SendResult(
            "retry", error="provider_unreachable"
        )


def test_accepted_without_a_message_id_is_ambiguous(configured):

    with patch(
        "notification_service.httpx.post",
        return_value=reply(200, {"unexpected": True})
    ):

        assert notification_service.send_email(job()).outcome == (
            "retry_ambiguous"
        )


def test_no_recipients_fails_without_calling_the_provider(configured):

    with patch("notification_service.httpx.post") as post:

        result = notification_service.send_email(job(recipients=[]))

    assert result == SendResult("failed", error="no_recipients")

    post.assert_not_called()


def test_retry_delays_grow_and_stop_growing():

    delays = [notification_service.retry_delay(n) for n in range(0, 8)]

    assert delays == [60, 60, 300, 900, 3600, 3600, 3600, 3600]


# =========================================
# THE WORKER
# =========================================

class Queue:
    """Stand-in for the database's queue functions."""

    def __init__(self, batches, complete_error_for=()):

        self.batches = list(batches)

        self.completed = []

        self.complete_error_for = set(complete_error_for)

    def rpc(self, name, params):

        self.call = (name, params)

        return self

    def execute(self):

        name, params = self.call

        if name == "claim_notifications":

            self.claim_params = params

            return SimpleNamespace(
                data=self.batches.pop(0) if self.batches else []
            )

        if params["target"] in self.complete_error_for:
            raise RuntimeError("database unreachable")

        self.completed.append(params)

        return SimpleNamespace(
            data="accepted" if params["outcome"] == "accepted" else "queued"
        )


def test_worker_sends_each_claimed_alert_and_records_it(configured):

    first, second = job(), job(attempt=3)

    queue = Queue([[first, second]])

    with patch(
        "notification_service.get_database", return_value=queue
    ), patch(
        "notification_service.httpx.post",
        side_effect=[reply(200, {"id": "m-1"}), reply(503)]
    ):

        handled = worker.run_once()

    assert handled == 2

    assert queue.claim_params == {
        "batch_size": notification_service.BATCH_SIZE,
        "lease_seconds": notification_service.LEASE_SECONDS,
    }

    accepted, retried = queue.completed

    assert accepted == {
        "target": first["id"],
        "lease": first["lease_token"],
        "outcome": "accepted",
        "provider_id": "m-1",
        "error": None,
        "retry_seconds": 60,
        "recipients": 1,
    }

    # The third attempt failed: wait 15 minutes.
    assert retried["outcome"] == "retry"

    assert retried["error"] == "http_503"

    assert retried["retry_seconds"] == 900


def test_one_alert_failing_to_record_does_not_stop_the_rest(configured):

    first, second = job(), job()

    queue = Queue([[first, second]], complete_error_for=[first["id"]])

    with patch(
        "notification_service.get_database", return_value=queue
    ), patch(
        "notification_service.httpx.post",
        return_value=reply(200, {"id": "m"})
    ):

        assert worker.run_once() == 2

    assert [done["target"] for done in queue.completed] == [second["id"]]


def test_worker_keeps_claiming_while_batches_are_full(configured):

    full = [job() for _ in range(notification_service.BATCH_SIZE)]

    queue = Queue([full, [job()]])

    with patch(
        "notification_service.get_database", return_value=queue
    ), patch(
        "notification_service.httpx.post",
        return_value=reply(200, {"id": "m"})
    ):

        assert worker.run_once() == notification_service.BATCH_SIZE + 1


def test_worker_refuses_to_start_without_settings(capsys):

    assert worker.main(["--once"]) == 1

    assert "RESEND_API_KEY" in capsys.readouterr().out


def test_worker_once_sends_and_stops(configured, capsys):

    queue = Queue([[job()]])

    with patch(
        "notification_service.get_database", return_value=queue
    ), patch(
        "notification_service.httpx.post",
        return_value=reply(200, {"id": "m"})
    ):

        assert worker.main(["--once"]) == 0

    assert "Alerts handled: 1" in capsys.readouterr().out


def test_inline_worker_is_off_unless_asked_for(monkeypatch):

    assert worker.inline_enabled() is False

    monkeypatch.setenv("CORESTORE_ALERT_WORKER", "inline")

    assert worker.inline_enabled() is True


# =========================================
# DELIVERY REPORTS
# =========================================

def sign(body: bytes, message_id="msg_1", timestamp=None) -> dict:

    timestamp = str(int(time.time()) if timestamp is None else timestamp)

    key = base64.b64decode(WEBHOOK_SECRET.removeprefix("whsec_"))

    signature = base64.b64encode(
        hmac.new(
            key,
            f"{message_id}.{timestamp}.".encode() + body,
            hashlib.sha256
        ).digest()
    ).decode()

    return {
        "svix-id": message_id,
        "svix-timestamp": timestamp,
        "svix-signature": f"v1,{signature}",
        "Content-Type": "application/json",
    }


def report(kind="email.delivered", email_id="resend-message-1") -> bytes:

    return json.dumps(
        {"type": kind, "data": {"email_id": email_id}}
    ).encode()


@pytest.fixture
def client():

    original = app.dependency_overrides.copy()

    try:

        with TestClient(app) as test_client:
            yield test_client

    finally:

        app.dependency_overrides.clear()

        app.dependency_overrides.update(original)


class Reports:

    def __init__(self, changed=True):
        self.calls = []
        self.changed = changed

    def rpc(self, name, params):
        self.calls.append((name, params))
        return self

    def execute(self):
        return SimpleNamespace(data=self.changed)


def test_reports_are_refused_until_a_secret_is_set(client):

    body = report()

    response = client.post(
        "/api/v1/webhooks/resend", content=body, headers=sign(body)
    )

    assert response.status_code == 404


@pytest.mark.parametrize("kind, expected", [
    ("email.delivered", "delivered"),
    ("email.bounced", "bounced"),
    ("email.complained", "bounced"),
])
def test_signed_report_is_recorded(client, monkeypatch, kind, expected):

    monkeypatch.setenv("RESEND_WEBHOOK_SECRET", WEBHOOK_SECRET)

    reports = Reports()

    body = report(kind)

    with patch("notification_service.get_database", return_value=reports):

        response = client.post(
            "/api/v1/webhooks/resend", content=body, headers=sign(body)
        )

    assert response.status_code == 200

    assert response.json() == {"received": True, "changed": True}

    assert reports.calls == [(
        "record_delivery_report",
        {"provider_id": "resend-message-1", "report": expected},
    )]


def test_other_report_kinds_are_accepted_and_ignored(client, monkeypatch):

    monkeypatch.setenv("RESEND_WEBHOOK_SECRET", WEBHOOK_SECRET)

    reports = Reports()

    body = report("email.opened")

    with patch("notification_service.get_database", return_value=reports):

        response = client.post(
            "/api/v1/webhooks/resend", content=body, headers=sign(body)
        )

    assert response.status_code == 200

    assert response.json()["changed"] is False

    assert reports.calls == []


def test_forged_changed_or_old_reports_are_refused(client, monkeypatch):

    monkeypatch.setenv("RESEND_WEBHOOK_SECRET", WEBHOOK_SECRET)

    body = report()

    reports = Reports()

    attempts = {
        "no signature": {"Content-Type": "application/json"},
        "wrong signature": {
            **sign(body), "svix-signature": "v1,AAAA"
        },
        "signed for another body": sign(report("email.bounced")),
        "too old": sign(body, timestamp=int(time.time()) - 3600),
        "from the future": sign(body, timestamp=int(time.time()) + 3600),
        "not a time": {**sign(body), "svix-timestamp": "soon"},
    }

    with patch("notification_service.get_database", return_value=reports):

        for case, headers in attempts.items():

            response = client.post(
                "/api/v1/webhooks/resend", content=body, headers=headers
            )

            assert response.status_code == 401, case

            assert response.json()["error"]["code"] == "INVALID_SIGNATURE"

    assert reports.calls == []


def test_one_of_several_signatures_is_enough():

    body = report()

    headers = sign(body)

    assert notification_service.webhook_signature_valid(
        WEBHOOK_SECRET,
        headers["svix-id"],
        headers["svix-timestamp"],
        f"v1,AAAA {headers['svix-signature']} v2,ignored",
        body
    )


def test_report_is_retried_by_the_provider_when_it_cannot_be_saved(
    client,
    monkeypatch
):

    monkeypatch.setenv("RESEND_WEBHOOK_SECRET", WEBHOOK_SECRET)

    body = report()

    # The shared setup blocks the database.
    response = client.post(
        "/api/v1/webhooks/resend", content=body, headers=sign(body)
    )

    assert response.status_code == 503


# =========================================
# DASHBOARD ROUTES
# =========================================

def task_record(**changes) -> dict:

    return {
        "id": str(uuid4()),
        "business_id": BUSINESS_ID,
        "lead_id": str(uuid4()),
        "ticket_id": None,
        "type": "lead_follow_up",
        "status": "pending",
        "due_at": "2026-12-07T14:30:00Z",
        "completed_at": None,
        "completed_by": None,
        "created_at": "2026-12-04T21:30:00Z",
        "updated_at": "2026-12-04T21:30:00Z",
        **changes,
    }


def notification_record(**changes) -> dict:

    return {
        "id": str(uuid4()),
        "business_id": BUSINESS_ID,
        "event_type": "lead_created",
        "lead_id": str(uuid4()),
        "ticket_id": None,
        "dedupe_key": "lead_created:x",
        "channel": "email",
        "state": "failed",
        "attempts": 5,
        "max_attempts": 5,
        "next_attempt_at": "2026-12-04T21:30:00Z",
        "lease_token": None,
        "provider_message_id": None,
        "error_code": "no_recipients",
        "recipient_count": 0,
        "manual_retries": 0,
        "created_at": "2026-12-04T21:30:00Z",
        "accepted_at": None,
        "delivered_at": None,
        "retried_at": None,
        **changes,
    }


def sign_in(role="owner", db=None, auth_method="account"):

    database = db if db is not None else object()

    app.dependency_overrides[get_admin_context] = lambda: AdminContext(
        user_id=USER_ID if auth_method == "account" else None,
        business_id=BUSINESS_ID,
        role=role,
        db=database,
        auth_method=auth_method
    )

    return {"Authorization": "Bearer test"}


def test_dashboard_routes_need_a_sign_in(client):

    for method, path in (
        ("get", "/api/admin/tasks"),
        ("patch", f"/api/admin/tasks/{uuid4()}"),
        ("get", "/api/admin/notifications"),
        ("post", f"/api/admin/notifications/{uuid4()}/retry"),
        ("get", "/api/admin/alert-settings"),
        ("patch", "/api/admin/alert-settings"),
    ):

        response = getattr(client, method)(path)

        assert response.status_code == 401, path


def test_tasks_are_listed_for_the_signed_in_business(client):

    headers = sign_in("agent")

    with patch(
        "business_service.get_tasks", return_value=[task_record()]
    ) as get_tasks:

        response = client.get(
            "/api/admin/tasks?open_only=true", headers=headers
        )

    assert response.status_code == 200

    [task] = response.json()

    assert task["status"] == "pending"

    # Internal columns are not sent to the browser.
    assert "completed_by" not in task

    assert get_tasks.call_args.args[1:] == (BUSINESS_ID, True)


def test_any_member_can_change_a_task_status(client):

    headers = sign_in("agent")

    task = task_record(status="done", completed_at="2026-12-05T10:00:00Z")

    with patch(
        "business_service.update_task", return_value=task
    ) as update:

        response = client.patch(
            f"/api/admin/tasks/{task['id']}",
            json={"status": "done"},
            headers=headers
        )

    assert response.status_code == 200

    assert response.json()["completed_at"] is not None

    assert update.call_args.args[2:] == ("done", BUSINESS_ID, None)


def test_task_status_is_validated_and_missing_tasks_are_404(client):

    headers = sign_in("agent")

    with patch("business_service.update_task", return_value=None) as update:

        missing = client.patch(
            f"/api/admin/tasks/{uuid4()}",
            json={"status": "done"},
            headers=headers
        )

        invalid = client.patch(
            f"/api/admin/tasks/{uuid4()}",
            json={"status": "forgotten"},
            headers=headers
        )

        extra = client.patch(
            f"/api/admin/tasks/{uuid4()}",
            json={"status": "done", "due_at": "2030-01-01T00:00:00Z"},
            headers=headers
        )

    assert missing.status_code == 404

    assert invalid.status_code == 422

    # A due time cannot be changed here.
    assert extra.status_code == 422

    assert update.call_count == 1


def test_task_update_sends_only_the_status_to_the_database():

    import business_service

    class Database:

        def table(self, name):
            self.name = name
            return self

        def update(self, data):
            self.data = data
            return self

        def eq(self, column, value):
            self.filters = [*getattr(self, "filters", []), (column, value)]
            return self

        def execute(self):
            return SimpleNamespace(data=[task_record(status="done")])

    database = Database()

    task_id = uuid4()

    business_service.update_task(database, task_id, "done", BUSINESS_ID)

    assert database.name == "tasks"

    assert database.data == {"status": "done"}

    assert database.filters == [
        ("id", str(task_id)), ("business_id", BUSINESS_ID)
    ]


def test_alerts_are_listed_with_their_state(client):

    headers = sign_in("agent")

    with patch(
        "business_service.get_notifications",
        return_value=[notification_record()]
    ):

        response = client.get("/api/admin/notifications", headers=headers)

    assert response.status_code == 200

    [alert] = response.json()

    assert alert["state"] == "failed"

    assert alert["error_code"] == "no_recipients"

    # Queue internals stay on the server.
    for hidden in ("lease_token", "dedupe_key", "provider_message_id"):
        assert hidden not in alert


def test_agents_cannot_send_an_alert_again(client):

    headers = sign_in("agent")

    with patch("business_service.retry_notification") as retry:

        response = client.post(
            f"/api/admin/notifications/{uuid4()}/retry", headers=headers
        )

    assert response.status_code == 403

    retry.assert_not_called()


def test_owner_sends_a_failed_alert_again(client):

    headers = sign_in("owner")

    failed = notification_record()

    queued = {**failed, "state": "queued", "attempts": 0, "error_code": None}

    with patch(
        "business_service.get_notification", side_effect=[failed, queued]
    ), patch(
        "business_service.retry_notification", return_value=True
    ) as retry:

        response = client.post(
            f"/api/admin/notifications/{failed['id']}/retry",
            headers=headers
        )

    assert response.status_code == 202

    assert response.json()["state"] == "queued"

    assert retry.call_args.kwargs == {"with_account": True}


def test_retry_of_a_missing_or_healthy_alert_is_refused(client):

    headers = sign_in("admin")

    with patch(
        "business_service.get_notification", return_value=None
    ):

        missing = client.post(
            f"/api/admin/notifications/{uuid4()}/retry", headers=headers
        )

    delivered = notification_record(state="delivered")

    with patch(
        "business_service.get_notification", return_value=delivered
    ), patch(
        "business_service.retry_notification", return_value=False
    ):

        healthy = client.post(
            f"/api/admin/notifications/{delivered['id']}/retry",
            headers=headers
        )

    assert missing.status_code == 404

    assert healthy.status_code == 409


def test_retry_goes_through_the_database_function_for_accounts():

    import business_service

    class Database:

        def rpc(self, name, params):
            self.call = (name, params)
            return self

        def execute(self):
            return SimpleNamespace(data=True)

    database = Database()

    alert = notification_record()

    assert business_service.retry_notification(
        database, alert, BUSINESS_ID, with_account=True
    ) is True

    assert database.call == ("retry_notification", {"target": alert["id"]})


def test_development_token_retry_is_limited_to_failed_alerts():

    import business_service

    class Database:

        def table(self, name):
            self.name = name
            return self

        def update(self, data):
            self.data = data
            return self

        def eq(self, column, value):
            self.filters = [*getattr(self, "filters", []), (column, value)]
            return self

        def in_(self, column, values):
            self.allowed = (column, values)
            return self

        def execute(self):
            return SimpleNamespace(data=[{}])

    database = Database()

    alert = notification_record(manual_retries=2)

    assert business_service.retry_notification(
        database, alert, BUSINESS_ID, with_account=False
    ) is True

    assert database.name == "notifications"

    assert database.data["state"] == "queued"

    assert database.data["attempts"] == 0

    # A new send key, so the provider sends it again.
    assert database.data["manual_retries"] == 3

    assert database.filters == [
        ("id", alert["id"]), ("business_id", BUSINESS_ID)
    ]

    assert database.allowed == ("state", ["failed", "bounced", "unknown"])


def test_alert_settings_show_recipients_and_whether_sending_is_set_up(
    client,
    monkeypatch
):

    headers = sign_in("agent")

    with patch(
        "business_service.get_alert_recipients",
        return_value=["owner@example.com"]
    ):

        before = client.get("/api/admin/alert-settings", headers=headers)

        monkeypatch.setenv("RESEND_API_KEY", "re_test_key")

        monkeypatch.setenv("CORESTORE_ALERT_FROM", "alerts@example.com")

        after = client.get("/api/admin/alert-settings", headers=headers)

    assert before.json() == {
        "recipients": ["owner@example.com"],
        "sending_configured": False,
    }

    assert after.json()["sending_configured"] is True


def test_owner_changes_the_alert_recipients(client):

    headers = sign_in("owner")

    with patch(
        "business_service.update_alert_recipients",
        side_effect=lambda db, recipients, business_id: recipients
    ) as update:

        response = client.patch(
            "/api/admin/alert-settings",
            json={"recipients": [
                "Owner@Example.com", "office@example.com",
                "owner@example.com"
            ]},
            headers=headers
        )

    assert response.status_code == 200

    # Lower case, repeats removed.
    assert response.json()["recipients"] == [
        "owner@example.com", "office@example.com"
    ]

    assert update.call_args.args[2] == BUSINESS_ID


def test_alert_recipients_are_validated(client):

    owner = sign_in("owner")

    with patch("business_service.update_alert_recipients") as update:

        not_an_email = client.patch(
            "/api/admin/alert-settings",
            json={"recipients": ["not-an-email"]},
            headers=owner
        )

        too_many = client.patch(
            "/api/admin/alert-settings",
            json={"recipients": [
                f"person{n}@example.com" for n in range(11)
            ]},
            headers=owner
        )

        agent = sign_in("agent")

        forbidden = client.patch(
            "/api/admin/alert-settings",
            json={"recipients": ["owner@example.com"]},
            headers=agent
        )

    assert not_an_email.status_code == 422

    assert too_many.status_code == 422

    assert forbidden.status_code == 403

    update.assert_not_called()


def test_lists_still_load_before_the_migration_is_run():
    """Tasks that cannot be read do not hide the leads."""

    import business_service

    class Database:

        def table(self, name):
            raise RuntimeError("relation does not exist")

    leads = [{"id": "lead-1"}]

    business_service.attach_tasks(Database(), BUSINESS_ID, leads, "lead_id")

    assert leads == [{"id": "lead-1", "task": None}]


# =========================================
# THE API CAN RUN THE WORKER ITSELF
# =========================================

def test_api_starts_the_inline_worker_only_when_configured(
    monkeypatch,
    configured
):

    started = []

    async def fake_worker():
        started.append(True)

    with patch("worker.run_inline", fake_worker):

        with TestClient(app):
            pass

        assert started == []

        monkeypatch.setenv("CORESTORE_ALERT_WORKER", "inline")

        with TestClient(app) as running:

            running.get("/health")

        assert started == [True]


def test_inline_worker_does_not_start_without_email_settings(monkeypatch):

    monkeypatch.setenv("CORESTORE_ALERT_WORKER", "inline")

    started = []

    async def fake_worker():
        started.append(True)

    with patch("worker.run_inline", fake_worker):

        with TestClient(app):
            pass

    assert started == []
