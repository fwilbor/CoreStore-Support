
from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    EmailStr,
    Field
)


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


class TicketResponse(TicketCreate):

    id: UUID

    business_id: UUID

    status: TicketStatus

    created_at: datetime


class TicketUpdate(BaseModel):

    model_config = ConfigDict(extra="forbid")

    status: TicketStatus


# =========================================
# PUBLIC CREATION RECEIPT
# =========================================

class CreationReceipt(BaseModel):

    id: UUID

    status: str
