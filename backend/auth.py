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

from fastapi import Depends, Header, HTTPException
from fastapi.security import (
    HTTPAuthorizationCredentials,
    HTTPBearer,
)
from postgrest import SyncPostgrestClient

from database import get_database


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

def development_token_context(
    token: str,
    requested_business: str | None,
) -> AdminContext | None:
    """
    Context for the shared development token, or
    None if the token is not the development token
    (or no development token is configured).
    """

    expected = os.getenv("CORESTORE_ADMIN_TOKEN")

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

    if requested_business is not None and (
        requested_business.lower() != business_id
    ):

        raise HTTPException(
            status_code=403,
            detail="You do not have access to this business.",
        )

    return AdminContext(
        user_id=None,
        business_id=business_id,
        role="owner",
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
# ADMINISTRATOR CONTEXT DEPENDENCY
# =========================================

def get_admin_context(
    credentials: HTTPAuthorizationCredentials | None = Depends(security),
    requested_business: str | None = Header(
        default=None,
        alias="X-CoreStore-Business",
    ),
) -> Iterator[AdminContext]:

    if credentials is None or not credentials.credentials:
        raise unauthorized()

    token = credentials.credentials

    # Checked first, so the development token is
    # never sent to Supabase Auth.
    development = development_token_context(
        token,
        requested_business,
    )

    if development is not None:
        yield development
        return

    user_id = verify_access_token(token)

    if user_id is None:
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

        membership = select_membership(
            memberships,
            requested_business,
        )

        yield AdminContext(
            user_id=user_id,
            business_id=membership["business_id"],
            role=membership["role"],
            db=db,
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
