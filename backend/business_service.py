
import base64
import hashlib
import logging
import json
import re
import secrets

from datetime import date, datetime, timezone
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
    KnowledgeDraftCreate,
    KnowledgeDraftUpdate,
    KnowledgeGapUpdate,
    MAX_KNOWLEDGE_DRAFTS,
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
# SAFE EDITS (v0.7 step 5)
# =========================================
# A lead, ticket or task carries a version that the
# database raises on every change (migration 011).
# An edit may name the version it was based on. If
# someone else changed the record in the meantime,
# the edit changes nothing.

class VersionConflict(Exception):
    """The record changed since the caller last read it."""


class NotAllowed(Exception):
    """The caller's role cannot make this change."""


class InvalidChange(Exception):
    """The change breaks a rule. The message is safe to show."""


CLOSED_LEAD_STATUSES = ("won", "lost", "closed_unknown", "closed")

REOPEN_ROLES = ("owner", "admin")


def get_record(db, table: str, record_id: UUID, business_id: str):

    result = (
        db
        .table(table)
        .select("*")
        .eq("id", str(record_id))
        .eq("business_id", business_id)
        .execute()
    )

    return result.data[0] if result.data else None


def versioned_update(
    db,
    table: str,
    record_id: UUID,
    business_id: str,
    data: dict,
    expected_version: int | None,
    current: dict | None = None
) -> dict | None:
    """
    Apply an update. With expected_version, only if
    the record is still at that version. Returns
    None if the record does not exist.

    current: the record, if the caller has just
    read it.
    """

    if expected_version is not None:

        if current is None:
            current = get_record(db, table, record_id, business_id)

        if current is None:
            return None

        if "version" not in current:

            # Before migration 011 is run there are no
            # versions to compare.
            expected_version = None

        elif current["version"] != expected_version:

            raise VersionConflict()

    query = (
        db
        .table(table)
        .update(data)
        .eq("id", str(record_id))
        .eq("business_id", business_id)
    )

    if expected_version is not None:
        query = query.eq("version", expected_version)

    result = query.execute()

    if result.data:
        return result.data[0]

    # It was there a moment ago at this version:
    # someone else changed it in between.
    if expected_version is not None:
        raise VersionConflict()

    return None


# =========================================
# LEAD UPDATE: STATUS, OUTCOME, ASSIGNEE
# =========================================

def update_lead(
    db,
    lead_id: UUID,
    payload: LeadUpdate,
    business_id: str,
    expected_version: int | None = None,
    role: str | None = None
) -> dict | None:
    """
    The database enforces the same rules (migration
    011). They are checked here first so the caller
    gets a clear answer.
    """

    current = get_record(db, "leads", lead_id, business_id)

    if current is None:
        return None

    if (
        expected_version is not None
        and "version" in current
        and current["version"] != expected_version
    ):
        raise VersionConflict()

    data = payload.model_dump(mode="json", exclude_unset=True)

    new_status = data.get("status", current["status"])

    was_closed = current["status"] in CLOSED_LEAD_STATUSES

    now_closed = new_status in CLOSED_LEAD_STATUSES

    if was_closed and not now_closed:

        if role not in REOPEN_ROLES:

            raise NotAllowed(
                "Only owners and administrators can reopen a closed lead."
            )

        if not data.get("outcome_reason"):
            raise InvalidChange("Give a reason for reopening this lead.")

    if (
        data.get("won_value_minor") is not None
        and new_status != "won"
    ):
        raise InvalidChange("Only a won lead has a value.")

    record = versioned_update(
        db, "leads", lead_id, business_id, data, expected_version,
        current
    )

    if record is None:
        return None

    attach_qualifications(db, business_id, [record])

    # Read after the update: leaving "new" completes
    # the follow-up (migration 009).
    attach_tasks(db, business_id, [record], "lead_id")

    return record


# =========================================
# LEAD DETAIL AND HISTORY (v0.7 step 5)
# =========================================

def get_lead_detail(
    db,
    lead_id: UUID,
    business_id: str
) -> dict | None:
    """A lead with its qualification, follow-up and history."""

    lead = get_record(db, "leads", lead_id, business_id)

    if lead is None:
        return None

    attach_qualifications(db, business_id, [lead])

    attach_tasks(db, business_id, [lead], "lead_id")

    try:

        lead["activities"] = (
            db
            .table("lead_activities")
            .select("*")
            .eq("business_id", business_id)
            .eq("lead_id", str(lead_id))
            .order("occurred_at")
            .limit(200)
            .execute()
            .data
        )

    except Exception:

        # For example before migration 011 is run.
        lead["activities"] = []

    return lead


def add_lead_activity(
    db,
    lead_id: UUID,
    activity_type: str,
    note: str,
    business_id: str,
    user_id: str | None
) -> dict | None:
    """Add a note or contact attempt. None if no such lead."""

    if get_record(db, "leads", lead_id, business_id) is None:
        return None

    result = (
        db
        .table("lead_activities")
        .insert({
            "business_id": business_id,
            "lead_id": str(lead_id),
            "type": activity_type,
            "note": note,
            "actor_id": user_id,
        })
        .execute()
    )

    return result.data[0]


# =========================================
# PAGED LISTS (v0.7 step 5)
# =========================================
# Newest first. The cursor names the last row of a
# page: its creation time and ID.

class InvalidCursor(Exception):
    """The cursor was not issued by this API."""


def encode_cursor(row: dict) -> str:

    raw = json.dumps([row["created_at"], row["id"]]).encode()

    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def decode_cursor(cursor: str | None) -> tuple[str | None, str | None]:

    if not cursor:
        return None, None

    try:

        padded = cursor + "=" * (-len(cursor) % 4)

        created_at, row_id = json.loads(
            base64.urlsafe_b64decode(padded.encode())
        )

        datetime.fromisoformat(created_at.replace("Z", "+00:00"))

        return created_at, str(UUID(row_id))

    except (ValueError, TypeError, AttributeError):

        raise InvalidCursor()


def get_page(
    db,
    function: str,
    business_id: str,
    limit: int,
    cursor: str | None,
    status: str | None
) -> tuple[list[dict], str | None]:
    """One page of leads or tickets, and the cursor for the next."""

    before_created, before_id = decode_cursor(cursor)

    rows = (
        db
        .rpc(function, {
            "target_business": business_id,
            "page_size": limit,
            "before_created": before_created,
            "before_id": before_id,
            "only_status": status,
        })
        .execute()
        .data
    ) or []

    # The database returns one row more than asked
    # for when there is a next page.
    page = rows[:limit]

    next_cursor = encode_cursor(page[-1]) if len(rows) > limit else None

    return page, next_cursor


def get_leads_page(
    db,
    business_id: str,
    limit: int,
    cursor: str | None = None,
    status: str | None = None
) -> tuple[list[dict], str | None]:

    leads, next_cursor = get_page(
        db, "list_leads_page", business_id, limit, cursor, status
    )

    attach_qualifications(db, business_id, leads)

    attach_tasks(db, business_id, leads, "lead_id")

    return leads, next_cursor


def get_tickets_page(
    db,
    business_id: str,
    limit: int,
    cursor: str | None = None,
    status: str | None = None
) -> tuple[list[dict], str | None]:

    tickets, next_cursor = get_page(
        db, "list_tickets_page", business_id, limit, cursor, status
    )

    attach_tasks(db, business_id, tickets, "ticket_id")

    return tickets, next_cursor


# =========================================
# MEMBERS AND METRICS (v0.7 step 5)
# =========================================
# Each has two database functions: one for a
# signed-in member, which checks membership, and one
# for the backend's own key (the development token).

def get_members(db, business_id: str, with_account: bool) -> list[dict]:

    function = (
        "list_business_members" if with_account
        else "business_member_list"
    )

    result = db.rpc(function, {"target_business": business_id}).execute()

    return result.data or []


def get_metrics(
    db,
    business_id: str,
    from_date: date,
    to_date: date,
    with_account: bool
) -> dict | None:

    function = (
        "business_metrics" if with_account
        else "business_metrics_data"
    )

    result = (
        db
        .rpc(function, {
            "target_business": business_id,
            "from_date": from_date.isoformat(),
            "to_date": to_date.isoformat(),
        })
        .execute()
    )

    return result.data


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
    business_id: str,
    expected_version: int | None = None
) -> dict | None:

    record = versioned_update(
        db,
        "support_tickets",
        ticket_id,
        business_id,
        payload.model_dump(mode="json", exclude_unset=True),
        expected_version
    )

    if record is None:
        return None

    attach_tasks(db, business_id, [record], "ticket_id")

    return record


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

    tasks = result.data

    attach_subjects(db, business_id, tasks)

    return tasks


def attach_subjects(db, business_id: str, tasks: list[dict]) -> None:
    """
    Add what each task is about as task["subject"],
    for the Action Center. Tasks are still listed if
    the leads or tickets cannot be read.
    """

    for task in tasks:
        task["subject"] = None

    sources = (
        ("lead_id", "leads", "lead", "name"),
        ("ticket_id", "support_tickets", "ticket", "subject"),
    )

    for key, table, kind, title in sources:

        ids = [task[key] for task in tasks if task.get(key)]

        if not ids:
            continue

        try:

            rows = (
                db
                .table(table)
                .select("*")
                .eq("business_id", business_id)
                .in_("id", ids)
                .execute()
                .data
            )

        except Exception:

            continue

        found = {row["id"]: row for row in rows}

        for task in tasks:

            row = found.get(task.get(key))

            if row:

                task["subject"] = {
                    "kind": kind,
                    "id": row["id"],
                    "title": row[title],
                    "status": row["status"],
                    "assignee_id": row.get("assignee_id"),
                }


def update_task(
    db,
    task_id: UUID,
    status: str,
    business_id: str,
    expected_version: int | None = None
) -> dict | None:

    # The database records when and by whom a task
    # was completed.
    return versioned_update(
        db, "tasks", task_id, business_id,
        {"status": status}, expected_version
    )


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


def question_key(question: str) -> str:
    """
    The same for two questions that differ only in
    case, punctuation or spacing. Matches
    knowledge_question_key in migration 012.
    """

    words = re.sub(r"[^\w\s]|_", "", question.lower()).split()

    normalized = " ".join(words) or question.lower().strip()

    return hashlib.md5(
        normalized.encode("utf-8"),
        usedforsecurity=False
    ).hexdigest()


def record_knowledge_gap(
    question: str,
    category: str,
    business_id: str
) -> None:
    """
    Record an unanswered question, with personal
    details removed. The same question asked again
    raises the count on the open gap.
    """

    database = get_database()

    question = redact_personal_details(question)[:2000]

    category = category[:40]

    try:

        database.rpc(
            "record_knowledge_gap",
            {
                "target_business": business_id,
                "gap_question": question,
                "gap_category": category,
                "gap_key": question_key(question),
            }
        ).execute()

        return

    except Exception:

        # Before migration 012 is run: one row
        # per question, as before.
        pass

    result = (
        database
        .table("knowledge_gaps")
        .insert({
            "business_id": business_id,
            "question": question,
            "category": category
        })
        .execute()
    )

    if not result.data:

        raise RuntimeError(
            "Knowledge gap recording failed."
        )


def attach_linked_documents(
    db,
    business_id: str,
    gaps: list[dict]
) -> list[dict]:
    """Add the document that answers each resolved gap."""

    document_ids = sorted({
        gap["linked_document_id"]
        for gap in gaps
        if gap.get("linked_document_id")
    })

    if not document_ids:
        return gaps

    result = (
        db
        .table("knowledge_documents")
        .select("id,ref,title,status,version")
        .eq("business_id", business_id)
        .in_("id", document_ids)
        .execute()
    )

    documents = {
        document["id"]: document
        for document in result.data
    }

    for gap in gaps:

        gap["linked_document"] = documents.get(
            gap.get("linked_document_id")
        )

    return gaps


def get_knowledge_gaps(
    db,
    business_id: str
) -> list[dict]:

    def load(order_by: str) -> list[dict]:

        return (
            db
            .table("knowledge_gaps")
            .select("*")
            .eq("business_id", business_id)
            .order(order_by, desc=True)
            .limit(200)
            .execute()
            .data
        )

    try:

        gaps = load("last_seen_at")

    except Exception:

        # Before migration 012 is run.
        return load("created_at")

    return attach_linked_documents(db, business_id, gaps)


def update_knowledge_gap(
    db,
    gap_id: UUID,
    payload: KnowledgeGapUpdate,
    business_id: str
) -> dict | None:

    current = get_record(db, "knowledge_gaps", gap_id, business_id)

    if current is None:
        return None

    data = {"status": payload.status}

    # Before migration 012 a gap has no link.
    grouped = "question_key" in current

    if (
        grouped
        and payload.status == "resolved"
        and current["status"] != "resolved"
    ):

        document = (
            get_record(
                db,
                "knowledge_documents",
                payload.linked_document_id,
                business_id
            )
            if payload.linked_document_id else None
        )

        if document is None or document["status"] != "published":

            raise InvalidChange(
                "Choose the published document that "
                "answers this question."
            )

        data["linked_document_id"] = document["id"]

    result = (
        db
        .table("knowledge_gaps")
        .update(data)
        .eq("id", str(gap_id))
        .eq("business_id", business_id)
        .execute()
    )

    if not result.data:
        return None

    return attach_linked_documents(
        db, business_id, result.data
    )[0]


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
    user_id: str | None,
    expected_version: int | None = None
) -> dict | None:

    # The database keeps the previous version and
    # increases the version number (migration 005).
    data = payload.model_dump(
        mode="json",
        exclude_unset=True
    )

    data["updated_by"] = user_id

    return versioned_update(
        db,
        "knowledge_documents",
        document_id,
        business_id,
        data,
        expected_version
    )


# =========================================
# KNOWLEDGE WORKFLOW (v0.7 step 6)
# =========================================
# Drafts are kept apart from documents, so the
# published wording keeps serving customers until
# an owner or administrator publishes the draft.

PUBLISH_ROLES = ("owner", "admin")

DOCUMENT_FIELDS = ("category", "title", "keywords", "content")


class AlreadyExists(Exception):
    """There is one already. The message is safe to show."""


def get_knowledge_drafts(
    db,
    business_id: str
) -> list[dict]:

    result = (
        db
        .table("knowledge_drafts")
        .select("*")
        .eq("business_id", business_id)
        .order("updated_at", desc=True)
        .limit(200)
        .execute()
    )

    return result.data


def create_knowledge_draft(
    db,
    payload: KnowledgeDraftCreate,
    business_id: str
) -> dict | None:
    """
    Returns None if the document (or the gap) is
    not in this business. The database records the
    author and the document version (migration 012).
    """

    data = payload.model_dump(mode="json", exclude_none=True)

    data["business_id"] = business_id

    drafts = get_knowledge_drafts(db, business_id)

    if len(drafts) >= MAX_KNOWLEDGE_DRAFTS:

        raise AlreadyExists(
            f"There are already {MAX_KNOWLEDGE_DRAFTS} drafts "
            "waiting. Publish or discard some first."
        )

    if payload.document_id is not None:

        if get_record(
            db, "knowledge_documents",
            payload.document_id, business_id
        ) is None:
            return None

        if any(
            draft["document_id"] == str(payload.document_id)
            for draft in drafts
        ):

            raise AlreadyExists(
                "This document already has a draft. "
                "Open that draft to continue."
            )

    if payload.gap_id is not None:

        if get_record(
            db, "knowledge_gaps",
            payload.gap_id, business_id
        ) is None:
            return None

    result = (
        db
        .table("knowledge_drafts")
        .insert(data)
        .execute()
    )

    return result.data[0]


def update_knowledge_draft(
    db,
    draft_id: UUID,
    payload: KnowledgeDraftUpdate,
    business_id: str,
    expected_version: int | None = None
) -> dict | None:

    return versioned_update(
        db,
        "knowledge_drafts",
        draft_id,
        business_id,
        payload.model_dump(mode="json", exclude_unset=True),
        expected_version
    )


def delete_knowledge_draft(
    db,
    draft_id: UUID,
    business_id: str,
    user_id: str | None,
    role: str
) -> bool:
    """
    Discard a draft: its author, or an owner or
    administrator. False if there is no such draft.
    """

    draft = get_record(db, "knowledge_drafts", draft_id, business_id)

    if draft is None:
        return False

    if role not in PUBLISH_ROLES and (
        user_id is None or draft["author_id"] != user_id
    ):

        raise NotAllowed(
            "Only the person who wrote this draft, an owner "
            "or an administrator can discard it."
        )

    result = (
        db
        .table("knowledge_drafts")
        .delete()
        .eq("id", str(draft_id))
        .eq("business_id", business_id)
        .execute()
    )

    return bool(result.data)


def publish_knowledge_draft(
    db,
    draft_id: UUID,
    business_id: str,
    expected_draft_version: int | None,
    expected_document_version: int | None
) -> dict | None:
    """
    Copy a draft into its document and remove the
    draft, in one step (migration 012). Returns the
    published document, or None if the draft is gone.
    """

    try:

        result = db.rpc(
            "publish_knowledge_draft",
            {
                "target_business": business_id,
                "target_draft": str(draft_id),
                "expected_draft_version": expected_draft_version,
                "expected_document_version": expected_document_version,
            }
        ).execute()

    except Exception as error:

        code = getattr(error, "code", None)

        if code == "CS404":
            return None

        if code == "CS409":
            raise VersionConflict() from error

        raise

    rows = result.data

    if isinstance(rows, dict):
        return rows

    return rows[0] if rows else None


def get_knowledge_versions(
    db,
    document_id: UUID,
    business_id: str
) -> list[dict] | None:
    """Earlier versions, newest first. None if no such document."""

    if get_record(
        db, "knowledge_documents", document_id, business_id
    ) is None:
        return None

    result = (
        db
        .table("knowledge_document_versions")
        .select("*")
        .eq("document_id", str(document_id))
        .eq("business_id", business_id)
        .order("version", desc=True)
        .limit(100)
        .execute()
    )

    return result.data


def restore_knowledge_version(
    db,
    document_id: UUID,
    version: int,
    business_id: str,
    user_id: str | None,
    expected_version: int | None = None
) -> dict | None:
    """
    Roll a document back: publish the wording of an
    earlier version again. Recorded as a new version,
    so nothing is lost. Returns None if there is no
    such document.
    """

    current = get_record(
        db, "knowledge_documents", document_id, business_id
    )

    if current is None:
        return None

    found = (
        db
        .table("knowledge_document_versions")
        .select("*")
        .eq("document_id", str(document_id))
        .eq("business_id", business_id)
        .eq("version", version)
        .execute()
        .data
    )

    if not found:
        raise InvalidChange("That version does not exist.")

    earlier = found[0]

    # Only wording that was approved once.
    if earlier["status"] != "published":

        raise InvalidChange(
            "Only a version that was published can be restored."
        )

    data = {field: earlier[field] for field in DOCUMENT_FIELDS}

    data["status"] = "published"

    data["updated_by"] = user_id

    return versioned_update(
        db,
        "knowledge_documents",
        document_id,
        business_id,
        data,
        expected_version,
        current
    )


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

# The whole row is read, so a column from a later
# migration that has not been run yet is simply
# absent. BusinessSettingsResponse picks what is sent.


def get_business_settings(
    db,
    business_id: str
) -> dict | None:

    result = (
        db
        .table("businesses")
        .select("*")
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
    Permanently delete one customer's leads, support
    tickets and conversations. Alerts about them that
    were still waiting to be sent go with them
    (migration 013).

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


# =========================================
# TEAM (v0.7 step 7)
# =========================================
# The database decides who may do each of these
# (migration 013): only owners. Its error codes are
# turned into messages here.

class Conflict(Exception):
    """The change cannot be made as things stand. Safe to show."""


TEAM_ERRORS = {
    "CSOWN": Conflict(
        "A business needs at least one owner. Make someone "
        "else an owner first."
    ),
    "CSMEM": Conflict("That person is already a member."),
    "CSLIM": Conflict(
        "Too many invitations are waiting. Revoke some first."
    ),
    "23505": Conflict("That person has already been invited."),
}


def team_change(change):
    """Run a team change, naming what the database refused."""

    try:

        return change()

    except Exception as error:

        known = TEAM_ERRORS.get(getattr(error, "code", None))

        if known is not None:
            raise known from error

        raise


def get_memberships(db, user_id: str) -> list[dict]:

    return (
        db
        .from_("business_members")
        .select("business_id,role")
        .eq("user_id", user_id)
        .execute()
        .data
    )


def accept_invitations(db) -> int:
    """
    Turn the signed-in user's open invitations into
    memberships. Returns how many businesses were
    joined; 0 if that cannot be done (for example
    before migration 013 is run).
    """

    try:

        joined = db.rpc("accept_business_invitations", {}).execute().data

    except Exception:

        return 0

    return joined if isinstance(joined, int) else 0


def get_invitations(db, business_id: str) -> list[dict]:
    """Invitations still waiting, newest first."""

    result = (
        db
        .table("business_invitations")
        .select("*")
        .eq("business_id", business_id)
        .eq("status", "pending")
        .order("created_at", desc=True)
        .limit(50)
        .execute()
    )

    return result.data


def create_invitation(
    db,
    business_id: str,
    email: str,
    role: str
) -> dict:

    result = team_change(
        lambda: (
            db
            .table("business_invitations")
            .insert({
                "business_id": business_id,
                "email": email,
                "role": role,
            })
            .execute()
        )
    )

    return result.data[0]


def revoke_invitation(
    db,
    invitation_id: UUID,
    business_id: str
) -> dict | None:

    result = (
        db
        .table("business_invitations")
        .update({"status": "revoked"})
        .eq("id", str(invitation_id))
        .eq("business_id", business_id)
        .eq("status", "pending")
        .execute()
    )

    return result.data[0] if result.data else None


def update_member_role(
    db,
    business_id: str,
    user_id: UUID,
    role: str
) -> dict | None:

    result = team_change(
        lambda: (
            db
            .table("business_members")
            .update({"role": role})
            .eq("business_id", business_id)
            .eq("user_id", str(user_id))
            .execute()
        )
    )

    return result.data[0] if result.data else None


def remove_member(
    db,
    business_id: str,
    user_id: UUID
) -> bool:

    result = team_change(
        lambda: (
            db
            .table("business_members")
            .delete()
            .eq("business_id", business_id)
            .eq("user_id", str(user_id))
            .execute()
        )
    )

    return bool(result.data)


# =========================================
# PRIVACY REQUESTS (v0.7 step 7)
# =========================================

logger = logging.getLogger("corestore.business")


def sign_up_business(
    name: str,
    industry: str,
    email: str,
    website_origin: str | None,
    plan: str | None = None,
) -> dict:
    """
    Create a business and an owner invitation for
    the address, from the sign-up page (migrations
    016 and 017). Returns {new_business_id,
    new_slug, created}; created is False when the
    address had already signed up and the same
    business is returned instead. The plan, when
    given, is recorded with the business.
    """

    arguments = {
        "new_name": name,
        "new_industry": industry,
        "owner_email": email,
        "site_origin": website_origin,
        "plan": plan,
    }

    try:

        rows = (
            get_database()
            .rpc("sign_up_business", arguments)
            .execute()
            .data
        )

    except Exception as error:

        # PGRST202: no function takes these arguments,
        # which is the database before migration 017.
        # Sign the business up without the plan rather
        # than turn the person away.
        if getattr(error, "code", None) != "PGRST202":
            raise

        logger.warning(
            "sign_up_business has no plan argument yet: "
            "run migration 017. Signing up without it."
        )

        arguments.pop("plan")

        rows = (
            get_database()
            .rpc("sign_up_business", arguments)
            .execute()
            .data
        )

    if isinstance(rows, dict):
        return rows

    return rows[0]


def record_privacy_request(business_id: str, email: str) -> None:
    """A customer asks a business to delete their data."""

    get_database().rpc(
        "record_privacy_request",
        {
            "target_business": business_id,
            "request_email": email,
        }
    ).execute()


def get_privacy_requests(db, business_id: str) -> list[dict]:

    result = (
        db
        .table("privacy_requests")
        .select("*")
        .eq("business_id", business_id)
        .order("created_at", desc=True)
        .limit(100)
        .execute()
    )

    return result.data


def complete_privacy_request(
    db,
    request_id: UUID,
    business_id: str
) -> dict | None:
    """
    Approve a request: delete the customer's data and
    mark the request completed, in one step. Returns
    what was deleted, or None if no such request is
    waiting.
    """

    try:

        result = db.rpc(
            "complete_privacy_request",
            {
                "target_business": business_id,
                "target_request": str(request_id),
            }
        ).execute()

    except Exception as error:

        if getattr(error, "code", None) == "CS404":
            return None

        raise

    return result.data


def decline_privacy_request(
    db,
    request_id: UUID,
    business_id: str
) -> dict | None:

    result = (
        db
        .table("privacy_requests")
        .update({"status": "declined"})
        .eq("id", str(request_id))
        .eq("business_id", business_id)
        .eq("status", "pending")
        .execute()
    )

    return result.data[0] if result.data else None


# =========================================
# AUDIT LOG (v0.7 step 7)
# =========================================

def get_audit_log(
    db,
    business_id: str,
    limit: int,
    before: datetime | None = None
) -> list[dict]:
    """Newest first. `before`: entries older than this time."""

    query = (
        db
        .table("audit_logs")
        .select("*")
        .eq("business_id", business_id)
    )

    if before is not None:
        query = query.lt("created_at", before.isoformat())

    return (
        query
        .order("created_at", desc=True)
        .limit(limit)
        .execute()
        .data
    )
