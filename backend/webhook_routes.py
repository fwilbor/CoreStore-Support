"""
CoreStore Support: reports from outside services
(v0.7 step 3).

POST /api/v1/webhooks/resend

Resend calls this when an alert email is delivered
or bounces. Optional: without it an alert stays at
"accepted". To turn it on, add this address as a
webhook in Resend and put its signing secret in
RESEND_WEBHOOK_SECRET.

Every report must carry a valid signature and be
at most five minutes old. Reports are safe to
receive more than once.
"""

import json
import logging

from fastapi import APIRouter, Request

import notification_service

from api_errors import ApiError


router = APIRouter(prefix="/api/v1/webhooks")

logger = logging.getLogger("corestore.alerts")

MAX_REPORT_BYTES = 100_000


@router.post("/resend", status_code=200)
async def resend_report(request: Request):

    secret = notification_service.webhook_secret()

    if not secret:

        raise ApiError(404, "NOT_FOUND", "Not found.")

    # The signature covers the exact bytes received.
    body = await request.body()

    if len(body) > MAX_REPORT_BYTES or not (
        notification_service.webhook_signature_valid(
            secret,
            request.headers.get("svix-id"),
            request.headers.get("svix-timestamp"),
            request.headers.get("svix-signature"),
            body
        )
    ):

        raise ApiError(401, "INVALID_SIGNATURE", "Invalid signature.")

    try:

        event = json.loads(body)

    except ValueError:

        event = None

    if not isinstance(event, dict):

        raise ApiError(400, "INVALID_REQUEST", "Invalid report.")

    try:

        changed = notification_service.record_delivery_report(event)

    except Exception as error:

        # A 5xx makes Resend send the report again later.
        logger.warning(
            "Delivery report not recorded: %s",
            type(error).__name__
        )

        raise ApiError(503, "UNAVAILABLE", "Try again later.")

    return {"received": True, "changed": changed}
