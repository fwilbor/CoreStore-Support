
import re

from uuid import UUID

from database import get_database

from business_schemas import (
    KnowledgeGapUpdate,
    LeadCreate,
    LeadUpdate,
    TicketCreate,
    TicketUpdate
)


# =========================================
# BUSINESS PROFILE VERIFICATION
# =========================================

def verify_business(
    business_id: str,
    expected_name: str
) -> None:

    result = (
        get_database()
        .table("businesses")
        .select("id,name")
        .eq("id", business_id)
        .execute()
    )

    if (
        not result.data
        or result.data[0]["name"] != expected_name
    ):

        raise RuntimeError(
            "Database business profile mismatch."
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
    business_id: str
) -> list[dict]:

    result = (
        get_database()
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
    lead_id: UUID,
    payload: LeadUpdate,
    business_id: str
) -> dict | None:

    result = (
        get_database()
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
    business_id: str
) -> list[dict]:

    result = (
        get_database()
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
    ticket_id: UUID,
    payload: TicketUpdate,
    business_id: str
) -> dict | None:

    result = (
        get_database()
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
    business_id: str
) -> list[dict]:

    result = (
        get_database()
        .table("knowledge_gaps")
        .select("*")
        .eq("business_id", business_id)
        .order("created_at", desc=True)
        .limit(200)
        .execute()
    )

    return result.data


def update_knowledge_gap(
    gap_id: UUID,
    payload: KnowledgeGapUpdate,
    business_id: str
) -> dict | None:

    result = (
        get_database()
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
