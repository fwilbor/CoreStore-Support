"""
CoreStore Support: owner command center tests
(v0.7 step 5).

Covers the API side of:

AT-18  an edit based on an old version is refused
       with 409 and changes nothing
AT-25  metrics: date range rules (the numbers
       themselves are checked against a fixture in
       migrations/tests/security_checks.sql)

plus lead outcomes, reopening, history, the team
list and paged lists.

The database is a small in-memory stand-in that
raises a record's version on every change, as
migration 011 does.
"""

from datetime import date
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

import pytest

from fastapi.testclient import TestClient

import business_service

from auth import AdminContext, get_admin_context
from main import app


BUSINESS_ID = str(uuid4())

OTHER_BUSINESS_ID = str(uuid4())

USER_ID = str(uuid4())


# =========================================
# A STAND-IN DATABASE
# =========================================

class Query:

    def __init__(self, store, table):

        self.store = store
        self.rows = store.tables.setdefault(table, [])
        self.filters = []
        self.changes = None
        self.new_row = None
        self.count = None

    def select(self, *_):
        return self

    def update(self, changes):
        self.changes = changes
        return self

    def insert(self, row):
        self.new_row = row
        return self

    def eq(self, column, value):
        self.filters.append(lambda row: row.get(column) == value)
        return self

    def in_(self, column, values):
        self.filters.append(lambda row: row.get(column) in values)
        return self

    def order(self, *_, **__):
        return self

    def limit(self, count):
        self.count = count
        return self

    def execute(self):

        if self.new_row is not None:

            row = {
                "id": str(uuid4()),
                "metadata": {},
                "occurred_at": "2026-12-03T15:00:00Z",
                **self.new_row,
            }

            self.rows.append(row)

            return SimpleNamespace(data=[row])

        found = [
            row for row in self.rows
            if all(check(row) for check in self.filters)
        ]

        if self.changes is not None:

            for row in found:

                row.update(self.changes)

                if "version" in row:
                    row["version"] += 1

            self.store.updates += len(found)

        return SimpleNamespace(data=[dict(row) for row in found])


class Store:

    def __init__(self):

        self.tables = {}
        self.calls = []
        self.results = {}
        self.updates = 0

    def table(self, name):
        return Query(self, name)

    def rpc(self, function, arguments):

        self.calls.append((function, arguments))

        result = self.results.get(function)

        if callable(result):
            result = result(arguments)

        return SimpleNamespace(
            execute=lambda: SimpleNamespace(data=result)
        )


def lead(**changes) -> dict:

    return {
        "id": str(uuid4()),
        "business_id": BUSINESS_ID,
        "name": "Dana Customer",
        "email": "dana@example.com",
        "interest": "Brake service",
        "consent": True,
        "status": "new",
        "version": 1,
        "created_at": "2026-12-01T15:00:00Z",
        **changes,
    }


def ticket(**changes) -> dict:

    return {
        "id": str(uuid4()),
        "business_id": BUSINESS_ID,
        "name": "Dana Customer",
        "email": "dana@example.com",
        "subject": "Invoice question",
        "description": "I was charged twice for one visit.",
        "consent": True,
        "status": "open",
        "version": 1,
        "created_at": "2026-12-01T15:00:00Z",
        **changes,
    }


@pytest.fixture
def store():

    return Store()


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


def version(number: int, headers: dict) -> dict:

    return {**headers, "If-Match": str(number)}


# =========================================
# AT-18: NO LOST UPDATES
# =========================================

def test_edit_based_on_an_old_version_is_refused(api, store):

    client, sign_in = api

    record = lead()

    store.tables["leads"] = [record]

    headers = sign_in("agent")

    # Two people open the lead at version 1.
    first = client.patch(
        f"/api/admin/leads/{record['id']}",
        json={"status": "contacted"},
        headers=version(1, headers)
    )

    assert first.status_code == 200

    assert first.json()["version"] == 2

    second = client.patch(
        f"/api/admin/leads/{record['id']}",
        json={"status": "qualified"},
        headers=version(1, headers)
    )

    assert second.status_code == 409

    assert "Reload" in second.json()["detail"]

    # The first person's change is still there.
    assert record["status"] == "contacted"

    assert store.updates == 1

    # After reloading, the second person's edit works.
    third = client.patch(
        f"/api/admin/leads/{record['id']}",
        json={"status": "qualified"},
        headers=version(2, headers)
    )

    assert third.status_code == 200

    assert record["status"] == "qualified"


def test_change_between_the_check_and_the_write_is_still_refused(store):
    """The write itself names the version, not only the check."""

    record = lead()

    store.tables["leads"] = [record]

    original = business_service.get_record

    def read_then_someone_else_writes(db, table, record_id, business_id):

        found = original(db, table, record_id, business_id)

        record["version"] = 2

        return found

    from business_schemas import LeadUpdate

    with patch(
        "business_service.get_record",
        side_effect=read_then_someone_else_writes
    ):

        with pytest.raises(business_service.VersionConflict):

            business_service.update_lead(
                store,
                record["id"],
                LeadUpdate(status="contacted"),
                BUSINESS_ID,
                expected_version=1,
                role="owner"
            )

    assert record["status"] == "new"


def test_edits_work_before_the_migration_adds_versions(api, store):
    """The dashboard always sends a version."""

    client, sign_in = api

    record = lead()

    del record["version"]

    store.tables["leads"] = [record]

    response = client.patch(
        f"/api/admin/leads/{record['id']}",
        json={"status": "contacted"},
        headers=version(1, sign_in("agent"))
    )

    assert response.status_code == 200

    assert record["status"] == "contacted"


def test_tickets_and_tasks_refuse_old_versions_too(api, store):

    client, sign_in = api

    request = ticket(version=3)

    task = {
        "id": str(uuid4()),
        "business_id": BUSINESS_ID,
        "lead_id": None,
        "ticket_id": request["id"],
        "type": "ticket_follow_up",
        "status": "pending",
        "due_at": "2026-12-07T14:30:00Z",
        "created_at": "2026-12-01T15:00:00Z",
        "version": 2,
    }

    store.tables["support_tickets"] = [request]

    store.tables["tasks"] = [task]

    headers = sign_in("agent")

    assert client.patch(
        f"/api/admin/tickets/{request['id']}",
        json={"status": "resolved"},
        headers=version(2, headers)
    ).status_code == 409

    assert client.patch(
        f"/api/admin/tasks/{task['id']}",
        json={"status": "done"},
        headers=version(1, headers)
    ).status_code == 409

    assert request["status"] == "open"

    assert task["status"] == "pending"

    done = client.patch(
        f"/api/admin/tasks/{task['id']}",
        json={"status": "done"},
        headers=version(2, headers)
    )

    assert done.status_code == 200

    assert done.json()["version"] == 3

    resolved = client.patch(
        f"/api/admin/tickets/{request['id']}",
        json={"status": "resolved"},
        headers=version(3, headers)
    )

    assert resolved.status_code == 200

    assert resolved.json()["version"] == 4


def test_edit_without_a_version_still_works(api, store):
    """Callers written before step 5 send no If-Match."""

    client, sign_in = api

    record = lead(version=7)

    store.tables["leads"] = [record]

    response = client.patch(
        f"/api/admin/leads/{record['id']}",
        json={"status": "contacted"},
        headers=sign_in("agent")
    )

    assert response.status_code == 200

    assert response.json()["version"] == 8


@pytest.mark.parametrize("value", ["abc", "-1", "1.5", "", "9" * 12])
def test_if_match_must_be_a_version_number(api, store, value):

    client, sign_in = api

    record = lead()

    store.tables["leads"] = [record]

    response = client.patch(
        f"/api/admin/leads/{record['id']}",
        json={"status": "contacted"},
        headers={**sign_in(), "If-Match": value}
    )

    assert response.status_code == 400

    assert record["status"] == "new"


def test_quoted_version_is_accepted(api, store):

    client, sign_in = api

    record = lead()

    store.tables["leads"] = [record]

    response = client.patch(
        f"/api/admin/leads/{record['id']}",
        json={"status": "contacted"},
        headers={**sign_in(), "If-Match": '"1"'}
    )

    assert response.status_code == 200


def test_browser_may_send_if_match_and_read_the_cursor(api):

    client, _ = api

    response = client.options(
        "/api/admin/leads/" + str(uuid4()),
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "PATCH",
            "Access-Control-Request-Headers": "if-match,authorization",
        }
    )

    assert response.status_code == 200

    allowed = response.headers["access-control-allow-headers"].lower()

    assert "if-match" in allowed


# =========================================
# OUTCOMES
# =========================================

def test_lead_is_won_with_a_value(api, store):

    client, sign_in = api

    record = lead(status="qualified")

    store.tables["leads"] = [record]

    response = client.patch(
        f"/api/admin/leads/{record['id']}",
        json={"status": "won", "won_value_minor": 125000},
        headers=sign_in("agent")
    )

    assert response.status_code == 200

    assert response.json()["status"] == "won"

    assert response.json()["won_value_minor"] == 125000


def test_lead_can_be_won_without_a_value(api, store):
    """The value is optional: metrics count it as missing."""

    client, sign_in = api

    record = lead()

    store.tables["leads"] = [record]

    response = client.patch(
        f"/api/admin/leads/{record['id']}",
        json={"status": "won"},
        headers=sign_in("agent")
    )

    assert response.status_code == 200

    assert response.json()["won_value_minor"] is None


@pytest.mark.parametrize("change", [
    {"status": "lost"},
    {"status": "lost", "outcome_reason": "   "},
    {"status": "contacted", "won_value_minor": 5000},
    {"status": "won", "won_value_minor": -1},
    {"status": "closed"},
    {"status": None},
    {},
    {"status": "won", "currency": "EUR"},
    {"status": "won", "version": 9},
])
def test_invalid_outcomes_are_refused(api, store, change):

    client, sign_in = api

    record = lead()

    store.tables["leads"] = [record]

    response = client.patch(
        f"/api/admin/leads/{record['id']}",
        json=change,
        headers=sign_in()
    )

    assert response.status_code == 422

    assert store.updates == 0


def test_value_cannot_be_added_to_a_lead_that_is_not_won(api, store):

    client, sign_in = api

    record = lead(status="contacted")

    store.tables["leads"] = [record]

    response = client.patch(
        f"/api/admin/leads/{record['id']}",
        json={"won_value_minor": 5000},
        headers=sign_in()
    )

    assert response.status_code == 422

    assert store.updates == 0


def test_lost_lead_keeps_its_reason(api, store):

    client, sign_in = api

    record = lead()

    store.tables["leads"] = [record]

    response = client.patch(
        f"/api/admin/leads/{record['id']}",
        json={"status": "lost", "outcome_reason": "Chose another shop"},
        headers=sign_in("agent")
    )

    assert response.status_code == 200

    assert response.json()["outcome_reason"] == "Chose another shop"


def test_closed_without_an_outcome_is_still_available(api, store):
    """The status from before step 5 was kept, under a clearer name."""

    client, sign_in = api

    record = lead()

    store.tables["leads"] = [record]

    response = client.patch(
        f"/api/admin/leads/{record['id']}",
        json={"status": "closed_unknown"},
        headers=sign_in("agent")
    )

    assert response.status_code == 200


def test_lead_saved_as_closed_before_the_migration_can_be_read(api, store):

    client, sign_in = api

    store.tables["leads"] = [lead(status="closed")]

    with patch(
        "business_service.get_leads",
        return_value=store.tables["leads"]
    ):

        response = client.get("/api/admin/leads", headers=sign_in())

    assert response.status_code == 200

    assert response.json()[0]["status"] == "closed"


# =========================================
# REOPENING
# =========================================

@pytest.mark.parametrize("closed", ["won", "lost", "closed_unknown", "closed"])
def test_agent_cannot_reopen_a_closed_lead(api, store, closed):

    client, sign_in = api

    record = lead(status=closed)

    store.tables["leads"] = [record]

    response = client.patch(
        f"/api/admin/leads/{record['id']}",
        json={"status": "contacted", "outcome_reason": "Customer called back"},
        headers=sign_in("agent")
    )

    assert response.status_code == 403

    assert record["status"] == closed


@pytest.mark.parametrize("role", ["owner", "admin"])
def test_owner_or_admin_reopens_with_a_reason(api, store, role):

    client, sign_in = api

    record = lead(status="lost", outcome_reason="No reply")

    store.tables["leads"] = [record]

    headers = sign_in(role)

    without_reason = client.patch(
        f"/api/admin/leads/{record['id']}",
        json={"status": "contacted"},
        headers=headers
    )

    assert without_reason.status_code == 422

    assert "reason" in without_reason.json()["detail"]

    assert record["status"] == "lost"

    response = client.patch(
        f"/api/admin/leads/{record['id']}",
        json={"status": "contacted", "outcome_reason": "Customer called back"},
        headers=headers
    )

    assert response.status_code == 200

    assert response.json()["status"] == "contacted"


def test_agent_may_correct_one_outcome_to_another(api, store):
    """Won to lost is not a reopening."""

    client, sign_in = api

    record = lead(status="won")

    store.tables["leads"] = [record]

    response = client.patch(
        f"/api/admin/leads/{record['id']}",
        json={"status": "lost", "outcome_reason": "Order cancelled"},
        headers=sign_in("agent")
    )

    assert response.status_code == 200


@pytest.mark.parametrize("code, expected", [
    ("42501", 403),
    ("23514", 422),
    ("23503", 422),
    ("XX000", 503),
])
def test_database_refusals_are_answered_clearly(api, store, code, expected):
    """The database enforces the rules as well (migration 011)."""

    client, sign_in = api

    record = lead()

    store.tables["leads"] = [record]

    error = Exception("database said no")

    error.code = code

    with patch("business_service.versioned_update", side_effect=error):

        response = client.patch(
            f"/api/admin/leads/{record['id']}",
            json={"assignee_id": str(uuid4())},
            headers=sign_in()
        )

    assert response.status_code == expected

    assert "database said no" not in response.text


# =========================================
# ASSIGNEES, NOTES AND HISTORY
# =========================================

def test_lead_is_assigned_and_unassigned(api, store):

    client, sign_in = api

    record = lead()

    store.tables["leads"] = [record]

    headers = sign_in("agent")

    assigned = client.patch(
        f"/api/admin/leads/{record['id']}",
        json={"assignee_id": USER_ID},
        headers=headers
    )

    assert assigned.status_code == 200

    assert assigned.json()["assignee_id"] == USER_ID

    # Only the assignee was sent to the database.
    assert record["status"] == "new"

    unassigned = client.patch(
        f"/api/admin/leads/{record['id']}",
        json={"assignee_id": None},
        headers=headers
    )

    assert unassigned.status_code == 200

    assert unassigned.json()["assignee_id"] is None


def test_ticket_is_assigned_without_changing_its_status(api, store):

    client, sign_in = api

    request = ticket(status="in_progress")

    store.tables["support_tickets"] = [request]

    response = client.patch(
        f"/api/admin/tickets/{request['id']}",
        json={"assignee_id": USER_ID},
        headers=sign_in("agent")
    )

    assert response.status_code == 200

    assert response.json()["status"] == "in_progress"

    assert client.patch(
        f"/api/admin/tickets/{request['id']}",
        json={},
        headers=sign_in("agent")
    ).status_code == 422


def test_lead_detail_has_its_history_in_order(api, store):

    client, sign_in = api

    record = lead()

    store.tables["leads"] = [record]

    store.tables["lead_activities"] = [
        {
            "id": str(uuid4()),
            "business_id": BUSINESS_ID,
            "lead_id": record["id"],
            "type": "created",
            "actor_id": None,
            "note": None,
            "metadata": {"source": "web_form"},
            "occurred_at": "2026-12-01T15:00:00Z",
        },
        {
            "id": str(uuid4()),
            "business_id": OTHER_BUSINESS_ID,
            "lead_id": record["id"],
            "type": "note",
            "note": "another business's note",
            "occurred_at": "2026-12-01T16:00:00Z",
        },
    ]

    response = client.get(
        f"/api/admin/leads/{record['id']}", headers=sign_in("agent")
    )

    assert response.status_code == 200

    body = response.json()

    assert body["version"] == 1

    assert [entry["type"] for entry in body["activities"]] == ["created"]


def test_lead_detail_of_another_business_is_not_found(api, store):

    client, sign_in = api

    record = lead(business_id=OTHER_BUSINESS_ID)

    store.tables["leads"] = [record]

    headers = sign_in()

    assert client.get(
        f"/api/admin/leads/{record['id']}", headers=headers
    ).status_code == 404

    assert client.patch(
        f"/api/admin/leads/{record['id']}",
        json={"status": "contacted"},
        headers=headers
    ).status_code == 404

    assert client.post(
        f"/api/admin/leads/{record['id']}/activities",
        json={"type": "note", "note": "hello"},
        headers=headers
    ).status_code == 404

    assert store.tables.get("lead_activities", []) == []

    assert record["status"] == "new"


def test_note_is_saved_under_the_signed_in_person(api, store):

    client, sign_in = api

    record = lead()

    store.tables["leads"] = [record]

    response = client.post(
        f"/api/admin/leads/{record['id']}/activities",
        json={"type": "contact_attempt", "note": "  Left a voicemail.  "},
        headers=sign_in("agent")
    )

    assert response.status_code == 201

    saved = store.tables["lead_activities"][0]

    assert saved["actor_id"] == USER_ID

    assert saved["business_id"] == BUSINESS_ID

    assert saved["note"] == "Left a voicemail."

    assert response.json()["type"] == "contact_attempt"


@pytest.mark.parametrize("body", [
    {"type": "status_changed", "note": "pretend"},
    {"type": "created", "note": "pretend"},
    {"type": "note", "note": "   "},
    {"type": "note"},
    {"type": "note", "note": "x" * 1001},
    {"type": "note", "note": "fine", "actor_id": str(uuid4())},
    {"type": "note", "note": "fine", "occurred_at": "2020-01-01T00:00:00Z"},
])
def test_history_cannot_be_forged_through_notes(api, store, body):

    client, sign_in = api

    record = lead()

    store.tables["leads"] = [record]

    response = client.post(
        f"/api/admin/leads/{record['id']}/activities",
        json=body,
        headers=sign_in()
    )

    assert response.status_code == 422

    assert store.tables.get("lead_activities", []) == []


def test_new_routes_need_a_sign_in(api):

    client, _ = api

    lead_id = uuid4()

    assert client.get(f"/api/admin/leads/{lead_id}").status_code == 401

    assert client.post(
        f"/api/admin/leads/{lead_id}/activities",
        json={"type": "note", "note": "hello"}
    ).status_code == 401

    assert client.get("/api/admin/members").status_code == 401

    assert client.get("/api/admin/metrics").status_code == 401


# =========================================
# TEAM
# =========================================

def test_members_are_listed_for_an_account_and_for_the_dev_token(api, store):

    client, sign_in = api

    team = [{"user_id": USER_ID, "email": "owner@example.com", "role": "owner"}]

    store.results["list_business_members"] = team

    store.results["business_member_list"] = team

    response = client.get("/api/admin/members", headers=sign_in("agent"))

    assert response.status_code == 200

    assert response.json() == team

    client.get(
        "/api/admin/members",
        headers=sign_in("owner", auth_method="dev_token")
    )

    # The account goes through the function that
    # checks membership.
    assert [name for name, _ in store.calls] == [
        "list_business_members", "business_member_list"
    ]

    assert all(
        arguments == {"target_business": BUSINESS_ID}
        for _, arguments in store.calls
    )


# =========================================
# PAGED LISTS
# =========================================

def page_of(rows):
    """Answer like list_leads_page: one more row than asked for."""

    def answer(arguments):

        start = 0

        if arguments["before_id"]:

            start = 1 + next(
                index for index, row in enumerate(rows)
                if row["id"] == arguments["before_id"]
            )

        return rows[start:start + arguments["page_size"] + 1]

    return answer


def test_leads_are_paged_without_gaps_or_repeats(api, store):

    client, sign_in = api

    leads = [
        lead(created_at=f"2026-12-01T15:00:{59 - index:02d}Z")
        for index in range(5)
    ]

    store.results["list_leads_page"] = page_of(leads)

    headers = sign_in("agent")

    seen = []

    cursor = None

    for _ in range(4):

        params = {"limit": 2}

        if cursor:
            params["cursor"] = cursor

        response = client.get(
            "/api/admin/leads", params=params, headers=headers
        )

        assert response.status_code == 200

        seen += [row["id"] for row in response.json()]

        cursor = response.headers.get("X-Next-Cursor")

        if not cursor:
            break

    assert seen == [row["id"] for row in leads]

    assert len(store.calls) == 3

    # The browser is allowed to read the header.
    assert "x-next-cursor" in client.get(
        "/api/admin/leads",
        params={"limit": 2},
        headers={**headers, "Origin": "http://localhost:5173"}
    ).headers["access-control-expose-headers"].lower()


def test_page_is_for_the_signed_in_business_and_filter(api, store):

    client, sign_in = api

    store.results["list_tickets_page"] = []

    response = client.get(
        "/api/admin/tickets",
        params={"limit": 10, "status": "open"},
        headers=sign_in("agent")
    )

    assert response.status_code == 200

    assert response.json() == []

    assert "X-Next-Cursor" not in response.headers

    assert store.calls == [("list_tickets_page", {
        "target_business": BUSINESS_ID,
        "page_size": 10,
        "before_created": None,
        "before_id": None,
        "only_status": "open",
    })]


@pytest.mark.parametrize("params", [
    {"limit": 0},
    {"limit": 101},
    {"limit": "many"},
    {"limit": 10, "status": "closed"},
    {"limit": 10, "status": "anything"},
    {"limit": 10, "cursor": "not-a-cursor"},
    {"limit": 10, "cursor": "W10"},
    {"limit": 10, "cursor": "x" * 301},
])
def test_bad_page_requests_are_refused(api, store, params):

    client, sign_in = api

    response = client.get(
        "/api/admin/leads", params=params, headers=sign_in()
    )

    assert response.status_code == 422

    assert store.calls == []


def test_cursor_round_trip():

    row = {"created_at": "2026-12-01T15:00:00+00:00", "id": str(uuid4())}

    cursor = business_service.encode_cursor(row)

    assert business_service.decode_cursor(cursor) == (
        row["created_at"], row["id"]
    )

    assert business_service.decode_cursor(None) == (None, None)


def test_list_without_paging_is_unchanged(api, store):
    """Callers written before step 5 still get the whole list."""

    client, sign_in = api

    with patch(
        "business_service.get_leads", return_value=[lead()]
    ) as whole_list:

        response = client.get("/api/admin/leads", headers=sign_in())

    assert response.status_code == 200

    assert len(response.json()) == 1

    whole_list.assert_called_once()

    assert store.calls == []


# =========================================
# ACTION CENTER: WHAT EACH TASK IS ABOUT
# =========================================

def test_tasks_say_what_they_are_about(api, store):

    client, sign_in = api

    record = lead(assignee_id=USER_ID)

    request = ticket()

    def task(**changes):

        return {
            "id": str(uuid4()),
            "business_id": BUSINESS_ID,
            "lead_id": None,
            "ticket_id": None,
            "status": "pending",
            "due_at": "2026-12-07T14:30:00Z",
            "created_at": "2026-12-01T15:00:00Z",
            "version": 1,
            **changes,
        }

    store.tables["leads"] = [record, lead(business_id=OTHER_BUSINESS_ID)]

    store.tables["support_tickets"] = [request]

    store.tables["tasks"] = [
        task(type="lead_follow_up", lead_id=record["id"]),
        task(type="ticket_follow_up", ticket_id=request["id"]),
        # Its lead cannot be read: still listed.
        task(type="lead_follow_up", lead_id=str(uuid4())),
    ]

    response = client.get("/api/admin/tasks", headers=sign_in("agent"))

    assert response.status_code == 200

    subjects = [row["subject"] for row in response.json()]

    assert subjects[0] == {
        "kind": "lead",
        "id": record["id"],
        "title": "Dana Customer",
        "status": "new",
        "assignee_id": USER_ID,
    }

    assert subjects[1]["kind"] == "ticket"

    assert subjects[1]["title"] == "Invoice question"

    assert subjects[2] is None


# =========================================
# AT-25: METRICS REQUESTS
# =========================================

METRICS = {
    "from": "2026-11-01",
    "to": "2026-11-30",
    "timezone": "America/Chicago",
    "leads": {"created": 4, "won": 1, "won_without_value": 0},
    "won_value": [{"currency": "USD", "total_minor": 125000, "leads": 1}],
    "first_response": {"responded": 0, "not_yet": 4, "median_seconds": None},
}


def test_metrics_for_a_chosen_range(api, store):

    client, sign_in = api

    store.results["business_metrics"] = METRICS

    response = client.get(
        "/api/admin/metrics",
        params={"from": "2026-11-01", "to": "2026-11-30"},
        headers=sign_in("agent")
    )

    assert response.status_code == 200

    # Passed through as the database computed it:
    # a missing value stays null, it is not made 0.
    assert response.json() == METRICS

    assert store.calls == [("business_metrics", {
        "target_business": BUSINESS_ID,
        "from_date": "2026-11-01",
        "to_date": "2026-11-30",
    })]


def test_metrics_default_to_the_last_30_days_where_the_business_is(
    api, store
):

    client, sign_in = api

    store.results["business_metrics_data"] = METRICS

    store.tables["businesses"] = [
        {"id": BUSINESS_ID, "timezone": "Pacific/Kiritimati"}
    ]

    with patch(
        "business_routes.business_today", return_value=date(2026, 12, 3)
    ):

        response = client.get(
            "/api/admin/metrics",
            headers=sign_in("owner", auth_method="dev_token")
        )

    assert response.status_code == 200

    name, arguments = store.calls[0]

    assert name == "business_metrics_data"

    assert arguments["to_date"] == "2026-12-03"

    # 30 days, both ends included.
    assert arguments["from_date"] == "2026-11-04"


def test_today_follows_the_business_timezone(store):

    import business_routes

    store.tables["businesses"] = [
        {"id": BUSINESS_ID, "timezone": "Pacific/Kiritimati"}
    ]

    context = AdminContext(
        user_id=USER_ID, business_id=BUSINESS_ID, role="owner", db=store
    )

    from datetime import datetime
    from zoneinfo import ZoneInfo

    assert business_routes.business_today(context) == datetime.now(
        ZoneInfo("Pacific/Kiritimati")
    ).date()

    # An unreadable timezone falls back to UTC.
    store.tables["businesses"][0]["timezone"] = "Not/AZone"

    assert business_routes.business_today(context) is not None


@pytest.mark.parametrize("params", [
    {"from": "2026-11-30", "to": "2026-11-01"},
    {"from": "2025-01-01", "to": "2026-11-01"},
    {"from": "yesterday"},
    {"from": "2026-13-01", "to": "2026-13-02"},
])
def test_bad_metrics_ranges_are_refused(api, store, params):

    client, sign_in = api

    response = client.get(
        "/api/admin/metrics", params=params, headers=sign_in()
    )

    assert response.status_code == 422

    assert store.calls == []


def test_a_full_year_is_allowed(api, store):

    client, sign_in = api

    store.results["business_metrics"] = METRICS

    response = client.get(
        "/api/admin/metrics",
        params={"from": "2025-12-04", "to": "2026-12-03"},
        headers=sign_in()
    )

    assert response.status_code == 200


def test_metrics_unavailable_is_said_plainly(api, store):
    """For example before migration 011 is run."""

    client, sign_in = api

    def missing(_):
        raise RuntimeError("function does not exist")

    store.results["business_metrics"] = missing

    response = client.get(
        "/api/admin/metrics",
        params={"from": "2026-11-01", "to": "2026-11-30"},
        headers=sign_in()
    )

    assert response.status_code == 503

    assert "function" not in response.text
