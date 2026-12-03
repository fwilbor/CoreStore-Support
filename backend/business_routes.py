
import logging

from uuid import UUID

from fastapi import (
    APIRouter,
    Depends,
    HTTPException
)

from auth import (
    AdminContext,
    AdminSession,
    get_admin_context,
    get_admin_session
)

from business_schemas import (
    CustomerErasureRequest,
    CustomerErasureResponse,
    PrivacySettingsResponse,
    PrivacySettingsUpdate,
    AdminBusinessResponse,
    AdminProfileResponse,
    BusinessProfileResponse,
    BusinessProfileUpdate,
    KnowledgeDocumentCreate,
    KnowledgeDocumentResponse,
    KnowledgeDocumentUpdate,
    MAX_KNOWLEDGE_DOCUMENTS,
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

import tenant_service

from rate_limit import limit_submissions
from tenant_service import Tenant, get_tenant


router = APIRouter(prefix="/api")

logger = logging.getLogger("corestore.knowledge_gaps")


# =========================================
# PUBLIC BUSINESS CONTEXT
# =========================================
# Customer requests are for the business named in
# the X-CoreStore-Business header, or the default
# business (CORESTORE_BUSINESS_ID). The business
# must exist (see tenant_service.get_tenant).
#
# Administrator routes do NOT use this: their
# business comes from the signed-in user's
# membership (see auth.py).

def get_business_id(
    tenant: Tenant = Depends(get_tenant)
) -> str:

    return tenant.business_id


# =========================================
# PUBLIC LEAD SUBMISSION
# =========================================

@router.post(
    "/leads",
    response_model=CreationReceipt,
    status_code=201,
    dependencies=[Depends(limit_submissions)]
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
    status_code=201,
    dependencies=[Depends(limit_submissions)]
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
    business_id: str
) -> None:
    """
    Record an unanswered question.

    Runs as a background task after the customer
    has their answer. It must never raise, so a
    database problem cannot affect the chat.
    """

    try:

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
# BUSINESSES THE USER CAN MANAGE
# =========================================
# Does not need X-CoreStore-Business, so the
# dashboard can offer a choice of business.

@router.get(
    "/admin/businesses",
    response_model=list[AdminBusinessResponse]
)
def list_admin_businesses(
    session: AdminSession = Depends(get_admin_session)
):

    roles = {
        membership["business_id"]: membership["role"]
        for membership in session.memberships
    }

    try:

        businesses = service.get_businesses(
            session.db,
            list(roles)
        )

    except Exception as error:

        logger.warning(
            "Business list failed: %s",
            type(error).__name__
        )

        raise HTTPException(
            status_code=503,
            detail="Administrator access unavailable."
        )

    return sorted(
        (
            AdminBusinessResponse(
                business_id=business["id"],
                business_name=business["name"],
                role=roles[business["id"]]
            )
            for business in businesses
            if business["id"] in roles
        ),
        key=lambda business: business.business_name.lower()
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


# =========================================
# ROLE-BASED PERMISSIONS (v0.7)
# =========================================
# Owners and administrators manage the business
# profile and knowledge. Agents can read them.
# The database enforces the same rule (migration
# 005); this check gives a clear error first.

EDITOR_ROLES = ("owner", "admin")


def require_editor(context: AdminContext) -> None:

    if context.role not in EDITOR_ROLES:

        raise HTTPException(
            status_code=403,
            detail=(
                "Only owners and administrators "
                "can make this change."
            )
        )


# =========================================
# KNOWLEDGE BASE MANAGEMENT (v0.7)
# =========================================

@router.get(
    "/admin/knowledge",
    response_model=list[KnowledgeDocumentResponse]
)
def list_knowledge_documents(
    context: AdminContext = Depends(get_admin_context)
):

    return service.get_knowledge_documents(
        context.db,
        context.business_id
    )


@router.post(
    "/admin/knowledge",
    response_model=KnowledgeDocumentResponse,
    status_code=201
)
def add_knowledge_document(
    payload: KnowledgeDocumentCreate,
    context: AdminContext = Depends(get_admin_context)
):

    require_editor(context)

    existing = service.get_knowledge_documents(
        context.db,
        context.business_id
    )

    if len(existing) >= MAX_KNOWLEDGE_DOCUMENTS:

        raise HTTPException(
            status_code=409,
            detail=(
                "Knowledge base is full "
                f"({MAX_KNOWLEDGE_DOCUMENTS} documents)."
            )
        )

    record = service.create_knowledge_document(
        context.db,
        payload,
        context.business_id,
        context.user_id
    )

    # Customers see the change straight away.
    tenant_service.invalidate(context.business_id)

    return record


@router.patch(
    "/admin/knowledge/{document_id}",
    response_model=KnowledgeDocumentResponse
)
def change_knowledge_document(
    document_id: UUID,
    payload: KnowledgeDocumentUpdate,
    context: AdminContext = Depends(get_admin_context)
):

    require_editor(context)

    record = service.update_knowledge_document(
        context.db,
        document_id,
        payload,
        context.business_id,
        context.user_id
    )

    if record is None:

        raise HTTPException(
            status_code=404,
            detail="Knowledge document not found."
        )

    tenant_service.invalidate(context.business_id)

    return record


# =========================================
# BUSINESS PROFILE MANAGEMENT (v0.7)
# =========================================

@router.get(
    "/admin/business",
    response_model=BusinessProfileResponse
)
def get_business_profile(
    context: AdminContext = Depends(get_admin_context)
):

    record = service.get_business_profile(
        context.db,
        context.business_id
    )

    if record is None:

        raise HTTPException(
            status_code=404,
            detail="Business not found."
        )

    return record


@router.patch(
    "/admin/business",
    response_model=BusinessProfileResponse
)
def change_business_profile(
    payload: BusinessProfileUpdate,
    context: AdminContext = Depends(get_admin_context)
):

    require_editor(context)

    record = service.update_business_profile(
        context.db,
        payload,
        context.business_id
    )

    if record is None:

        raise HTTPException(
            status_code=404,
            detail="Business not found."
        )

    tenant_service.invalidate(context.business_id)

    return record


# =========================================
# PRIVACY: RETENTION AND ERASURE (IMP-014)
# =========================================

privacy_logger = logging.getLogger("corestore.privacy")


@router.get(
    "/admin/privacy",
    response_model=PrivacySettingsResponse
)
def get_privacy_settings(
    context: AdminContext = Depends(get_admin_context)
):

    retention_days = service.get_retention_days(
        context.db,
        context.business_id
    )

    if retention_days is None:

        raise HTTPException(
            status_code=404,
            detail="Business not found."
        )

    return PrivacySettingsResponse(
        retention_days=retention_days
    )


@router.patch(
    "/admin/privacy",
    response_model=PrivacySettingsResponse
)
def change_privacy_settings(
    payload: PrivacySettingsUpdate,
    context: AdminContext = Depends(get_admin_context)
):

    require_editor(context)

    retention_days = service.update_retention_days(
        context.db,
        payload.retention_days,
        context.business_id
    )

    if retention_days is None:

        raise HTTPException(
            status_code=404,
            detail="Business not found."
        )

    return PrivacySettingsResponse(
        retention_days=retention_days
    )


@router.post(
    "/admin/customers/erase",
    response_model=CustomerErasureResponse
)
def erase_customer(
    payload: CustomerErasureRequest,
    context: AdminContext = Depends(get_admin_context)
):
    """Permanently delete one customer's records."""

    require_editor(context)

    deleted = service.erase_customer_records(
        context.db,
        payload.email,
        context.business_id
    )

    # A record that the erasure happened, without
    # keeping the customer's email address.
    privacy_logger.info(
        "Customer records erased: business=%s user=%s "
        "leads=%s support_tickets=%s",
        context.business_id,
        context.user_id or context.auth_method,
        deleted["leads"],
        deleted["support_tickets"]
    )

    return deleted
