"""
CoreStore Support: data retention (IMP-014).

Once a day, deletes:

* customer records older than each business's
  retention period (migration 006): leads, support
  tickets with their chat transcripts, and
  knowledge gaps;
* conversations whose session has ended
  (migration 007), 24 hours after they started.

Runs inside the backend process. Set
CORESTORE_RETENTION_JOB=off to disable it, for
example when the clean-up is scheduled in the
database instead.

Run it once by hand with:

    python retention.py
"""

import asyncio
import logging
import os

from database import get_database


logger = logging.getLogger("corestore.retention")

FIRST_RUN_DELAY_SECONDS = 60

RUN_EVERY_SECONDS = 24 * 60 * 60


def purge_expired_records() -> dict:
    """Delete expired records. Returns how many of each."""

    result = (
        get_database()
        .rpc("purge_expired_records")
        .execute()
    )

    return result.data


def purge_expired_conversations() -> int:
    """Delete conversations whose session has ended (migration 007)."""

    result = (
        get_database()
        .rpc("purge_expired_conversations")
        .execute()
    )

    return result.data


def purge_expired_idempotency_keys() -> int:
    """Forget finished requests after 24 hours (migration 008)."""

    result = (
        get_database()
        .rpc("purge_expired_idempotency_keys")
        .execute()
    )

    return result.data


def purge_operational_records() -> dict:
    """Finished rate limit windows and old AI usage (migration 014)."""

    result = (
        get_database()
        .rpc("purge_operational_records")
        .execute()
    )

    return result.data


def purge_abandoned_signups() -> int:
    """
    Businesses created from the sign-up page more
    than 7 days ago that nobody claimed (migration
    016). Returns how many were deleted.
    """

    return (
        get_database()
        .rpc("purge_abandoned_signups")
        .execute()
        .data
    )


CLEAN_UPS = {
    "customer records": "purge_expired_records",
    "conversations": "purge_expired_conversations",
    "request keys": "purge_expired_idempotency_keys",
    "limit counters and AI usage": "purge_operational_records",
    "unclaimed sign-ups": "purge_abandoned_signups",
}


def clean_up() -> None:
    """Run every clean-up. One failing does not stop the others."""

    for subject, function_name in CLEAN_UPS.items():

        try:

            deleted = globals()[function_name]()

            logger.info(
                "Retention clean-up of %s deleted: %s",
                subject,
                deleted
            )

        except Exception as error:

            # For example before its migration is run.
            logger.warning(
                "Retention clean-up of %s failed: %s",
                subject,
                type(error).__name__
            )


def job_enabled() -> bool:

    return (
        os.getenv("CORESTORE_RETENTION_JOB", "on").strip().lower()
        not in ("off", "false", "0", "no")
    )


async def run_daily() -> None:
    """Background task: one clean-up a day. Never raises."""

    await asyncio.sleep(FIRST_RUN_DELAY_SECONDS)

    while True:

        await asyncio.to_thread(clean_up)

        await asyncio.sleep(RUN_EVERY_SECONDS)


if __name__ == "__main__":

    print("Customer records deleted:", purge_expired_records())

    print("Conversations deleted:", purge_expired_conversations())

    print("Request keys deleted:", purge_expired_idempotency_keys())

    print("Operational records deleted:", purge_operational_records())
