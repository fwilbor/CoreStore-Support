"""
CoreStore Support: abuse prevention (IMP-014).

Limits how often one visitor, and one business's
visitors in total, can use the public endpoints.
Every chat message costs an OpenAI request, and
the contact forms write to the database, so none
of them may be called without limit.

Limits (each can be changed in backend/.env):

  Chat messages     20 per minute per visitor
                    3,000 per day per business
  Contact forms     5 per 10 minutes per visitor
  Failed sign-ins   10 per 5 minutes per visitor

/api/v1 routes, which have a visitor session,
also count per session:

  Chat messages     10 per minute per session
                    30 per minute per visitor
                    and business
  Contact forms     5 per hour per session
  New sessions      60 per 10 minutes per visitor

A request over the limit gets 429 with a
Retry-After header.

Where the counters live (v0.7 step 8):

  CORESTORE_RATE_LIMIT_STORE=memory    (the default)
      In this process's memory. Fine for one
      backend process, as in local development.
  CORESTORE_RATE_LIMIT_STORE=database
      In the database (migration 014), shared by
      every backend process. Required in
      production. If the database cannot be asked,
      the process falls back to its own memory for
      that request, so a fault never removes a
      limit.

A shared limit covers a fixed window that starts
with its first event; a limit in memory covers the
last `window` seconds. Keys are stored as a keyed
hash, so no network address is kept.
"""

import hashlib
import hmac
import logging
import math
import os
import time

from collections import deque

from fastapi import Depends, HTTPException, Request

from database import get_database
from tenant_service import Tenant, get_tenant


logger = logging.getLogger("corestore.limits")


def setting(name: str, default: int) -> int:
    """A positive whole number from the environment."""

    try:

        value = int(os.getenv(name, ""))

    except ValueError:

        return default

    return value if value > 0 else default


# =========================================
# SLIDING WINDOW LIMITER
# =========================================

MAX_TRACKED_KEYS = 50_000


class RateLimiter:
    """Allow at most `limit` events per `window` seconds per key."""

    def __init__(self, limit: int, window: float, name: str = ""):

        self.limit = limit

        self.window = window

        # Tells one limit's shared counters from
        # another's. Without a name the limit is
        # kept in memory only.
        self.name = name

        self.events: dict[str, deque[float]] = {}

    def _recent(self, key: str, now: float) -> deque[float]:

        events = self.events.get(key)

        if events is None:

            if len(self.events) >= MAX_TRACKED_KEYS:
                self._forget_expired(now)

            events = self.events[key] = deque()

        while events and events[0] <= now - self.window:
            events.popleft()

        return events

    def _forget_expired(self, now: float) -> None:

        expired = [
            key for key, events in self.events.items()
            if not events or events[-1] <= now - self.window
        ]

        for key in expired:
            del self.events[key]

        # Still full of active keys: start again
        # rather than grow without bound.
        if len(self.events) >= MAX_TRACKED_KEYS:
            self.events.clear()

    def retry_after(self, key: str) -> int:
        """Seconds until the key may act again (0 = allowed now)."""

        shared = ask_shared([(self, key)], count_events=False)

        if shared is not UNAVAILABLE:
            return shared[1] if shared else 0

        return self._retry_after(key)

    def record(self, key: str) -> None:

        if ask_shared([(self, key)]) is UNAVAILABLE:
            self._record(key)

    def hit(self, key: str) -> int:
        """Count one event. Returns 0, or seconds to wait if refused."""

        refused = hit_all([(self, key)])

        return refused[1] if refused else 0

    # In this process's memory

    def _retry_after(self, key: str) -> int:

        now = time.monotonic()

        events = self._recent(key, now)

        if len(events) < self.limit:
            return 0

        return max(1, math.ceil(events[0] + self.window - now))

    def _record(self, key: str) -> None:

        now = time.monotonic()

        self._recent(key, now).append(now)

    def _hit(self, key: str) -> int:

        wait = self._retry_after(key)

        if wait == 0:
            self._record(key)

        return wait

    def reset(self) -> None:

        self.events.clear()


# =========================================
# SHARED COUNTERS (migration 014)
# =========================================

# The shared counters could not be asked.
UNAVAILABLE = object()


def shared_store() -> bool:

    return (
        os.getenv("CORESTORE_RATE_LIMIT_STORE", "").strip().lower()
        == "database"
    )


def stored_key(limiter: RateLimiter, key: str) -> str:
    """What is kept in the database in place of the key."""

    secret = (
        os.getenv("CORESTORE_SESSION_SECRET")
        or os.getenv("SUPABASE_SECRET_KEY")
        or "corestore"
    )

    return hmac.new(
        secret.encode(),
        f"{limiter.name}|{key}".encode(),
        hashlib.sha256
    ).hexdigest()


def ask_shared(
    checks: list[tuple[RateLimiter, str]],
    count_events: bool = True
):
    """
    Returns None (allowed), (index, wait) for the
    first limit that refused, or UNAVAILABLE.
    """

    if not shared_store() or not all(
        limiter.name for limiter, _ in checks
    ):
        return UNAVAILABLE

    try:

        answer = (
            get_database()
            .rpc("hit_rate_limits", {
                "checks": [
                    {
                        "key": stored_key(limiter, key),
                        "limit": limiter.limit,
                        "window": max(1, int(limiter.window)),
                    }
                    for limiter, key in checks
                ],
                "count_events": count_events,
            })
            .execute()
            .data
        )

        if answer is None:
            return None

        return int(answer["index"]), max(1, int(answer["wait"]))

    except Exception as error:

        logger.warning(
            "Shared rate limits unavailable, counting in "
            "this process: %s",
            type(error).__name__
        )

        return UNAVAILABLE


def hit_all(
    checks: list[tuple[RateLimiter, str]]
) -> tuple[int, int] | None:
    """
    Count one event against each limit in turn,
    stopping at the first that is full. Returns
    None, or (which check refused, seconds to wait).
    """

    shared = ask_shared(checks)

    if shared is not UNAVAILABLE:
        return shared

    for index, (limiter, key) in enumerate(checks):

        wait = limiter._hit(key)

        if wait:
            return index, wait

    return None


chat_limiter = RateLimiter(
    setting("CORESTORE_CHAT_LIMIT_PER_MINUTE", 20),
    60,
    name="chat_limiter"
)

business_chat_limiter = RateLimiter(
    setting("CORESTORE_BUSINESS_CHAT_LIMIT_PER_DAY", 3000),
    24 * 60 * 60,
    name="business_chat_limiter"
)

submission_limiter = RateLimiter(
    setting("CORESTORE_FORM_LIMIT_PER_10_MINUTES", 5),
    10 * 60,
    name="submission_limiter"
)

failed_sign_in_limiter = RateLimiter(
    setting("CORESTORE_FAILED_SIGN_IN_LIMIT_PER_5_MINUTES", 10),
    5 * 60,
    name="failed_sign_in_limiter"
)


# Limits for /api/v1 routes with a visitor session

session_chat_limiter = RateLimiter(
    setting("CORESTORE_SESSION_CHAT_LIMIT_PER_MINUTE", 10),
    60,
    name="session_chat_limiter"
)

visitor_business_chat_limiter = RateLimiter(
    setting("CORESTORE_VISITOR_CHAT_LIMIT_PER_MINUTE", 30),
    60,
    name="visitor_business_chat_limiter"
)

session_submission_limiter = RateLimiter(
    setting("CORESTORE_SESSION_FORM_LIMIT_PER_HOUR", 5),
    60 * 60,
    name="session_submission_limiter"
)

session_start_limiter = RateLimiter(
    setting("CORESTORE_SESSION_START_LIMIT_PER_10_MINUTES", 60),
    10 * 60,
    name="session_start_limiter"
)


# Test questions in the dashboard's knowledge preview.
# Each one is a paid AI request.
knowledge_preview_limiter = RateLimiter(
    setting("CORESTORE_PREVIEW_LIMIT_PER_10_MINUTES", 20),
    10 * 60,
    name="knowledge_preview_limiter"
)


# Invitation emails per business, and deletion
# requests per visitor (v0.7 step 7).
invitation_limiter = RateLimiter(
    setting("CORESTORE_INVITATION_LIMIT_PER_HOUR", 30),
    60 * 60,
    name="invitation_limiter"
)

privacy_request_limiter = RateLimiter(
    setting("CORESTORE_PRIVACY_REQUEST_LIMIT_PER_HOUR", 3),
    60 * 60,
    name="privacy_request_limiter"
)

business_privacy_request_limiter = RateLimiter(
    setting("CORESTORE_BUSINESS_PRIVACY_REQUEST_LIMIT_PER_DAY", 100),
    24 * 60 * 60,
    name="business_privacy_request_limiter"
)

# Self-service sign-ups: per visitor, and for the
# whole deployment, since each one creates a
# business and sends an email.
signup_limiter = RateLimiter(
    setting("CORESTORE_SIGNUP_LIMIT_PER_HOUR", 3),
    60 * 60,
    name="signup_limiter"
)

deployment_signup_limiter = RateLimiter(
    setting("CORESTORE_SIGNUP_LIMIT_PER_DAY", 50),
    24 * 60 * 60,
    name="deployment_signup_limiter"
)


def reset_all() -> None:

    for limiter in (
        invitation_limiter,
        privacy_request_limiter,
        business_privacy_request_limiter,
        knowledge_preview_limiter,
        chat_limiter,
        business_chat_limiter,
        submission_limiter,
        failed_sign_in_limiter,
        session_chat_limiter,
        visitor_business_chat_limiter,
        session_submission_limiter,
        session_start_limiter,
        signup_limiter,
        deployment_signup_limiter,
    ):
        limiter.reset()


# =========================================
# WHO IS CALLING
# =========================================

def client_address(request: Request) -> str:
    """
    The visitor's network address.

    By default this is the address that connected
    to the backend. Behind a reverse proxy or load
    balancer that is the proxy itself, so set
    CORESTORE_TRUSTED_PROXIES to the number of
    proxies in front of the backend. The address is
    then read from X-Forwarded-For, counting from
    the right, which a visitor cannot forge.
    """

    proxies = setting("CORESTORE_TRUSTED_PROXIES", 0)

    if proxies:

        forwarded = [
            part.strip()
            for part in request.headers.get(
                "x-forwarded-for", ""
            ).split(",")
            if part.strip()
        ]

        if len(forwarded) >= proxies:
            return forwarded[-proxies]

    return request.client.host if request.client else "unknown"


def too_many_requests(wait: int, detail: str) -> HTTPException:

    return HTTPException(
        status_code=429,
        detail=detail,
        headers={"Retry-After": str(wait)}
    )


# =========================================
# ROUTE DEPENDENCIES
# =========================================

def limit_chat(
    request: Request,
    tenant: Tenant = Depends(get_tenant)
) -> None:

    wait = chat_limiter.hit(client_address(request))

    if wait:

        raise too_many_requests(
            wait,
            "Too many messages. Please wait a moment."
        )

    wait = business_chat_limiter.hit(tenant.business_id)

    if wait:

        raise too_many_requests(
            wait,
            "The assistant is busy. Please try again later."
        )


def limit_submissions(request: Request) -> None:

    wait = submission_limiter.hit(client_address(request))

    if wait:

        raise too_many_requests(
            wait,
            "Too many requests. Please try again later."
        )
