
import logging
import os

from uuid import UUID

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Request
)

from auth import AdminContext, get_admin_context

from business_schemas import (
    AdminProfileResponse,
    KnowledgeGapResponse,
    KnowledgeGapUpdate,
    LeadCreate,
    LeadResponse,
    LeadUpdate,
    TicketCreate,
    TicketResponse,
    TicketUpdate,
    CreationReceipt
)

import business_service as service


router = APIRouter(prefix="/api")

logger = logging.getLogger("corestore.knowledge_gaps")


# =========================================
# PUBLIC BUSINESS CONTEXT
# =========================================
# The customer-facing assistant serves one
# business per deployment (CORESTORE_BUSINESS_ID).
# Administrator routes do NOT use this: their
# business comes from the signed-in user's
# membership (see auth.py).

def get_business_id(
    request: Request
) -> str:

    business_id = os.getenv(
        "CORESTORE_BUSINESS_ID"
    )

    try:

        business_id = str(UUID(business_id))

        service.verify_business(
            business_id=business_id,
            expected_name=(
                request.app.state.business[
                    "business_name"
                ]
            )
        )

        return business_id

    except Exception:

        raise HTTPException(
            status_code=503,
            detail="Business configuration unavailable."
        )


# =========================================
# PUBLIC LEAD SUBMISSION
# =========================================

@router.post(
    "/leads",
    response_model=CreationReceipt,
    status_code=201
)
def submit_lead(
    payload: LeadCreate,
    business_id: str = Depends(get_business_id)
):

    try:

        record = service.create_lead(
            payload,
            business_id
        )

        return CreationReceipt(
            id=record["id"],
            status=record["status"]
        )

    except Exception:

        raise HTTPException(
            status_code=503,
            detail="Unable to submit lead."
        )


# =========================================
# PUBLIC SUPPORT REQUEST
# =========================================

@router.post(
    "/tickets",
    response_model=CreationReceipt,
    status_code=201
)
def submit_ticket(
    payload: TicketCreate,
    business_id: str = Depends(get_business_id)
):

    try:

        record = service.create_ticket(
            payload,
            business_id
        )

        return CreationReceipt(
            id=record["id"],
            status=record["status"]
        )

    except Exception:

        raise HTTPException(
            status_code=503,
            detail="Unable to submit support request."
        )


# =========================================
# KNOWLEDGE GAP RECORDING (IMP-017)
# =========================================

def log_knowledge_gap(
    question: str,
    category: str,
    business_name: str
) -> None:
    """
    Record an unanswered question.

    Runs as a background task after the customer
    has their answer. It must never raise, so a
    database problem cannot affect the chat.
    """

    try:

        business_id = str(UUID(
            os.getenv("CORESTORE_BUSINESS_ID", "")
        ))

        service.verify_business(
            business_id=business_id,
            expected_name=business_name
        )

        service.record_knowledge_gap(
            question,
            category,
            business_id
        )

    except Exception as error:

        logger.warning(
            "Knowledge gap not recorded: %s",
            type(error).__name__
        )


# =========================================
# SIGNED-IN ADMINISTRATOR (IMP-012)
# =========================================

@router.get(
    "/admin/me",
    response_model=AdminProfileResponse
)
def get_admin_profile(
    context: AdminContext = Depends(get_admin_context)
):

    business = service.get_business_summary(
        context.db,
        context.business_id
    )

    if business is None:

        raise HTTPException(
            status_code=403,
            detail="You do not have access to this business."
        )

    return AdminProfileResponse(
        user_id=context.user_id,
        auth_method=context.auth_method,
        role=context.role,
        business_id=business["id"],
        business_name=business["name"]
    )


# =========================================
# PROTECTED LEAD MANAGEMENT
# =========================================

@router.get(
    "/admin/leads",
    response_model=list[LeadResponse]
)
def list_leads(
    context: AdminContext = Depends(get_admin_context)
):

    return service.get_leads(
        context.db,
        context.business_id
    )


@router.patch(
    "/admin/leads/{lead_id}",
    response_model=LeadResponse
)
def change_lead_status(
    lead_id: UUID,
    payload: LeadUpdate,
    context: AdminContext = Depends(get_admin_context)
):

    record = service.update_lead(
        context.db,
        lead_id,
        payload,
        context.business_id
    )

    if record is None:

        raise HTTPException(
            status_code=404,
            detail="Lead not found."
        )

    return record


# =========================================
# PROTECTED SUPPORT TICKET MANAGEMENT
# =========================================

@router.get(
    "/admin/tickets",
    response_model=list[TicketResponse]
)
def list_tickets(
    context: AdminContext = Depends(get_admin_context)
):

    return service.get_tickets(
        context.db,
        context.business_id
    )


@router.patch(
    "/admin/tickets/{ticket_id}",
    response_model=TicketResponse
)
def change_ticket_status(
    ticket_id: UUID,
    payload: TicketUpdate,
    context: AdminContext = Depends(get_admin_context)
):

    record = service.update_ticket(
        context.db,
        ticket_id,
        payload,
        context.business_id
    )

    if record is None:

        raise HTTPException(
            status_code=404,
            detail="Support ticket not found."
        )

    return record


# =========================================
# PROTECTED KNOWLEDGE GAP MANAGEMENT
# =========================================

@router.get(
    "/admin/knowledge-gaps",
    response_model=list[KnowledgeGapResponse]
)
def list_knowledge_gaps(
    context: AdminContext = Depends(get_admin_context)
):

    return service.get_knowledge_gaps(
        context.db,
        context.business_id
    )


@router.patch(
    "/admin/knowledge-gaps/{gap_id}",
    response_model=KnowledgeGapResponse
)
def change_knowledge_gap_status(
    gap_id: UUID,
    payload: KnowledgeGapUpdate,
    context: AdminContext = Depends(get_admin_context)
):

    record = service.update_knowledge_gap(
        context.db,
        gap_id,
        payload,
        context.business_id
    )

    if record is None:

        raise HTTPException(
            status_code=404,
            detail="Knowledge gap not found."
        )

    return record
