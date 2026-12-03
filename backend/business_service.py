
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
    BusinessSettingsUpdate,
    LeadQualificationOverride,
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
    business_id: str,
    conversation_id: str | None = None
) -> dict:

    data = payload.model_dump(mode="json")

    data["business_id"] = business_id

    # The conversation the request came from
    # (v0.7 sessions, migration 007).
    if conversation_id is not None:
        data["conversation_id"] = conversation_id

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

    leads = result.data

    attach_qualifications(db, business_id, leads)

    attach_tasks(db, business_id, leads, "lead_id")

    return leads


def attach_qualifications(
    db,
    business_id: str,
    leads: list[dict]
) -> None:
    """
    Add each lead's qualification (migration 008) as
    lead["qualification"]. Leads are still listed if
    the qualifications cannot be read.
    """

    for lead in leads:
        lead["qualification"] = None

    if not leads:
        return

    try:

        result = (
            db
            .table("lead_qualifications")
            .select("*")
            .eq("business_id", business_id)
            .in_("lead_id", [lead["id"] for lead in leads])
            .execute()
        )

    except Exception:

        # For example before migration 008 is run.
        return

    found = {row["lead_id"]: row for row in result.data}

    for lead in leads:
        lead["qualification"] = found.get(lead["id"])


# =========================================
# LEAD PRIORITY OVERRIDE
# =========================================

def override_lead_priority(
    db,
    lead_id: UUID,
    payload: LeadQualificationOverride,
    business_id: str,
    user_id: str | None
) -> dict | None:
    """
    Record a staff member's own priority for a lead,
    with who, when and why. The calculated score,
    priority and evidence are left as they were.
    """

    removing = payload.priority is None

    result = (
        db
        .table("lead_qualifications")
        .update({
            "override_priority": payload.priority,
            "override_reason": payload.reason,
            "overridden_by": None if removing else user_id,
            "overridden_at": (
                None if removing
                else datetime.now(timezone.utc).isoformat()
            ),
        })
        .eq("lead_id", str(lead_id))
        .eq("business_id", business_id)
        .execute()
    )

    return result.data[0] if result.data else None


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

    if not result.data:
        return None

    attach_qualifications(db, business_id, result.data)

    # Read after the update: leaving "new" completes
    # the follow-up (migration 009).
    attach_tasks(db, business_id, result.data, "lead_id")

    return result.data[0]


# =========================================
# SUPPORT TICKET CREATION
# =========================================

def create_ticket(
    payload: TicketCreate,
    business_id: str,
    conversation_id: str | None = None
) -> dict:

    data = payload.model_dump(mode="json")

    data["business_id"] = business_id

    if conversation_id is not None:
        data["conversation_id"] = conversation_id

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

    tickets = result.data

    attach_tasks(db, business_id, tickets, "ticket_id")

    return tickets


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

    if not result.data:
        return None

    attach_tasks(db, business_id, result.data, "ticket_id")

    return result.data[0]


# =========================================
# FOLLOW-UP TASKS (v0.7 step 3)
# =========================================

def attach_tasks(
    db,
    business_id: str,
    records: list[dict],
    key: str
) -> None:
    """
    Add each record's follow-up task (migration 009)
    as record["task"]. key is "lead_id" or
    "ticket_id". Records are still listed if the
    tasks cannot be read.
    """

    for record in records:
        record["task"] = None

    if not records:
        return

    try:

        result = (
            db
            .table("tasks")
            .select("*")
            .eq("business_id", business_id)
            .in_(key, [record["id"] for record in records])
            .execute()
        )

    except Exception:

        # For example before migration 009 is run.
        return

    found = {row[key]: row for row in result.data}

    for record in records:
        record["task"] = found.get(record["id"])


def get_tasks(
    db,
    business_id: str,
    open_only: bool = False
) -> list[dict]:
    """Follow-ups, soonest due first."""

    query = (
        db
        .table("tasks")
        .select("*")
        .eq("business_id", business_id)
    )

    if open_only:
        query = query.in_("status", ["pending", "in_progress"])

    result = (
        query
        .order("due_at")
        .limit(200)
        .execute()
    )

    return result.data


def update_task(
    db,
    task_id: UUID,
    status: str,
    business_id: str
) -> dict | None:

    # The database records when and by whom a task
    # was completed.
    result = (
        db
        .table("tasks")
        .update({"status": status})
        .eq("id", str(task_id))
        .eq("business_id", business_id)
        .execute()
    )

    return result.data[0] if result.data else None


# =========================================
# OWNER ALERTS (v0.7 step 3)
# =========================================

RETRYABLE_STATES = ("failed", "bounced", "unknown")


def get_notifications(
    db,
    business_id: str
) -> list[dict]:

    result = (
        db
        .table("notifications")
        .select("*")
        .eq("business_id", business_id)
        .order("created_at", desc=True)
        .limit(100)
        .execute()
    )

    return result.data


def get_notification(
    db,
    notification_id: UUID,
    business_id: str
) -> dict | None:

    result = (
        db
        .table("notifications")
        .select("*")
        .eq("id", str(notification_id))
        .eq("business_id", business_id)
        .execute()
    )

    return result.data[0] if result.data else None


def retry_notification(
    db,
    notification: dict,
    business_id: str,
    with_account: bool
) -> bool:
    """
    Queue a failed, bounced or unknown alert again.
    Returns False if it is not in one of those
    states (or the database refuses).
    """

    if with_account:

        # Checks the role and records who asked.
        result = (
            db
            .rpc("retry_notification", {"target": notification["id"]})
            .execute()
        )

        return bool(result.data)

    # Development token: no signed-in user to record.
    result = (
        db
        .table("notifications")
        .update({
            "state": "queued",
            "attempts": 0,
            "manual_retries": notification.get("manual_retries", 0) + 1,
            "first_attempt_at": None,
            "next_attempt_at": datetime.now(timezone.utc).isoformat(),
            "error_code": None,
            "retried_at": datetime.now(timezone.utc).isoformat(),
        })
        .eq("id", notification["id"])
        .eq("business_id", business_id)
        .in_("state", list(RETRYABLE_STATES))
        .execute()
    )

    return bool(result.data)


def get_alert_recipients(
    db,
    business_id: str
) -> list[str] | None:

    result = (
        db
        .table("businesses")
        .select("notification_emails")
        .eq("id", business_id)
        .execute()
    )

    return (
        result.data[0]["notification_emails"]
        if result.data else None
    )


def update_alert_recipients(
    db,
    recipients: list[str],
    business_id: str
) -> list[str] | None:

    result = (
        db
        .table("businesses")
        .update({"notification_emails": recipients})
        .eq("id", business_id)
        .execute()
    )

    return (
        result.data[0]["notification_emails"]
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
# WEBSITE WIDGET AND SETTINGS (v0.7 step 4)
# =========================================

BUSINESS_SETTINGS_COLUMNS = (
    "slug,allowed_origins,widget_accent_color,widget_greeting,"
    "timezone,service_areas,follow_up_hours"
)


def get_business_settings(
    db,
    business_id: str
) -> dict | None:

    result = (
        db
        .table("businesses")
        .select(BUSINESS_SETTINGS_COLUMNS)
        .eq("id", business_id)
        .execute()
    )

    return result.data[0] if result.data else None


def update_business_settings(
    db,
    payload: BusinessSettingsUpdate,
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
