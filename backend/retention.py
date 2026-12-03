"""
CoreStore Support: data retention (IMP-014).

Once a day, deletes customer records older than
each business's retention period (migration 006):
leads, support tickets with their chat transcripts,
and knowledge gaps.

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


def job_enabled() -> bool:

    return (
        os.getenv("CORESTORE_RETENTION_JOB", "on").strip().lower()
        not in ("off", "false", "0", "no")
    )


async def run_daily() -> None:
    """Background task: one clean-up a day. Never raises."""

    await asyncio.sleep(FIRST_RUN_DELAY_SECONDS)

    while True:

        try:

            deleted = await asyncio.to_thread(purge_expired_records)

            logger.info("Retention clean-up deleted: %s", deleted)

        except Exception as error:

            # For example before migration 006 is run.
            logger.warning(
                "Retention clean-up failed: %s",
                type(error).__name__
            )

        await asyncio.sleep(RUN_EVERY_SECONDS)


if __name__ == "__main__":

    print("Deleted:", purge_expired_records())
