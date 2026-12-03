"""
CoreStore Support: production configuration check
(SEC-01, SEC-05, AT-27, v0.7 step 8).

With CORESTORE_ENV=production the backend and the
alert worker refuse to start while any setting
below is unsafe. Nothing here applies to local
development, where CORESTORE_ENV is not set.

Check a deployment's settings without starting it:

    python config_check.py

Only the names of settings are ever printed or
logged, never their values.
"""

import os
import sys

from urllib.parse import urlsplit

from dotenv import load_dotenv

from database import BASE_DIR
from origins import LOCAL_HOSTS, ORIGIN_PATTERN


MIN_SECRET_LENGTH = 32

REQUIRED = (
    "SUPABASE_URL",
    "SUPABASE_SECRET_KEY",
    "SUPABASE_PUBLISHABLE_KEY",
    "OPENAI_API_KEY",
    "OPENAI_MODEL",
    "CORESTORE_SESSION_SECRET",
    "CORESTORE_ALLOWED_ORIGINS",
    "CORESTORE_DASHBOARD_URL",
)


def production_mode() -> bool:

    return os.getenv("CORESTORE_ENV", "").strip().lower() == "production"


def value(name: str) -> str:

    return os.getenv(name, "").strip()


def secure_address(address: str) -> bool:
    """An https address that is not this machine."""

    try:

        parts = urlsplit(address)

    except ValueError:

        return False

    return (
        parts.scheme == "https"
        and bool(parts.hostname)
        and parts.hostname not in LOCAL_HOSTS
    )


def problems() -> list[str]:
    """What must be fixed before running in production."""

    found = []

    if value("CORESTORE_ADMIN_TOKEN"):

        found.append(
            "CORESTORE_ADMIN_TOKEN is set. The development token "
            "bypasses the database's access rules: remove it."
        )

    for name in REQUIRED:

        if not value(name):
            found.append(f"{name} is not set.")

    origins = [
        origin.strip().rstrip("/")
        for origin in value("CORESTORE_ALLOWED_ORIGINS").split(",")
        if origin.strip()
    ]

    if any(origin == "*" for origin in origins):

        found.append(
            "CORESTORE_ALLOWED_ORIGINS contains \"*\", which would "
            "let any website call the API."
        )

    if any(
        origin != "*" and not (
            ORIGIN_PATTERN.match(origin) and secure_address(origin)
        )
        for origin in origins
    ):

        found.append(
            "CORESTORE_ALLOWED_ORIGINS must list only https "
            "addresses, and none on this machine (localhost)."
        )

    for name in ("CORESTORE_DASHBOARD_URL", "SUPABASE_URL"):

        if value(name) and not secure_address(value(name)):

            found.append(
                f"{name} must be an https address that is "
                "not on this machine."
            )

    secret = value("CORESTORE_SESSION_SECRET")

    if secret and len(secret) < MIN_SECRET_LENGTH:

        found.append(
            "CORESTORE_SESSION_SECRET must be at least "
            f"{MIN_SECRET_LENGTH} characters."
        )

    if value("SUPABASE_SECRET_KEY") and (
        value("SUPABASE_SECRET_KEY") == value("SUPABASE_PUBLISHABLE_KEY")
    ):

        found.append(
            "SUPABASE_SECRET_KEY and SUPABASE_PUBLISHABLE_KEY "
            "are the same key."
        )

    if value("CORESTORE_RATE_LIMIT_STORE").lower() != "database":

        found.append(
            "CORESTORE_RATE_LIMIT_STORE must be \"database\", so "
            "every backend process shares the same limits "
            "(needs migration 014)."
        )

    return found


def advice() -> list[str]:
    """Worth knowing, but the backend still starts."""

    found = []

    if not value("RESEND_API_KEY") or not value("CORESTORE_ALERT_FROM"):

        found.append(
            "RESEND_API_KEY or CORESTORE_ALERT_FROM is not set: "
            "owner alerts and invitation notices are not emailed."
        )

    elif not value("RESEND_WEBHOOK_SECRET"):

        found.append(
            "RESEND_WEBHOOK_SECRET is not set: alerts stay at "
            "\"Sent\" without a delivery report."
        )

    if value("CORESTORE_ALERT_WORKER").lower() == "inline":

        found.append(
            "CORESTORE_ALERT_WORKER=inline sends alerts from the "
            "web process. Run worker.py separately in production."
        )

    if not value("CORESTORE_TRUSTED_PROXIES"):

        found.append(
            "CORESTORE_TRUSTED_PROXIES is not set. Behind a load "
            "balancer every visitor then shares one address, and "
            "one rate limit."
        )

    if not value("CORESTORE_DAILY_TOKEN_CAP"):

        found.append(
            "CORESTORE_DAILY_TOKEN_CAP is not set: there is no "
            "daily AI allowance for the deployment as a whole, "
            "only one per business."
        )

    return found


def enforce() -> None:
    """Refuse to start in production with unsafe settings."""

    if not production_mode():
        return

    found = problems()

    if found:

        raise RuntimeError(
            "CoreStore Support will not start in production:\n"
            + "\n".join(f"  - {problem}" for problem in found)
        )


def main() -> int:

    load_dotenv(BASE_DIR / ".env")

    found = problems()

    print(
        "Checking settings for production"
        + ("" if production_mode()
           else " (CORESTORE_ENV is not \"production\" here)")
        + "."
    )

    for problem in found:
        print(f"  MUST FIX  {problem}")

    for note in advice():
        print(f"  ADVICE    {note}")

    if not found:
        print("  No blocking problems found.")

    return 1 if found else 0


if __name__ == "__main__":

    sys.exit(main())
