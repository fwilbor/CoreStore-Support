"""
CoreStore Support: team, privacy requests and audit
log tests (v0.7 step 7).

Covers the API side of:

AT-04  an agent (or administrator) cannot invite,
       change roles or remove members: 403, nothing
       is written and no email is sent
AT-23  a customer's deletion request is recorded
       without saying what the business holds, and
       only an owner or administrator can approve
       it, for their own business

The database's own enforcement, and what a deletion
removes, are checked in
migrations/tests/security_checks.sql.
"""

from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

import httpx
import pytest

from fastapi.testclient import TestClient

import invitations
import rate_limit

from auth import (
    AdminContext,
    AdminSession,
    get_admin_context,
    get_admin_session
)
from conftest import DEFAULT_BUSINESS_ID
from invitations import Delivery
from main import app
from tenant_service import TenantNotFound
from test_knowledge_workflow import (
    DatabaseError,
    WorkflowQuery,
    WorkflowStore
)


BUSINESS_ID = str(uuid4())

OTHER_BUSINESS_ID = str(uuid4())

USER_ID = str(uuid4())

MEMBER_ID = str(uuid4())


# =========================================
# A STAND-IN DATABASE
# =========================================

class TeamQuery(WorkflowQuery):

    def lt(self, column, value):
        self.filters.append(lambda row: row.get(column) < value)
        return self

    def execute(self):

        if self.new_row is not None:

            refusal = self.store.refuse.get(self.table)

            if refusal:
                raise DatabaseError(refusal)

            if self.table == "business_invitations":

                # What the database fills in (migration 013).
                self.new_row = {
                    "status": "pending",
                    "invited_by": USER_ID,
                    "created_at": "2026-12-03T12:00:00Z",
                    "expires_at": "2026-12-10T12:00:00Z",
                    **self.new_row,
                    "email": self.new_row["email"].lower(),
                }

        elif (self.changes is not None or self.removing) and (
            self.store.refuse.get(self.table)
        ):
            raise DatabaseError(self.store.refuse[self.table])

        return super().execute()


class TeamStore(WorkflowStore):

    def __init__(self):

        super().__init__()

        # table -> the error code the database answers with
        self.refuse = {}

        self.tables["businesses"] = [
            {"id": BUSINESS_ID, "name": "Corner Bakery", "industry": "Food"},
            {"id": OTHER_BUSINESS_ID, "name": "Other Shop", "industry": "Retail"},
        ]

    def table(self, name):
        return TeamQuery(self, name)

    from_ = table


def member(user_id=MEMBER_ID, role="agent", business_id=BUSINESS_ID):

    return {
        "business_id": business_id,
        "user_id": user_id,
        "role": role,
        "created_at": "2026-12-01T12:00:00Z",
    }


def invitation(**changes):

    return {
        "id": str(uuid4()),
        "business_id": BUSINESS_ID,
        "email": "new.person@example.com",
        "role": "agent",
        "status": "pending",
        "invited_by": USER_ID,
        "accepted_by": None,
        "created_at": "2026-12-03T12:00:00Z",
        "expires_at": "2026-12-10T12:00:00Z",
        "closed_at": None,
        **changes,
    }


def privacy_request(**changes):

    return {
        "id": str(uuid4()),
        "business_id": BUSINESS_ID,
        "request_type": "delete",
        "email": "gone@example.com",
        "status": "pending",
        "outcome": None,
        "handled_by": None,
        "handled_at": None,
        "created_at": "2026-12-03T12:00:00Z",
        **changes,
    }


def audit_entry(action, created_at, business_id=BUSINESS_ID, **changes):

    return {
        "id": str(uuid4()),
        "business_id": business_id,
        "actor_id": USER_ID,
        "actor_type": "member",
        "action": action,
        "object_type": None,
        "object_id": None,
        "metadata": {},
        "created_at": created_at,
        **changes,
    }


@pytest.fixture
def store():

    return TeamStore()


@pytest.fixture
def api(store):

    original = app.dependency_overrides.copy()

    def sign_in(role="owner", auth_method="account"):

        app.dependency_overrides[get_admin_context] = lambda: AdminContext(
            user_id=USER_ID if auth_method == "account" else None,
            business_id=BUSINESS_ID,
            role=role,
            db=store,
            auth_method=auth_method
        )

        return {"Authorization": "Bearer test"}

    try:

        with TestClient(app) as client:
            yield client, sign_in

    finally:

        app.dependency_overrides.clear()

        app.dependency_overrides.update(original)


@pytest.fixture
def emails():
    """Stands in for the invitation email. Records each one."""

    with patch(
        "invitations.send_invitation",
        return_value=Delivery("sent", True)
    ) as send:

        yield send


NEW_INVITATION = {"email": "New.Person@Example.com", "role": "admin"}


# =========================================
# SIGN-IN REQUIRED
# =========================================

@pytest.mark.parametrize(
    "method, endpoint, body",
    [
        ("GET", "/api/admin/invitations", None),
        ("POST", "/api/admin/members/invite", NEW_INVITATION),
        ("POST", f"/api/admin/invitations/{uuid4()}/resend", None),
        ("DELETE", f"/api/admin/invitations/{uuid4()}", None),
        ("PATCH", f"/api/admin/members/{uuid4()}", {"role": "owner"}),
        ("DELETE", f"/api/admin/members/{uuid4()}", None),
        ("GET", "/api/admin/privacy-requests", None),
        ("POST", f"/api/admin/privacy-requests/{uuid4()}/complete", None),
        ("POST", f"/api/admin/privacy-requests/{uuid4()}/decline", None),
        ("GET", "/api/admin/audit-log", None),
    ]
)
def test_sign_in_required(emails, method, endpoint, body):

    with TestClient(app) as client:

        response = client.request(method, endpoint, json=body)

    assert response.status_code == 401

    emails.assert_not_called()


# =========================================
# AT-04: ONLY OWNERS MANAGE THE TEAM
# =========================================

@pytest.mark.parametrize("role", ["agent", "admin"])
@pytest.mark.parametrize(
    "method, endpoint, body",
    [
        ("GET", "/api/admin/invitations", None),
        ("POST", "/api/admin/members/invite", NEW_INVITATION),
        ("POST", "/api/admin/invitations/{invitation}/resend", None),
        ("DELETE", "/api/admin/invitations/{invitation}", None),
        ("PATCH", "/api/admin/members/{member}", {"role": "owner"}),
        ("DELETE", "/api/admin/members/{member}", None),
    ]
)
def test_only_owners_manage_the_team(
    api, store, emails, role, method, endpoint, body
):

    client, sign_in = api

    waiting = invitation()

    colleague = member()

    store.tables["business_invitations"] = [waiting]

    store.tables["business_members"] = [colleague]

    response = client.request(
        method,
        endpoint.format(invitation=waiting["id"], member=MEMBER_ID),
        json=body,
        headers=sign_in(role)
    )

    assert response.status_code == 403

    # Nothing was written, and nobody was emailed.
    assert store.updates == 0

    assert store.tables["business_invitations"] == [waiting]

    assert waiting["status"] == "pending"

    assert store.tables["business_members"] == [colleague]

    assert colleague["role"] == "agent"

    emails.assert_not_called()


def test_database_refusal_is_a_403(api, store, emails):
    """The database's own rule, should the API's check be bypassed."""

    client, sign_in = api

    store.refuse["business_invitations"] = "42501"

    response = client.post(
        "/api/admin/members/invite",
        json=NEW_INVITATION,
        headers=sign_in("owner")
    )

    assert response.status_code == 403

    emails.assert_not_called()


# =========================================
# INVITING
# =========================================

@pytest.mark.parametrize("auth_method", ["account", "development_token"])
def test_owner_invites_a_member(api, store, emails, auth_method):

    client, sign_in = api

    response = client.post(
        "/api/admin/members/invite",
        json=NEW_INVITATION,
        headers=sign_in("owner", auth_method)
    )

    assert response.status_code == 202

    body = response.json()

    assert body["delivery"] == "sent"

    assert body["emailed"] is True

    assert body["invitation"]["email"] == "new.person@example.com"

    assert body["invitation"]["role"] == "admin"

    assert body["invitation"]["status"] == "pending"

    saved, = store.tables["business_invitations"]

    assert saved["business_id"] == BUSINESS_ID

    emails.assert_called_once_with(
        "new.person@example.com", "Corner Bakery"
    )


def test_invitation_sends_only_what_the_database_accepts(api, store, emails):
    """The inviter, status and dates are the database's to set."""

    client, sign_in = api

    sent = []

    original = TeamQuery.insert

    def record(self, row):
        sent.append(dict(row))
        return original(self, row)

    with patch.object(TeamQuery, "insert", record):

        client.post(
            "/api/admin/members/invite",
            json=NEW_INVITATION,
            headers=sign_in("owner")
        )

    assert sent == [{
        "business_id": BUSINESS_ID,
        "email": "New.Person@example.com",
        "role": "admin",
    }]


def test_invitation_stands_when_the_email_fails(api, store):

    client, sign_in = api

    with patch(
        "invitations.send_invitation",
        return_value=Delivery("failed", False)
    ):

        response = client.post(
            "/api/admin/members/invite",
            json=NEW_INVITATION,
            headers=sign_in("owner")
        )

    assert response.status_code == 202

    assert response.json()["delivery"] == "failed"

    assert response.json()["emailed"] is False

    assert len(store.tables["business_invitations"]) == 1


@pytest.mark.parametrize(
    "code, wording",
    [
        ("CSMEM", "already a member"),
        ("23505", "already been invited"),
        ("CSLIM", "Too many invitations"),
    ]
)
def test_invitation_the_database_refuses(api, store, emails, code, wording):

    client, sign_in = api

    store.refuse["business_invitations"] = code

    response = client.post(
        "/api/admin/members/invite",
        json=NEW_INVITATION,
        headers=sign_in("owner")
    )

    assert response.status_code == 409

    assert wording in response.json()["detail"]

    emails.assert_not_called()


@pytest.mark.parametrize(
    "body",
    [
        {"email": "not an address", "role": "agent"},
        {"email": "a@example.com", "role": "superuser"},
        {"email": "a@example.com", "role": "agent", "status": "accepted"},
        {"role": "agent"},
    ]
)
def test_invalid_invitation(api, store, emails, body):

    client, sign_in = api

    response = client.post(
        "/api/admin/members/invite",
        json=body,
        headers=sign_in("owner")
    )

    assert response.status_code == 422

    assert store.tables.get("business_invitations", []) == []

    emails.assert_not_called()


def test_invitation_emails_are_limited(api, store, emails, monkeypatch):

    client, sign_in = api

    monkeypatch.setattr(rate_limit.invitation_limiter, "limit", 1)

    headers = sign_in("owner")

    first = client.post(
        "/api/admin/members/invite", json=NEW_INVITATION, headers=headers
    )

    second = client.post(
        "/api/admin/members/invite",
        json={"email": "another@example.com"},
        headers=headers
    )

    assert (first.status_code, second.status_code) == (202, 429)

    # Refused before anything was saved.
    assert len(store.tables["business_invitations"]) == 1

    assert emails.call_count == 1


def test_list_invitations_shows_those_waiting(api, store):

    client, sign_in = api

    store.tables["business_invitations"] = [
        invitation(),
        invitation(email="left@example.com", status="revoked"),
        invitation(email="joined@example.com", status="accepted"),
        invitation(email="elsewhere@example.com", business_id=OTHER_BUSINESS_ID),
    ]

    response = client.get(
        "/api/admin/invitations",
        headers=sign_in("owner")
    )

    assert response.status_code == 200

    assert [row["email"] for row in response.json()] == [
        "new.person@example.com"
    ]


def test_resend_invitation(api, store, emails):

    client, sign_in = api

    waiting = invitation()

    store.tables["business_invitations"] = [waiting]

    response = client.post(
        f"/api/admin/invitations/{waiting['id']}/resend",
        headers=sign_in("owner")
    )

    assert response.status_code == 202

    emails.assert_called_once_with(
        "new.person@example.com", "Corner Bakery"
    )

    assert store.updates == 0


@pytest.mark.parametrize(
    "changes",
    [
        {"status": "revoked"},
        {"status": "accepted"},
        {"business_id": OTHER_BUSINESS_ID},
    ]
)
def test_resend_closed_or_foreign_invitation(api, store, emails, changes):

    client, sign_in = api

    closed = invitation(**changes)

    store.tables["business_invitations"] = [closed]

    headers = sign_in("owner")

    resent = client.post(
        f"/api/admin/invitations/{closed['id']}/resend",
        headers=headers
    )

    revoked = client.delete(
        f"/api/admin/invitations/{closed['id']}",
        headers=headers
    )

    assert (resent.status_code, revoked.status_code) == (404, 404)

    emails.assert_not_called()

    assert closed["status"] == changes.get("status", "pending")


def test_revoke_invitation(api, store):

    client, sign_in = api

    waiting = invitation()

    store.tables["business_invitations"] = [waiting]

    response = client.delete(
        f"/api/admin/invitations/{waiting['id']}",
        headers=sign_in("owner")
    )

    assert response.status_code == 204

    assert waiting["status"] == "revoked"


# =========================================
# THE INVITATION EMAIL
# =========================================

class FakeAuthError(Exception):

    def __init__(self, code, status=422, message=""):

        super().__init__(message)

        self.code = code

        self.status = status

        self.message = message


def supabase(error=None):
    """Stands in for the Supabase client. Records each invitation."""

    invited = []

    def invite_user_by_email(email, options):

        invited.append((email, options))

        if error:
            raise error

    client = SimpleNamespace(
        auth=SimpleNamespace(
            admin=SimpleNamespace(
                invite_user_by_email=invite_user_by_email
            )
        )
    )

    return client, invited


def test_new_person_is_invited_through_supabase(monkeypatch):

    monkeypatch.setenv("CORESTORE_DASHBOARD_URL", "https://app.example.com/")

    client, invited = supabase()

    with patch("invitations.get_database", return_value=client):

        delivery = invitations.send_invitation(
            "new.person@example.com", "Corner Bakery"
        )

    assert delivery == Delivery("sent", True)

    assert invited == [(
        "new.person@example.com",
        {"redirect_to": "https://app.example.com/admin"},
    )]


@pytest.mark.parametrize(
    "error",
    [
        FakeAuthError("email_exists"),
        FakeAuthError(
            None,
            message="A user with this email address has already "
                    "been registered"
        ),
    ]
)
def test_person_with_an_account_is_sent_a_notice(monkeypatch, error):

    monkeypatch.setenv("RESEND_API_KEY", "re_test")

    monkeypatch.setenv("CORESTORE_ALERT_FROM", "alerts@example.com")

    client, _ = supabase(error)

    with patch(
        "invitations.get_database", return_value=client
    ), patch(
        "invitations.httpx.post",
        return_value=httpx.Response(200, json={"id": "email_1"})
    ) as post:

        delivery = invitations.send_invitation(
            "member@example.com", "Corner Bakery"
        )

    assert delivery == Delivery("existing_account", True)

    sent = post.call_args.kwargs["json"]

    assert sent["to"] == ["member@example.com"]

    assert "Corner Bakery" in sent["subject"]

    assert "/admin" in sent["text"]


def test_person_with_an_account_when_email_is_not_set_up():

    client, _ = supabase(FakeAuthError("email_exists"))

    with patch("invitations.get_database", return_value=client):

        delivery = invitations.send_invitation(
            "member@example.com", "Corner Bakery"
        )

    # They join by signing in. Nobody was emailed.
    assert delivery == Delivery("existing_account", False)


@pytest.mark.parametrize(
    "error",
    [
        FakeAuthError("over_email_send_rate_limit", status=429),
        RuntimeError("Supabase is unreachable."),
    ]
)
def test_failed_invitation_email_never_raises(error, caplog):

    client, _ = supabase(error)

    with patch("invitations.get_database", return_value=client):

        delivery = invitations.send_invitation(
            "new.person@example.com", "Corner Bakery"
        )

    assert delivery == Delivery("failed", False)

    # The address is not written to the log.
    assert "new.person" not in caplog.text


# =========================================
# AN INVITATION BECOMES A MEMBERSHIP AT SIGN-IN
# =========================================

@pytest.fixture
def session(store):

    original = app.dependency_overrides.copy()

    def sign_in(memberships, auth_method="account"):

        app.dependency_overrides[get_admin_session] = lambda: AdminSession(
            user_id=USER_ID,
            memberships=memberships,
            db=store,
            auth_method=auth_method
        )

    try:

        with TestClient(app) as client:
            yield client, sign_in

    finally:

        app.dependency_overrides.clear()

        app.dependency_overrides.update(original)


def test_signing_in_accepts_an_invitation(session, store):

    client, sign_in = session

    # Not a member of anything yet.
    sign_in([])

    def accept(_):

        store.tables["business_members"] = [
            member(USER_ID, "admin")
        ]

        return 1

    store.results["accept_business_invitations"] = accept

    response = client.get(
        "/api/admin/businesses",
        headers={"Authorization": "Bearer test"}
    )

    assert response.status_code == 200

    assert response.json() == [{
        "business_id": BUSINESS_ID,
        "business_name": "Corner Bakery",
        "role": "admin",
    }]


def test_signing_in_without_an_invitation_changes_nothing(session, store):

    client, sign_in = session

    sign_in([{"business_id": BUSINESS_ID, "role": "agent"}])

    store.results["accept_business_invitations"] = 0

    response = client.get(
        "/api/admin/businesses",
        headers={"Authorization": "Bearer test"}
    )

    assert [row["role"] for row in response.json()] == ["agent"]


def test_sign_in_works_before_migration_013(session, store):

    client, sign_in = session

    sign_in([{"business_id": BUSINESS_ID, "role": "owner"}])

    def missing(_):
        raise DatabaseError("PGRST202")

    store.results["accept_business_invitations"] = missing

    response = client.get(
        "/api/admin/businesses",
        headers={"Authorization": "Bearer test"}
    )

    assert response.status_code == 200

    assert [row["role"] for row in response.json()] == ["owner"]


def test_development_token_accepts_no_invitations(session, store):

    client, sign_in = session

    sign_in(
        [{"business_id": BUSINESS_ID, "role": "owner"}],
        "development_token"
    )

    client.get(
        "/api/admin/businesses",
        headers={"Authorization": "Bearer test"}
    )

    assert store.calls == []


# =========================================
# ROLES AND REMOVAL
# =========================================

def test_owner_changes_a_role(api, store):

    client, sign_in = api

    colleague = member()

    store.tables["business_members"] = [colleague]

    response = client.patch(
        f"/api/admin/members/{MEMBER_ID}",
        json={"role": "admin"},
        headers=sign_in("owner")
    )

    assert response.status_code == 200

    assert response.json() == {"role": "admin"}

    assert colleague["role"] == "admin"


def test_owner_removes_a_member(api, store):

    client, sign_in = api

    other = member(business_id=OTHER_BUSINESS_ID)

    store.tables["business_members"] = [member(), other]

    response = client.delete(
        f"/api/admin/members/{MEMBER_ID}",
        headers=sign_in("owner")
    )

    assert response.status_code == 204

    # The same person's membership elsewhere is untouched.
    assert store.tables["business_members"] == [other]


def test_last_owner_is_kept(api, store):

    client, sign_in = api

    only_owner = member(USER_ID, "owner")

    store.tables["business_members"] = [only_owner]

    store.refuse["business_members"] = "CSOWN"

    headers = sign_in("owner")

    demoted = client.patch(
        f"/api/admin/members/{USER_ID}",
        json={"role": "agent"},
        headers=headers
    )

    removed = client.delete(
        f"/api/admin/members/{USER_ID}",
        headers=headers
    )

    assert (demoted.status_code, removed.status_code) == (409, 409)

    assert "at least one owner" in demoted.json()["detail"]

    assert store.tables["business_members"] == [only_owner]

    assert only_owner["role"] == "owner"


def test_member_of_another_business_is_not_found(api, store):

    client, sign_in = api

    elsewhere = member(business_id=OTHER_BUSINESS_ID)

    store.tables["business_members"] = [elsewhere]

    headers = sign_in("owner")

    changed = client.patch(
        f"/api/admin/members/{MEMBER_ID}",
        json={"role": "owner"},
        headers=headers
    )

    removed = client.delete(
        f"/api/admin/members/{MEMBER_ID}",
        headers=headers
    )

    assert (changed.status_code, removed.status_code) == (404, 404)

    assert store.tables["business_members"] == [elsewhere]

    assert elsewhere["role"] == "agent"


def test_invalid_role(api, store):

    client, sign_in = api

    store.tables["business_members"] = [member()]

    response = client.patch(
        f"/api/admin/members/{MEMBER_ID}",
        json={"role": "superuser"},
        headers=sign_in("owner")
    )

    assert response.status_code == 422

    assert store.updates == 0


# =========================================
# AT-23: A CUSTOMER ASKS FOR DELETION
# =========================================

REQUEST_URL = "/api/v1/public/default/privacy-requests"


@pytest.fixture
def public(store):

    with patch(
        "business_service.get_database", return_value=store
    ), TestClient(app) as client:

        yield client


def test_customer_request_is_recorded(public, store):

    response = public.post(
        REQUEST_URL,
        json={"email": "Gone@Example.com"}
    )

    assert response.status_code == 202

    # Says nothing about what the business holds.
    assert response.json() == {"status": "received"}

    (function, arguments), = store.calls

    assert function == "record_privacy_request"

    assert arguments["target_business"] == DEFAULT_BUSINESS_ID

    assert arguments["request_email"].lower() == "gone@example.com"

    # Nothing is deleted by asking.
    assert store.updates == 0


def test_customer_request_cannot_name_a_business(public, store):
    """The business comes from the address, never from the body."""

    response = public.post(
        REQUEST_URL,
        json={"email": "gone@example.com", "business_id": BUSINESS_ID}
    )

    assert response.status_code == 422

    assert store.calls == []


def test_customer_request_needs_an_email_address(public, store):

    response = public.post(REQUEST_URL, json={"email": "not an address"})

    assert response.status_code == 422

    assert store.calls == []


def test_customer_request_for_an_unknown_business(public, store):

    with patch(
        "public_routes.load_tenant_by_locator",
        side_effect=TenantNotFound("no-such-business")
    ):

        response = public.post(
            "/api/v1/public/no-such-business/privacy-requests",
            json={"email": "gone@example.com"}
        )

    assert response.status_code == 404

    assert store.calls == []


def test_customer_requests_are_limited(public, store):

    statuses = [
        public.post(
            REQUEST_URL,
            json={"email": f"person{number}@example.com"}
        ).status_code
        for number in range(4)
    ]

    assert statuses == [202, 202, 202, 429]

    assert len(store.calls) == 3


def test_customer_is_not_told_it_worked_when_it_did_not(public, store):

    def broken(_):
        raise RuntimeError("Database is down.")

    store.results["record_privacy_request"] = broken

    response = public.post(
        REQUEST_URL,
        json={"email": "gone@example.com"}
    )

    assert response.status_code == 503

    assert "could not be recorded" in response.json()["error"]["message"]


# =========================================
# AT-23: HANDLING A REQUEST
# =========================================

@pytest.mark.parametrize(
    "method, endpoint",
    [
        ("GET", "/api/admin/privacy-requests"),
        ("POST", "/api/admin/privacy-requests/{request}/complete"),
        ("POST", "/api/admin/privacy-requests/{request}/decline"),
        ("GET", "/api/admin/audit-log"),
    ]
)
def test_agent_has_no_part_in_privacy_requests(api, store, method, endpoint):

    client, sign_in = api

    waiting = privacy_request()

    store.tables["privacy_requests"] = [waiting]

    response = client.request(
        method,
        endpoint.format(request=waiting["id"]),
        headers=sign_in("agent")
    )

    assert response.status_code == 403

    assert store.calls == []

    assert waiting["status"] == "pending"


@pytest.mark.parametrize("role", ["owner", "admin"])
def test_list_privacy_requests(api, store, role):

    client, sign_in = api

    store.tables["privacy_requests"] = [
        privacy_request(),
        privacy_request(
            email=None,
            status="completed",
            outcome={"leads": 1, "support_tickets": 0},
            handled_by=USER_ID,
            handled_at="2026-12-03T13:00:00Z"
        ),
        privacy_request(business_id=OTHER_BUSINESS_ID, email="theirs@example.com"),
    ]

    response = client.get(
        "/api/admin/privacy-requests",
        headers=sign_in(role)
    )

    assert response.status_code == 200

    waiting, done = response.json()

    assert waiting["email"] == "gone@example.com"

    assert done["email"] is None

    assert done["outcome"] == {"leads": 1, "support_tickets": 0}


@pytest.mark.parametrize("role", ["owner", "admin"])
def test_approving_a_request_deletes_through_the_database(api, store, role):

    client, sign_in = api

    waiting = privacy_request()

    store.tables["privacy_requests"] = [waiting]

    store.results["complete_privacy_request"] = {
        "leads": 1,
        "support_tickets": 1,
        "conversations": 1,
        "alerts_cancelled": 2,
    }

    response = client.post(
        f"/api/admin/privacy-requests/{waiting['id']}/complete",
        headers=sign_in(role)
    )

    assert response.status_code == 200

    assert response.json() == {
        "leads": 1,
        "support_tickets": 1,
        "conversations": 1,
        "alerts_cancelled": 2,
    }

    # One call: the deletion and closing the request
    # happen together in the database, for this
    # business only.
    assert store.calls == [(
        "complete_privacy_request",
        {
            "target_business": BUSINESS_ID,
            "target_request": waiting["id"],
        }
    )]


@pytest.mark.parametrize(
    "code, status",
    [("CS404", 404), ("42501", 403), ("XX000", 503)]
)
def test_approving_a_request_the_database_refuses(api, store, code, status):

    client, sign_in = api

    def refuse(_):
        raise DatabaseError(code)

    store.results["complete_privacy_request"] = refuse

    response = client.post(
        f"/api/admin/privacy-requests/{uuid4()}/complete",
        headers=sign_in("owner")
    )

    assert response.status_code == status

    if status == 503:
        assert "Nothing was deleted" in response.json()["detail"]


def test_declining_a_request(api, store):

    client, sign_in = api

    waiting = privacy_request()

    store.tables["privacy_requests"] = [waiting]

    response = client.post(
        f"/api/admin/privacy-requests/{waiting['id']}/decline",
        headers=sign_in("admin")
    )

    assert response.status_code == 200

    assert response.json()["status"] == "declined"

    # Declining deletes nothing.
    assert store.calls == []


@pytest.mark.parametrize(
    "changes",
    [{"status": "completed", "email": None}, {"business_id": OTHER_BUSINESS_ID}]
)
def test_declining_a_handled_or_foreign_request(api, store, changes):

    client, sign_in = api

    handled = privacy_request(**changes)

    store.tables["privacy_requests"] = [handled]

    response = client.post(
        f"/api/admin/privacy-requests/{handled['id']}/decline",
        headers=sign_in("owner")
    )

    assert response.status_code == 404

    assert handled["status"] == changes.get("status", "pending")


def test_erasing_by_hand_reports_everything_deleted(api, store):

    client, sign_in = api

    store.results["erase_customer_records"] = {
        "leads": 2,
        "support_tickets": 0,
        "conversations": 1,
        "alerts_cancelled": 1,
    }

    response = client.post(
        "/api/admin/customers/erase",
        json={"email": "gone@example.com", "confirm": True},
        headers=sign_in("owner")
    )

    assert response.status_code == 200

    assert response.json()["conversations"] == 1

    assert response.json()["alerts_cancelled"] == 1


# =========================================
# AUDIT LOG
# =========================================

@pytest.mark.parametrize("role", ["owner", "admin"])
def test_audit_log_is_limited_to_the_business(api, store, role):

    client, sign_in = api

    store.tables["audit_logs"] = [
        audit_entry(
            "member.removed", "2026-12-03T12:00:00+00:00",
            object_type="member", object_id=MEMBER_ID,
            metadata={"role": "agent"}
        ),
        audit_entry(
            "member.added", "2026-12-03T10:00:00+00:00",
            business_id=OTHER_BUSINESS_ID
        ),
    ]

    response = client.get(
        "/api/admin/audit-log",
        headers=sign_in(role)
    )

    assert response.status_code == 200

    entry, = response.json()

    assert entry["action"] == "member.removed"

    assert entry["metadata"] == {"role": "agent"}

    assert entry["object_id"] == MEMBER_ID


def test_audit_log_older_entries(api, store):

    client, sign_in = api

    store.tables["audit_logs"] = [
        audit_entry("knowledge.published", "2026-12-03T12:00:00+00:00"),
        audit_entry("member.added", "2026-12-02T12:00:00+00:00"),
    ]

    response = client.get(
        "/api/admin/audit-log",
        params={"before": "2026-12-03T00:00:00+00:00", "limit": 10},
        headers=sign_in("owner")
    )

    assert [entry["action"] for entry in response.json()] == [
        "member.added"
    ]


def test_audit_log_page_size_is_bounded(api):

    client, sign_in = api

    response = client.get(
        "/api/admin/audit-log",
        params={"limit": 1000},
        headers=sign_in("owner")
    )

    assert response.status_code == 422
