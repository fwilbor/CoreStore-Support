"""
Shared test setup.

No test may reach the real Supabase project. The
tenant loader is blocked by default, so the default
business falls back to the bundled JSON files, as
it does when the database is unreachable.
"""

from unittest.mock import patch

import pytest

import invitations  # noqa: F401
import rate_limit
import spend
import tenant_service
import widget_sightings


DEFAULT_BUSINESS_ID = "11111111-1111-4111-8111-111111111111"

# test_openai.py is a manual connectivity script that
# makes a real, paid OpenAI request when imported.
# Run it directly with: python test_openai.py
collect_ignore = ["test_openai.py"]


@pytest.fixture(autouse=True)
def isolated_tenants(monkeypatch):

    monkeypatch.setenv("CORESTORE_BUSINESS_ID", DEFAULT_BUSINESS_ID)

    tenant_service.clear_cache()

    # Limits start fresh, and no background clean-up
    # or production mode leaks in from backend/.env.
    rate_limit.reset_all()

    spend.reset()

    widget_sightings.forget_all()

    monkeypatch.delenv("CORESTORE_RATE_LIMIT_STORE", raising=False)

    for name in (
        "CORESTORE_DAILY_TOKEN_CAP_PER_BUSINESS",
        "CORESTORE_DAILY_TOKEN_CAP",
        "CORESTORE_AI_RESERVE_TOKENS",
    ):
        monkeypatch.delenv(name, raising=False)

    monkeypatch.setenv("CORESTORE_RETENTION_JOB", "off")

    monkeypatch.setenv(
        "CORESTORE_SESSION_SECRET",
        "test-session-secret-0123456789abcdef"
    )

    monkeypatch.delenv("CORESTORE_ENV", raising=False)

    # No test sends a real email or starts the alert
    # worker, whatever backend/.env says.
    for name in (
        "RESEND_API_KEY",
        "RESEND_WEBHOOK_SECRET",
        "CORESTORE_ALERT_FROM",
        "CORESTORE_ALERT_WORKER",
        "CORESTORE_DASHBOARD_URL",
    ):
        monkeypatch.delenv(name, raising=False)

    monkeypatch.delenv("CORESTORE_TRUSTED_PROXIES", raising=False)

    # No test may reach the real database. Tests that
    # need one patch in a stand-in of their own.
    blocked = RuntimeError("Database blocked in tests.")

    with patch(
        "tenant_service.get_database", side_effect=blocked
    ), patch(
        "retention.get_database", side_effect=blocked
    ), patch(
        "sessions.get_database", side_effect=blocked
    ), patch(
        "intake_service.get_database", side_effect=blocked
    ), patch(
        "business_service.get_database", side_effect=blocked
    ), patch(
        "notification_service.get_database", side_effect=blocked
    ), patch(
        "invitations.get_database", side_effect=blocked
    ), patch(
        "rate_limit.get_database", side_effect=blocked
    ), patch(
        "spend.get_database", side_effect=blocked
    ), patch(
        "main.get_database", side_effect=blocked
    ), patch(
        "widget_sightings.get_database", side_effect=blocked
    ), patch(
        "notification_service.httpx.post",
        side_effect=AssertionError("Real email is forbidden in tests.")
    ):
        yield

    tenant_service.clear_cache()
