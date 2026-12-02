
import logging
import os
import secrets

from uuid import UUID

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Request
)

from fastapi.security import (
    HTTPBearer,
    HTTPAuthorizationCredentials
)

from business_schemas import (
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

security = HTTPBearer(auto_error=False)


# =========================================
# DEVELOPMENT ADMIN AUTHORIZATION
# =========================================

def require_admin(
    credentials: HTTPAuthorizationCredentials
    | None = Depends(security)
):

    expected_token = os.getenv(
        "CORESTORE_ADMIN_TOKEN"
    )

    if not expected_token:

        raise HTTPException(
            status_code=503,
            detail="Administrator access unavailable."
        )

    if (
        credentials is None
        or not secrets.compare_digest(
            credentials.credentials,
            expected_token
        )
    ):

        raise HTTPException(
            status_code=401,
            detail="Administrator access required.",
            headers={
                "WWW-Authenticate": "Bearer"
            }
        )


# =========================================
# BUSINESS CONTEXT
# =========================================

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
# PROTECTED LEAD MANAGEMENT
# =========================================

@router.get(
    "/admin/leads",
    response_model=list[LeadResponse],
    dependencies=[Depends(require_admin)]
)
def list_leads(
    business_id: str = Depends(get_business_id)
):

    return service.get_leads(business_id)


@router.patch(
    "/admin/leads/{lead_id}",
    response_model=LeadResponse,
    dependencies=[Depends(require_admin)]
)
def change_lead_status(
    lead_id: UUID,
    payload: LeadUpdate,
    business_id: str = Depends(get_business_id)
):

    record = service.update_lead(
        lead_id,
        payload,
        business_id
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
    response_model=list[TicketResponse],
    dependencies=[Depends(require_admin)]
)
def list_tickets(
    business_id: str = Depends(get_business_id)
):

    return service.get_tickets(business_id)


@router.patch(
    "/admin/tickets/{ticket_id}",
    response_model=TicketResponse,
    dependencies=[Depends(require_admin)]
)
def change_ticket_status(
    ticket_id: UUID,
    payload: TicketUpdate,
    business_id: str = Depends(get_business_id)
):

    record = service.update_ticket(
        ticket_id,
        payload,
        business_id
    )

    if record is None:

        raise HTTPException(
            status_code=404,
            detail="Support ticket not found."
        )

    return record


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
# PROTECTED KNOWLEDGE GAP MANAGEMENT
# =========================================

@router.get(
    "/admin/knowledge-gaps",
    response_model=list[KnowledgeGapResponse],
    dependencies=[Depends(require_admin)]
)
def list_knowledge_gaps(
    business_id: str = Depends(get_business_id)
):

    return service.get_knowledge_gaps(business_id)


@router.patch(
    "/admin/knowledge-gaps/{gap_id}",
    response_model=KnowledgeGapResponse,
    dependencies=[Depends(require_admin)]
)
def change_knowledge_gap_status(
    gap_id: UUID,
    payload: KnowledgeGapUpdate,
    business_id: str = Depends(get_business_id)
):

    record = service.update_knowledge_gap(
        gap_id,
        payload,
        business_id
    )

    if record is None:

        raise HTTPException(
            status_code=404,
            detail="Knowledge gap not found."
        )

    return record
