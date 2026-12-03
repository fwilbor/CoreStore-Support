"""
CoreStore Support: the daily AI allowance
(FR-14, AT-21, v0.7 step 8).

Every answer from the AI model is paid for by the
token. Before a request is made, room for it is
reserved in today's allowance: the business's own,
and the allowance for the whole deployment. With no
room left the model is not called, and the customer
is offered a person instead.

Settings (backend/.env):

  CORESTORE_DAILY_TOKEN_CAP_PER_BUSINESS
      Tokens one business may use in a day (UTC).
      Default 2,000,000. A business can be given
      its own figure in businesses.daily_ai_token_cap.
  CORESTORE_DAILY_TOKEN_CAP
      Tokens every business together may use in a
      day. Not set: no such limit.
  CORESTORE_AI_RESERVE_TOKENS
      Set aside for one request until its real use
      is known. Default 6,000.
  CORESTORE_AI_CONCURRENCY
      AI requests this process makes at once.
      Default 10.

The allowance is kept in the database (migration
014), so every backend process shares it. If the
database cannot be asked, this process keeps its
own count with the same figures, so a database
fault never removes the limit.
"""

import logging
import os
import threading

from dataclasses import dataclass
from datetime import date, datetime, timezone

from database import get_database


logger = logging.getLogger("corestore.spend")


def setting(name: str, default: int) -> int:

    try:

        value = int(os.getenv(name, ""))

    except ValueError:

        return default

    return value if value > 0 else default


def business_cap() -> int:

    return setting("CORESTORE_DAILY_TOKEN_CAP_PER_BUSINESS", 2_000_000)


def deployment_cap() -> int | None:

    return setting("CORESTORE_DAILY_TOKEN_CAP", 0) or None


def reserve_tokens() -> int:

    return setting("CORESTORE_AI_RESERVE_TOKENS", 6_000)


@dataclass(frozen=True)
class Reservation:

    business_id: str

    day: date

    tokens: int

    # False: counted in this process only, because
    # the database could not be asked.
    shared: bool


# =========================================
# THIS PROCESS'S OWN COUNT (the fallback)
# =========================================

_lock = threading.Lock()

# (business_id, day) -> tokens used or reserved
_local: dict[tuple[str, date], int] = {}


def reset() -> None:

    with _lock:
        _local.clear()


def _reserve_locally(business_id: str, day: date, tokens: int) -> bool:

    with _lock:

        # Yesterday's counts are no longer needed.
        for key in [key for key in _local if key[1] != day]:
            del _local[key]

        used = _local.get((business_id, day), 0)

        total = sum(_local.values())

        overall = deployment_cap()

        if used + tokens > business_cap() or (
            overall is not None and total + tokens > overall
        ):
            return False

        _local[(business_id, day)] = used + tokens

        return True


def _settle_locally(reservation: Reservation, actual: int | None) -> None:

    if actual is None:
        return

    with _lock:

        key = (reservation.business_id, reservation.day)

        if key in _local:

            _local[key] = max(
                0, _local[key] - reservation.tokens + actual
            )


# =========================================
# RESERVE AND SETTLE
# =========================================

def reserve(business_id: str) -> Reservation | None:
    """
    Set aside room for one AI request. None means
    today's allowance is used up: do not call the
    model.
    """

    day = datetime.now(timezone.utc).date()

    tokens = reserve_tokens()

    try:

        answer = (
            get_database()
            .rpc("reserve_ai_request", {
                "target_business": business_id,
                "business_cap": business_cap(),
                "deployment_cap": deployment_cap(),
                "reserve_tokens": tokens,
            })
            .execute()
            .data
        )

        if not isinstance(answer, dict) or "allowed" not in answer:
            raise ValueError("Unexpected answer.")

    except Exception as error:

        # The database could not be asked (or
        # migration 014 has not been run).
        logger.warning(
            "AI allowance counted in this process only: %s",
            type(error).__name__
        )

        if _reserve_locally(business_id, day, tokens):
            return Reservation(business_id, day, tokens, shared=False)

        logger.warning(
            "AI allowance reached (local count) business=%s",
            business_id
        )

        return None

    if answer["allowed"] is not True:

        logger.warning(
            "AI allowance reached business=%s scope=%s",
            business_id,
            answer.get("reason")
        )

        return None

    return Reservation(business_id, day, tokens, shared=True)


def settle(
    reservation: Reservation,
    tokens_in: int | None,
    tokens_out: int | None
) -> None:
    """
    Replace the reservation with what was really
    used. Unknown use counts as the whole
    reservation. Never raises.
    """

    actual = (
        tokens_in + tokens_out
        if tokens_in is not None and tokens_out is not None
        else None
    )

    if not reservation.shared:

        _settle_locally(reservation, actual)

        return

    try:

        (
            get_database()
            .rpc("settle_ai_request", {
                "target_business": reservation.business_id,
                "reserved_on": reservation.day.isoformat(),
                "reserve_tokens": reservation.tokens,
                "actual_tokens": actual,
            })
            .execute()
        )

    except Exception as error:

        # The reservation stays, which errs on the
        # side of spending less. It is counted as
        # used by the next day's clean-up.
        logger.warning(
            "AI use could not be settled: %s",
            type(error).__name__
        )


# =========================================
# HOW MANY AT ONCE
# =========================================

_slots = threading.BoundedSemaphore(
    setting("CORESTORE_AI_CONCURRENCY", 10)
)

# How long a request waits for a free slot.
SLOT_WAIT_SECONDS = 5


def take_slot() -> bool:

    return _slots.acquire(timeout=SLOT_WAIT_SECONDS)


def free_slot() -> None:

    _slots.release()
