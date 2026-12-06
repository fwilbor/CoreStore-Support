"""
CoreStore Support: standard API errors (/api/v1).

Every error from an /api/v1 route has one shape:

    {
      "error": {
        "code": "SESSION_EXPIRED",
        "message": "Safe text for people.",
        "request_id": "uuid",
        "details": []
      }
    }

Internal exception text is never returned. Older
routes (/api/...) keep FastAPI's default errors.

Every response, on every route, carries an
X-Request-ID header for tracing.
"""

import logging
import time

from uuid import uuid4

import config_check

from fastapi import FastAPI, Request
from fastapi.exception_handlers import (
    http_exception_handler,
    request_validation_exception_handler,
)
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException


V1_PREFIX = "/api/v1/"

# Codes for errors raised as plain HTTP errors by
# shared code (tenant lookup, rate limits).
DEFAULT_CODES = {
    400: "BAD_REQUEST",
    401: "UNAUTHORIZED",
    403: "FORBIDDEN",
    404: "NOT_FOUND",
    405: "METHOD_NOT_ALLOWED",
    409: "CONFLICT",
    422: "VALIDATION_ERROR",
    429: "RATE_LIMITED",
    503: "UNAVAILABLE",
}


class ApiError(Exception):
    """An error with a stable code for /api/v1 clients."""

    def __init__(
        self,
        status_code: int,
        code: str,
        message: str,
        headers: dict[str, str] | None = None,
    ):

        super().__init__(message)

        self.status_code = status_code

        self.code = code

        self.message = message

        self.headers = headers


def request_id(request: Request) -> str:

    return getattr(request.state, "request_id", "")


def error_response(
    request: Request,
    status_code: int,
    code: str,
    message: str,
    details: list | None = None,
    headers: dict[str, str] | None = None,
) -> JSONResponse:

    return JSONResponse(
        status_code=status_code,
        content={
            "error": {
                "code": code,
                "message": message,
                "request_id": request_id(request),
                "details": details or [],
            }
        },
        headers=headers,
    )


def is_v1(request: Request) -> bool:

    return request.url.path.startswith(V1_PREFIX)


access_log = logging.getLogger("corestore.access")

# Answered over plain http too: the host's own checks.
OPEN_PATHS = ("/health", "/ready")

# The public routes from before /api/v1. They take
# the conversation history from the caller, and the
# contact forms have no duplicate protection,
# qualification or consent record. Nothing in the
# product calls them any more, so in production they
# are closed: every request is refused here, before
# any business is looked up, any limit counted or
# any AI request made. They still work in local
# development.
LEGACY_PUBLIC_PATHS = frozenset((
    "/api/business",
    "/api/chat",
    "/api/leads",
    "/api/tickets",
))


def legacy_public_path(path: str) -> bool:

    return path.rstrip("/") in LEGACY_PUBLIC_PATHS


def install(app: FastAPI) -> None:
    """Add the request ID and the /api/v1 error format."""

    @app.middleware("http")
    async def add_request_id(request: Request, call_next):

        request.state.request_id = str(uuid4())

        started = time.perf_counter()

        production = config_check.production_mode()

        # In production the host ends HTTPS and says
        # so in X-Forwarded-Proto. A request it
        # received over plain http is refused. Health
        # checks from inside the host carry no such
        # header and are let through.
        if (
            production
            and request.headers.get("x-forwarded-proto", "https")
                .split(",")[0].strip().lower() == "http"
            and request.url.path not in OPEN_PATHS
        ):

            response = JSONResponse(
                status_code=400,
                content={"detail": "HTTPS is required."}
            )

        elif production and legacy_public_path(request.url.path):

            response = error_response(
                request,
                410,
                "ENDPOINT_RETIRED",
                "This address is no longer available. "
                f"Use {V1_PREFIX}public/{{business}} instead."
            )

        else:

            response = await call_next(request)

        response.headers["X-Request-ID"] = request.state.request_id

        response.headers["X-Content-Type-Options"] = "nosniff"

        response.headers["Referrer-Policy"] = "no-referrer"

        if production:

            response.headers["Strict-Transport-Security"] = (
                "max-age=31536000; includeSubDomains"
            )

        # One line per request: which route, the
        # result and how long it took. The route is
        # its pattern ("/api/admin/leads/{lead_id}"),
        # so no record IDs, and never the query, the
        # body or who asked.
        route = request.scope.get("route")

        access_log.info(
            "request id=%s method=%s route=%s status=%s ms=%d",
            request.state.request_id,
            request.method,
            getattr(route, "path", "unmatched"),
            response.status_code,
            (time.perf_counter() - started) * 1000
        )

        return response

    @app.exception_handler(ApiError)
    async def handle_api_error(request: Request, error: ApiError):

        return error_response(
            request,
            error.status_code,
            error.code,
            error.message,
            headers=error.headers,
        )

    @app.exception_handler(StarletteHTTPException)
    async def handle_http_error(
        request: Request,
        error: StarletteHTTPException
    ):

        if not is_v1(request):
            return await http_exception_handler(request, error)

        return error_response(
            request,
            error.status_code,
            DEFAULT_CODES.get(error.status_code, "ERROR"),
            (
                error.detail
                if isinstance(error.detail, str)
                else "The request could not be completed."
            ),
            headers=getattr(error, "headers", None),
        )

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(
        request: Request,
        error: RequestValidationError
    ):

        if not is_v1(request):

            return await request_validation_exception_handler(
                request, error
            )

        # Field and reason only: the submitted value
        # is never echoed back.
        details = [
            {
                "field": ".".join(
                    str(part) for part in problem.get("loc", [])
                    if part != "body"
                ),
                "message": problem.get("msg", "Invalid value."),
            }
            for problem in error.errors()
        ]

        return error_response(
            request,
            422,
            "VALIDATION_ERROR",
            "Some of the information sent is not valid.",
            details=details,
        )
