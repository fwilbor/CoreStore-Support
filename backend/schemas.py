from typing import Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_validator
)


# ==========================================
# 1. CUSTOMER REQUEST SCHEMA
# ==========================================

MAX_HISTORY_TURNS = 10


class ChatTurn(BaseModel):
    """One earlier message in the conversation."""

    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True
    )

    role: Literal["customer", "assistant"]

    text: str = Field(
        min_length=1,
        max_length=2000
    )


class ChatRequest(BaseModel):

    model_config = ConfigDict(extra="forbid")

    question: str = Field(
        min_length=1,
        max_length=2000,
        description="The customer's question."
    )

    # IMP-016: earlier turns, oldest first, so the
    # assistant can understand follow-up questions.
    history: list[ChatTurn] = Field(
        default_factory=list,
        max_length=MAX_HISTORY_TURNS,
        description="Earlier conversation turns."
    )

    @field_validator("question", mode="before")
    @classmethod
    def clean_question(cls, value):

        if isinstance(value, str):
            return value.strip()

        return value


# ==========================================
# 2. AI RESPONSE SCHEMA
# ==========================================

class AssistantResponse(BaseModel):

    model_config = ConfigDict(extra="forbid")

    answer: str

    category: Literal[
        "general",
        "services",
        "pricing",
        "onboarding",
        "privacy",
        "support",
        "other"
    ]

    requires_human: bool

    escalation_reason: str

    source_ids: list[str]

    # IMP-017: the customer asked for business
    # information the knowledge base lacks.
    knowledge_gap: bool


Intent = Literal[
    "information",
    "pricing",
    "purchase",
    "appointment",
    "callback",
    "support",
    "complaint",
    "other"
]


class StatedFacts(BaseModel):
    """
    Details the customer stated, quoted in their own
    words. Null when the customer has not said.
    The server keeps a value only if it really is a
    quote from the customer (intake.py).
    """

    model_config = ConfigDict(extra="forbid")

    service_type: str | None

    timeline: str | None

    location: str | None

    budget: str | None


class AssistantAnalysis(AssistantResponse):
    """What the AI model is asked to return (v0.7)."""

    intent: Intent

    facts: StatedFacts


LEGACY_FIELDS = tuple(AssistantResponse.model_fields)


# ==========================================
# 3. PUBLIC BUSINESS PROFILE
# ==========================================

class BusinessResponse(BaseModel):

    business_name: str

    industry: str

    description: str

    products_and_services: list[str]

    business_hours: str

    website: str | None = None


# ==========================================
# 4. HEALTH CHECK SCHEMA
# ==========================================

class HealthResponse(BaseModel):

    status: str

    version: str

    business: str

    knowledge_documents: int
