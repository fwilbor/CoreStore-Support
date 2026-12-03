"""
CoreStore Support: knowledge workflow tests
(v0.7 step 6).

Covers the API side of:

AT-04  an agent cannot publish or roll back: 403,
       and nothing is written
AT-19  customers are answered from the published
       wording only, and get a newly published or
       rolled-back version straight away
AT-20  a recorded knowledge gap has personal details
       removed, and a failure to record one never
       reaches the customer

plus drafts, the test-question preview, and gaps
that are grouped and linked to the document that
answers them. The database's own enforcement is
checked in migrations/tests/security_checks.sql.
"""

from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

import pytest

from fastapi.testclient import TestClient

import business_service
import tenant_service

from auth import AdminContext, get_admin_context
from business_routes import log_knowledge_gap
from business_schemas import (
    MAX_KNOWLEDGE_DOCUMENTS,
    MAX_KNOWLEDGE_DRAFTS
)
from main import app
from schemas import AssistantResponse
from test_command_center import Query, Store


BUSINESS_ID = str(uuid4())

OTHER_BUSINESS_ID = str(uuid4())

USER_ID = str(uuid4())

OTHER_USER_ID = str(uuid4())


# =========================================
# A STAND-IN DATABASE
# =========================================

class DatabaseError(Exception):
    """An error from the database, with its code."""

    def __init__(self, code):

        super().__init__(code)

        self.code = code


class WorkflowQuery(Query):

    def __init__(self, store, table):

        super().__init__(store, table)

        self.table = table

        self.removing = False

    def delete(self):
        self.removing = True
        return self

    def execute(self):

        if self.new_row is not None and self.table == "knowledge_drafts":

            # What the database fills in (migration 012).
            self.new_row = {
                "document_id": None,
                "version": 1,
                "created_at": "2026-12-03T12:00:00Z",
                "updated_at": "2026-12-03T12:00:00Z",
                **self.new_row,
            }

        if not self.removing:
            return super().execute()

        found = [
            row for row in self.rows
            if all(check(row) for check in self.filters)
        ]

        for row in found:
            self.rows.remove(row)

        self.store.updates += len(found)

        return SimpleNamespace(data=found)


class WorkflowStore(Store):

    def table(self, name):
        return WorkflowQuery(self, name)

    def publish(self, arguments):
        """What publish_knowledge_draft does in migration 012."""

        drafts = self.tables.setdefault("knowledge_drafts", [])

        documents = self.tables.setdefault("knowledge_documents", [])

        draft = next(
            (
                row for row in drafts
                if row["id"] == arguments["target_draft"]
                and row["business_id"] == arguments["target_business"]
            ),
            None
        )

        if draft is None:
            raise DatabaseError("CS404")

        if draft["version"] != arguments["expected_draft_version"]:
            raise DatabaseError("CS409")

        wording = {
            field: draft[field]
            for field in ("category", "title", "keywords", "content")
        }

        if draft["document_id"] is None:

            published = document(ref="KB-NEW001", **wording)

            documents.append(published)

        else:

            published = next(
                row for row in documents
                if row["id"] == draft["document_id"]
            )

            if published["version"] != arguments["expected_document_version"]:
                raise DatabaseError("CS409")

            self.tables.setdefault(
                "knowledge_document_versions", []
            ).append(earlier(published))

            published.update(
                wording,
                status="published",
                version=published["version"] + 1
            )

        drafts.remove(draft)

        self.updates += 1

        return [dict(published)]


def document(**changes) -> dict:

    return {
        "id": str(uuid4()),
        "business_id": BUSINESS_ID,
        "ref": "KB-HOURS1",
        "title": "Opening hours",
        "category": "general",
        "keywords": ["hours", "open"],
        "content": "Open 9 to 5, Monday to Friday.",
        "status": "published",
        "version": 1,
        "created_at": "2026-12-01T12:00:00Z",
        "updated_at": "2026-12-01T12:00:00Z",
        **changes,
    }


def earlier(current: dict, **changes) -> dict:
    """A document's row in its history."""

    return {
        "document_id": current["id"],
        "business_id": current["business_id"],
        "version": current["version"],
        "title": current["title"],
        "category": current["category"],
        "keywords": current["keywords"],
        "content": current["content"],
        "status": current["status"],
        "updated_by": None,
        "valid_from": "2026-12-01T12:00:00Z",
        "valid_to": "2026-12-02T12:00:00Z",
        **changes,
    }


def draft(**changes) -> dict:

    return {
        "id": str(uuid4()),
        "business_id": BUSINESS_ID,
        "document_id": None,
        "base_version": None,
        "gap_id": None,
        "title": "Parking",
        "category": "general",
        "keywords": ["parking"],
        "content": "Free parking behind the shop.",
        "author_id": USER_ID,
        "updated_by": USER_ID,
        "version": 1,
        "created_at": "2026-12-03T12:00:00Z",
        "updated_at": "2026-12-03T12:00:00Z",
        **changes,
    }


def gap(**changes) -> dict:

    return {
        "id": str(uuid4()),
        "business_id": BUSINESS_ID,
        "question": "Do you have parking?",
        "category": "other",
        "status": "open",
        "created_at": "2026-12-01T12:00:00Z",
        "question_key": business_service.question_key(
            "Do you have parking?"
        ),
        "occurrence_count": 3,
        "last_seen_at": "2026-12-03T09:00:00Z",
        "linked_document_id": None,
        "linked_document_version": None,
        "resolved_by": None,
        "resolved_at": None,
        **changes,
    }


NEW_DRAFT = {
    "title": "  Parking  ",
    "category": "general",
    "keywords": ["parking"],
    "content": "Free parking behind the shop.",
}


@pytest.fixture
def store():

    database = WorkflowStore()

    database.results["publish_knowledge_draft"] = database.publish

    return database


@pytest.fixture
def api(store):

    original = app.dependency_overrides.copy()

    def sign_in(role="owner", user_id=USER_ID):

        app.dependency_overrides[get_admin_context] = lambda: AdminContext(
            user_id=user_id,
            business_id=BUSINESS_ID,
            role=role,
            db=store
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
# SIGN-IN REQUIRED
# =========================================

@pytest.mark.parametrize(
    "method, endpoint, body",
    [
        ("GET", "/api/admin/knowledge/drafts", None),
        ("POST", "/api/admin/knowledge/drafts", NEW_DRAFT),
        ("PATCH", f"/api/admin/knowledge/drafts/{uuid4()}", {"title": "x"}),
        ("DELETE", f"/api/admin/knowledge/drafts/{uuid4()}", None),
        ("POST", f"/api/admin/knowledge/drafts/{uuid4()}/publish", {}),
        ("GET", f"/api/admin/knowledge/{uuid4()}/versions", None),
        ("POST", f"/api/admin/knowledge/{uuid4()}/rollback", {"version": 1}),
        (
            "POST", "/api/admin/knowledge/preview",
            {**NEW_DRAFT, "question": "Is there parking?"}
        ),
    ]
)
def test_sign_in_required(method, endpoint, body):

    with patch(
        "assistant.ask_assistant",
        side_effect=AssertionError("No AI request without sign-in.")
    ), TestClient(app) as client:

        response = client.request(method, endpoint, json=body)

    assert response.status_code == 401


# =========================================
# DRAFTS: ANY MEMBER
# =========================================

@pytest.mark.parametrize("role", ["agent", "admin", "owner"])
def test_any_member_can_write_a_draft(api, store, role):

    client, sign_in = api

    response = client.post(
        "/api/admin/knowledge/drafts",
        json=NEW_DRAFT,
        headers=sign_in(role)
    )

    assert response.status_code == 201

    assert response.json()["title"] == "Parking"

    saved = store.tables["knowledge_drafts"]

    assert len(saved) == 1

    assert saved[0]["business_id"] == BUSINESS_ID

    # The database names the author (migration 012):
    # the API must not send one.
    assert "author_id" not in saved[0]

    # Nothing was added to the published knowledge.
    assert store.tables.get("knowledge_documents", []) == []


def test_draft_of_a_change_leaves_the_published_document_alone(api, store):

    client, sign_in = api

    published = document()

    store.tables["knowledge_documents"] = [published]

    response = client.post(
        "/api/admin/knowledge/drafts",
        json={
            **NEW_DRAFT,
            "document_id": published["id"],
            "content": "Open 8 to 6.",
        },
        headers=sign_in("agent")
    )

    assert response.status_code == 201

    assert published["content"] == "Open 9 to 5, Monday to Friday."

    assert published["version"] == 1


def test_draft_for_another_business_document_is_not_found(api, store):

    client, sign_in = api

    foreign = document(business_id=OTHER_BUSINESS_ID)

    store.tables["knowledge_documents"] = [foreign]

    response = client.post(
        "/api/admin/knowledge/drafts",
        json={**NEW_DRAFT, "document_id": foreign["id"]},
        headers=sign_in("agent")
    )

    assert response.status_code == 404

    assert store.tables.get("knowledge_drafts", []) == []


def test_a_document_has_one_draft_at_a_time(api, store):

    client, sign_in = api

    published = document()

    store.tables["knowledge_documents"] = [published]

    store.tables["knowledge_drafts"] = [
        draft(document_id=published["id"])
    ]

    response = client.post(
        "/api/admin/knowledge/drafts",
        json={**NEW_DRAFT, "document_id": published["id"]},
        headers=sign_in("agent")
    )

    assert response.status_code == 409

    assert "already has a draft" in response.json()["detail"]

    assert len(store.tables["knowledge_drafts"]) == 1


def test_draft_limit(api, store):

    client, sign_in = api

    store.tables["knowledge_drafts"] = [
        draft() for _ in range(MAX_KNOWLEDGE_DRAFTS)
    ]

    response = client.post(
        "/api/admin/knowledge/drafts",
        json=NEW_DRAFT,
        headers=sign_in("agent")
    )

    assert response.status_code == 409

    assert len(store.tables["knowledge_drafts"]) == MAX_KNOWLEDGE_DRAFTS


def test_list_drafts_is_limited_to_the_business(api, store):

    client, sign_in = api

    store.tables["knowledge_drafts"] = [
        draft(),
        draft(business_id=OTHER_BUSINESS_ID, title="Not ours"),
    ]

    response = client.get(
        "/api/admin/knowledge/drafts",
        headers=sign_in("agent")
    )

    assert response.status_code == 200

    assert [row["title"] for row in response.json()] == ["Parking"]


def test_edit_draft_based_on_an_old_version_is_refused(api, store):

    client, sign_in = api

    waiting = draft()

    store.tables["knowledge_drafts"] = [waiting]

    headers = sign_in("agent")

    first = client.patch(
        f"/api/admin/knowledge/drafts/{waiting['id']}",
        json={"content": "Free parking at the back."},
        headers=version(1, headers)
    )

    assert first.status_code == 200

    assert first.json()["version"] == 2

    second = client.patch(
        f"/api/admin/knowledge/drafts/{waiting['id']}",
        json={"content": "Paid parking only."},
        headers=version(1, headers)
    )

    assert second.status_code == 409

    assert waiting["content"] == "Free parking at the back."


def test_draft_cannot_be_emptied(api, store):

    client, sign_in = api

    waiting = draft()

    store.tables["knowledge_drafts"] = [waiting]

    response = client.patch(
        f"/api/admin/knowledge/drafts/{waiting['id']}",
        json={"content": "   "},
        headers=sign_in("agent")
    )

    assert response.status_code == 422

    assert store.updates == 0


def test_agent_discards_only_their_own_draft(api, store):

    client, sign_in = api

    mine = draft()

    theirs = draft(author_id=OTHER_USER_ID, title="Someone else's")

    store.tables["knowledge_drafts"] = [mine, theirs]

    headers = sign_in("agent")

    refused = client.delete(
        f"/api/admin/knowledge/drafts/{theirs['id']}",
        headers=headers
    )

    assert refused.status_code == 403

    assert len(store.tables["knowledge_drafts"]) == 2

    allowed = client.delete(
        f"/api/admin/knowledge/drafts/{mine['id']}",
        headers=headers
    )

    assert allowed.status_code == 204

    assert store.tables["knowledge_drafts"] == [theirs]


@pytest.mark.parametrize("role", ["owner", "admin"])
def test_owner_and_admin_discard_any_draft(api, store, role):

    client, sign_in = api

    theirs = draft(author_id=OTHER_USER_ID)

    store.tables["knowledge_drafts"] = [theirs]

    response = client.delete(
        f"/api/admin/knowledge/drafts/{theirs['id']}",
        headers=sign_in(role)
    )

    assert response.status_code == 204

    assert store.tables["knowledge_drafts"] == []


def test_discard_missing_draft(api):

    client, sign_in = api

    response = client.delete(
        f"/api/admin/knowledge/drafts/{uuid4()}",
        headers=sign_in("owner")
    )

    assert response.status_code == 404


# =========================================
# AT-04: AGENTS CANNOT PUBLISH OR ROLL BACK
# =========================================

def test_agent_cannot_publish(api, store):

    client, sign_in = api

    published = document()

    waiting = draft(
        document_id=published["id"],
        content="Open 8 to 6."
    )

    store.tables["knowledge_documents"] = [published]

    store.tables["knowledge_drafts"] = [waiting]

    with patch("tenant_service.invalidate") as invalidate:

        response = client.post(
            f"/api/admin/knowledge/drafts/{waiting['id']}/publish",
            json={"document_version": 1},
            headers=version(1, sign_in("agent"))
        )

    assert response.status_code == 403

    # Nothing was asked of the database, and nothing changed.
    assert store.calls == []

    assert store.updates == 0

    assert published["content"] == "Open 9 to 5, Monday to Friday."

    assert store.tables["knowledge_drafts"] == [waiting]

    invalidate.assert_not_called()


def test_agent_cannot_roll_back(api, store):

    client, sign_in = api

    published = document(version=2, content="Open 8 to 6.")

    store.tables["knowledge_documents"] = [published]

    store.tables["knowledge_document_versions"] = [
        earlier(document(id=published["id"]))
    ]

    response = client.post(
        f"/api/admin/knowledge/{published['id']}/rollback",
        json={"version": 1},
        headers=sign_in("agent")
    )

    assert response.status_code == 403

    assert store.updates == 0

    assert published["content"] == "Open 8 to 6."


def test_database_refusal_to_publish_is_a_403(api, store):
    """The database's own rule, should the API's check be bypassed."""

    client, sign_in = api

    waiting = draft()

    store.tables["knowledge_drafts"] = [waiting]

    def refuse(_):
        raise DatabaseError("42501")

    store.results["publish_knowledge_draft"] = refuse

    response = client.post(
        f"/api/admin/knowledge/drafts/{waiting['id']}/publish",
        json={},
        headers=version(1, sign_in("admin"))
    )

    assert response.status_code == 403


# =========================================
# PUBLISHING
# =========================================

@pytest.mark.parametrize("role", ["owner", "admin"])
def test_publish_a_draft_change(api, store, role):

    client, sign_in = api

    published = document()

    waiting = draft(
        document_id=published["id"],
        base_version=1,
        title="Opening hours",
        content="Open 8 to 6."
    )

    store.tables["knowledge_documents"] = [published]

    store.tables["knowledge_drafts"] = [waiting]

    with patch("tenant_service.invalidate") as invalidate:

        response = client.post(
            f"/api/admin/knowledge/drafts/{waiting['id']}/publish",
            json={"document_version": 1},
            headers=version(1, sign_in(role))
        )

    assert response.status_code == 200

    assert response.json()["content"] == "Open 8 to 6."

    assert response.json()["version"] == 2

    assert store.calls == [(
        "publish_knowledge_draft",
        {
            "target_business": BUSINESS_ID,
            "target_draft": waiting["id"],
            "expected_draft_version": 1,
            "expected_document_version": 1,
        }
    )]

    assert store.tables["knowledge_drafts"] == []

    invalidate.assert_called_once_with(BUSINESS_ID)


def test_publish_a_draft_of_a_new_document(api, store):

    client, sign_in = api

    waiting = draft()

    store.tables["knowledge_drafts"] = [waiting]

    response = client.post(
        f"/api/admin/knowledge/drafts/{waiting['id']}/publish",
        json={},
        headers=version(1, sign_in("owner"))
    )

    assert response.status_code == 200

    assert response.json()["status"] == "published"

    assert [
        row["title"] for row in store.tables["knowledge_documents"]
    ] == ["Parking"]


def test_publish_is_refused_if_the_draft_changed(api, store):

    client, sign_in = api

    waiting = draft(version=2)

    store.tables["knowledge_drafts"] = [waiting]

    response = client.post(
        f"/api/admin/knowledge/drafts/{waiting['id']}/publish",
        json={},
        headers=version(1, sign_in("owner"))
    )

    assert response.status_code == 409

    assert store.tables["knowledge_drafts"] == [waiting]

    assert store.tables["knowledge_documents"] == []


def test_publish_is_refused_if_the_document_changed(api, store):

    client, sign_in = api

    published = document(version=3, content="Open 7 to 7.")

    waiting = draft(document_id=published["id"], content="Open 8 to 6.")

    store.tables["knowledge_documents"] = [published]

    store.tables["knowledge_drafts"] = [waiting]

    response = client.post(
        f"/api/admin/knowledge/drafts/{waiting['id']}/publish",
        json={"document_version": 2},
        headers=version(1, sign_in("owner"))
    )

    assert response.status_code == 409

    assert published["content"] == "Open 7 to 7."

    assert store.tables["knowledge_drafts"] == [waiting]


def test_publish_missing_or_foreign_draft(api, store):

    client, sign_in = api

    foreign = draft(business_id=OTHER_BUSINESS_ID)

    store.tables["knowledge_drafts"] = [foreign]

    for draft_id in (foreign["id"], str(uuid4())):

        response = client.post(
            f"/api/admin/knowledge/drafts/{draft_id}/publish",
            json={},
            headers=version(1, sign_in("owner"))
        )

        assert response.status_code == 404

    assert store.calls == []

    assert store.tables["knowledge_drafts"] == [foreign]


def test_publish_new_document_when_the_knowledge_base_is_full(api, store):

    client, sign_in = api

    waiting = draft()

    store.tables["knowledge_drafts"] = [waiting]

    store.tables["knowledge_documents"] = [
        document() for _ in range(MAX_KNOWLEDGE_DOCUMENTS)
    ]

    response = client.post(
        f"/api/admin/knowledge/drafts/{waiting['id']}/publish",
        json={},
        headers=version(1, sign_in("owner"))
    )

    assert response.status_code == 409

    assert "full" in response.json()["detail"]

    assert store.calls == []


# =========================================
# HISTORY AND ROLLBACK
# =========================================

def test_history_lists_earlier_versions(api, store):

    client, sign_in = api

    published = document(version=3)

    store.tables["knowledge_documents"] = [published]

    store.tables["knowledge_document_versions"] = [
        earlier(published, version=1, content="Open 9 to 5."),
        earlier(published, version=2, content="Open 8 to 6."),
        earlier(document(business_id=OTHER_BUSINESS_ID)),
    ]

    response = client.get(
        f"/api/admin/knowledge/{published['id']}/versions",
        headers=sign_in("agent")
    )

    assert response.status_code == 200

    assert sorted(
        row["content"] for row in response.json()
    ) == ["Open 8 to 6.", "Open 9 to 5."]


def test_history_of_a_foreign_document_is_not_found(api, store):

    client, sign_in = api

    foreign = document(business_id=OTHER_BUSINESS_ID)

    store.tables["knowledge_documents"] = [foreign]

    store.tables["knowledge_document_versions"] = [earlier(foreign)]

    response = client.get(
        f"/api/admin/knowledge/{foreign['id']}/versions",
        headers=sign_in("owner")
    )

    assert response.status_code == 404


def roll_back_fixture(store, **version_changes):

    published = document(
        version=2,
        title="Hours",
        content="Open 8 to 6.",
        status="archived"
    )

    store.tables["knowledge_documents"] = [published]

    store.tables["knowledge_document_versions"] = [
        earlier(
            published,
            **{
                "version": 1,
                "title": "Opening hours",
                "content": "Open 9 to 5.",
                "status": "published",
                **version_changes,
            }
        )
    ]

    return published


@pytest.mark.parametrize("role", ["owner", "admin"])
def test_roll_back_publishes_the_earlier_wording(api, store, role):

    client, sign_in = api

    published = roll_back_fixture(store)

    with patch("tenant_service.invalidate") as invalidate:

        response = client.post(
            f"/api/admin/knowledge/{published['id']}/rollback",
            json={"version": 1},
            headers=version(2, sign_in(role))
        )

    assert response.status_code == 200

    body = response.json()

    assert body["content"] == "Open 9 to 5."

    assert body["title"] == "Opening hours"

    assert body["status"] == "published"

    # A rollback is a new version: nothing is lost.
    assert body["version"] == 3

    assert published["updated_by"] == USER_ID

    invalidate.assert_called_once_with(BUSINESS_ID)


def test_roll_back_to_a_version_that_was_never_published(api, store):

    client, sign_in = api

    published = roll_back_fixture(store, status="draft")

    response = client.post(
        f"/api/admin/knowledge/{published['id']}/rollback",
        json={"version": 1},
        headers=sign_in("owner")
    )

    assert response.status_code == 422

    assert published["content"] == "Open 8 to 6."


def test_roll_back_to_a_version_that_does_not_exist(api, store):

    client, sign_in = api

    published = roll_back_fixture(store)

    response = client.post(
        f"/api/admin/knowledge/{published['id']}/rollback",
        json={"version": 7},
        headers=sign_in("owner")
    )

    assert response.status_code == 422

    assert store.updates == 0


def test_roll_back_based_on_an_old_version_is_refused(api, store):

    client, sign_in = api

    published = roll_back_fixture(store)

    response = client.post(
        f"/api/admin/knowledge/{published['id']}/rollback",
        json={"version": 1},
        headers=version(1, sign_in("owner"))
    )

    assert response.status_code == 409

    assert published["content"] == "Open 8 to 6."


def test_roll_back_missing_document(api):

    client, sign_in = api

    response = client.post(
        f"/api/admin/knowledge/{uuid4()}/rollback",
        json={"version": 1},
        headers=sign_in("owner")
    )

    assert response.status_code == 404


def test_edit_document_based_on_an_old_version_is_refused(api, store):

    client, sign_in = api

    published = document(version=2)

    store.tables["knowledge_documents"] = [published]

    response = client.patch(
        f"/api/admin/knowledge/{published['id']}",
        json={"content": "Open all day."},
        headers=version(1, sign_in("owner"))
    )

    assert response.status_code == 409

    assert published["content"] == "Open 9 to 5, Monday to Friday."


# =========================================
# AT-19: ONLY THE PUBLISHED VERSION IS USED
# =========================================

def business_row() -> dict:

    return {
        "id": BUSINESS_ID,
        "name": "Corner Bakery",
        "industry": "Food",
        "description": "A neighbourhood bakery.",
        "products_and_services": ["Bread"],
        "business_hours": "See opening hours",
        "contact_email": None,
        "website": None,
        "pricing_policy": "Prices are on the menu.",
        "tone": "Warm",
        "escalation_policy": "Ask the manager.",
        "active": True,
        "slug": "corner-bakery",
        "timezone": "America/Chicago",
        "allowed_origins": [],
    }


def customer_wording() -> list[str]:
    """What the assistant is given for the next customer."""

    tenant = tenant_service.load_tenant(BUSINESS_ID)

    return [
        entry["content"]
        for entry in tenant.knowledge_base["documents"]
    ]


def test_customers_get_only_published_wording(api, store):

    client, sign_in = api

    published = document(content="Open 9 to 5.")

    store.tables["businesses"] = [business_row()]

    store.tables["knowledge_documents"] = [
        published,
        document(ref="KB-UNPUB1", status="draft", content="Not ready."),
        document(ref="KB-OLD001", status="archived", content="Retired."),
    ]

    with patch("tenant_service.get_database", return_value=store):

        assert customer_wording() == ["Open 9 to 5."]

        # An agent drafts a change. Customers still get
        # the published wording, even from a fresh read.
        created = client.post(
            "/api/admin/knowledge/drafts",
            json={
                **NEW_DRAFT,
                "document_id": published["id"],
                "content": "Open 8 to 6.",
            },
            headers=sign_in("agent")
        )

        assert created.status_code == 201

        tenant_service.clear_cache()

        assert customer_wording() == ["Open 9 to 5."]

        # An owner publishes. The next customer gets the
        # new wording without waiting for the cache.
        approved = client.post(
            f"/api/admin/knowledge/drafts/{created.json()['id']}/publish",
            json={"document_version": 1},
            headers=version(1, sign_in("owner"))
        )

        assert approved.status_code == 200

        assert customer_wording() == ["Open 8 to 6."]

        # The owner rolls back. The next customer gets
        # the earlier wording again.
        restored = client.post(
            f"/api/admin/knowledge/{published['id']}/rollback",
            json={"version": 1},
            headers=version(2, sign_in("owner"))
        )

        assert restored.status_code == 200

        assert restored.json()["version"] == 3

        assert customer_wording() == ["Open 9 to 5."]


def test_refused_publish_leaves_customers_on_the_published_wording(
    api, store
):

    client, sign_in = api

    published = document(content="Open 9 to 5.")

    waiting = draft(document_id=published["id"], content="Open 8 to 6.")

    store.tables["businesses"] = [business_row()]

    store.tables["knowledge_documents"] = [published]

    store.tables["knowledge_drafts"] = [waiting]

    with patch("tenant_service.get_database", return_value=store):

        response = client.post(
            f"/api/admin/knowledge/drafts/{waiting['id']}/publish",
            json={"document_version": 1},
            headers=version(1, sign_in("agent"))
        )

        assert response.status_code == 403

        tenant_service.clear_cache()

        assert customer_wording() == ["Open 9 to 5."]


# =========================================
# PREVIEW: A TEST QUESTION
# =========================================

def answer(**changes) -> AssistantResponse:

    return AssistantResponse(**{
        "answer": "We open at 8.",
        "category": "general",
        "requires_human": False,
        "escalation_reason": "",
        "source_ids": ["KB-HOURS1"],
        "knowledge_gap": False,
        **changes,
    })


PREVIEW = {
    "question": "What are your opening hours?",
    "title": "Opening hours",
    "category": "general",
    "keywords": ["hours", "open"],
    "content": "Open 8 to 6.",
}


def test_preview_answers_with_the_draft_in_place(api, store):

    client, sign_in = api

    published = document(content="Open 9 to 5.")

    other = document(
        ref="KB-PARK01",
        title="Parking",
        keywords=["parking"],
        content="Free parking."
    )

    store.tables["businesses"] = [business_row()]

    store.tables["knowledge_documents"] = [published, other]

    with patch(
        "tenant_service.get_database", return_value=store
    ), patch(
        "assistant.ask_assistant", return_value=answer()
    ) as ask, patch(
        "business_service.record_knowledge_gap"
    ) as record_gap:

        response = client.post(
            "/api/admin/knowledge/preview",
            json={**PREVIEW, "document_id": published["id"]},
            headers=sign_in("agent")
        )

        assert response.status_code == 200

        question, business, knowledge_base = ask.call_args.args

        assert question == "What are your opening hours?"

        assert business["business_name"] == "Corner Bakery"

        # The draft replaces the document it changes.
        assert sorted(
            entry["content"] for entry in knowledge_base["documents"]
        ) == ["Free parking.", "Open 8 to 6."]

        # Customers are unaffected.
        assert sorted(customer_wording()) == [
            "Free parking.", "Open 9 to 5."
        ]

    assert response.json() == {
        "answer": "We open at 8.",
        "requires_human": False,
        "knowledge_gap": False,
        "sources": [{
            "ref": "KB-HOURS1",
            "title": "Opening hours",
            "is_draft": True,
        }],
        "draft_matched": True,
        "draft_used": True,
    }

    # A test question leaves no trace.
    record_gap.assert_not_called()

    assert store.updates == 0

    assert published["content"] == "Open 9 to 5."


def test_preview_of_a_new_document_says_when_it_was_not_used(api, store):

    client, sign_in = api

    store.tables["businesses"] = [business_row()]

    store.tables["knowledge_documents"] = [document()]

    with patch(
        "tenant_service.get_database", return_value=store
    ), patch(
        "assistant.ask_assistant", return_value=answer()
    ) as ask:

        response = client.post(
            "/api/admin/knowledge/preview",
            json={
                **PREVIEW,
                "title": "Gift cards",
                "keywords": ["voucher"],
                "content": "Sold at the counter.",
            },
            headers=sign_in("owner")
        )

    assert response.status_code == 200

    assert len(ask.call_args.args[2]["documents"]) == 2

    body = response.json()

    assert body["draft_matched"] is False

    assert body["draft_used"] is False

    assert body["sources"] == [{
        "ref": "KB-HOURS1",
        "title": "Opening hours",
        "is_draft": False,
    }]


def test_preview_of_a_foreign_document_is_not_found(api, store):

    client, sign_in = api

    foreign = document(business_id=OTHER_BUSINESS_ID)

    store.tables["knowledge_documents"] = [foreign]

    with patch(
        "assistant.ask_assistant",
        side_effect=AssertionError("No AI request.")
    ):

        response = client.post(
            "/api/admin/knowledge/preview",
            json={**PREVIEW, "document_id": foreign["id"]},
            headers=sign_in("owner")
        )

    assert response.status_code == 404


def test_preview_is_rate_limited(api, store, monkeypatch):

    import rate_limit

    client, sign_in = api

    monkeypatch.setattr(rate_limit.knowledge_preview_limiter, "limit", 2)

    store.tables["businesses"] = [business_row()]

    with patch(
        "tenant_service.get_database", return_value=store
    ), patch(
        "assistant.ask_assistant", return_value=answer(source_ids=[])
    ) as ask:

        statuses = [
            client.post(
                "/api/admin/knowledge/preview",
                json=PREVIEW,
                headers=sign_in("agent")
            ).status_code
            for _ in range(3)
        ]

    assert statuses == [200, 200, 429]

    assert ask.call_count == 2


# =========================================
# KNOWLEDGE GAPS: GROUPING
# =========================================

def test_same_question_has_the_same_key():

    key = business_service.question_key

    assert (
        key("Do you offer gift cards?")
        == key("  do you offer   GIFT cards ")
        == key("Do you offer gift-cards?!".replace("-", " "))
    )

    assert key("Do you offer gift cards?") != key("Do you deliver?")

    # Nothing but punctuation still gets a key of its own.
    assert key("???") != key("!!!")


def test_recording_a_gap_removes_personal_details(store):
    """AT-20: what is kept is the question, not the customer."""

    with patch("business_service.get_database", return_value=store):

        business_service.record_knowledge_gap(
            "Can you call me on +1 (555) 010-9999 or mail "
            "dana@example.com about gift cards?",
            "other",
            BUSINESS_ID
        )

    (function, arguments), = store.calls

    assert function == "record_knowledge_gap"

    assert arguments["target_business"] == BUSINESS_ID

    assert arguments["gap_question"] == (
        "Can you call me on [number] or mail [email] about gift cards?"
    )

    # The key is made from the redacted question.
    assert arguments["gap_key"] == business_service.question_key(
        arguments["gap_question"]
    )

    assert "dana" not in str(arguments)

    assert "9999" not in arguments["gap_question"]

    # Grouping is the database's job: no second write.
    assert store.tables.get("knowledge_gaps", []) == []


def test_recording_a_gap_before_migration_012(store):

    def missing(_):
        raise DatabaseError("PGRST202")

    store.results["record_knowledge_gap"] = missing

    with patch("business_service.get_database", return_value=store):

        business_service.record_knowledge_gap(
            "Email me at dana@example.com", "other", BUSINESS_ID
        )

    saved, = store.tables["knowledge_gaps"]

    assert saved["question"] == "Email me at [email]"

    assert saved["business_id"] == BUSINESS_ID


def test_a_gap_that_cannot_be_recorded_does_not_raise():
    """AT-20: the customer already has their answer."""

    with patch(
        "business_service.get_database",
        side_effect=RuntimeError("Database is down.")
    ):

        assert log_knowledge_gap(
            "Do you offer gift cards?", "other", BUSINESS_ID
        ) is None


# =========================================
# KNOWLEDGE GAPS: LINK TO THE ANSWER
# =========================================

def test_gap_list_shows_counts_and_the_linked_document(api, store):

    client, sign_in = api

    published = document(ref="KB-PARK01", title="Parking", version=4)

    store.tables["knowledge_documents"] = [published]

    store.tables["knowledge_gaps"] = [
        gap(),
        gap(
            question="Where can I park?",
            status="resolved",
            linked_document_id=published["id"],
            linked_document_version=2
        ),
        gap(business_id=OTHER_BUSINESS_ID, question="Not ours"),
    ]

    response = client.get(
        "/api/admin/knowledge-gaps",
        headers=sign_in("agent")
    )

    assert response.status_code == 200

    waiting, answered = response.json()

    assert waiting["occurrence_count"] == 3

    assert waiting["linked_document"] is None

    assert answered["linked_document_version"] == 2

    assert answered["linked_document"] == {
        "id": published["id"],
        "ref": "KB-PARK01",
        "title": "Parking",
        "status": "published",
        "version": 4,
    }


def test_resolving_a_gap_needs_a_document(api, store):

    client, sign_in = api

    waiting = gap()

    store.tables["knowledge_gaps"] = [waiting]

    response = client.patch(
        f"/api/admin/knowledge-gaps/{waiting['id']}",
        json={"status": "resolved"},
        headers=sign_in("agent")
    )

    assert response.status_code == 422

    assert "published document" in response.json()["detail"]

    assert waiting["status"] == "open"


@pytest.mark.parametrize(
    "changes",
    [
        {"status": "draft"},
        {"status": "archived"},
        {"business_id": OTHER_BUSINESS_ID},
    ]
)
def test_gap_link_must_be_a_published_document_of_the_business(
    api, store, changes
):

    client, sign_in = api

    waiting = gap()

    target = document(**changes)

    store.tables["knowledge_gaps"] = [waiting]

    store.tables["knowledge_documents"] = [target]

    response = client.patch(
        f"/api/admin/knowledge-gaps/{waiting['id']}",
        json={"status": "resolved", "linked_document_id": target["id"]},
        headers=sign_in("owner")
    )

    assert response.status_code == 422

    assert waiting["status"] == "open"

    assert waiting["linked_document_id"] is None


def test_resolving_a_gap_links_the_document(api, store):

    client, sign_in = api

    waiting = gap()

    published = document(ref="KB-PARK01", title="Parking")

    store.tables["knowledge_gaps"] = [waiting]

    store.tables["knowledge_documents"] = [published]

    response = client.patch(
        f"/api/admin/knowledge-gaps/{waiting['id']}",
        json={"status": "resolved", "linked_document_id": published["id"]},
        headers=sign_in("agent")
    )

    assert response.status_code == 200

    body = response.json()

    assert body["status"] == "resolved"

    assert body["linked_document_id"] == published["id"]

    assert body["linked_document"]["title"] == "Parking"


def test_dismissing_a_gap_needs_no_document(api, store):

    client, sign_in = api

    waiting = gap()

    store.tables["knowledge_gaps"] = [waiting]

    response = client.patch(
        f"/api/admin/knowledge-gaps/{waiting['id']}",
        json={"status": "dismissed"},
        headers=sign_in("agent")
    )

    assert response.status_code == 200

    assert waiting["status"] == "dismissed"


def test_gap_from_before_migration_012_resolves_without_a_link(api, store):

    client, sign_in = api

    old = {
        "id": str(uuid4()),
        "business_id": BUSINESS_ID,
        "question": "Do you deliver?",
        "category": "other",
        "status": "open",
        "created_at": "2026-12-01T12:00:00Z",
    }

    store.tables["knowledge_gaps"] = [old]

    response = client.patch(
        f"/api/admin/knowledge-gaps/{old['id']}",
        json={"status": "resolved"},
        headers=sign_in("agent")
    )

    assert response.status_code == 200

    assert response.json()["occurrence_count"] == 1

    assert "linked_document_id" not in old


def test_gap_in_another_business_is_not_found(api, store):

    client, sign_in = api

    foreign = gap(business_id=OTHER_BUSINESS_ID)

    store.tables["knowledge_gaps"] = [foreign]

    response = client.patch(
        f"/api/admin/knowledge-gaps/{foreign['id']}",
        json={"status": "dismissed"},
        headers=sign_in("owner")
    )

    assert response.status_code == 404

    assert foreign["status"] == "open"
