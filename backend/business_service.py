
from uuid import UUID

from database import get_database

from business_schemas import (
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
