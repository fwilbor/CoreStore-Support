"""
CoreStore Support: public customer API, version 1.

    POST /api/v1/public/{locator}/sessions
    POST /api/v1/public/{locator}/chat
    POST /api/v1/public/{locator}/leads
    POST /api/v1/public/{locator}/tickets

{locator} is the business's slug (or its ID, or
"default"). A visitor first opens a session, then
sends the session token with every other request:

    Authorization: Bearer <session_token>

The token must belong to the business in the
address. The assistant's context comes from the
conversation stored on the server (sessions.py).

The assistant never creates anything. It may
PROPOSE a callback or a support request; the
customer reviews the form and confirms. Leads and
tickets need an Idempotency-Key header, so a request
sent twice creates one record.

Errors use the standard format in api_errors.py.
"""

import logging

from datetime import datetime
from uuid import UUID

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    Header,
    Request,
    Response
)
from fastapi.security import (
    HTTPAuthorizationCredentials,
    HTTPBearer,
)
from pydantic import (
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    ValidationError,
    field_validator
)
from typing import Literal

import assistant
import business_service
import intake
import intake_service
import rate_limit
import sessions
import widget_sightings

from api_errors import ApiError
from business_routes import log_knowledge_gap
from business_schemas import CreationReceipt
from origins import (
    EMBED_ORIGIN_HEADER,
    clean_origin,
    embed_allowed_for,
    origin_allowed_for,
)
from schemas import (
    AssistantResponse,
    BusinessResponse,
    ChatTurn,
    Intent
)
from tenant_service import (
    Tenant,
    TenantNotFound,
    TenantUnavailable,
    load_tenant_by_locator
)


logger = logging.getLogger("corestore.public")

router = APIRouter(prefix="/api/v1/public/{locator}")

bearer = HTTPBearer(auto_error=False)

AI_NOTICE = (
    "You are chatting with an AI assistant. It can make "
    "mistakes. Please don't share passwords, payment card "
    "details or other sensitive information."
)

AI_NOTICE_VERSION = "2026-12-02"


# =========================================
# REQUEST AND RESPONSE SHAPES
# =========================================

class SessionResponse(BaseModel):

    session_token: str

    conversation_id: UUID

    expires_at: datetime

    # Seconds without a message before the session ends
    idle_timeout_seconds: int

    business: BusinessResponse

    notice: str

    notice_version: str


class WidgetConfigResponse(BaseModel):
    """What the website widget needs before it is opened."""

    business_name: str

    # #rrggbb, or None for the standard colour
    accent_color: str | None = None

    # None = the standard welcome
    greeting: str | None = None

    notice: str


class ChatMessageRequest(BaseModel):

    model_config = ConfigDict(extra="forbid")

    # Chosen by the browser for each new message. A
    # repeat of the same ID returns the same answer
    # without asking the assistant again.
    message_id: UUID

    question: str = Field(min_length=1, max_length=2000)

    @field_validator("question", mode="before")
    @classmethod
    def clean_question(cls, value):

        return value.strip() if isinstance(value, str) else value


class FactResponse(BaseModel):
    """Something the customer stated, in their words."""

    value: str

    # The customer message it was quoted from
    sequence_no: int

    provenance: Literal["customer_stated"] = "customer_stated"


class ProposedAction(BaseModel):
    """
    Something the customer may choose to do next.
    Nothing happens until they confirm the form.
    """

    type: Literal["request_callback", "create_support_ticket"]

    # Sent back with the lead so the details the
    # assistant understood are attached to it.
    proposal_id: UUID | None = None

    requires_confirmation: Literal[True] = True

    expires_in_seconds: int | None = None

    # Starting values for the form, editable.
    prefill: dict[str, str] = Field(default_factory=dict)


class ChatResponse(AssistantResponse):

    intent: Intent = "other"

    # Every fact name is present. None = not stated.
    extracted_facts: dict[str, FactResponse | None] = Field(
        default_factory=dict
    )

    # Details not yet stated, when the customer wants
    # to be contacted.
    missing_fields: list[str] = Field(default_factory=list)

    proposed_actions: list[ProposedAction] = Field(default_factory=list)


class PublicLeadCreate(BaseModel):

    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True
    )

    name: str = Field(min_length=1, max_length=120)

    email: EmailStr

    # Optional. Digits with the usual punctuation.
    phone: str | None = Field(
        default=None,
        min_length=5,
        max_length=30,
        pattern=r"^\+?[0-9][0-9 ().\-]*$"
    )

    interest: str = Field(min_length=1, max_length=500)

    # Agreement to be contacted about this request.
    consent: Literal[True]

    # A separate, optional choice. Off unless chosen.
    marketing_consent: bool = False

    # From the assistant's callback proposal, if the
    # form was opened from one.
    proposal_id: UUID | None = None

    @field_validator("phone", mode="before")
    @classmethod
    def empty_phone_is_no_phone(cls, value):

        if isinstance(value, str) and not value.strip():
            return None

        return value


IdempotencyKey = Header(
    alias="Idempotency-Key",
    min_length=8,
    max_length=200,
    description=(
        "Chosen by the browser for each new request. Sending "
        "the same key and body again returns the same receipt."
    )
)

PROPOSAL_SECONDS = 15 * 60


class PublicTicketCreate(BaseModel):

    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True
    )

    email: EmailStr

    subject: str = Field(min_length=1, max_length=150)

    description: str = Field(min_length=1, max_length=2000)

    consent: Literal[True]

    # The customer chooses to share the conversation.
    # The server attaches its own copy.
    attach_transcript: bool = False


# =========================================
# WHICH BUSINESS, WHICH SESSION
# =========================================

class PublicSession:
    """A verified visitor session with one business."""

    def __init__(self, tenant: Tenant, conversation_id: str):

        self.tenant = tenant

        self.conversation_id = conversation_id


def get_public_tenant(locator: str) -> Tenant:

    try:

        return load_tenant_by_locator(locator)

    except TenantNotFound:

        raise ApiError(404, "BUSINESS_NOT_FOUND", "Business not found.")

    except TenantUnavailable:

        raise ApiError(
            503,
            "UNAVAILABLE",
            "This business is temporarily unavailable."
        )


def session_expired() -> ApiError:

    return ApiError(
        401,
        "SESSION_EXPIRED",
        "Your session has ended. Please start a new one.",
        headers={"WWW-Authenticate": "Bearer"}
    )


def get_public_session(
    tenant: Tenant = Depends(get_public_tenant),
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
) -> PublicSession:

    if credentials is None or not credentials.credentials:

        raise ApiError(
            401,
            "SESSION_REQUIRED",
            "Start a session first.",
            headers={"WWW-Authenticate": "Bearer"}
        )

    try:

        claims = sessions.read_token(credentials.credentials)

    except RuntimeError:

        raise ApiError(
            503, "UNAVAILABLE", "Sessions are temporarily unavailable."
        )

    # A token for one business is no use at another
    # business's address.
    if claims is None or claims.business_id != tenant.business_id:
        raise session_expired()

    return PublicSession(tenant, claims.conversation_id)


def limited(wait: int, message: str) -> ApiError:

    return ApiError(
        429,
        "RATE_LIMITED",
        message,
        headers={"Retry-After": str(wait)}
    )


def public_profile(tenant: Tenant) -> BusinessResponse:

    business = tenant.business

    return BusinessResponse(
        business_name=business["business_name"],
        industry=business["industry"],
        description=business["description"],
        products_and_services=business["products_and_services"],
        business_hours=business["business_hours"],
        website=business.get("website")
    )


def check_website(request: Request, tenant: Tenant) -> None:
    """
    Refuse websites the business has not allowed:
    both the page making the request and, for the
    widget, the page it is embedded in.
    """

    if not origin_allowed_for(
        request.headers.get("origin"),
        tenant.allowed_origins
    ) or not embed_allowed_for(
        request.headers.get(EMBED_ORIGIN_HEADER),
        tenant.allowed_origins
    ):

        raise ApiError(
            403,
            "ORIGIN_NOT_ALLOWED",
            "This website is not allowed to use this assistant."
        )


# =========================================
# WEBSITE WIDGET (v0.7 step 4)
# =========================================
# Read by the widget when a page loads, to draw its
# launcher in the business's colour. No session or
# conversation is created until a visitor opens it.

@router.get(
    "/widget",
    response_model=WidgetConfigResponse
)
def widget_config(
    request: Request,
    background: BackgroundTasks,
    tenant: Tenant = Depends(get_public_tenant)
):

    check_website(request, tenant)

    # The owner's "is it installed?" signal: noted
    # after the reply, only for a listed website
    # (migration 015).
    embedded_in = clean_origin(
        request.headers.get(EMBED_ORIGIN_HEADER)
    )

    if (
        embedded_in in tenant.allowed_origins
        and widget_sightings.worth_noting(
            tenant.business_id, embedded_in
        )
    ):
        background.add_task(
            widget_sightings.note, tenant.business_id, embedded_in
        )

    return WidgetConfigResponse(
        business_name=tenant.business["business_name"],
        accent_color=tenant.accent_color,
        greeting=tenant.greeting,
        notice=AI_NOTICE
    )


# =========================================
# OPEN A SESSION
# =========================================

@router.post(
    "/sessions",
    response_model=SessionResponse,
    status_code=201
)
def open_session(
    request: Request,
    tenant: Tenant = Depends(get_public_tenant)
):

    wait = rate_limit.session_start_limiter.hit(
        rate_limit.client_address(request)
    )

    if wait:
        raise limited(wait, "Too many new sessions. Try again later.")

    check_website(request, tenant)

    try:

        conversation = sessions.start_conversation(
            tenant.business_id
        )

        token = sessions.issue_token(
            conversation["id"],
            tenant.business_id,
            conversation["expires_at"]
        )

    except Exception as error:

        logger.warning(
            "Session could not be started: %s",
            type(error).__name__
        )

        raise ApiError(
            503, "UNAVAILABLE", "Sessions are temporarily unavailable."
        )

    return SessionResponse(
        session_token=token,
        conversation_id=conversation["id"],
        expires_at=conversation["expires_at"],
        idle_timeout_seconds=sessions.IDLE_SECONDS,
        business=public_profile(tenant),
        notice=AI_NOTICE,
        notice_version=AI_NOTICE_VERSION
    )


# =========================================
# CHAT
# =========================================

def limit_session_chat(
    request: Request,
    session: PublicSession = Depends(get_public_session)
) -> None:

    business_id = session.tenant.business_id

    checks = (
        (
            rate_limit.session_chat_limiter,
            session.conversation_id,
            "Too many messages. Please wait a moment."
        ),
        (
            rate_limit.visitor_business_chat_limiter,
            f"{rate_limit.client_address(request)}|{business_id}",
            "Too many messages. Please wait a moment."
        ),
        (
            rate_limit.business_chat_limiter,
            business_id,
            "The assistant is busy. Please try again later."
        ),
    )

    # One question to the shared counters for all three.
    refused = rate_limit.hit_all(
        [(limiter, key) for limiter, key, _ in checks]
    )

    if refused:

        index, wait = refused

        raise limited(wait, checks[index][2])


@router.post(
    "/chat",
    response_model=ChatResponse,
    dependencies=[Depends(limit_session_chat)]
)
def chat(
    payload: ChatMessageRequest,
    background_tasks: BackgroundTasks,
    session: PublicSession = Depends(get_public_session)
):

    tenant = session.tenant

    try:

        turn = sessions.begin_turn(
            session.conversation_id,
            tenant.business_id,
            payload.message_id,
            payload.question
        )

    except Exception as error:

        logger.warning(
            "Chat turn could not be started: %s",
            type(error).__name__
        )

        raise ApiError(
            503, "UNAVAILABLE", "The assistant is temporarily unavailable."
        )

    status = turn.get("status")

    if status in ("not_found", "expired"):
        raise session_expired()

    if status == "full":

        raise ApiError(
            409,
            "CONVERSATION_FULL",
            "This conversation has reached its limit. "
            "Please start a new one."
        )

    if status == "duplicate":

        # The same message sent again: return the
        # answer already given, at no further cost.
        try:

            return ChatResponse(**turn["response"])

        except (TypeError, ValidationError):

            raise ApiError(
                409,
                "MESSAGE_IN_PROGRESS",
                "This message is still being answered."
            )

    if status != "new":

        raise ApiError(
            503, "UNAVAILABLE", "The assistant is temporarily unavailable."
        )

    # Context comes from the server's own copy of the
    # conversation, never from the browser.
    earlier_messages = turn.get("history") or []

    history = [
        ChatTurn(
            role=earlier["role"],
            text=earlier["text"][:sessions.MAX_TURN_TEXT]
        )
        for earlier in earlier_messages
    ]

    known = intake.clean_intake(turn.get("intake"))

    result = assistant.analyze(
        question=payload.question,
        business=tenant.business,
        knowledge_base=tenant.knowledge_base,
        history=history,
        known_facts={
            name: fact["value"]
            for name, fact in known.get("facts", {}).items()
        },
        business_id=tenant.business_id
    )

    response, understood = build_chat_response(
        result.response,
        payload.question,
        turn["sequence_no"],
        earlier_messages,
        known,
        session
    )

    try:

        sessions.complete_turn(
            session.conversation_id,
            tenant.business_id,
            turn["sequence_no"],
            response.model_dump(mode="json"),
            understood
        )

    except Exception as error:

        # The customer still gets the answer. Only the
        # context for their next message is affected.
        logger.warning(
            "Answer could not be stored: %s",
            type(error).__name__
        )

    if response.knowledge_gap:

        background_tasks.add_task(
            log_knowledge_gap,
            payload.question,
            response.category,
            tenant.business_id
        )

    if result.tokens_in is not None and result.tokens_out is not None:

        background_tasks.add_task(
            record_usage,
            tenant.business_id,
            session.conversation_id,
            result.model,
            result.tokens_in,
            result.tokens_out
        )

    return response


def record_usage(
    business_id: str,
    conversation_id: str,
    model: str,
    tokens_in: int,
    tokens_out: int
) -> None:
    """Background task: never fails the chat."""

    try:

        intake_service.record_usage(
            business_id, conversation_id, model, tokens_in, tokens_out
        )

    except Exception as error:

        logger.warning(
            "Token use could not be recorded: %s",
            type(error).__name__
        )


def build_chat_response(
    analysis,
    question: str,
    sequence_no: int,
    earlier_messages: list[dict],
    known: dict,
    session: PublicSession
) -> tuple[ChatResponse, dict]:
    """
    Turn the AI model's suggestion into the answer
    sent to the customer.

    The model suggests an intent and quotes facts.
    The server keeps only facts the customer really
    wrote, and decides which actions to offer. Returns
    the response and the updated intake.
    """

    customer_messages = [
        (earlier["sequence_no"], earlier["text"])
        for earlier in earlier_messages
        if earlier.get("role") == "customer"
        and isinstance(earlier.get("sequence_no"), int)
    ]

    customer_messages.append((sequence_no, question))

    suggested = getattr(analysis, "facts", None)

    understood = intake.merge_intake(
        known,
        intake.validate_facts(
            suggested.model_dump() if suggested else {},
            customer_messages
        ),
        getattr(analysis, "intent", "other"),
        sequence_no
    )

    intent = getattr(analysis, "intent", "other")

    actions = []

    wants_contact = intent in intake.CONTACT_INTENTS

    if wants_contact:

        try:

            proposal_id = intake_service.create_proposal(
                session.conversation_id,
                session.tenant.business_id,
                understood
            )

            actions.append(ProposedAction(
                type="request_callback",
                proposal_id=proposal_id,
                expires_in_seconds=PROPOSAL_SECONDS,
                prefill={
                    "interest": intake.interest_summary(
                        understood, question
                    ),
                }
            ))

        except Exception as error:

            # No proposal: the customer can still use
            # the ordinary contact form.
            logger.warning(
                "Callback proposal could not be stored: %s",
                type(error).__name__
            )

    elif intent in intake.SUPPORT_INTENTS or analysis.requires_human:

        actions.append(ProposedAction(
            type="create_support_ticket",
            prefill={"description": question[:sessions.MAX_TURN_TEXT]}
        ))

    facts = understood.get("facts", {})

    response = ChatResponse(
        answer=analysis.answer,
        category=analysis.category,
        requires_human=analysis.requires_human,
        escalation_reason=analysis.escalation_reason,
        source_ids=analysis.source_ids,
        knowledge_gap=analysis.knowledge_gap,
        intent=intent,
        extracted_facts={
            name: (
                FactResponse(**facts[name]) if name in facts else None
            )
            for name in intake.FACT_NAMES
        },
        missing_fields=(
            intake.missing_fields(understood) if wants_contact else []
        ),
        proposed_actions=actions
    )

    return response, understood


# =========================================
# CONTACT REQUESTS
# =========================================

def limit_session_submissions(
    request: Request,
    session: PublicSession = Depends(get_public_session)
) -> None:

    checks = (
        (rate_limit.session_submission_limiter, session.conversation_id),
        (rate_limit.submission_limiter, rate_limit.client_address(request)),
    )

    for limiter, key in checks:

        wait = limiter.hit(key)

        if wait:

            raise limited(
                wait, "Too many requests. Please try again later."
            )


def receipt_for(outcome, response: Response) -> CreationReceipt:
    """
    Turn the result of create_public_lead or
    create_public_ticket into a receipt or an error.
    """

    status = outcome.get("status") if isinstance(outcome, dict) else None

    if status in ("expired", "not_found"):
        raise session_expired()

    if status == "conflict":

        raise ApiError(
            409,
            "IDEMPOTENCY_CONFLICT",
            "This request key was already used for a different request."
        )

    if status == "proposal_invalid":
        raise proposal_invalid()

    if status not in ("created", "replayed"):
        raise RuntimeError("Unexpected result.")

    if status == "replayed":

        # The same request sent again: the original
        # receipt, and nothing new was created.
        response.headers["Idempotency-Replayed"] = "true"

    return CreationReceipt(**outcome["receipt"])


def proposal_invalid() -> ApiError:

    return ApiError(
        409,
        "PROPOSAL_INVALID",
        "This request has expired or was already sent. "
        "Please send the form again."
    )


@router.post(
    "/leads",
    response_model=CreationReceipt,
    status_code=201,
    dependencies=[Depends(limit_session_submissions)]
)
def submit_lead(
    payload: PublicLeadCreate,
    response: Response,
    idempotency_key: str = IdempotencyKey,
    session: PublicSession = Depends(get_public_session)
):

    tenant = session.tenant

    try:

        understood = {}

        if payload.proposal_id is not None:

            understood = intake_service.get_proposal_intake(
                payload.proposal_id,
                session.conversation_id,
                tenant.business_id
            )

            if understood is None:
                raise proposal_invalid()

        # Fixed rules, never the AI model (intake.py).
        qualification = intake.qualify(
            understood,
            tenant.business,
            tenant.knowledge_base,
            tenant.service_areas,
            has_phone=payload.phone is not None
        )

        outcome = intake_service.submit_lead(
            conversation_id=session.conversation_id,
            business_id=tenant.business_id,
            idempotency_key=idempotency_key,
            body=payload.model_dump(mode="json"),
            lead={
                "name": payload.name,
                "email": str(payload.email),
                "phone": payload.phone,
                "interest": payload.interest,
            },
            qualification=qualification,
            proposal_id=payload.proposal_id,
            marketing_consent=payload.marketing_consent
        )

        return receipt_for(outcome, response)

    except ApiError:

        raise

    except Exception as error:

        logger.warning(
            "Lead could not be created: %s", type(error).__name__
        )

        raise ApiError(503, "UNAVAILABLE", "Unable to submit lead.")


@router.post(
    "/tickets",
    response_model=CreationReceipt,
    status_code=201,
    dependencies=[Depends(limit_session_submissions)]
)
def submit_ticket(
    payload: PublicTicketCreate,
    response: Response,
    idempotency_key: str = IdempotencyKey,
    session: PublicSession = Depends(get_public_session)
):

    try:

        outcome = intake_service.submit_ticket(
            conversation_id=session.conversation_id,
            business_id=session.tenant.business_id,
            idempotency_key=idempotency_key,
            body=payload.model_dump(mode="json"),
            ticket={
                "email": str(payload.email),
                "subject": payload.subject,
                "description": payload.description,
            },
            attach_transcript=payload.attach_transcript
        )

        return receipt_for(outcome, response)

    except ApiError:

        raise

    except Exception as error:

        logger.warning(
            "Ticket could not be created: %s", type(error).__name__
        )

        raise ApiError(
            503, "UNAVAILABLE", "Unable to submit support request."
        )


# =========================================
# PRIVACY REQUESTS (v0.7 step 7)
# =========================================
# A customer asks the business to delete their
# information. The answer is always the same, so it
# says nothing about whether the business holds
# anything for that address. Nothing is deleted
# here: an owner or administrator checks the request
# first (see business_routes.py).

class PrivacyRequestCreate(BaseModel):

    model_config = ConfigDict(extra="forbid")

    email: EmailStr


class PrivacyRequestReceipt(BaseModel):

    status: Literal["received"] = "received"


@router.post(
    "/privacy-requests",
    response_model=PrivacyRequestReceipt,
    status_code=202
)
def request_deletion(
    payload: PrivacyRequestCreate,
    request: Request,
    tenant: Tenant = Depends(get_public_tenant)
):

    check_website(request, tenant)

    wait = rate_limit.privacy_request_limiter.hit(
        rate_limit.client_address(request)
    ) or rate_limit.business_privacy_request_limiter.hit(
        tenant.business_id
    )

    if wait:
        raise limited(wait, "Too many requests. Try again later.")

    try:

        business_service.record_privacy_request(
            tenant.business_id,
            str(payload.email)
        )

    except Exception as error:

        logger.warning(
            "Privacy request not recorded: %s",
            type(error).__name__
        )

        raise ApiError(
            503,
            "UNAVAILABLE",
            "Your request could not be recorded. Please try again."
        )

    return PrivacyRequestReceipt()
