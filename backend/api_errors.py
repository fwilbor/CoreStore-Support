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

from uuid import uuid4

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


def install(app: FastAPI) -> None:
    """Add the request ID and the /api/v1 error format."""

    @app.middleware("http")
    async def add_request_id(request: Request, call_next):

        request.state.request_id = str(uuid4())

        response = await call_next(request)

        response.headers["X-Request-ID"] = request.state.request_id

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
