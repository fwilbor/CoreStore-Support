
import logging

from datetime import date, datetime, timedelta
from typing import Literal
from uuid import UUID
from zoneinfo import ZoneInfo

from fastapi import (
    APIRouter,
    Depends,
    Header,
    HTTPException,
    Query,
    Response
)

from auth import (
    AdminContext,
    AdminSession,
    get_admin_context,
    get_admin_session
)

from business_schemas import (
    WidgetSightingResponse,
    CustomerErasureRequest,
    CustomerErasureResponse,
    PrivacySettingsResponse,
    PrivacySettingsUpdate,
    AdminBusinessResponse,
    AdminProfileResponse,
    AuditEntryResponse,
    InvitationCreate,
    InvitationResponse,
    InvitationResult,
    MemberUpdate,
    PrivacyRequestResponse,
    BusinessProfileResponse,
    BusinessProfileUpdate,
    KnowledgeDocumentCreate,
    KnowledgeDocumentResponse,
    KnowledgeDocumentUpdate,
    KnowledgeDraftCreate,
    KnowledgeDraftPublish,
    KnowledgeDraftResponse,
    KnowledgeDraftUpdate,
    KnowledgePreviewRequest,
    KnowledgePreviewResponse,
    KnowledgeRollback,
    KnowledgeVersionResponse,
    MAX_KNOWLEDGE_DOCUMENTS,
    KnowledgeGapResponse,
    KnowledgeGapUpdate,
    LeadCreate,
    LeadQualificationOverride,
    LeadQualificationResponse,
    LeadActivityCreate,
    LeadActivityResponse,
    LeadDetailResponse,
    LeadResponse,
    LeadUpdate,
    MemberResponse,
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

import assistant

import business_service as service

import invitations

import notification_service

import tenant_service
import widget_sightings

from knowledge_service import retrieve_knowledge
from rate_limit import (
    invitation_limiter,
    knowledge_preview_limiter,
    limit_submissions,
    too_many_requests
)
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

    memberships = session.memberships

    # An invitation becomes a membership the first
    # time the invited person signs in (migration 013).
    if (
        session.auth_method == "account"
        and service.accept_invitations(session.db)
    ):

        try:

            memberships = service.get_memberships(
                session.db,
                session.user_id
            )

        except Exception:

            # Shown at the next sign-in instead.
            pass

    roles = {
        membership["business_id"]: membership["role"]
        for membership in memberships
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

# Lists (v0.7 step 5). Without "limit" the whole
# list is returned, as before. With "limit" one page
# is returned, newest first, and the X-Next-Cursor
# response header holds the "cursor" for the next
# page when there is one.

PageLimit = Query(default=None, ge=1, le=100)

PageCursor = Query(default=None, max_length=300)

LeadStatusFilter = Literal[
    "new", "contacted", "qualified", "won", "lost", "closed_unknown"
]

TicketStatusFilter = Literal["open", "in_progress", "resolved"]


def read_page(response: Response, load) -> list[dict]:
    """Run a paged read and set the next-page header."""

    try:

        rows, next_cursor = load()

    except service.InvalidCursor:

        raise HTTPException(
            status_code=422,
            detail="The cursor is not valid. Start again from the first page."
        )

    except Exception:

        raise HTTPException(
            status_code=503,
            detail="Unable to load the list."
        )

    if next_cursor:
        response.headers["X-Next-Cursor"] = next_cursor

    return rows


# =========================================
# SAFE EDITS (v0.7 step 5)
# =========================================
# An edit may carry If-Match: the version of the
# record it was based on. If the record has changed
# since, the answer is 409 and nothing is changed.

def read_version(if_match: str | None) -> int | None:

    if if_match is None:
        return None

    value = if_match.strip().removeprefix("W/").strip('"')

    if not value.isdigit() or len(value) > 9:

        raise HTTPException(
            status_code=400,
            detail="If-Match must be the record's version number."
        )

    return int(value)


CONFLICT_DETAIL = (
    "Someone else changed this record. Reload it, then make "
    "your change again."
)


def apply_edit(edit, unavailable: str):
    """
    Run an edit and turn what stopped it into a
    clear answer. The database enforces the same
    rules as the service (migration 011): its error
    codes are mapped here too.
    """

    try:

        return edit()

    except HTTPException:

        raise

    except service.VersionConflict:

        raise HTTPException(status_code=409, detail=CONFLICT_DETAIL)

    except service.NotAllowed as error:

        raise HTTPException(status_code=403, detail=str(error))

    except service.InvalidChange as error:

        raise HTTPException(status_code=422, detail=str(error))

    except (service.AlreadyExists, service.Conflict) as error:

        raise HTTPException(status_code=409, detail=str(error))

    except Exception as error:

        code = getattr(error, "code", None)

        if code == "23505":

            raise HTTPException(
                status_code=409,
                detail="That already exists. Reload to see it."
            )

        if code == "42501":

            raise HTTPException(
                status_code=403,
                detail="Your role cannot make this change."
            )

        if code in ("23514", "23503"):

            raise HTTPException(
                status_code=422,
                detail="That change is not allowed for this record."
            )

        raise HTTPException(status_code=503, detail=unavailable)


@router.get(
    "/admin/leads",
    response_model=list[LeadResponse]
)
def list_leads(
    response: Response,
    limit: int | None = PageLimit,
    cursor: str | None = PageCursor,
    status: LeadStatusFilter | None = None,
    context: AdminContext = Depends(get_admin_context)
):

    if limit is None and cursor is None and status is None:

        return service.get_leads(
            context.db,
            context.business_id
        )

    return read_page(
        response,
        lambda: service.get_leads_page(
            context.db,
            context.business_id,
            limit or 50,
            cursor,
            status
        )
    )


@router.get(
    "/admin/leads/{lead_id}",
    response_model=LeadDetailResponse
)
def get_lead(
    lead_id: UUID,
    context: AdminContext = Depends(get_admin_context)
):
    """One lead with its history."""

    try:

        record = service.get_lead_detail(
            context.db,
            lead_id,
            context.business_id
        )

    except Exception:

        raise HTTPException(
            status_code=503,
            detail="Unable to load the lead."
        )

    if record is None:

        raise HTTPException(
            status_code=404,
            detail="Lead not found."
        )

    return record


@router.patch(
    "/admin/leads/{lead_id}",
    response_model=LeadResponse
)
def change_lead_status(
    lead_id: UUID,
    payload: LeadUpdate,
    if_match: str | None = Header(default=None),
    context: AdminContext = Depends(get_admin_context)
):

    expected_version = read_version(if_match)

    record = apply_edit(
        lambda: service.update_lead(
            context.db,
            lead_id,
            payload,
            context.business_id,
            expected_version,
            context.role
        ),
        "Unable to update the lead."
    )

    if record is None:

        raise HTTPException(
            status_code=404,
            detail="Lead not found."
        )

    return record


@router.post(
    "/admin/leads/{lead_id}/activities",
    response_model=LeadActivityResponse,
    status_code=201
)
def add_lead_activity(
    lead_id: UUID,
    payload: LeadActivityCreate,
    context: AdminContext = Depends(get_admin_context)
):
    """Add a note or a contact attempt to a lead's history."""

    record = apply_edit(
        lambda: service.add_lead_activity(
            context.db,
            lead_id,
            payload.type,
            payload.note,
            context.business_id,
            context.user_id
        ),
        "Unable to save the note."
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
    response: Response,
    limit: int | None = PageLimit,
    cursor: str | None = PageCursor,
    status: TicketStatusFilter | None = None,
    context: AdminContext = Depends(get_admin_context)
):

    if limit is None and cursor is None and status is None:

        return service.get_tickets(
            context.db,
            context.business_id
        )

    return read_page(
        response,
        lambda: service.get_tickets_page(
            context.db,
            context.business_id,
            limit or 50,
            cursor,
            status
        )
    )


@router.patch(
    "/admin/tickets/{ticket_id}",
    response_model=TicketResponse
)
def change_ticket_status(
    ticket_id: UUID,
    payload: TicketUpdate,
    if_match: str | None = Header(default=None),
    context: AdminContext = Depends(get_admin_context)
):

    expected_version = read_version(if_match)

    record = apply_edit(
        lambda: service.update_ticket(
            context.db,
            ticket_id,
            payload,
            context.business_id,
            expected_version
        ),
        "Unable to update the support ticket."
    )

    if record is None:

        raise HTTPException(
            status_code=404,
            detail="Support ticket not found."
        )

    return record


# =========================================
# TEAM AND METRICS (v0.7 step 5)
# =========================================

@router.get(
    "/admin/members",
    response_model=list[MemberResponse]
)
def list_members(
    context: AdminContext = Depends(get_admin_context)
):
    """Who a lead or ticket can be assigned to."""

    try:

        return service.get_members(
            context.db,
            context.business_id,
            with_account=context.auth_method == "account"
        )

    except Exception:

        raise HTTPException(
            status_code=503,
            detail="Unable to load the team."
        )


MAX_METRICS_DAYS = 366

DEFAULT_METRICS_DAYS = 30


def business_today(context: AdminContext) -> date:
    """Today's date where the business is."""

    try:

        settings = service.get_business_settings(
            context.db,
            context.business_id
        )

        zone = ZoneInfo((settings or {}).get("timezone") or "UTC")

    except Exception:

        zone = ZoneInfo("UTC")

    return datetime.now(zone).date()


@router.get("/admin/metrics")
def get_metrics(
    from_date: date | None = Query(default=None, alias="from"),
    to_date: date | None = Query(default=None, alias="to"),
    context: AdminContext = Depends(get_admin_context)
):
    """
    Counts for a range of days in the business's
    timezone, both ends included. Each count comes
    with what it is a share of (migration 011).
    """

    if to_date is None:
        to_date = business_today(context)

    if from_date is None:
        from_date = to_date - timedelta(days=DEFAULT_METRICS_DAYS - 1)

    if from_date > to_date:

        raise HTTPException(
            status_code=422,
            detail="The start date must not be after the end date."
        )

    if (to_date - from_date).days >= MAX_METRICS_DAYS:

        raise HTTPException(
            status_code=422,
            detail="Choose a range of at most 366 days."
        )

    try:

        metrics = service.get_metrics(
            context.db,
            context.business_id,
            from_date,
            to_date,
            with_account=context.auth_method == "account"
        )

    except Exception:

        metrics = None

    if not isinstance(metrics, dict):

        raise HTTPException(
            status_code=503,
            detail="Unable to load the numbers."
        )

    return metrics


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
    if_match: str | None = Header(default=None),
    context: AdminContext = Depends(get_admin_context)
):

    expected_version = read_version(if_match)

    record = apply_edit(
        lambda: service.update_task(
            context.db,
            task_id,
            payload.status,
            context.business_id,
            expected_version
        ),
        "Unable to update the follow-up."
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

    record = apply_edit(
        lambda: service.update_knowledge_gap(
            context.db,
            gap_id,
            payload,
            context.business_id
        ),
        "Unable to update the knowledge gap."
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

    document_count_allows_another(context)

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
    if_match: str | None = Header(default=None),
    context: AdminContext = Depends(get_admin_context)
):

    require_editor(context)

    expected_version = read_version(if_match)

    record = apply_edit(
        lambda: service.update_knowledge_document(
            context.db,
            document_id,
            payload,
            context.business_id,
            context.user_id,
            expected_version
        ),
        "Unable to save the document."
    )

    if record is None:

        raise HTTPException(
            status_code=404,
            detail="Knowledge document not found."
        )

    tenant_service.invalidate(context.business_id)

    return record


# =========================================
# KNOWLEDGE WORKFLOW (v0.7 step 6)
# =========================================
# Any member writes drafts and tries them out.
# Owners and administrators publish and roll back.
# The database enforces the same rule (migrations
# 005 and 012).

def document_count_allows_another(context: AdminContext) -> None:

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


@router.get(
    "/admin/knowledge/drafts",
    response_model=list[KnowledgeDraftResponse]
)
def list_knowledge_drafts(
    context: AdminContext = Depends(get_admin_context)
):

    try:

        return service.get_knowledge_drafts(
            context.db,
            context.business_id
        )

    except Exception:

        raise HTTPException(
            status_code=503,
            detail="Unable to load drafts."
        )


@router.post(
    "/admin/knowledge/drafts",
    response_model=KnowledgeDraftResponse,
    status_code=201
)
def add_knowledge_draft(
    payload: KnowledgeDraftCreate,
    context: AdminContext = Depends(get_admin_context)
):

    record = apply_edit(
        lambda: service.create_knowledge_draft(
            context.db,
            payload,
            context.business_id
        ),
        "Unable to save the draft."
    )

    if record is None:

        raise HTTPException(
            status_code=404,
            detail="Knowledge document not found."
        )

    return record


@router.patch(
    "/admin/knowledge/drafts/{draft_id}",
    response_model=KnowledgeDraftResponse
)
def change_knowledge_draft(
    draft_id: UUID,
    payload: KnowledgeDraftUpdate,
    if_match: str | None = Header(default=None),
    context: AdminContext = Depends(get_admin_context)
):

    expected_version = read_version(if_match)

    record = apply_edit(
        lambda: service.update_knowledge_draft(
            context.db,
            draft_id,
            payload,
            context.business_id,
            expected_version
        ),
        "Unable to save the draft."
    )

    if record is None:

        raise HTTPException(
            status_code=404,
            detail="Draft not found."
        )

    return record


@router.delete(
    "/admin/knowledge/drafts/{draft_id}",
    status_code=204
)
def discard_knowledge_draft(
    draft_id: UUID,
    context: AdminContext = Depends(get_admin_context)
):

    deleted = apply_edit(
        lambda: service.delete_knowledge_draft(
            context.db,
            draft_id,
            context.business_id,
            context.user_id,
            context.role
        ),
        "Unable to discard the draft."
    )

    if not deleted:

        raise HTTPException(
            status_code=404,
            detail="Draft not found."
        )

    return Response(status_code=204)


@router.post(
    "/admin/knowledge/drafts/{draft_id}/publish",
    response_model=KnowledgeDocumentResponse
)
def publish_knowledge_draft(
    draft_id: UUID,
    payload: KnowledgeDraftPublish,
    if_match: str | None = Header(default=None),
    context: AdminContext = Depends(get_admin_context)
):

    require_editor(context)

    expected_version = read_version(if_match)

    def publish():

        draft = service.get_record(
            context.db,
            "knowledge_drafts",
            draft_id,
            context.business_id
        )

        if draft is None:
            return None

        # A draft of a new document adds one.
        if draft["document_id"] is None:
            document_count_allows_another(context)

        return service.publish_knowledge_draft(
            context.db,
            draft_id,
            context.business_id,
            expected_version,
            payload.document_version
        )

    try:

        record = apply_edit(publish, "Unable to publish the draft.")

    finally:

        # Customers get the new wording straight
        # away. Also after a failure, in case the
        # database applied the change and only the
        # answer was lost.
        tenant_service.invalidate(context.business_id)

    if record is None:

        raise HTTPException(
            status_code=404,
            detail="Draft not found."
        )

    return record


@router.get(
    "/admin/knowledge/{document_id}/versions",
    response_model=list[KnowledgeVersionResponse]
)
def list_knowledge_versions(
    document_id: UUID,
    context: AdminContext = Depends(get_admin_context)
):

    try:

        versions = service.get_knowledge_versions(
            context.db,
            document_id,
            context.business_id
        )

    except Exception:

        raise HTTPException(
            status_code=503,
            detail="Unable to load the document's history."
        )

    if versions is None:

        raise HTTPException(
            status_code=404,
            detail="Knowledge document not found."
        )

    return versions


@router.post(
    "/admin/knowledge/{document_id}/rollback",
    response_model=KnowledgeDocumentResponse
)
def roll_back_knowledge_document(
    document_id: UUID,
    payload: KnowledgeRollback,
    if_match: str | None = Header(default=None),
    context: AdminContext = Depends(get_admin_context)
):

    require_editor(context)

    expected_version = read_version(if_match)

    try:

        record = apply_edit(
            lambda: service.restore_knowledge_version(
                context.db,
                document_id,
                payload.version,
                context.business_id,
                context.user_id,
                expected_version
            ),
            "Unable to restore that version."
        )

    finally:

        tenant_service.invalidate(context.business_id)

    if record is None:

        raise HTTPException(
            status_code=404,
            detail="Knowledge document not found."
        )

    return record


# A draft of a new document has no reference yet.
DRAFT_REF = "DRAFT"


@router.post(
    "/admin/knowledge/preview",
    response_model=KnowledgePreviewResponse
)
def preview_knowledge(
    payload: KnowledgePreviewRequest,
    context: AdminContext = Depends(get_admin_context)
):
    """
    Answer a test question as the assistant would
    if this draft were published. Nothing is saved:
    no conversation, no knowledge gap, and customers
    keep getting the published wording.
    """

    ref = DRAFT_REF

    if payload.document_id is not None:

        try:

            document = service.get_record(
                context.db,
                "knowledge_documents",
                payload.document_id,
                context.business_id
            )

        except Exception:

            raise HTTPException(
                status_code=503,
                detail="Unable to load the document."
            )

        if document is None:

            raise HTTPException(
                status_code=404,
                detail="Knowledge document not found."
            )

        ref = document["ref"]

    try:

        tenant = tenant_service.load_tenant(context.business_id)

    except Exception:

        raise HTTPException(
            status_code=503,
            detail="Unable to load the business."
        )

    # Each test question is a paid AI request.
    wait = knowledge_preview_limiter.hit(
        f"{context.business_id}:{context.user_id}"
    )

    if wait:

        raise too_many_requests(
            wait,
            "Too many test questions. Please wait a few minutes."
        )

    draft = {
        "id": ref,
        "category": payload.category,
        "title": payload.title,
        "keywords": payload.keywords,
        "content": payload.content,
    }

    # The published knowledge, with the draft in
    # place of the document it changes.
    documents = [
        published
        for published in tenant.knowledge_base["documents"]
        if published["id"] != ref
    ] + [draft]

    knowledge_base = {
        **tenant.knowledge_base,
        "documents": documents,
    }

    matched = retrieve_knowledge(payload.question, documents, limit=3)

    answer = assistant.ask_assistant(
        payload.question,
        tenant.business,
        knowledge_base,
        business_id=context.business_id
    )

    titles = {
        document["id"]: document["title"]
        for document in documents
    }

    return KnowledgePreviewResponse(
        answer=answer.answer,
        requires_human=answer.requires_human,
        knowledge_gap=answer.knowledge_gap,
        sources=[
            {
                "ref": source_id,
                "title": titles[source_id],
                "is_draft": source_id == ref,
            }
            for source_id in answer.source_ids
            if source_id in titles
        ],
        draft_matched=any(
            document["id"] == ref for document in matched
        ),
        draft_used=ref in answer.source_ids
    )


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


# Where the widget has been seen working, for the
# setup guide and the Website Widget tab. Any
# member may read it. Needs migration 015.

@router.get(
    "/admin/widget-sightings",
    response_model=list[WidgetSightingResponse]
)
def get_widget_sightings(
    context: AdminContext = Depends(get_admin_context)
):

    try:

        return widget_sightings.list_sightings(
            context.db,
            context.business_id
        )

    except Exception:

        raise HTTPException(
            status_code=503,
            detail="Unable to load where the widget was seen."
        )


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


# =========================================
# TEAM (v0.7 step 7)
# =========================================
# Only owners manage the team. The database
# enforces the same rule (migration 013); this
# check gives a clear error first.

def require_owner(context: AdminContext) -> None:

    if context.role != "owner":

        raise HTTPException(
            status_code=403,
            detail="Only owners can manage the team."
        )


def business_name(context: AdminContext) -> str:

    try:

        summary = service.get_business_summary(
            context.db,
            context.business_id
        )

    except Exception:

        summary = None

    return summary["name"] if summary else "a business"


def limit_invitation_emails(context: AdminContext) -> None:
    """Checked before anything is saved or sent."""

    wait = invitation_limiter.hit(context.business_id)

    if wait:

        raise too_many_requests(
            wait,
            "Too many invitation emails. Try again later."
        )


@router.get(
    "/admin/invitations",
    response_model=list[InvitationResponse]
)
def list_invitations(
    context: AdminContext = Depends(get_admin_context)
):

    require_owner(context)

    try:

        return service.get_invitations(
            context.db,
            context.business_id
        )

    except Exception:

        raise HTTPException(
            status_code=503,
            detail="Unable to load invitations."
        )


@router.post(
    "/admin/members/invite",
    response_model=InvitationResult,
    status_code=202
)
def invite_member(
    payload: InvitationCreate,
    context: AdminContext = Depends(get_admin_context)
):

    require_owner(context)

    limit_invitation_emails(context)

    invitation = apply_edit(
        lambda: service.create_invitation(
            context.db,
            context.business_id,
            str(payload.email),
            payload.role
        ),
        "Unable to save the invitation."
    )

    delivery = invitations.send_invitation(
        invitation["email"],
        business_name(context)
    )

    return InvitationResult(
        invitation=invitation,
        delivery=delivery.status,
        emailed=delivery.emailed
    )


@router.post(
    "/admin/invitations/{invitation_id}/resend",
    response_model=InvitationResult,
    status_code=202
)
def resend_invitation(
    invitation_id: UUID,
    context: AdminContext = Depends(get_admin_context)
):
    """Email a waiting invitation again."""

    require_owner(context)

    try:

        invitation = service.get_record(
            context.db,
            "business_invitations",
            invitation_id,
            context.business_id
        )

    except Exception:

        raise HTTPException(
            status_code=503,
            detail="Unable to load the invitation."
        )

    if invitation is None or invitation["status"] != "pending":

        raise HTTPException(
            status_code=404,
            detail="Invitation not found."
        )

    limit_invitation_emails(context)

    delivery = invitations.send_invitation(
        invitation["email"],
        business_name(context)
    )

    return InvitationResult(
        invitation=invitation,
        delivery=delivery.status,
        emailed=delivery.emailed
    )


@router.delete(
    "/admin/invitations/{invitation_id}",
    status_code=204
)
def revoke_invitation(
    invitation_id: UUID,
    context: AdminContext = Depends(get_admin_context)
):

    require_owner(context)

    revoked = apply_edit(
        lambda: service.revoke_invitation(
            context.db,
            invitation_id,
            context.business_id
        ),
        "Unable to revoke the invitation."
    )

    if revoked is None:

        raise HTTPException(
            status_code=404,
            detail="Invitation not found."
        )

    return Response(status_code=204)


@router.patch(
    "/admin/members/{user_id}",
    response_model=MemberUpdate
)
def change_member_role(
    user_id: UUID,
    payload: MemberUpdate,
    context: AdminContext = Depends(get_admin_context)
):

    require_owner(context)

    member = apply_edit(
        lambda: service.update_member_role(
            context.db,
            context.business_id,
            user_id,
            payload.role
        ),
        "Unable to change the role."
    )

    if member is None:

        raise HTTPException(
            status_code=404,
            detail="Member not found."
        )

    return MemberUpdate(role=member["role"])


@router.delete(
    "/admin/members/{user_id}",
    status_code=204
)
def remove_member(
    user_id: UUID,
    context: AdminContext = Depends(get_admin_context)
):

    require_owner(context)

    removed = apply_edit(
        lambda: service.remove_member(
            context.db,
            context.business_id,
            user_id
        ),
        "Unable to remove the member."
    )

    if not removed:

        raise HTTPException(
            status_code=404,
            detail="Member not found."
        )

    return Response(status_code=204)


# =========================================
# PRIVACY REQUESTS (v0.7 step 7)
# =========================================
# A customer asks for their data to be deleted
# (see public_routes.py). An owner or administrator
# checks that the request is genuine, then approves
# or declines it.

@router.get(
    "/admin/privacy-requests",
    response_model=list[PrivacyRequestResponse]
)
def list_privacy_requests(
    context: AdminContext = Depends(get_admin_context)
):

    require_editor(context)

    try:

        return service.get_privacy_requests(
            context.db,
            context.business_id
        )

    except Exception:

        raise HTTPException(
            status_code=503,
            detail="Unable to load privacy requests."
        )


@router.post(
    "/admin/privacy-requests/{request_id}/complete",
    response_model=CustomerErasureResponse
)
def approve_privacy_request(
    request_id: UUID,
    context: AdminContext = Depends(get_admin_context)
):
    """Delete the customer's data and close the request."""

    require_editor(context)

    deleted = apply_edit(
        lambda: service.complete_privacy_request(
            context.db,
            request_id,
            context.business_id
        ),
        "Unable to delete the customer's data. Nothing was deleted."
    )

    if deleted is None:

        raise HTTPException(
            status_code=404,
            detail="Privacy request not found."
        )

    return deleted


@router.post(
    "/admin/privacy-requests/{request_id}/decline",
    response_model=PrivacyRequestResponse
)
def decline_privacy_request(
    request_id: UUID,
    context: AdminContext = Depends(get_admin_context)
):

    require_editor(context)

    record = apply_edit(
        lambda: service.decline_privacy_request(
            context.db,
            request_id,
            context.business_id
        ),
        "Unable to decline the request."
    )

    if record is None:

        raise HTTPException(
            status_code=404,
            detail="Privacy request not found."
        )

    return record


# =========================================
# AUDIT LOG (v0.7 step 7)
# =========================================

@router.get(
    "/admin/audit-log",
    response_model=list[AuditEntryResponse]
)
def list_audit_log(
    limit: int = Query(default=50, ge=1, le=100),
    before: datetime | None = None,
    context: AdminContext = Depends(get_admin_context)
):
    """Sensitive actions, newest first."""

    require_editor(context)

    try:

        return service.get_audit_log(
            context.db,
            context.business_id,
            limit,
            before
        )

    except Exception:

        raise HTTPException(
            status_code=503,
            detail="Unable to load the audit log."
        )
