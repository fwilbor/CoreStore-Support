"""
Shared test setup.

No test may reach the real Supabase project. The
tenant loader is blocked by default, so the default
business falls back to the bundled JSON files, as
it does when the database is unreachable.
"""

from unittest.mock import patch

import pytest

import rate_limit
import tenant_service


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

    monkeypatch.setenv("CORESTORE_RETENTION_JOB", "off")

    monkeypatch.delenv("CORESTORE_ENV", raising=False)

    monkeypatch.delenv("CORESTORE_TRUSTED_PROXIES", raising=False)

    with patch(
        "tenant_service.get_database",
        side_effect=RuntimeError("Database blocked in tests.")
    ):
        yield

    tenant_service.clear_cache()
