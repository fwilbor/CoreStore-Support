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

The counters live in this process's memory. That
suits a single backend process. Several processes
or servers would each count separately, so a
shared store is needed before scaling out.
"""

import math
import os
import time

from collections import deque

from fastapi import Depends, HTTPException, Request

from tenant_service import Tenant, get_tenant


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

    def __init__(self, limit: int, window: float):

        self.limit = limit

        self.window = window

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

        now = time.monotonic()

        events = self._recent(key, now)

        if len(events) < self.limit:
            return 0

        return max(1, math.ceil(events[0] + self.window - now))

    def record(self, key: str) -> None:

        now = time.monotonic()

        self._recent(key, now).append(now)

    def hit(self, key: str) -> int:
        """Count one event. Returns 0, or seconds to wait if refused."""

        wait = self.retry_after(key)

        if wait == 0:
            self.record(key)

        return wait

    def reset(self) -> None:

        self.events.clear()


chat_limiter = RateLimiter(
    setting("CORESTORE_CHAT_LIMIT_PER_MINUTE", 20),
    60
)

business_chat_limiter = RateLimiter(
    setting("CORESTORE_BUSINESS_CHAT_LIMIT_PER_DAY", 3000),
    24 * 60 * 60
)

submission_limiter = RateLimiter(
    setting("CORESTORE_FORM_LIMIT_PER_10_MINUTES", 5),
    10 * 60
)

failed_sign_in_limiter = RateLimiter(
    setting("CORESTORE_FAILED_SIGN_IN_LIMIT_PER_5_MINUTES", 10),
    5 * 60
)


# Limits for /api/v1 routes with a visitor session

session_chat_limiter = RateLimiter(
    setting("CORESTORE_SESSION_CHAT_LIMIT_PER_MINUTE", 10),
    60
)

visitor_business_chat_limiter = RateLimiter(
    setting("CORESTORE_VISITOR_CHAT_LIMIT_PER_MINUTE", 30),
    60
)

session_submission_limiter = RateLimiter(
    setting("CORESTORE_SESSION_FORM_LIMIT_PER_HOUR", 5),
    60 * 60
)

session_start_limiter = RateLimiter(
    setting("CORESTORE_SESSION_START_LIMIT_PER_10_MINUTES", 60),
    10 * 60
)


def reset_all() -> None:

    for limiter in (
        chat_limiter,
        business_chat_limiter,
        submission_limiter,
        failed_sign_in_limiter,
        session_chat_limiter,
        visitor_business_chat_limiter,
        session_submission_limiter,
        session_start_limiter,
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
