"""
CoreStore Support: tenant (business) loading.

Each business's profile and published knowledge
live in the database (migration 005). This module
loads them for the customer-facing assistant and
keeps a short-lived cache, so a chat message does
not need a database round trip every time.

Which business a public request is for:

1. the X-CoreStore-Business header, if sent
   (a website embedding the assistant);
2. otherwise CORESTORE_BUSINESS_ID, the default
   business for this deployment.

Reliability:

* If the database cannot be reached, the last
  loaded copy of a business keeps being served.
* For the default business only, the bundled
  business_config.json and knowledge_base.json
  are used when the database has never answered
  (for example before migration 005 is run).
"""

import json
import logging
import os
import time

from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from uuid import UUID

from fastapi import Header, HTTPException

from database import get_database
from knowledge_service import load_knowledge_base


logger = logging.getLogger("corestore.tenants")

BASE_DIR = Path(__file__).resolve().parent

# How long a loaded business is reused before the
# database is asked again. Edits made through this
# server apply immediately (see invalidate()).
CACHE_SECONDS = 30

MAX_CACHED_TENANTS = 500

# The assistant ranks documents in memory, so the
# number per business is bounded.
MAX_PUBLISHED_DOCUMENTS = 200

PROFILE_COLUMNS = (
    "id,name,industry,description,products_and_services,"
    "business_hours,contact_email,website,pricing_policy,"
    "tone,escalation_policy"
)

DOCUMENT_COLUMNS = "ref,category,title,keywords,content"


@dataclass(frozen=True)
class Tenant:
    """A business as the assistant sees it."""

    business_id: str

    # Same shape as business_config.json
    business: dict

    # Same shape as knowledge_base.json
    knowledge_base: dict


class TenantNotFound(Exception):
    """No business has this identifier."""


class TenantUnavailable(Exception):
    """The business could not be loaded right now."""


# =========================================
# DEFAULT BUSINESS
# =========================================

def default_business_id() -> str | None:
    """The business served when a request names none."""

    try:

        return str(UUID(os.getenv("CORESTORE_BUSINESS_ID", "")))

    except ValueError:

        return None


@lru_cache(maxsize=1)
def bundled_configuration() -> tuple[dict, dict]:
    """The JSON files shipped with the backend."""

    with (BASE_DIR / "business_config.json").open(
        "r",
        encoding="utf-8"
    ) as file:

        business = json.load(file)

    return business, load_knowledge_base()


def bundled_tenant(business_id: str) -> Tenant:

    business, knowledge_base = bundled_configuration()

    return Tenant(
        business_id=business_id,
        business=business,
        knowledge_base=knowledge_base
    )


# =========================================
# DATABASE LOADING
# =========================================

def fetch_tenant(business_id: str) -> Tenant:
    """Load a business and its published knowledge."""

    database = get_database()

    profile = (
        database
        .table("businesses")
        .select(PROFILE_COLUMNS)
        .eq("id", business_id)
        .execute()
        .data
    )

    if not profile:
        raise TenantNotFound(business_id)

    row = profile[0]

    documents = (
        database
        .table("knowledge_documents")
        .select(DOCUMENT_COLUMNS)
        .eq("business_id", business_id)
        .eq("status", "published")
        .order("ref")
        .limit(MAX_PUBLISHED_DOCUMENTS)
        .execute()
        .data
    )

    business = {
        "business_name": row["name"],
        "industry": row["industry"],
        "description": row["description"],
        "products_and_services": row["products_and_services"],
        "business_hours": row["business_hours"],
        "contact_email": row["contact_email"],
        "website": row["website"],
        "pricing_policy": row["pricing_policy"],
        "tone": row["tone"],
        "escalation_policy": row["escalation_policy"],
    }

    knowledge_base = {
        "business_name": row["name"],
        "documents": [
            {
                "id": document["ref"],
                "category": document["category"],
                "title": document["title"],
                "keywords": document["keywords"],
                "content": document["content"],
            }
            for document in documents
        ],
    }

    return Tenant(
        business_id=business_id,
        business=business,
        knowledge_base=knowledge_base
    )


# =========================================
# CACHE
# =========================================

# business_id -> (expires_at, Tenant or None)
# None records that the business does not exist.
_cache: dict[str, tuple[float, Tenant | None]] = {}


def clear_cache() -> None:

    _cache.clear()


def invalidate(business_id: str) -> None:
    """Forget a business after its profile or knowledge changed."""

    _cache.pop(str(business_id), None)


def _remember(business_id: str, tenant: Tenant | None) -> None:

    if len(_cache) >= MAX_CACHED_TENANTS:
        _cache.clear()

    _cache[business_id] = (
        time.monotonic() + CACHE_SECONDS,
        tenant
    )


# =========================================
# LOAD A TENANT
# =========================================

def load_tenant(business_id: str) -> Tenant:
    """
    Return the business, from the cache when fresh.

    Raises TenantNotFound or TenantUnavailable.
    """

    cached = _cache.get(business_id)

    if cached and cached[0] > time.monotonic():

        if cached[1] is None:
            raise TenantNotFound(business_id)

        return cached[1]

    try:

        tenant = fetch_tenant(business_id)

    except TenantNotFound:

        _remember(business_id, None)

        raise

    except Exception as error:

        logger.warning(
            "Business could not be loaded from the database: %s",
            type(error).__name__
        )

        # Keep serving the last good copy.
        if cached and cached[1] is not None:

            _remember(business_id, cached[1])

            return cached[1]

        # The default business can fall back to
        # the configuration shipped with the backend.
        if business_id == default_business_id():

            tenant = bundled_tenant(business_id)

            _remember(business_id, tenant)

            return tenant

        raise TenantUnavailable(business_id) from error

    _remember(business_id, tenant)

    return tenant


# =========================================
# PUBLIC REQUEST DEPENDENCIES
# =========================================

def get_tenant(
    requested_business: str | None = Header(
        default=None,
        alias="X-CoreStore-Business",
    ),
) -> Tenant:
    """The business a public (customer) request is for."""

    if requested_business is None:

        business_id = default_business_id()

        if business_id is None:

            raise HTTPException(
                status_code=503,
                detail="Business configuration unavailable."
            )

    else:

        try:

            business_id = str(UUID(requested_business))

        except ValueError:

            raise HTTPException(
                status_code=400,
                detail="Invalid business identifier."
            )

    try:

        return load_tenant(business_id)

    except TenantNotFound:

        raise HTTPException(
            status_code=404,
            detail="Business not found."
        )

    except TenantUnavailable:

        raise HTTPException(
            status_code=503,
            detail="Business configuration unavailable."
        )
