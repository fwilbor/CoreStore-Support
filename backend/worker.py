"""
CoreStore Support: alert worker (v0.7 step 3).

Sends the owner alerts queued by the database. Runs
as its own process, beside the API:

    python worker.py          keep running
    python worker.py --once   send what is due, then stop
                              (for hosts that run jobs
                              on a schedule)

Several workers can run at once: each alert is
claimed with a lease (see notification_service.py).

For local development the API can run the same loop
itself: set CORESTORE_ALERT_WORKER=inline.
"""

import asyncio
import logging
import os
import sys
import time

import config_check
import notification_service


logger = logging.getLogger("corestore.alerts")

# Wait between checks when there is nothing to send.
IDLE_SECONDS = 5

# Wait after an error, for example the database
# being unreachable.
ERROR_SECONDS = 30


def run_once() -> int:
    """Send everything that is due. Returns how many alerts."""

    handled = 0

    while True:

        count = notification_service.process_batch()

        handled += count

        if count < notification_service.BATCH_SIZE:
            return handled


def run_forever() -> None:

    while True:

        try:

            handled = run_once()

            time.sleep(0 if handled else IDLE_SECONDS)

        except Exception as error:

            # For example before migration 009 is run.
            logger.warning(
                "Alert worker: %s. Trying again in %s seconds.",
                type(error).__name__,
                ERROR_SECONDS
            )

            time.sleep(ERROR_SECONDS)


# =========================================
# INSIDE THE API PROCESS (local development)
# =========================================

def inline_enabled() -> bool:

    return (
        os.getenv("CORESTORE_ALERT_WORKER", "").strip().lower()
        == "inline"
    )


async def run_inline() -> None:
    """Background task for the API. Never raises."""

    while True:

        try:

            handled = await asyncio.to_thread(run_once)

            await asyncio.sleep(0 if handled else IDLE_SECONDS)

        except Exception as error:

            logger.warning(
                "Alert worker: %s. Trying again in %s seconds.",
                type(error).__name__,
                ERROR_SECONDS
            )

            await asyncio.sleep(ERROR_SECONDS)


def main(arguments: list[str]) -> int:

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(name)s %(message)s"
    )

    # httpx logs every request at INFO: one line per
    # check for alerts, every few seconds. Failures
    # still appear, from httpx's warnings and from
    # this worker's own messages.
    logging.getLogger("httpx").setLevel(logging.WARNING)

    # The same production rules as the web process.
    try:

        config_check.enforce()

    except RuntimeError as error:

        print(error)

        return 1

    missing = notification_service.missing_settings()

    if missing:

        print(
            "Alerts cannot be sent yet. Set these in backend/.env: "
            + ", ".join(missing)
        )

        return 1

    if "--once" in arguments:

        print("Alerts handled:", run_once())

        return 0

    print("CoreStore alert worker running. Press Ctrl+C to stop.")

    try:

        run_forever()

    except KeyboardInterrupt:

        print("Alert worker stopped.")

    return 0


if __name__ == "__main__":

    sys.exit(main(sys.argv[1:]))
