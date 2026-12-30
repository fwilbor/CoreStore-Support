"""
CoreStore Support: self-service sign-up tests.

The database and Supabase Auth are stand-ins. What
is checked: the page's request creates one business
through the database function, the right email goes
out, nothing about existing accounts leaks, the
limits and the off switch work, and a failure is
never reported as success.
"""

from types import SimpleNamespace
from unittest.mock import patch

import pytest

from fastapi.testclient import TestClient

import rate_limit
import retention
import signup_routes

from invitations import Delivery
from main import app


SIGNUP_URL = "/api/v1/public/signups"

NEW_BUSINESS_ID = "99999999-9999-4999-8999-999999999999"


def good_request(**changes):

    return {
        "business_name": "Sunny Side Roofing",
        "industry": "Home improvement",
        "email": "Owner@SunnySide.example",
        "website": "https://www.sunnyside.example/contact",
        **changes,
    }


class SignUpStore:
    """Records sign_up_business calls; answers like migration 016."""

    def __init__(self):

        self.calls = []

        self.created = True

        self.error = None

    def rpc(self, name, arguments=None):

        self.calls.append((name, arguments or {}))

        store = self

        class Call:

            def execute(self):

                if store.error:
                    raise store.error

                return SimpleNamespace(data=[{
                    "new_business_id": NEW_BUSINESS_ID,
                    "new_slug": "sunny-side-roofing",
                    "created": store.created,
                }])

        return Call()


class DatabaseError(Exception):

    def __init__(self, code):

        super().__init__(code)

        self.code = code


@pytest.fixture
def store():

    return SignUpStore()


@pytest.fixture
def emails():
    """Invitation emails asked for, as (address, business name)."""

    class Sent(list):

        delivery = Delivery("sent", True)

    sent = Sent()

    def send_invitation(email, business_name):

        sent.append((email, business_name))

        return sent.delivery

    with patch("signup_routes.invitations.send_invitation", send_invitation):

        yield sent


@pytest.fixture
def client(store, emails):

    with patch(
        "business_service.get_database", return_value=store
    ), TestClient(app) as test_client:

        yield test_client


# =========================================
# A SIGN-UP
# =========================================

def test_sign_up_creates_the_business_and_emails_the_owner(
    client, store, emails
):

    response = client.post(SIGNUP_URL, json=good_request())

    assert response.status_code == 202

    assert response.json() == {"status": "received"}

    (function, arguments), = store.calls

    assert function == "sign_up_business"

    assert arguments == {
        "new_name": "Sunny Side Roofing",
        "new_industry": "Home improvement",
        "owner_email": "owner@sunnyside.example",
        # Only the website's origin, lower case.
        "site_origin": "https://www.sunnyside.example",
        # No plan chosen.
        "plan": None,
    }

    assert emails == [("owner@sunnyside.example", "Sunny Side Roofing")]


@pytest.mark.parametrize("website, origin", [
    (None, None),
    ("", None),
    ("   ", None),
    ("www.sunnyside.example", "https://www.sunnyside.example"),
    ("HTTP://SunnySide.example/", "http://sunnyside.example"),
    ("https://shop.example:8443/a/b?c=d", "https://shop.example:8443"),
    ("ftp://files.example", None),
    ("not a website", None),
    ("javascript:alert(1)", None),
])
def test_the_website_becomes_an_origin_or_nothing(
    client, store, website, origin
):

    response = client.post(SIGNUP_URL, json=good_request(website=website))

    assert response.status_code == 202

    (_, arguments), = store.calls

    assert arguments["site_origin"] == origin


def test_spaces_in_the_name_are_tidied(client, store):

    client.post(
        SIGNUP_URL,
        json=good_request(business_name="  Sunny   Side\tRoofing ")
    )

    (_, arguments), = store.calls

    assert arguments["new_name"] == "Sunny Side Roofing"


@pytest.mark.parametrize("plan", ["starter", "assisted"])
def test_the_chosen_plan_is_passed_on(client, store, plan):
    """A plan button on the front page is not lost."""

    response = client.post(SIGNUP_URL, json=good_request(plan=plan))

    assert response.status_code == 202

    (_, arguments), = store.calls

    assert arguments["plan"] == plan


def test_a_database_without_migration_017_still_signs_up(
    client, store, emails
):
    """
    Until 017 is run the function has four arguments
    and PostgREST answers PGRST202 to a call with
    five. The sign-up goes through without the plan
    rather than failing.
    """

    class Missing(Exception):
        code = "PGRST202"

    attempts = []

    original_rpc = store.rpc

    def rpc(name, arguments=None):

        attempts.append(dict(arguments or {}))

        if "plan" in (arguments or {}):

            class Call:
                def execute(self):
                    raise Missing()

            return Call()

        return original_rpc(name, arguments)

    store.rpc = rpc

    response = client.post(SIGNUP_URL, json=good_request(plan="assisted"))

    assert response.status_code == 202

    assert [("plan" in attempt) for attempt in attempts] == [True, False]

    assert len(emails) == 1


def test_signing_up_again_is_the_same_answer(client, store, emails):
    """A retry reuses the business and sends the email again."""

    store.created = False

    response = client.post(SIGNUP_URL, json=good_request())

    assert response.status_code == 202

    assert response.json() == {"status": "received"}

    assert len(emails) == 1


def test_an_address_with_an_account_gets_the_same_answer(
    client, store, emails
):
    """Nothing says whether the address already has an account."""

    emails.delivery = Delivery("existing_account", False)

    response = client.post(SIGNUP_URL, json=good_request())

    assert response.status_code == 202

    assert response.json() == {"status": "received"}


# =========================================
# WHAT IS REFUSED
# =========================================

@pytest.mark.parametrize("changes, field", [
    ({"email": "not an address"}, "email"),
    ({"business_name": "S"}, "business_name"),
    ({"business_name": "x" * 121}, "business_name"),
    ({"industry": ""}, "industry"),
    ({"website": "x" * 201}, "website"),
    ({"plan": "Gold Plan!"}, "plan"),
    ({"plan": "x" * 41}, "plan"),
    ({"role": "owner"}, "role"),
])
def test_invalid_request(client, store, emails, changes, field):

    response = client.post(SIGNUP_URL, json=good_request(**changes))

    assert response.status_code == 422

    body = response.json()["error"]

    assert body["code"] == "VALIDATION_ERROR"

    assert field in [detail["field"] for detail in body["details"]]

    assert store.calls == []

    assert emails == []


def test_the_database_s_own_validation_is_a_422(client, store, emails):

    store.error = DatabaseError("23514")

    response = client.post(SIGNUP_URL, json=good_request())

    assert response.status_code == 422

    assert response.json()["error"]["code"] == "VALIDATION_ERROR"

    assert emails == []


def test_a_filled_hidden_field_does_nothing(client, store, emails):

    response = client.post(
        SIGNUP_URL,
        json=good_request(company="Acme Form Fillers")
    )

    # The same answer, so the program learns nothing.
    assert response.status_code == 202

    assert store.calls == []

    assert emails == []


def test_an_empty_hidden_field_is_fine(client, store):

    response = client.post(SIGNUP_URL, json=good_request(company=""))

    assert response.status_code == 202

    assert len(store.calls) == 1


# =========================================
# LIMITS AND THE OFF SWITCH
# =========================================

def test_sign_ups_from_one_connection_are_limited(client, store, emails):

    statuses = [
        client.post(
            SIGNUP_URL,
            json=good_request(email=f"owner{number}@example.com")
        ).status_code
        for number in range(4)
    ]

    assert statuses == [202, 202, 202, 429]

    assert len(store.calls) == 3

    last = client.post(SIGNUP_URL, json=good_request())

    assert last.json()["error"]["code"] == "RATE_LIMITED"

    assert "Retry-After" in last.headers


def test_sign_ups_for_the_whole_deployment_are_limited(
    client, store, emails, monkeypatch
):

    monkeypatch.setattr(rate_limit.signup_limiter, "limit", 100)

    monkeypatch.setattr(rate_limit.deployment_signup_limiter, "limit", 2)

    statuses = [
        client.post(
            SIGNUP_URL,
            json=good_request(email=f"owner{number}@example.com")
        ).status_code
        for number in range(3)
    ]

    assert statuses == [202, 202, 429]

    assert len(store.calls) == 2


def test_sign_up_can_be_switched_off(client, store, emails, monkeypatch):

    monkeypatch.setenv("CORESTORE_SIGNUPS", "off")

    response = client.post(SIGNUP_URL, json=good_request())

    assert response.status_code == 404

    assert store.calls == []

    assert emails == []


@pytest.mark.parametrize("value, enabled", [
    ("", True),
    ("on", True),
    ("yes", True),
    ("off", False),
    ("False", False),
    ("0", False),
    ("no", False),
])
def test_the_switch_s_spellings(monkeypatch, value, enabled):

    monkeypatch.setenv("CORESTORE_SIGNUPS", value)

    assert signup_routes.signups_enabled() is enabled


# =========================================
# FAILURES ARE NOT REPORTED AS SUCCESS
# =========================================

def test_a_database_failure_is_a_503(client, store, emails):

    store.error = RuntimeError("Function not found.")

    response = client.post(SIGNUP_URL, json=good_request())

    assert response.status_code == 503

    assert response.json()["error"]["code"] == "UNAVAILABLE"

    # No email for a business that does not exist.
    assert emails == []


def test_an_email_that_could_not_be_sent_is_a_503(client, store, emails):

    emails.delivery = Delivery("failed", False)

    response = client.post(SIGNUP_URL, json=good_request())

    assert response.status_code == 503

    assert response.json()["error"]["code"] == "EMAIL_NOT_SENT"


def test_the_database_is_not_reached_without_a_stand_in(emails):
    """conftest blocks the database: the route must cope."""

    with TestClient(app) as client:

        response = client.post(SIGNUP_URL, json=good_request())

    assert response.status_code == 503

    assert emails == []


# =========================================
# CLEAN-UP OF UNCLAIMED SIGN-UPS
# =========================================

def test_daily_clean_up_includes_unclaimed_sign_ups():

    assert "purge_abandoned_signups" in retention.CLEAN_UPS.values()


def test_clean_up_calls_the_database_function():

    class Database:

        def rpc(self, name):

            assert name == "purge_abandoned_signups"

            return SimpleNamespace(
                execute=lambda: SimpleNamespace(data=2)
            )

    with patch("retention.get_database", return_value=Database()):

        assert retention.purge_abandoned_signups() == 2
