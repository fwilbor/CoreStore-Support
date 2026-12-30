"""
CoreStore Support: website widget (v0.7 step 4).

Covers what the widget reads before it opens, which
websites may embed it (AT-24), two businesses'
widgets in one deployment (AT-02), the headers a
browser must be allowed to send, and the install
and settings routes.

How the widget behaves in a browser (keyboard,
focus, 320px width) is checked by hand: see
docs/specification.md section 9.
"""

from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

import pytest

from fastapi.testclient import TestClient

import origins

from auth import AdminContext, get_admin_context
from main import app

# Shared stand-ins for the tenant loader and the
# conversation store.
from test_public_sessions import (  # noqa: F401
    BAKERY_ID,
    GARAGE_ID,
    TENANTS,
    client,
    store,
)


GARAGE_SITE = "https://citygarage.example"

# The deployment's own pages (local development).
OWN_SITE = "http://localhost:5173"

EMBED = origins.EMBED_ORIGIN_HEADER


@pytest.fixture
def branded():
    """The garage has chosen a colour and a greeting."""

    with patch.dict(TENANTS, {
        GARAGE_ID: replace(
            TENANTS[GARAGE_ID],
            accent_color="#ffd23f",
            greeting="Hello from City Garage."
        )
    }):
        yield


# =========================================
# WHAT THE WIDGET READS BEFORE IT OPENS
# =========================================

def test_widget_settings_need_no_session_and_start_no_conversation(
    client, store, branded
):

    response = client.get("/api/v1/public/city-garage/widget")

    assert response.status_code == 200

    assert response.json() == {
        "business_name": "City Garage",
        "accent_color": "#ffd23f",
        "greeting": "Hello from City Garage.",
        "notice": response.json()["notice"],
    }

    assert "AI assistant" in response.json()["notice"]

    # A page view costs nothing: no conversation yet.
    assert store.started == []


def test_two_businesses_get_their_own_branding(client, store, branded):
    """AT-02."""

    garage = client.get("/api/v1/public/city-garage/widget").json()

    bakery = client.get("/api/v1/public/corner-bakery/widget").json()

    assert garage["business_name"] == "City Garage"

    assert bakery["business_name"] == "Corner Bakery"

    # The bakery has chosen nothing: the standard look.
    assert bakery["accent_color"] is None

    assert bakery["greeting"] is None

    assert "Garage" not in str(bakery)


def test_widget_settings_hold_nothing_private(client, store):

    body = client.get("/api/v1/public/city-garage/widget").json()

    assert set(body) == {
        "business_name", "accent_color", "greeting", "notice"
    }


def test_unknown_business_has_no_widget(client, store):

    response = client.get("/api/v1/public/no-such-business/widget")

    assert response.status_code == 404

    assert response.json()["error"]["code"] == "BUSINESS_NOT_FOUND"


# =========================================
# WHICH WEBSITES MAY EMBED IT (AT-24)
# =========================================
# The widget's own requests come from the
# deployment's pages. The website it sits in is
# reported in X-CoreStore-Embed-Origin.

@pytest.mark.parametrize("embedded_in, status", [
    # Not in a frame
    (None, 200),
    # The business's own website
    (GARAGE_SITE, 200),
    (GARAGE_SITE + "/", 200),
    ("HTTPS://CityGarage.example", 200),
    # The preview in the Business Operations Center
    (OWN_SITE, 200),
    # Someone else's website
    ("https://attacker.example", 403),
    ("https://citygarage.example.attacker.example", 403),
    ("http://citygarage.example", 403),
    # In a frame, but the page could not be identified
    ("unknown", 403),
    ("null", 403),
    ("", 403),
    ("not a website", 403),
])
def test_widget_only_loads_on_allowed_websites(
    client, store, embedded_in, status
):

    headers = {"Origin": OWN_SITE}

    if embedded_in is not None:
        headers[EMBED] = embedded_in

    settings = client.get(
        "/api/v1/public/city-garage/widget", headers=headers
    )

    session = client.post(
        "/api/v1/public/city-garage/sessions", headers=headers
    )

    assert settings.status_code == status

    assert session.status_code == (201 if status == 200 else 403)

    if status == 403:

        assert settings.json()["error"]["code"] == "ORIGIN_NOT_ALLOWED"

        assert session.json()["error"]["code"] == "ORIGIN_NOT_ALLOWED"

        assert store.started == []


@pytest.mark.parametrize(
    "embedded_in", ["https://anywhere.example", "unknown"]
)
def test_business_without_a_list_can_be_embedded_anywhere(
    client, store, embedded_in
):

    response = client.post(
        "/api/v1/public/corner-bakery/sessions",
        headers={"Origin": OWN_SITE, EMBED: embedded_in}
    )

    assert response.status_code == 201


def test_another_sites_own_page_cannot_claim_an_allowed_embed(
    client, store
):
    """
    A page that calls the API itself is judged by the
    browser's Origin header, whatever it claims.
    """

    response = client.post(
        "/api/v1/public/city-garage/sessions",
        headers={"Origin": "https://attacker.example", EMBED: GARAGE_SITE}
    )

    assert response.status_code == 403

    assert store.started == []


def test_one_business_allowed_website_does_not_unlock_another(
    client, store
):

    with patch.dict(TENANTS, {
        BAKERY_ID: replace(
            TENANTS[BAKERY_ID],
            allowed_origins=("https://cornerbakery.example",)
        )
    }):

        response = client.get(
            "/api/v1/public/corner-bakery/widget",
            headers={"Origin": OWN_SITE, EMBED: GARAGE_SITE}
        )

    assert response.status_code == 403


@pytest.mark.parametrize("value, expected", [
    ("https://www.example.com", "https://www.example.com"),
    ("https://www.example.com/", "https://www.example.com"),
    (" HTTPS://WWW.Example.com ", "https://www.example.com"),
    ("http://localhost:3000", "http://localhost:3000"),
    ("https://www.example.com/page", None),
    ("https://www.example.com?x=1", None),
    ("https://user@example.com", None),
    ("ftp://example.com", None),
    ("example.com", None),
    ("https://*.example.com", None),
    ("*", None),
    ("", None),
    (None, None),
])
def test_website_addresses_are_put_in_one_form(value, expected):

    assert origins.clean_origin(value) == expected


# =========================================
# WHAT A BROWSER MAY SEND
# =========================================

@pytest.mark.parametrize("path, method, header", [
    ("/api/v1/public/default/leads", "POST", "idempotency-key"),
    ("/api/v1/public/default/tickets", "POST", "idempotency-key"),
    ("/api/v1/public/default/sessions", "POST", "x-corestore-embed-origin"),
    ("/api/v1/public/default/widget", "GET", "x-corestore-embed-origin"),
])
def test_browser_is_allowed_to_send_the_headers_the_pages_use(
    client, path, method, header
):
    """
    Before a cross-site request with a custom header,
    a browser asks permission. Without it the request
    is never sent.
    """

    response = client.options(path, headers={
        "Origin": OWN_SITE,
        "Access-Control-Request-Method": method,
        "Access-Control-Request-Headers": f"authorization,{header}",
    })

    assert response.status_code == 200

    allowed = response.headers["access-control-allow-headers"].lower()

    assert header in allowed

    assert "authorization" in allowed


# =========================================
# INSTALL AND SETTINGS ROUTES
# =========================================

BUSINESS_ID = str(uuid4())


def settings_row(**changes) -> dict:

    return {
        "slug": "city-garage",
        "allowed_origins": [GARAGE_SITE],
        "widget_accent_color": None,
        "widget_greeting": None,
        "timezone": "America/Chicago",
        "service_areas": ["Austin"],
        "follow_up_hours": {},
        "currency": "USD",
        # The plan chosen at sign-up (migration 017);
        # none for a business set up by hand.
        "requested_plan": None,
        **changes,
    }


@pytest.fixture
def admin():

    original = app.dependency_overrides.copy()

    def sign_in(role="owner"):

        app.dependency_overrides[get_admin_context] = lambda: AdminContext(
            user_id=str(uuid4()),
            business_id=BUSINESS_ID,
            role=role,
            db=object()
        )

        return {"Authorization": "Bearer test"}

    try:

        with TestClient(app) as test_client:
            yield test_client, sign_in

    finally:

        app.dependency_overrides.clear()

        app.dependency_overrides.update(original)


def test_settings_need_a_sign_in(admin):

    test_client, _ = admin

    assert test_client.get("/api/admin/settings").status_code == 401

    assert test_client.patch(
        "/api/admin/settings", json={"timezone": "UTC"}
    ).status_code == 401


def test_any_member_reads_the_settings(admin):

    test_client, sign_in = admin

    with patch(
        "business_service.get_business_settings",
        return_value={**settings_row(), "name": "not part of the reply"}
    ):

        response = test_client.get(
            "/api/admin/settings", headers=sign_in("agent")
        )

    assert response.status_code == 200

    assert response.json() == settings_row()


def test_owner_saves_widget_and_schedule_settings(admin):

    test_client, sign_in = admin

    saved = {}

    def update(db, payload, business_id):

        saved.update(payload.model_dump(exclude_unset=True))

        return settings_row(**saved)

    with patch(
        "business_service.update_business_settings", side_effect=update
    ), patch("tenant_service.invalidate") as invalidate:

        response = test_client.patch(
            "/api/admin/settings",
            json={
                "allowed_origins": [
                    "https://CityGarage.example/",
                    "https://citygarage.example",
                    "http://localhost:3000",
                ],
                "widget_accent_color": "#FFD23F",
                "widget_greeting": "  Hello.  ",
                "timezone": "America/New_York",
                "service_areas": ["Austin", "austin", " Round Rock "],
                "follow_up_hours": {"1": ["08:00", "16:30"]},
            },
            headers=sign_in("owner")
        )

    assert response.status_code == 200

    # One form, no repeats.
    assert saved["allowed_origins"] == [
        GARAGE_SITE, "http://localhost:3000"
    ]

    assert saved["widget_accent_color"] == "#ffd23f"

    assert saved["widget_greeting"] == "Hello."

    assert saved["service_areas"] == ["Austin", "Round Rock"]

    assert saved["follow_up_hours"] == {"1": ("08:00", "16:30")}

    # The assistant and widget pick the change up at once.
    invalidate.assert_called_once_with(BUSINESS_ID)


def test_colour_and_greeting_can_be_cleared(admin):

    test_client, sign_in = admin

    with patch(
        "business_service.update_business_settings",
        return_value=settings_row()
    ) as update, patch("tenant_service.invalidate"):

        response = test_client.patch(
            "/api/admin/settings",
            json={"widget_accent_color": None, "widget_greeting": None},
            headers=sign_in("admin")
        )

    assert response.status_code == 200

    assert update.call_args.args[1].model_dump(exclude_unset=True) == {
        "widget_accent_color": None, "widget_greeting": None,
    }


@pytest.mark.parametrize("body", [
    {},
    {"slug": "another-name"},
    {"timezone": None},
    {"timezone": "Mars/Olympus"},
    {"allowed_origins": ["citygarage.example"]},
    {"allowed_origins": ["https://citygarage.example/contact"]},
    {"allowed_origins": ["http://citygarage.example"]},
    {"allowed_origins": ["*"]},
    {"allowed_origins": [f"https://site{n}.example" for n in range(21)]},
    {"widget_accent_color": "red"},
    {"widget_accent_color": "#12345"},
    {"widget_greeting": "x" * 301},
    {"service_areas": ["x" * 81]},
    {"service_areas": [f"Town {n}" for n in range(51)]},
    {"follow_up_hours": {"8": ["09:00", "17:00"]}},
    {"follow_up_hours": {"1": ["17:00", "09:00"]}},
    {"follow_up_hours": {"1": ["9am", "5pm"]}},
    {"follow_up_hours": {"1": ["09:00"]}},
])
def test_settings_are_validated(admin, body):

    test_client, sign_in = admin

    with patch("business_service.update_business_settings") as update:

        response = test_client.patch(
            "/api/admin/settings", json=body, headers=sign_in("owner")
        )

    assert response.status_code == 422, body

    update.assert_not_called()


def test_agents_cannot_change_settings(admin):

    test_client, sign_in = admin

    with patch("business_service.update_business_settings") as update:

        response = test_client.patch(
            "/api/admin/settings",
            json={"timezone": "UTC"},
            headers=sign_in("agent")
        )

    assert response.status_code == 403

    update.assert_not_called()


def test_settings_update_touches_only_the_signed_in_business():

    import business_service

    from business_schemas import BusinessSettingsUpdate

    class Database:

        def table(self, name):
            self.name = name
            return self

        def update(self, data):
            self.data = data
            return self

        def eq(self, column, value):
            self.filter = (column, value)
            return self

        def execute(self):
            return SimpleNamespace(data=[settings_row()])

    database = Database()

    business_service.update_business_settings(
        database,
        BusinessSettingsUpdate(timezone="UTC"),
        BUSINESS_ID
    )

    assert database.name == "businesses"

    assert database.filter == ("id", BUSINESS_ID)

    # Only what was sent, plus the change time. The
    # slug can never be changed here.
    assert set(database.data) == {"timezone", "updated_at"}


# =========================================
# IS THE WIDGET INSTALLED? (migration 015)
# =========================================

import widget_sightings  # noqa: E402


@pytest.fixture
def sightings():
    """Records the sightings the routes ask to note."""

    widget_sightings.forget_all()

    noted = []

    with patch(
        "widget_sightings.note",
        side_effect=lambda business, origin: noted.append((business, origin))
    ):
        yield noted

    widget_sightings.forget_all()


def test_widget_on_a_listed_website_is_noted_once_per_interval(
    client, store, sightings
):

    headers = {"Origin": OWN_SITE, EMBED: GARAGE_SITE}

    for _ in range(3):

        response = client.get(
            "/api/v1/public/city-garage/widget", headers=headers
        )

        assert response.status_code == 200

    assert sightings == [(GARAGE_ID, GARAGE_SITE)]


@pytest.mark.parametrize("headers", [
    # Not in a frame: the dashboard preview, or the page itself.
    {"Origin": OWN_SITE},
    # The deployment's own page framing it.
    {"Origin": OWN_SITE, EMBED: OWN_SITE},
])
def test_widget_not_on_a_listed_website_is_not_noted(
    client, store, sightings, headers
):

    response = client.get(
        "/api/v1/public/city-garage/widget", headers=headers
    )

    assert response.status_code == 200

    assert sightings == []


def test_business_without_a_list_is_not_noted(client, store, sightings):

    response = client.get(
        "/api/v1/public/corner-bakery/widget",
        headers={"Origin": OWN_SITE, EMBED: "https://anywhere.example"}
    )

    assert response.status_code == 200

    assert sightings == []


def test_refused_website_is_not_noted(client, store, sightings):

    response = client.get(
        "/api/v1/public/city-garage/widget",
        headers={"Origin": OWN_SITE, EMBED: "https://attacker.example"}
    )

    assert response.status_code == 403

    assert sightings == []


def test_a_failed_note_never_breaks_the_widget(client, store):

    widget_sightings.forget_all()

    with patch(
        "widget_sightings.get_database",
        side_effect=RuntimeError("database unavailable")
    ):

        response = client.get(
            "/api/v1/public/city-garage/widget",
            headers={"Origin": OWN_SITE, EMBED: GARAGE_SITE}
        )

    widget_sightings.forget_all()

    assert response.status_code == 200


def test_sighting_is_recorded_through_the_database_function():

    calls = []

    class Database:
        def rpc(self, name, params):
            calls.append((name, params))
            return SimpleNamespace(execute=lambda: None)

    with patch("widget_sightings.get_database", return_value=Database()):
        widget_sightings.note("business-1", "https://shop.example")

    assert calls == [(
        "record_widget_sighting",
        {"target_business": "business-1", "seen_origin": "https://shop.example"},
    )]


def test_widget_sightings_need_a_sign_in(admin):

    test_client, _ = admin

    assert test_client.get("/api/admin/widget-sightings").status_code == 401


def test_any_member_reads_where_the_widget_was_seen(admin):

    test_client, sign_in = admin

    rows = [{
        "origin": "https://citygarage.example",
        "first_seen_at": "2026-12-01T10:00:00+00:00",
        "last_seen_at": "2026-12-09T09:30:00+00:00",
    }]

    with patch(
        "widget_sightings.list_sightings", return_value=rows
    ) as listed:

        response = test_client.get(
            "/api/admin/widget-sightings", headers=sign_in("agent")
        )

    assert response.status_code == 200

    assert response.json()[0]["origin"] == "https://citygarage.example"

    # Only the signed-in business is asked for.
    assert listed.call_args.args[1] == BUSINESS_ID


def test_widget_sightings_unavailable_before_migration_015(admin):

    test_client, sign_in = admin

    with patch(
        "widget_sightings.list_sightings",
        side_effect=RuntimeError("relation does not exist")
    ):

        response = test_client.get(
            "/api/admin/widget-sightings", headers=sign_in("owner")
        )

    assert response.status_code == 503
