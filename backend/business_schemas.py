
from datetime import datetime
from typing import Literal
from uuid import UUID

from typing import Annotated

from zoneinfo import ZoneInfo

from pydantic import (
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    StringConstraints,
    field_validator,
    model_validator
)

import origins

from schemas import ChatTurn


LeadStatus = Literal[
    "new",
    "contacted",
    "qualified",
    "closed"
]


TicketStatus = Literal[
    "open",
    "in_progress",
    "resolved"
]


# =========================================
# CUSTOMER LEAD REQUEST
# =========================================

class LeadCreate(BaseModel):

    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True
    )

    name: str = Field(
        min_length=1,
        max_length=120
    )

    email: EmailStr

    interest: str = Field(
        min_length=1,
        max_length=500
    )

    consent: Literal[True]


# =========================================
# FOLLOW-UP TASKS (v0.7 step 3)
# =========================================

TaskStatus = Literal["pending", "in_progress", "done", "cancelled"]


class TaskResponse(BaseModel):
    """
    The follow-up for a lead or ticket (migration
    009). Created by the database with the record.
    """

    model_config = ConfigDict(extra="ignore")

    id: UUID

    lead_id: UUID | None = None

    ticket_id: UUID | None = None

    type: str

    status: TaskStatus

    due_at: datetime

    completed_at: datetime | None = None

    created_at: datetime


class TaskUpdate(BaseModel):

    model_config = ConfigDict(extra="forbid")

    status: TaskStatus


QualificationPriority = Literal["high", "medium", "low", "unassessed"]

OverridePriority = Literal["high", "medium", "low", "not_fit"]


class LeadQualificationResponse(BaseModel):
    """
    How a lead was scored (intake.py, migration 008).
    The score comes from fixed rules and is not a
    probability of a sale.
    """

    # The database may gain columns before this does.
    model_config = ConfigDict(extra="ignore")

    intent: str | None = None

    # The customer's own words. None = not stated.
    service_type: str | None = None

    timeline: str | None = None

    location: str | None = None

    budget: str | None = None

    evidence: dict = Field(default_factory=dict)

    rule_version: str

    # None when there was too little evidence
    score: int | None = None

    priority: QualificationPriority

    missing_fields: list[str] = Field(default_factory=list)

    # Set by a staff member. The original stays above.
    override_priority: OverridePriority | None = None

    override_reason: str | None = None

    overridden_by: UUID | None = None

    overridden_at: datetime | None = None


class LeadResponse(LeadCreate):

    # Stored records are not requests: new database
    # columns must not break reading them.
    model_config = ConfigDict(extra="ignore")

    id: UUID

    business_id: UUID

    status: LeadStatus

    created_at: datetime

    phone: str | None = None

    # web_form or assistant_callback
    source: str = "web_form"

    qualification: LeadQualificationResponse | None = None

    # The follow-up task, if there is one
    task: TaskResponse | None = None


class LeadQualificationOverride(BaseModel):
    """
    A staff member's own judgement of a lead's
    priority, with the reason. Send priority null
    to remove the override.
    """

    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True
    )

    priority: OverridePriority | None

    reason: str | None = Field(
        default=None,
        min_length=1,
        max_length=500
    )

    @model_validator(mode="after")
    def reason_goes_with_priority(self):

        if (self.priority is None) != (self.reason is None):

            raise ValueError(
                "Give a reason with a priority, and neither to "
                "remove the override."
            )

        return self


class LeadUpdate(BaseModel):

    model_config = ConfigDict(extra="forbid")

    status: LeadStatus


# =========================================
# CHAT TRANSCRIPT (IMP-015)
# =========================================

MAX_TRANSCRIPT_MESSAGES = 20

# Same message shape as chat history.
TranscriptMessage = ChatTurn


# =========================================
# SUPPORT TICKET REQUEST
# =========================================

class TicketCreate(BaseModel):

    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True
    )

    email: EmailStr

    subject: str = Field(
        min_length=1,
        max_length=150
    )

    description: str = Field(
        min_length=1,
        max_length=2000
    )

    consent: Literal[True]

    # Optional chat conversation shared by the
    # customer so staff have full context.
    transcript: list[TranscriptMessage] = Field(
        default_factory=list,
        max_length=MAX_TRANSCRIPT_MESSAGES
    )


class TicketResponse(TicketCreate):

    # See LeadResponse.
    model_config = ConfigDict(extra="ignore")

    id: UUID

    business_id: UUID

    status: TicketStatus

    created_at: datetime

    # The follow-up task, if there is one
    task: TaskResponse | None = None


class TicketUpdate(BaseModel):

    model_config = ConfigDict(extra="forbid")

    status: TicketStatus


# =========================================
# KNOWLEDGE GAPS (IMP-017)
# =========================================

KnowledgeGapStatus = Literal[
    "open",
    "resolved",
    "dismissed"
]


class KnowledgeGapResponse(BaseModel):

    id: UUID

    business_id: UUID

    question: str

    category: str

    status: KnowledgeGapStatus

    created_at: datetime


class KnowledgeGapUpdate(BaseModel):

    model_config = ConfigDict(extra="forbid")

    status: KnowledgeGapStatus


# =========================================
# SIGNED-IN ADMINISTRATOR (IMP-012)
# =========================================

class AdminProfileResponse(BaseModel):

    # None when signed in with the development token
    user_id: UUID | None

    auth_method: Literal["account", "development_token"]

    role: Literal["owner", "admin", "agent"]

    business_id: UUID

    business_name: str


class AdminBusinessResponse(BaseModel):
    """A business the signed-in user can manage."""

    business_id: UUID

    business_name: str

    role: Literal["owner", "admin", "agent"]


# =========================================
# KNOWLEDGE DOCUMENTS (v0.7)
# =========================================

MAX_KNOWLEDGE_DOCUMENTS = 200

KnowledgeCategory = Literal[
    "general",
    "services",
    "pricing",
    "onboarding",
    "privacy",
    "support",
    "other"
]

KnowledgeDocumentStatus = Literal[
    "draft",
    "published",
    "archived"
]

Keyword = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True,
        min_length=1,
        max_length=40
    )
]


class KnowledgeDocumentCreate(BaseModel):

    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True
    )

    title: str = Field(min_length=1, max_length=150)

    category: KnowledgeCategory

    keywords: list[Keyword] = Field(
        default_factory=list,
        max_length=20
    )

    content: str = Field(min_length=1, max_length=4000)

    # Only published documents reach customers.
    status: KnowledgeDocumentStatus = "published"


class KnowledgeDocumentUpdate(BaseModel):

    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True
    )

    title: str | None = Field(
        default=None, min_length=1, max_length=150
    )

    category: KnowledgeCategory | None = None

    keywords: list[Keyword] | None = Field(
        default=None, max_length=20
    )

    content: str | None = Field(
        default=None, min_length=1, max_length=4000
    )

    status: KnowledgeDocumentStatus | None = None

    @model_validator(mode="after")
    def require_a_change(self):

        if not self.model_fields_set:
            raise ValueError("Provide at least one field to change.")

        if any(
            getattr(self, field) is None
            for field in self.model_fields_set
        ):
            raise ValueError("Fields cannot be set to null.")

        return self


class KnowledgeDocumentResponse(BaseModel):

    id: UUID

    business_id: UUID

    ref: str

    title: str

    category: str

    keywords: list[str]

    content: str

    status: KnowledgeDocumentStatus

    version: int

    created_at: datetime

    updated_at: datetime


# =========================================
# BUSINESS PROFILE (v0.7)
# =========================================

ProductOrService = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True,
        min_length=1,
        max_length=120
    )
]

# Profile fields that may be empty (null).
NULLABLE_PROFILE_FIELDS = frozenset({"contact_email", "website"})


class BusinessProfileUpdate(BaseModel):

    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True
    )

    name: str | None = Field(
        default=None, min_length=1, max_length=120
    )

    industry: str | None = Field(
        default=None, min_length=1, max_length=120
    )

    description: str | None = Field(
        default=None, max_length=1000
    )

    products_and_services: list[ProductOrService] | None = Field(
        default=None, max_length=20
    )

    business_hours: str | None = Field(
        default=None, max_length=200
    )

    contact_email: EmailStr | None = None

    website: str | None = Field(
        default=None, max_length=200
    )

    pricing_policy: str | None = Field(
        default=None, max_length=500
    )

    tone: str | None = Field(
        default=None, max_length=200
    )

    escalation_policy: str | None = Field(
        default=None, max_length=500
    )

    @model_validator(mode="after")
    def require_a_change(self):

        if not self.model_fields_set:
            raise ValueError("Provide at least one field to change.")

        if any(
            getattr(self, field) is None
            for field in self.model_fields_set - NULLABLE_PROFILE_FIELDS
        ):
            raise ValueError("This field cannot be set to null.")

        return self


class BusinessProfileResponse(BaseModel):

    id: UUID

    name: str

    industry: str

    description: str

    products_and_services: list[str]

    business_hours: str

    contact_email: str | None

    website: str | None

    pricing_policy: str

    tone: str

    escalation_policy: str


# =========================================
# WEBSITE WIDGET AND SETTINGS (v0.7 step 4)
# =========================================

MAX_ALLOWED_WEBSITES = 20

MAX_SERVICE_AREAS = 50

WEEKDAYS = ("1", "2", "3", "4", "5", "6", "7")

ServiceArea = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=80)
]

AccentColor = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True,
        to_lower=True,
        pattern=r"^#[0-9a-fA-F]{6}$"
    )
]

ClockTime = Annotated[
    str,
    StringConstraints(pattern=r"^([01][0-9]|2[0-3]):[0-5][0-9]$")
]

# Settings that may be cleared (null).
NULLABLE_SETTINGS = frozenset({"widget_accent_color", "widget_greeting"})


class BusinessSettingsResponse(BaseModel):
    """Install details and settings (migrations 007 to 010)."""

    model_config = ConfigDict(extra="ignore")

    # The business's public address. Read only:
    # installed websites depend on it.
    slug: str

    # Websites allowed to embed the assistant.
    # Empty = not restricted yet.
    allowed_origins: list[str] = Field(default_factory=list)

    widget_accent_color: str | None = None

    widget_greeting: str | None = None

    timezone: str = "UTC"

    service_areas: list[str] = Field(default_factory=list)

    # Weekday ("1" Monday to "7" Sunday) to
    # [opens, closes]. Empty = Monday to Friday,
    # 09:00 to 17:00.
    follow_up_hours: dict[str, list[str]] = Field(default_factory=dict)


class BusinessSettingsUpdate(BaseModel):

    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True
    )

    allowed_origins: list[str] | None = Field(
        default=None, max_length=MAX_ALLOWED_WEBSITES
    )

    widget_accent_color: AccentColor | None = None

    widget_greeting: str | None = Field(
        default=None, min_length=1, max_length=300
    )

    timezone: str | None = Field(
        default=None, min_length=1, max_length=64
    )

    service_areas: list[ServiceArea] | None = Field(
        default=None, max_length=MAX_SERVICE_AREAS
    )

    follow_up_hours: dict[str, tuple[ClockTime, ClockTime]] | None = None

    @field_validator("allowed_origins")
    @classmethod
    def websites_are_origins(cls, value):
        """
        Each entry is a website's address without a
        path: https://www.example.com. Plain http is
        accepted for a local address only.
        """

        if value is None:
            return value

        cleaned = []

        for entry in value:

            origin = origins.clean_origin(entry)

            if origin is None:

                raise ValueError(
                    "Enter each website as https://www.example.com, "
                    "without anything after the domain."
                )

            if origin.startswith("http://") and not origins.is_local(origin):
                raise ValueError("Websites must use https.")

            if origin not in cleaned:
                cleaned.append(origin)

        return cleaned

    @field_validator("timezone")
    @classmethod
    def timezone_exists(cls, value):

        if value is None:
            return value

        try:

            ZoneInfo(value)

        except (KeyError, ValueError, OSError):

            raise ValueError(
                "Unknown timezone. Use a name such as America/Chicago."
            )

        return value

    @field_validator("service_areas")
    @classmethod
    def no_repeated_areas(cls, value):

        if value is None:
            return value

        unique = []

        for area in value:

            if area.casefold() not in (
                kept.casefold() for kept in unique
            ):
                unique.append(area)

        return unique

    @field_validator("follow_up_hours")
    @classmethod
    def hours_make_sense(cls, value):

        if value is None:
            return value

        for day, (opens, closes) in value.items():

            if day not in WEEKDAYS:
                raise ValueError("Days are numbered 1 (Monday) to 7 (Sunday).")

            if opens >= closes:
                raise ValueError("Closing time must be after opening time.")

        return value

    @model_validator(mode="after")
    def require_a_change(self):

        if not self.model_fields_set:
            raise ValueError("Provide at least one setting to change.")

        if any(
            getattr(self, field) is None
            for field in self.model_fields_set - NULLABLE_SETTINGS
        ):
            raise ValueError("This setting cannot be set to null.")

        return self


# =========================================
# PRIVACY (IMP-014)
# =========================================

class PrivacySettingsResponse(BaseModel):

    # Days customer records are kept before the
    # daily clean-up deletes them.
    retention_days: int


class PrivacySettingsUpdate(BaseModel):

    model_config = ConfigDict(extra="forbid")

    retention_days: int = Field(ge=30, le=1095)


class CustomerErasureRequest(BaseModel):

    model_config = ConfigDict(extra="forbid")

    email: EmailStr

    # Deleting is permanent, so it must be confirmed.
    confirm: Literal[True]


class CustomerErasureResponse(BaseModel):

    leads: int

    support_tickets: int


# =========================================
# OWNER ALERTS (v0.7 step 3)
# =========================================

NotificationState = Literal[
    "queued", "sending", "accepted", "delivered",
    "bounced", "failed", "unknown"
]

MAX_ALERT_RECIPIENTS = 10


class NotificationResponse(BaseModel):
    """
    One owner alert and what happened to it
    (migration 009). "accepted" means the email
    provider took it, not that it arrived.
    """

    model_config = ConfigDict(extra="ignore")

    id: UUID

    event_type: str

    lead_id: UUID | None = None

    ticket_id: UUID | None = None

    state: NotificationState

    attempts: int

    max_attempts: int

    next_attempt_at: datetime | None = None

    # A short code such as "no_recipients"
    error_code: str | None = None

    recipient_count: int | None = None

    created_at: datetime

    accepted_at: datetime | None = None

    delivered_at: datetime | None = None

    retried_at: datetime | None = None


class AlertSettingsResponse(BaseModel):

    # Empty = alerts go to the owners' sign-in emails.
    recipients: list[str]

    # False until the email settings are filled in
    # on the server (see notification_service.py).
    sending_configured: bool


class AlertSettingsUpdate(BaseModel):

    model_config = ConfigDict(extra="forbid")

    recipients: list[EmailStr] = Field(max_length=MAX_ALERT_RECIPIENTS)

    @model_validator(mode="after")
    def no_repeats(self):

        unique = []

        for address in self.recipients:

            address = address.strip().lower()

            if address not in unique:
                unique.append(address)

        self.recipients = unique

        return self


# =========================================
# PUBLIC CREATION RECEIPT
# =========================================

class CreationReceipt(BaseModel):

    id: UUID

    status: str
