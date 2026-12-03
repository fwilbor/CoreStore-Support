
from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    EmailStr,
    Field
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


# =========================================
# PUBLIC CREATION RECEIPT
# =========================================

class CreationReceipt(BaseModel):

    id: UUID

    status: str
