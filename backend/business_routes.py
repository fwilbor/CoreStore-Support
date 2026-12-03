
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
    LeadQualificationOverride,
    LeadQualificationResponse,
    LeadResponse,
    LeadUpdate,
    TicketCreate,
    TicketResponse,
    TicketUpdate,
    CreationReceipt,
    AlertSettingsResponse,
    AlertSettingsUpdate,
    BusinessSettingsResponse,
    BusinessSettingsUpdate,
    NotificationResponse,
    TaskResponse,
    TaskUpdate
)

import business_service as service

import notification_service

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


@router.patch(
    "/admin/leads/{lead_id}/qualification",
    response_model=LeadQualificationResponse
)
def override_lead_priority(
    lead_id: UUID,
    payload: LeadQualificationOverride,
    context: AdminContext = Depends(get_admin_context)
):
    """
    Any member may set their own priority for a lead,
    with a reason. The calculated one is kept.
    """

    try:

        record = service.override_lead_priority(
            context.db,
            lead_id,
            payload,
            context.business_id,
            context.user_id
        )

    except Exception:

        raise HTTPException(
            status_code=503,
            detail="Unable to update the lead's priority."
        )

    if record is None:

        raise HTTPException(
            status_code=404,
            detail="Lead qualification not found."
        )

    logger.info(
        "Lead priority override: business=%s lead=%s by=%s priority=%s",
        context.business_id,
        lead_id,
        context.user_id or context.auth_method,
        payload.priority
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
# FOLLOW-UP TASKS (v0.7 step 3)
# =========================================
# A task is created by the database with each lead
# and ticket (migration 009). Any member may change
# its status.

@router.get(
    "/admin/tasks",
    response_model=list[TaskResponse]
)
def list_tasks(
    open_only: bool = False,
    context: AdminContext = Depends(get_admin_context)
):

    try:

        return service.get_tasks(
            context.db,
            context.business_id,
            open_only
        )

    except Exception:

        raise HTTPException(
            status_code=503,
            detail="Unable to load follow-ups."
        )


@router.patch(
    "/admin/tasks/{task_id}",
    response_model=TaskResponse
)
def change_task_status(
    task_id: UUID,
    payload: TaskUpdate,
    context: AdminContext = Depends(get_admin_context)
):

    try:

        record = service.update_task(
            context.db,
            task_id,
            payload.status,
            context.business_id
        )

    except Exception:

        raise HTTPException(
            status_code=503,
            detail="Unable to update the follow-up."
        )

    if record is None:

        raise HTTPException(
            status_code=404,
            detail="Follow-up not found."
        )

    return record


# =========================================
# OWNER ALERTS (v0.7 step 3)
# =========================================
# Members see what happened to each alert. Owners
# and administrators choose who receives alerts and
# may send a failed one again.

alerts_logger = logging.getLogger("corestore.alerts")


@router.get(
    "/admin/notifications",
    response_model=list[NotificationResponse]
)
def list_notifications(
    context: AdminContext = Depends(get_admin_context)
):

    try:

        return service.get_notifications(
            context.db,
            context.business_id
        )

    except Exception:

        raise HTTPException(
            status_code=503,
            detail="Unable to load alerts."
        )


@router.post(
    "/admin/notifications/{notification_id}/retry",
    response_model=NotificationResponse,
    status_code=202
)
def retry_notification(
    notification_id: UUID,
    context: AdminContext = Depends(get_admin_context)
):
    """Queue a failed, bounced or unknown alert again."""

    require_editor(context)

    try:

        notification = service.get_notification(
            context.db,
            notification_id,
            context.business_id
        )

        if notification is None:

            raise HTTPException(
                status_code=404,
                detail="Alert not found."
            )

        queued = service.retry_notification(
            context.db,
            notification,
            context.business_id,
            with_account=context.auth_method == "account"
        )

        if not queued:

            raise HTTPException(
                status_code=409,
                detail=(
                    "Only an alert that failed, bounced or has an "
                    "unknown result can be sent again."
                )
            )

        record = service.get_notification(
            context.db,
            notification_id,
            context.business_id
        )

    except HTTPException:

        raise

    except Exception:

        raise HTTPException(
            status_code=503,
            detail="Unable to send the alert again."
        )

    alerts_logger.info(
        "Alert retry requested: business=%s alert=%s by=%s was=%s",
        context.business_id,
        notification_id,
        context.user_id or context.auth_method,
        notification["state"]
    )

    return record


@router.get(
    "/admin/alert-settings",
    response_model=AlertSettingsResponse
)
def get_alert_settings(
    context: AdminContext = Depends(get_admin_context)
):

    try:

        recipients = service.get_alert_recipients(
            context.db,
            context.business_id
        )

    except Exception:

        raise HTTPException(
            status_code=503,
            detail="Unable to load alert settings."
        )

    if recipients is None:

        raise HTTPException(
            status_code=404,
            detail="Business not found."
        )

    return AlertSettingsResponse(
        recipients=recipients,
        sending_configured=not notification_service.missing_settings()
    )


@router.patch(
    "/admin/alert-settings",
    response_model=AlertSettingsResponse
)
def change_alert_settings(
    payload: AlertSettingsUpdate,
    context: AdminContext = Depends(get_admin_context)
):

    require_editor(context)

    try:

        recipients = service.update_alert_recipients(
            context.db,
            payload.recipients,
            context.business_id
        )

    except Exception:

        raise HTTPException(
            status_code=503,
            detail="Unable to save alert settings."
        )

    if recipients is None:

        raise HTTPException(
            status_code=404,
            detail="Business not found."
        )

    return AlertSettingsResponse(
        recipients=recipients,
        sending_configured=not notification_service.missing_settings()
    )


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
# WEBSITE WIDGET AND SETTINGS (v0.7 step 4)
# =========================================
# The business's public address, the websites that
# may embed its assistant, how the widget looks, and
# the timezone, working hours and service areas used
# for follow-ups and lead scoring.

@router.get(
    "/admin/settings",
    response_model=BusinessSettingsResponse
)
def get_business_settings(
    context: AdminContext = Depends(get_admin_context)
):

    try:

        record = service.get_business_settings(
            context.db,
            context.business_id
        )

    except Exception:

        raise HTTPException(
            status_code=503,
            detail="Unable to load settings."
        )

    if record is None:

        raise HTTPException(
            status_code=404,
            detail="Business not found."
        )

    return record


@router.patch(
    "/admin/settings",
    response_model=BusinessSettingsResponse
)
def change_business_settings(
    payload: BusinessSettingsUpdate,
    context: AdminContext = Depends(get_admin_context)
):

    require_editor(context)

    try:

        record = service.update_business_settings(
            context.db,
            payload,
            context.business_id
        )

    except Exception:

        raise HTTPException(
            status_code=503,
            detail="Unable to save settings."
        )

    if record is None:

        raise HTTPException(
            status_code=404,
            detail="Business not found."
        )

    # The assistant and the widget use the new
    # settings at once.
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
