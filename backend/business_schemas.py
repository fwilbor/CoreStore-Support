
from datetime import datetime
from typing import Literal
from uuid import UUID

from typing import Annotated

from pydantic import (
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    StringConstraints,
    model_validator
)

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


class LeadResponse(LeadCreate):

    id: UUID

    business_id: UUID

    status: LeadStatus

    created_at: datetime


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

    id: UUID

    business_id: UUID

    status: TicketStatus

    created_at: datetime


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
# PUBLIC CREATION RECEIPT
# =========================================

class CreationReceipt(BaseModel):

    id: UUID

    status: str
