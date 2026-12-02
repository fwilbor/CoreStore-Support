from contextlib import asynccontextmanager

from fastapi import BackgroundTasks, FastAPI, Request

from fastapi.middleware.cors import CORSMiddleware

from assistant import (
    ask_assistant,
    load_business_config
)

from knowledge_service import load_knowledge_base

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


# ==========================================
# 1. APPLICATION LIFECYCLE
# ==========================================

VERSION = "0.6.0"


@asynccontextmanager
async def lifespan(app: FastAPI):

    # Load business information at startup
    business = load_business_config()

    knowledge_base = load_knowledge_base()

    # Prevent business data mismatches
    if (
        business["business_name"]
        != knowledge_base["business_name"]
    ):
        raise RuntimeError(
            "Business profile and knowledge "
            "base do not match."
        )

    # Store configuration in application state
    app.state.business = business

    app.state.knowledge_base = knowledge_base

    print("CoreStore Support API initialized.")

    yield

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



# ==========================================
# 3. CORS CONFIGURATION
# ==========================================

origins = [
    "http://localhost:5173",
    "http://127.0.0.1:5173",
    "http://localhost:3000"
]

app.add_middleware(

    CORSMiddleware,

    allow_origins=origins,

    allow_credentials=False,

    allow_methods=["GET", "POST", "PATCH"],

    allow_headers=["Content-Type", "Authorization"]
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
def health(request: Request):

    business = request.app.state.business

    knowledge_base = (
        request.app.state.knowledge_base
    )

    return HealthResponse(
        status="healthy",
        version=VERSION,
        business=business["business_name"],
        knowledge_documents=len(
            knowledge_base["documents"]
        )
    )


# ==========================================
# 6. PUBLIC BUSINESS PROFILE
# ==========================================

@app.get(
    "/api/business",
    response_model=BusinessResponse
)
def get_business(request: Request):

    business = request.app.state.business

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
    response_model=AssistantResponse
)
def chat(
    payload: ChatRequest,
    request: Request,
    background_tasks: BackgroundTasks
):

    business = request.app.state.business

    knowledge_base = (
        request.app.state.knowledge_base
    )

    response = ask_assistant(
        question=payload.question,
        business=business,
        knowledge_base=knowledge_base,
        history=payload.history
    )

    # IMP-017: record unanswered questions after
    # the response is sent, without delaying it.
    if response.knowledge_gap:

        background_tasks.add_task(
            log_knowledge_gap,
            payload.question,
            response.category,
            business["business_name"]
        )

    return response
