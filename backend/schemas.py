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

class ChatRequest(BaseModel):

    model_config = ConfigDict(extra="forbid")

    question: str = Field(
        min_length=1,
        max_length=2000,
        description="The customer's question."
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
