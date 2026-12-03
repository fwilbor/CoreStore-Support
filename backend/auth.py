"""
CoreStore Support: administrator authentication
and tenant context (IMP-012, IMP-013).

Every administrator request:

1. Must carry a Supabase Auth access token,
   or the optional development token (below).
2. The token is verified with Supabase Auth.
3. The user's business membership is looked up.
   The business is never chosen by the browser
   unless the user belongs to several businesses,
   and even then only among their memberships.
4. Database queries run as the signed-in user,
   so row-level security in Postgres enforces
   isolation even if application code is wrong.

Development token (CORESTORE_ADMIN_TOKEN):
an optional shared token kept for local
development. It acts as the owner of
CORESTORE_BUSINESS_ID using the secret key, so
row-level security does NOT apply. Leave it
unset in any public deployment.
"""

import logging
import os
import secrets

from collections.abc import Iterator
from dataclasses import dataclass
from typing import Literal
from uuid import UUID

from fastapi import Depends, Header, HTTPException, Request
from fastapi.security import (
    HTTPAuthorizationCredentials,
    HTTPBearer,
)
from postgrest import SyncPostgrestClient

from database import get_database
from rate_limit import (
    client_address,
    failed_sign_in_limiter,
    too_many_requests,
)


logger = logging.getLogger("corestore.auth")

security = HTTPBearer(auto_error=False)

Role = Literal["owner", "admin", "agent"]

AuthMethod = Literal["account", "development_token"]


@dataclass(frozen=True)
class AdminContext:
    """Who is signed in and which business they act for."""

    user_id: str | None
    business_id: str
    role: Role
    db: SyncPostgrestClient
    auth_method: AuthMethod = "account"


@dataclass(frozen=True)
class AdminSession:
    """A verified sign-in, before a business is chosen."""

    user_id: str | None
    memberships: list[dict]
    db: SyncPostgrestClient
    auth_method: AuthMethod = "account"


def unauthorized(detail: str = "Sign in required.") -> HTTPException:

    return HTTPException(
        status_code=401,
        detail=detail,
        headers={"WWW-Authenticate": "Bearer"},
    )


# =========================================
# TOKEN VERIFICATION
# =========================================

def verify_access_token(token: str) -> str | None:
    """Return the user ID for a valid token, else None."""

    try:

        response = get_database().auth.get_user(token)

    except Exception as error:

        logger.info("Token rejected: %s", type(error).__name__)

        return None

    user = getattr(response, "user", None)

    return str(user.id) if user and user.id else None


# =========================================
# DEVELOPMENT TOKEN (CORESTORE_ADMIN_TOKEN)
# =========================================

def production_mode() -> bool:

    return os.getenv("CORESTORE_ENV", "").strip().lower() == "production"


def development_token_blocked() -> bool:
    """A development token is configured but must not be used."""

    return production_mode() and bool(
        os.getenv("CORESTORE_ADMIN_TOKEN")
    )


def development_token_session(token: str) -> AdminSession | None:
    """
    Session for the shared development token, or
    None if the token is not the development token
    (or no development token is configured).
    """

    expected = os.getenv("CORESTORE_ADMIN_TOKEN")

    # The token bypasses row-level security, so it
    # is never accepted in production.
    if production_mode():
        return None

    if not expected or not secrets.compare_digest(
        token.encode(),
        expected.encode(),
    ):
        return None

    try:

        business_id = str(UUID(
            os.getenv("CORESTORE_BUSINESS_ID", "")
        ))

        db = get_database()

    except (ValueError, RuntimeError):

        raise HTTPException(
            status_code=503,
            detail="Administrator access unavailable.",
        )

    # The token is owner of the configured business only.
    return AdminSession(
        user_id=None,
        memberships=[{"business_id": business_id, "role": "owner"}],
        db=db,
        auth_method="development_token",
    )


# =========================================
# USER-SCOPED DATABASE CLIENT
# =========================================

def user_database(token: str) -> SyncPostgrestClient:
    """
    A PostgREST client that acts as the signed-in
    user (role "authenticated"), so row-level
    security policies apply to every query.
    """

    url = os.getenv("SUPABASE_URL")

    key = os.getenv("SUPABASE_PUBLISHABLE_KEY")

    if not url or not key:

        raise RuntimeError(
            "Supabase user access is not configured."
        )

    return SyncPostgrestClient(
        f"{url.rstrip('/')}/rest/v1",
        headers={
            "apikey": key,
            "Authorization": f"Bearer {token}",
        },
    )


# =========================================
# ADMINISTRATOR SESSION DEPENDENCY
# =========================================

def get_admin_session(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(security),
) -> Iterator[AdminSession]:
    """Verify the sign-in and load the user's memberships."""

    if credentials is None or not credentials.credentials:
        raise unauthorized()

    token = credentials.credentials

    # IMP-014: slow down guessing of tokens. Only
    # failed attempts count, so signed-in users are
    # never limited.
    visitor = client_address(request)

    wait = failed_sign_in_limiter.retry_after(visitor)

    if wait:

        raise too_many_requests(
            wait,
            "Too many failed sign-in attempts. Try again later."
        )

    # Checked first, so the development token is
    # never sent to Supabase Auth.
    development = development_token_session(token)

    if development is not None:
        yield development
        return

    user_id = verify_access_token(token)

    if user_id is None:

        failed_sign_in_limiter.record(visitor)

        raise unauthorized("Your session is invalid or has expired.")

    try:

        db = user_database(token)

    except RuntimeError:

        raise HTTPException(
            status_code=503,
            detail="Administrator access unavailable.",
        )

    with db:

        try:

            memberships = (
                db.from_("business_members")
                .select("business_id,role")
                .eq("user_id", user_id)
                .execute()
                .data
            )

        except Exception as error:

            logger.warning(
                "Membership lookup failed: %s",
                type(error).__name__,
            )

            raise HTTPException(
                status_code=503,
                detail="Administrator access unavailable.",
            )

        yield AdminSession(
            user_id=user_id,
            memberships=memberships,
            db=db,
        )


# =========================================
# ADMINISTRATOR CONTEXT DEPENDENCY
# =========================================

def get_admin_context(
    session: AdminSession = Depends(get_admin_session),
    requested_business: str | None = Header(
        default=None,
        alias="X-CoreStore-Business",
    ),
) -> AdminContext:
    """Choose the business this request acts for."""

    membership = select_membership(
        session.memberships,
        requested_business,
    )

    return AdminContext(
        user_id=session.user_id,
        business_id=membership["business_id"],
        role=membership["role"],
        db=session.db,
        auth_method=session.auth_method,
    )


def select_membership(
    memberships: list[dict],
    requested_business: str | None,
) -> dict:
    """Choose which business this request acts for."""

    if not memberships:

        raise HTTPException(
            status_code=403,
            detail="Your account is not linked to a business.",
        )

    if requested_business is None:

        if len(memberships) > 1:

            raise HTTPException(
                status_code=400,
                detail="Select a business with the X-CoreStore-Business header.",
            )

        return memberships[0]

    try:

        requested_business = str(UUID(requested_business))

    except ValueError:

        raise HTTPException(
            status_code=400,
            detail="Invalid business identifier.",
        )

    for membership in memberships:

        if membership["business_id"] == requested_business:
            return membership

    # Same response as having no access, so business
    # IDs cannot be probed.
    raise HTTPException(
        status_code=403,
        detail="You do not have access to this business.",
    )
