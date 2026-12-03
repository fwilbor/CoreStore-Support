"""
CoreStore Support: knowledge base and business
profile management, with role permissions (v0.7).

Owners and administrators edit. Agents read.
The same rule is enforced in the database; see
test_database_security.py.
"""

import os

from unittest.mock import patch
from uuid import uuid4

import pytest

from fastapi.testclient import TestClient

os.environ.setdefault("OPENAI_API_KEY", "test-key")
os.environ.setdefault("OPENAI_MODEL", "test-model")

import tenant_service

from auth import AdminContext, get_admin_context
from business_schemas import MAX_KNOWLEDGE_DOCUMENTS
from main import app


BUSINESS_ID = str(uuid4())

USER_ID = str(uuid4())

USER_DB = object()

HEADERS = {"Authorization": "Bearer test-token"}


def document(**changes):

    return {
        "id": str(uuid4()),
        "business_id": BUSINESS_ID,
        "ref": "KB-A1B2C3",
        "title": "Opening hours",
        "category": "general",
        "keywords": ["hours", "open"],
        "content": "Open 9 to 5, Monday to Friday.",
        "status": "published",
        "version": 1,
        "created_at": "2026-12-02T12:00:00Z",
        "updated_at": "2026-12-02T12:00:00Z",
        **changes,
    }


def profile(**changes):

    return {
        "id": BUSINESS_ID,
        "name": "Corner Bakery",
        "industry": "Food",
        "description": "A neighbourhood bakery.",
        "products_and_services": ["Bread"],
        "business_hours": "7am to 3pm",
        "contact_email": None,
        "website": None,
        "pricing_policy": "Prices are on the menu.",
        "tone": "Warm",
        "escalation_policy": "Ask the manager.",
        **changes,
    }


NEW_DOCUMENT = {
    "title": "  Opening hours  ",
    "category": "general",
    "keywords": [" hours ", "open"],
    "content": "Open 9 to 5, Monday to Friday.",
}


@pytest.fixture
def client():

    with patch(
        "business_service.get_database",
        side_effect=AssertionError("Real database access is forbidden.")
    ), TestClient(app) as test_client:

        yield test_client

    app.dependency_overrides.pop(get_admin_context, None)


@pytest.fixture
def sign_in(client):
    """Sign in with the given role."""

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


# ==========================================
# SIGN-IN REQUIRED
# ==========================================

@pytest.mark.parametrize(
    "method, endpoint, body",
    [
        ("GET", "/api/admin/knowledge", None),
        ("POST", "/api/admin/knowledge", NEW_DOCUMENT),
        ("PATCH", f"/api/admin/knowledge/{uuid4()}", {"status": "archived"}),
        ("GET", "/api/admin/business", None),
        ("PATCH", "/api/admin/business", {"tone": "Formal"}),
    ]
)
def test_sign_in_required(client, method, endpoint, body):

    response = client.request(method, endpoint, json=body)

    assert response.status_code == 401


# ==========================================
# READING (every role)
# ==========================================

@pytest.mark.parametrize("role", ["owner", "admin", "agent"])
def test_every_role_can_read(client, sign_in, role):

    sign_in(role)

    with patch(
        "business_service.get_knowledge_documents",
        return_value=[document()]
    ) as mock_documents, patch(
        "business_service.get_business_profile",
        return_value=profile()
    ) as mock_profile:

        documents = client.get("/api/admin/knowledge", headers=HEADERS)

        business = client.get("/api/admin/business", headers=HEADERS)

    assert documents.status_code == 200

    assert documents.json()[0]["ref"] == "KB-A1B2C3"

    assert business.status_code == 200

    assert business.json()["escalation_policy"] == "Ask the manager."

    mock_documents.assert_called_once_with(USER_DB, BUSINESS_ID)

    mock_profile.assert_called_once_with(USER_DB, BUSINESS_ID)


# ==========================================
# EDITING (owners and administrators only)
# ==========================================

@pytest.mark.parametrize(
    "method, endpoint, body",
    [
        ("POST", "/api/admin/knowledge", NEW_DOCUMENT),
        ("PATCH", f"/api/admin/knowledge/{uuid4()}", {"status": "archived"}),
        ("PATCH", "/api/admin/business", {"tone": "Formal"}),
    ],
    ids=["add-document", "edit-document", "edit-profile"]
)
def test_agents_cannot_edit(client, sign_in, method, endpoint, body):

    sign_in("agent")

    with patch(
        "business_service.create_knowledge_document"
    ) as mock_create, patch(
        "business_service.update_knowledge_document"
    ) as mock_update, patch(
        "business_service.update_business_profile"
    ) as mock_profile, patch(
        "business_service.get_knowledge_documents"
    ) as mock_list:

        response = client.request(
            method, endpoint, json=body, headers=HEADERS
        )

    assert response.status_code == 403

    for mock in (mock_create, mock_update, mock_profile, mock_list):
        mock.assert_not_called()


@pytest.mark.parametrize("role", ["owner", "admin"])
def test_add_knowledge_document(client, sign_in, role):

    sign_in(role)

    with patch(
        "business_service.get_knowledge_documents",
        return_value=[]
    ), patch(
        "business_service.create_knowledge_document",
        return_value=document()
    ) as mock_create, patch(
        "tenant_service.invalidate"
    ) as mock_invalidate:

        response = client.post(
            "/api/admin/knowledge",
            json=NEW_DOCUMENT,
            headers=HEADERS
        )

    assert response.status_code == 201

    assert response.json()["version"] == 1

    db, payload, business_id, user_id = mock_create.call_args.args

    assert (db, business_id, user_id) == (USER_DB, BUSINESS_ID, USER_ID)

    # Text is trimmed; new documents are published
    assert payload.title == "Opening hours"

    assert payload.keywords == ["hours", "open"]

    assert payload.status == "published"

    # Customers get the new knowledge straight away
    mock_invalidate.assert_called_once_with(BUSINESS_ID)


def test_new_document_gets_a_reference_and_business():

    import business_service

    inserted = {}

    class FakeTable:

        def insert(self, data):
            inserted.update(data)
            return self

        def execute(self):
            return type("Result", (), {"data": [inserted]})()

    class FakeDatabase:

        def table(self, name):
            assert name == "knowledge_documents"
            return FakeTable()

    from business_schemas import KnowledgeDocumentCreate

    business_service.create_knowledge_document(
        FakeDatabase(),
        KnowledgeDocumentCreate(**NEW_DOCUMENT),
        BUSINESS_ID,
        USER_ID
    )

    assert inserted["business_id"] == BUSINESS_ID

    assert inserted["updated_by"] == USER_ID

    assert inserted["ref"].startswith("KB-")

    assert len(inserted["ref"]) == 9


def test_knowledge_base_full(client, sign_in):

    sign_in("owner")

    with patch(
        "business_service.get_knowledge_documents",
        return_value=[document()] * MAX_KNOWLEDGE_DOCUMENTS
    ), patch(
        "business_service.create_knowledge_document"
    ) as mock_create:

        response = client.post(
            "/api/admin/knowledge",
            json=NEW_DOCUMENT,
            headers=HEADERS
        )

    assert response.status_code == 409

    mock_create.assert_not_called()


@pytest.mark.parametrize(
    "payload",
    [
        {**NEW_DOCUMENT, "title": ""},
        {**NEW_DOCUMENT, "content": "x" * 4001},
        {**NEW_DOCUMENT, "category": "secrets"},
        {**NEW_DOCUMENT, "keywords": ["k"] * 21},
        {**NEW_DOCUMENT, "keywords": [""]},
        {**NEW_DOCUMENT, "status": "deleted"},
        {**NEW_DOCUMENT, "business_id": str(uuid4())},
        {**NEW_DOCUMENT, "ref": "KB001"},
        {**NEW_DOCUMENT, "version": 9},
    ]
)
def test_invalid_new_document(client, sign_in, payload):

    sign_in("owner")

    with patch(
        "business_service.create_knowledge_document"
    ) as mock_create:

        response = client.post(
            "/api/admin/knowledge",
            json=payload,
            headers=HEADERS
        )

    assert response.status_code == 422

    mock_create.assert_not_called()


def test_edit_knowledge_document(client, sign_in):

    sign_in("admin")

    document_id = uuid4()

    with patch(
        "business_service.update_knowledge_document",
        return_value=document(status="archived", version=2)
    ) as mock_update, patch(
        "tenant_service.invalidate"
    ) as mock_invalidate:

        response = client.patch(
            f"/api/admin/knowledge/{document_id}",
            json={"status": "archived"},
            headers=HEADERS
        )

    assert response.status_code == 200

    assert response.json()["version"] == 2

    db, called_id, payload, business_id, user_id, expected_version = (
        mock_update.call_args.args
    )

    # No If-Match header: the edit is not tied to a version.
    assert expected_version is None

    assert (db, called_id, business_id, user_id) == (
        USER_DB, document_id, BUSINESS_ID, USER_ID
    )

    # Only the changed field is sent to the database
    assert payload.model_dump(exclude_unset=True) == {"status": "archived"}

    mock_invalidate.assert_called_once_with(BUSINESS_ID)


def test_edit_missing_document(client, sign_in):

    sign_in("owner")

    with patch(
        "business_service.update_knowledge_document",
        return_value=None
    ), patch("tenant_service.invalidate") as mock_invalidate:

        response = client.patch(
            f"/api/admin/knowledge/{uuid4()}",
            json={"title": "New title"},
            headers=HEADERS
        )

    assert response.status_code == 404

    mock_invalidate.assert_not_called()


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"title": None},
        {"content": ""},
        {"business_id": str(uuid4())},
        {"version": 5},
    ]
)
def test_invalid_document_edit(client, sign_in, payload):

    sign_in("owner")

    with patch(
        "business_service.update_knowledge_document"
    ) as mock_update:

        response = client.patch(
            f"/api/admin/knowledge/{uuid4()}",
            json=payload,
            headers=HEADERS
        )

    assert response.status_code == 422

    mock_update.assert_not_called()


# ==========================================
# BUSINESS PROFILE
# ==========================================

def test_edit_business_profile(client, sign_in):

    sign_in("owner")

    with patch(
        "business_service.update_business_profile",
        return_value=profile(tone="Formal", website=None)
    ) as mock_update, patch(
        "tenant_service.invalidate"
    ) as mock_invalidate:

        response = client.patch(
            "/api/admin/business",
            json={"tone": "  Formal ", "website": None},
            headers=HEADERS
        )

    assert response.status_code == 200

    db, payload, business_id = mock_update.call_args.args

    assert (db, business_id) == (USER_DB, BUSINESS_ID)

    # Website and contact email may be cleared
    assert payload.model_dump(exclude_unset=True) == {
        "tone": "Formal",
        "website": None,
    }

    mock_invalidate.assert_called_once_with(BUSINESS_ID)


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"name": ""},
        {"name": None},
        {"contact_email": "not-an-email"},
        {"products_and_services": ["x"] * 21},
        {"description": "x" * 1001},
        {"id": str(uuid4())},
    ]
)
def test_invalid_profile_edit(client, sign_in, payload):

    sign_in("owner")

    with patch(
        "business_service.update_business_profile"
    ) as mock_update:

        response = client.patch(
            "/api/admin/business",
            json=payload,
            headers=HEADERS
        )

    assert response.status_code == 422

    mock_update.assert_not_called()


def test_profile_edit_reaches_customers(client, sign_in):
    """An edit clears the cached copy the assistant uses."""

    sign_in("owner")

    tenant_service._remember(BUSINESS_ID, None)

    with patch(
        "business_service.update_business_profile",
        return_value=profile()
    ):

        client.patch(
            "/api/admin/business",
            json={"tone": "Formal"},
            headers=HEADERS
        )

    assert BUSINESS_ID not in tenant_service._cache
