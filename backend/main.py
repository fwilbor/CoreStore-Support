import asyncio
import logging
import os

from contextlib import asynccontextmanager

from fastapi import BackgroundTasks, Depends, FastAPI

from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from assistant import ask_assistant

from schemas import (
    ChatRequest,
    AssistantResponse,
    BusinessResponse,
    HealthResponse
)
from business_routes import (
    log_knowledge_gap,
    router as business_router
)

import api_errors
import config_check
import notification_service
import retention
import tenant_service
import worker

from database import get_database
from origins import DEFAULT_ORIGINS, allowed_origins
from public_routes import router as public_router
from signup_routes import router as signup_router
from webhook_routes import router as webhook_router
from rate_limit import limit_chat
from tenant_service import Tenant, get_tenant


logger = logging.getLogger("corestore")


def show_logs() -> None:
    """
    Print CoreStore's own log lines (requests,
    limits, AI allowance, warnings) beside the web
    server's. Without this only warnings appear.
    """

    if not logger.handlers:

        handler = logging.StreamHandler()

        handler.setFormatter(logging.Formatter(
            "%(asctime)s %(levelname)s %(name)s %(message)s"
        ))

        logger.addHandler(handler)

    logger.setLevel(logging.INFO)


# ==========================================
# 1. APPLICATION LIFECYCLE
# ==========================================

VERSION = "0.7.0"


@asynccontextmanager
async def lifespan(app: FastAPI):

    # Business profiles and knowledge are loaded
    # from the database per request (see
    # tenant_service.py). The bundled JSON files
    # are the fallback for the default business,
    # so they are validated at startup.
    business, knowledge_base = (
        tenant_service.bundled_configuration()
    )

    # Prevent business data mismatches
    if (
        business["business_name"]
        != knowledge_base["business_name"]
    ):
        raise RuntimeError(
            "Business profile and knowledge "
            "base do not match."
        )

    show_logs()

    # In production, unsafe settings stop the backend
    # from starting: the development token, websites
    # that are not https, missing secrets (AT-27).
    # See config_check.py. Local development is not
    # affected.
    config_check.enforce()

    if config_check.production_mode():

        for note in config_check.advice():
            logger.warning("Configuration: %s", note)

    # IMP-014: delete expired customer records daily.
    retention_task = (
        asyncio.create_task(retention.run_daily())
        if retention.job_enabled() else None
    )

    # Owner alerts are sent by worker.py, a separate
    # process. For local development the API can do
    # it itself: CORESTORE_ALERT_WORKER=inline.
    alert_task = None

    if worker.inline_enabled():

        missing = notification_service.missing_settings()

        if missing:

            logger.warning(
                "Alerts are not being sent. Set in backend/.env: %s",
                ", ".join(missing)
            )

        else:

            alert_task = asyncio.create_task(worker.run_inline())

    print("CoreStore Support API initialized.")

    yield

    if retention_task:
        retention_task.cancel()

    if alert_task:
        alert_task.cancel()

    print("CoreStore Support API shutting down.")


# ==========================================
# 2. INITIALIZE FASTAPI
# ==========================================

app = FastAPI(

    title="CoreStore Support API",

    description=(
        "A configurable AI customer support "
        "platform for small businesses."
    ),

    version=VERSION,

    lifespan=lifespan
)

app.include_router(business_router)

# Self-service sign-up: before the public router,
# whose addresses start with a business locator.
app.include_router(signup_router)

# Version 1 of the public customer API, with
# visitor sessions and the standard error format.
app.include_router(public_router)

# Delivery reports from the email provider.
app.include_router(webhook_router)

api_errors.install(app)



# ==========================================
# 3. CORS CONFIGURATION
# ==========================================

# Websites allowed to call this API from a browser.
# Set CORESTORE_ALLOWED_ORIGINS (comma-separated)
# when deploying; the default is local development.
# See origins.py.

origins = allowed_origins()

app.add_middleware(

    CORSMiddleware,

    allow_origins=origins,

    allow_credentials=False,

    allow_methods=["GET", "POST", "PATCH", "DELETE"],

    allow_headers=[
        "Content-Type",
        "Authorization",
        # Business choice for users in several
        # businesses (see auth.py)
        "X-CoreStore-Business",
        # One lead or ticket per request, even if it
        # is sent twice (public_routes.py)
        "Idempotency-Key",
        # The website a widget is embedded in
        # (origins.py)
        "X-CoreStore-Embed-Origin",
        # The version an edit was based on
        # (business_routes.py)
        "If-Match"
    ],

    expose_headers=[
        "Idempotency-Replayed", "Retry-After", "X-Next-Cursor"
    ]
)


# ==========================================
# 4. APPLICATION INFORMATION
# ==========================================

@app.get("/")
def root():

    return {
        "application": "CoreStore Support",
        "version": VERSION,
        "message": (
            "The Core of Your Business, "
            "Powered by AI."
        ),
        "documentation": "/docs"
    }


# ==========================================
# 5. HEALTH CHECK
# ==========================================

@app.get(
    "/health",
    response_model=HealthResponse
)
def health():

    # Reports the default business. If it cannot be
    # loaded, the bundled configuration is reported
    # so the health check itself never fails.
    business_id = tenant_service.default_business_id()

    try:

        tenant = tenant_service.load_tenant(business_id)

    except Exception:

        tenant = tenant_service.bundled_tenant(business_id or "")

    return HealthResponse(
        status="healthy",
        version=VERSION,
        business=tenant.business["business_name"],
        knowledge_documents=len(
            tenant.knowledge_base["documents"]
        )
    )


# Can the backend do its work right now? For the
# host's readiness check and for monitoring. Says
# only yes or no.

@app.get("/ready")
def ready():

    try:

        (
            get_database()
            .table("businesses")
            .select("id")
            .limit(1)
            .execute()
        )

    except Exception as error:

        logger.warning(
            "Readiness check failed: %s",
            type(error).__name__
        )

        return JSONResponse(
            status_code=503,
            content={"status": "unavailable"}
        )

    return {"status": "ready"}


# ==========================================
# 6. PUBLIC BUSINESS PROFILE
# ==========================================

@app.get(
    "/api/business",
    response_model=BusinessResponse
)
def get_business(tenant: Tenant = Depends(get_tenant)):

    business = tenant.business

    return BusinessResponse(
        business_name=business["business_name"],
        industry=business["industry"],
        description=business["description"],
        products_and_services=(
            business["products_and_services"]
        ),
        business_hours=business["business_hours"],
        website=business.get("website")
    )


# ==========================================
# 7. AI CUSTOMER SUPPORT ENDPOINT
# ==========================================

@app.post(
    "/api/chat",
    response_model=AssistantResponse,
    dependencies=[Depends(limit_chat)]
)
def chat(
    payload: ChatRequest,
    background_tasks: BackgroundTasks,
    tenant: Tenant = Depends(get_tenant)
):

    response = ask_assistant(
        question=payload.question,
        business=tenant.business,
        knowledge_base=tenant.knowledge_base,
        history=payload.history,
        business_id=tenant.business_id
    )

    # IMP-017: record unanswered questions after
    # the response is sent, without delaying it.
    if response.knowledge_gap:

        background_tasks.add_task(
            log_knowledge_gap,
            payload.question,
            response.category,
            tenant.business_id
        )

    return response
