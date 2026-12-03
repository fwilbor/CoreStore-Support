
import re
import secrets

from datetime import datetime, timezone
from uuid import UUID

from database import get_database

# Functions that take a `db` argument are used by
# administrators: pass the user-scoped client from
# auth.AdminContext so row-level security applies.
# Public submissions use the service-role client.

from business_schemas import (
    BusinessProfileUpdate,
    KnowledgeDocumentCreate,
    KnowledgeDocumentUpdate,
    KnowledgeGapUpdate,
    LeadCreate,
    LeadUpdate,
    TicketCreate,
    TicketUpdate
)


# =========================================
# LEAD CREATION
# =========================================

def create_lead(
    payload: LeadCreate,
    business_id: str
) -> dict:

    data = payload.model_dump(mode="json")

    data["business_id"] = business_id

    result = (
        get_database()
        .table("leads")
        .insert(data)
        .execute()
    )

    if not result.data:

        raise RuntimeError(
            "Lead creation failed."
        )

    return result.data[0]


# =========================================
# LEAD RETRIEVAL
# =========================================

def get_leads(
    db,
    business_id: str
) -> list[dict]:

    result = (
        db
        .table("leads")
        .select("*")
        .eq("business_id", business_id)
        .order("created_at", desc=True)
        .limit(100)
        .execute()
    )

    return result.data


# =========================================
# LEAD STATUS UPDATE
# =========================================

def update_lead(
    db,
    lead_id: UUID,
    payload: LeadUpdate,
    business_id: str
) -> dict | None:

    result = (
        db
        .table("leads")
        .update(
            payload.model_dump(mode="json")
        )
        .eq("id", str(lead_id))
        .eq("business_id", business_id)
        .execute()
    )

    return (
        result.data[0]
        if result.data else None
    )


# =========================================
# SUPPORT TICKET CREATION
# =========================================

def create_ticket(
    payload: TicketCreate,
    business_id: str
) -> dict:

    data = payload.model_dump(mode="json")

    data["business_id"] = business_id

    result = (
        get_database()
        .table("support_tickets")
        .insert(data)
        .execute()
    )

    if not result.data:

        raise RuntimeError(
            "Support ticket creation failed."
        )

    return result.data[0]


# =========================================
# SUPPORT TICKET RETRIEVAL
# =========================================

def get_tickets(
    db,
    business_id: str
) -> list[dict]:

    result = (
        db
        .table("support_tickets")
        .select("*")
        .eq("business_id", business_id)
        .order("created_at", desc=True)
        .limit(100)
        .execute()
    )

    return result.data


# =========================================
# SUPPORT TICKET STATUS UPDATE
# =========================================

def update_ticket(
    db,
    ticket_id: UUID,
    payload: TicketUpdate,
    business_id: str
) -> dict | None:

    result = (
        db
        .table("support_tickets")
        .update(
            payload.model_dump(mode="json")
        )
        .eq("id", str(ticket_id))
        .eq("business_id", business_id)
        .execute()
    )

    return (
        result.data[0]
        if result.data else None
    )


# =========================================
# KNOWLEDGE GAPS (IMP-017)
# =========================================

EMAIL_PATTERN = re.compile(
    r"[\w.+-]+@[\w-]+(\.[\w-]+)+"
)

# Phone, card and account numbers: 7+ digits,
# optionally separated by spaces or punctuation.
NUMBER_PATTERN = re.compile(
    r"\+?\(?\d(?:[\s().-]*\d){6,}"
)


def redact_personal_details(text: str) -> str:
    """Remove email addresses and long numbers."""

    text = EMAIL_PATTERN.sub("[email]", text)

    return NUMBER_PATTERN.sub("[number]", text)


def record_knowledge_gap(
    question: str,
    category: str,
    business_id: str
) -> dict:

    result = (
        get_database()
        .table("knowledge_gaps")
        .insert({
            "business_id": business_id,
            "question": redact_personal_details(question)[:2000],
            "category": category[:40]
        })
        .execute()
    )

    if not result.data:

        raise RuntimeError(
            "Knowledge gap recording failed."
        )

    return result.data[0]


def get_knowledge_gaps(
    db,
    business_id: str
) -> list[dict]:

    result = (
        db
        .table("knowledge_gaps")
        .select("*")
        .eq("business_id", business_id)
        .order("created_at", desc=True)
        .limit(200)
        .execute()
    )

    return result.data


def update_knowledge_gap(
    db,
    gap_id: UUID,
    payload: KnowledgeGapUpdate,
    business_id: str
) -> dict | None:

    result = (
        db
        .table("knowledge_gaps")
        .update(
            payload.model_dump(mode="json")
        )
        .eq("id", str(gap_id))
        .eq("business_id", business_id)
        .execute()
    )

    return (
        result.data[0]
        if result.data else None
    )


# =========================================
# ADMINISTRATOR BUSINESS LIST
# =========================================

def get_businesses(
    db,
    business_ids: list[str]
) -> list[dict]:

    if not business_ids:
        return []

    result = (
        db
        .table("businesses")
        .select("id,name")
        .in_("id", business_ids)
        .execute()
    )

    return result.data


# =========================================
# ADMINISTRATOR BUSINESS SUMMARY
# =========================================

def get_business_summary(
    db,
    business_id: str
) -> dict | None:

    result = (
        db
        .table("businesses")
        .select("id,name,industry")
        .eq("id", business_id)
        .execute()
    )

    return result.data[0] if result.data else None


# =========================================
# KNOWLEDGE DOCUMENTS (v0.7)
# =========================================

KNOWLEDGE_DOCUMENT_COLUMNS = (
    "id,business_id,ref,title,category,keywords,"
    "content,status,version,created_at,updated_at"
)


def get_knowledge_documents(
    db,
    business_id: str
) -> list[dict]:

    result = (
        db
        .table("knowledge_documents")
        .select(KNOWLEDGE_DOCUMENT_COLUMNS)
        .eq("business_id", business_id)
        .order("updated_at", desc=True)
        .limit(500)
        .execute()
    )

    return result.data


def new_document_ref() -> str:
    """A short reference shown to customers as a source."""

    return f"KB-{secrets.token_hex(3).upper()}"


def create_knowledge_document(
    db,
    payload: KnowledgeDocumentCreate,
    business_id: str,
    user_id: str | None
) -> dict:

    data = payload.model_dump(mode="json")

    data["business_id"] = business_id

    data["ref"] = new_document_ref()

    data["updated_by"] = user_id

    result = (
        db
        .table("knowledge_documents")
        .insert(data)
        .execute()
    )

    return result.data[0]


def update_knowledge_document(
    db,
    document_id: UUID,
    payload: KnowledgeDocumentUpdate,
    business_id: str,
    user_id: str | None
) -> dict | None:

    # The database keeps the previous version and
    # increases the version number (migration 005).
    data = payload.model_dump(
        mode="json",
        exclude_unset=True
    )

    data["updated_by"] = user_id

    result = (
        db
        .table("knowledge_documents")
        .update(data)
        .eq("id", str(document_id))
        .eq("business_id", business_id)
        .execute()
    )

    return result.data[0] if result.data else None


# =========================================
# BUSINESS PROFILE (v0.7)
# =========================================

BUSINESS_PROFILE_COLUMNS = (
    "id,name,industry,description,products_and_services,"
    "business_hours,contact_email,website,pricing_policy,"
    "tone,escalation_policy"
)


def get_business_profile(
    db,
    business_id: str
) -> dict | None:

    result = (
        db
        .table("businesses")
        .select(BUSINESS_PROFILE_COLUMNS)
        .eq("id", business_id)
        .execute()
    )

    return result.data[0] if result.data else None


def update_business_profile(
    db,
    payload: BusinessProfileUpdate,
    business_id: str
) -> dict | None:

    data = payload.model_dump(
        mode="json",
        exclude_unset=True
    )

    data["updated_at"] = (
        datetime.now(timezone.utc).isoformat()
    )

    result = (
        db
        .table("businesses")
        .update(data)
        .eq("id", business_id)
        .execute()
    )

    return result.data[0] if result.data else None


# =========================================
# PRIVACY (IMP-014)
# =========================================

def get_retention_days(
    db,
    business_id: str
) -> int | None:

    result = (
        db
        .table("businesses")
        .select("retention_days")
        .eq("id", business_id)
        .execute()
    )

    return (
        result.data[0]["retention_days"]
        if result.data else None
    )


def update_retention_days(
    db,
    retention_days: int,
    business_id: str
) -> int | None:

    result = (
        db
        .table("businesses")
        .update({"retention_days": retention_days})
        .eq("id", business_id)
        .execute()
    )

    return (
        result.data[0]["retention_days"]
        if result.data else None
    )


def erase_customer_records(
    db,
    email: str,
    business_id: str
) -> dict:
    """
    Permanently delete one customer's leads and
    support tickets (with their chat transcripts).

    The database function matches the exact email,
    ignoring case, within this business only.
    """

    result = (
        db
        .rpc(
            "erase_customer_records",
            {
                "target_business": business_id,
                "target_email": email
            }
        )
        .execute()
    )

    return result.data
