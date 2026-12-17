"""
CoreStore Support: is the widget installed?
(FR-17 onboarding, migration 015)

When a page of one of a business's listed websites
loads the widget, the website and time are noted,
so the owner can see in the dashboard that the
install worked.

Noting is best effort and never slows or fails the
widget: it runs after the reply is sent, at most
once every 10 minutes per business and website in
each process, and any error is only logged. The
database applies the same 10 minutes and ignores
websites the business has not listed.
"""

import logging
import threading
import time

from database import get_database


logger = logging.getLogger("corestore.widget")

INTERVAL_SECONDS = 10 * 60

# Enough for every listed website of many
# businesses. Cleared when full.
MAX_REMEMBERED = 10_000

_noted: dict[tuple[str, str], float] = {}

_lock = threading.Lock()


def worth_noting(business_id: str, origin: str) -> bool:
    """
    True at most once per interval for a business and
    website in this process, and claims that turn.
    """

    key = (business_id, origin)

    now = time.monotonic()

    with _lock:

        last = _noted.get(key)

        if last is not None and now - last < INTERVAL_SECONDS:
            return False

        if len(_noted) >= MAX_REMEMBERED:
            _noted.clear()

        _noted[key] = now

        return True


def note(business_id: str, origin: str) -> None:
    """Record a sighting. Never raises."""

    try:

        get_database().rpc(
            "record_widget_sighting",
            {"target_business": business_id, "seen_origin": origin}
        ).execute()

    except Exception as error:

        # Before migration 015, or the database is
        # unavailable: nothing is lost but the note.
        logger.warning(
            "Widget sighting not recorded: %s", type(error).__name__
        )


def forget_all() -> None:
    """For tests."""

    with _lock:
        _noted.clear()


def list_sightings(db, business_id: str) -> list[dict]:
    """Where the business's widget has been seen, newest first."""

    result = (
        db
        .table("widget_sightings")
        .select("origin,first_seen_at,last_seen_at")
        .eq("business_id", business_id)
        .order("last_seen_at", desc=True)
        .execute()
    )

    return result.data or []
