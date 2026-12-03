"""
CoreStore Support: owner alerts (v0.7 step 3).

When a lead or support ticket is saved, the database
queues an alert in the same transaction (migration
009). This module sends queued alerts by email
through Resend and records what happened.

It is run by worker.py, a separate process.

Rules
-----
* An alert email holds a link to the dashboard and
  no customer details.
* Each alert is claimed with a lease, so two workers
  never send the same one, and an alert whose worker
  stopped is picked up again.
* Every send carries an idempotency key, so Resend
  refuses a second copy of the same alert.
* Retries are limited (see RETRY_DELAYS_SECONDS and
  max_attempts in the database). After the last one
  an alert is "failed", or "unknown" if it may have
  been sent. Both are shown in the dashboard.

Settings (backend/.env)
-----------------------
RESEND_API_KEY           required to send
CORESTORE_ALERT_FROM     sender, on a domain verified
                         in Resend, for example
                         "CoreStore Support <alerts@example.com>"
CORESTORE_DASHBOARD_URL  where the alert's link goes
RESEND_WEBHOOK_SECRET    optional: lets Resend report
                         deliveries and bounces
"""

import base64
import hashlib
import hmac
import html
import logging
import os
import time

from dataclasses import dataclass
from datetime import datetime
from zoneinfo import ZoneInfo

import httpx

from database import get_database


logger = logging.getLogger("corestore.alerts")

RESEND_URL = "https://api.resend.com/emails"

SEND_TIMEOUT_SECONDS = 15

# How long a worker may hold an alert. Longer than
# the send timeout, so a slow send is not handed to
# a second worker.
LEASE_SECONDS = 120

BATCH_SIZE = 10

# Wait before attempt 2, 3, 4 and 5.
RETRY_DELAYS_SECONDS = (60, 300, 900, 3600)

DEFAULT_DASHBOARD_URL = "http://localhost:5173"

# Provider reports older or newer than this are refused.
WEBHOOK_TOLERANCE_SECONDS = 300


# =========================================
# SETTINGS
# =========================================

def api_key() -> str:

    return os.getenv("RESEND_API_KEY", "").strip()


def sender() -> str:

    return os.getenv("CORESTORE_ALERT_FROM", "").strip()


def dashboard_url() -> str:

    return (
        os.getenv("CORESTORE_DASHBOARD_URL", "").strip()
        or DEFAULT_DASHBOARD_URL
    )


def missing_settings() -> list[str]:
    """Settings that must be filled in before alerts can be sent."""

    return [
        name
        for name, value in (
            ("RESEND_API_KEY", api_key()),
            ("CORESTORE_ALERT_FROM", sender()),
        )
        if not value
    ]


# =========================================
# THE EMAIL
# =========================================

EVENT_WORDING = {
    "lead_created": ("New lead", "A new lead is waiting"),
    "ticket_created": (
        "New support request",
        "A new support request is waiting"
    ),
}

PRIORITY_WORDING = {
    "high": "High priority",
    "medium": "Medium priority",
    "low": "Low priority",
    "not_fit": "Marked as not a fit",
}


def local_time(value: str | None, zone: str | None) -> str | None:
    """An ISO timestamp, shown in the business's timezone."""

    if not value:
        return None

    try:

        moment = datetime.fromisoformat(value.replace("Z", "+00:00"))

        moment = moment.astimezone(ZoneInfo(zone or "UTC"))

    except (ValueError, KeyError, OSError):

        return None

    hour = moment.strftime("%I:%M %p").lstrip("0")

    return (
        f"{moment.strftime('%a')} {moment.day} "
        f"{moment.strftime('%b')}, {hour} {moment.tzname()}"
    )


def build_email(job: dict) -> dict:
    """
    The alert's subject and body. Built only from
    the business's name, the kind of record, its
    priority and times: never the customer's name,
    contact details or words.
    """

    title, opening = EVENT_WORDING.get(
        job.get("event_type"),
        ("New request", "A new request is waiting")
    )

    business = job.get("business_name") or "your business"

    priority = PRIORITY_WORDING.get(job.get("priority"))

    received = local_time(job.get("created_at"), job.get("timezone"))

    due = local_time(job.get("due_at"), job.get("timezone"))

    link = dashboard_url()

    lines = [f"{opening} for {business}."]

    if priority:
        lines.append(f"{priority}.")

    if received:
        lines.append(f"Received: {received}")

    if due:
        lines.append(f"Follow up by: {due}")

    footer = (
        "For privacy, this email does not include the customer's "
        "details. Sign in to see them."
    )

    text = "\n".join([
        *lines,
        "",
        f"Open the dashboard: {link}",
        "",
        footer,
    ])

    paragraphs = "".join(
        f"<p>{html.escape(line)}</p>" for line in lines
    )

    body = (
        f"{paragraphs}"
        f'<p><a href="{html.escape(link, quote=True)}">'
        "Open the dashboard</a></p>"
        f'<p style="color:#666;font-size:13px">{html.escape(footer)}</p>'
    )

    subject = f"{title}: {business}"

    if job.get("priority") == "high":
        subject = f"{title} (high priority): {business}"

    return {"subject": subject[:200], "text": text, "html": body}


# =========================================
# SENDING
# =========================================

@dataclass(frozen=True)
class SendResult:
    """
    outcome: accepted | retry | retry_ambiguous | failed
    (see complete_notification in migration 009).
    """

    outcome: str
    provider_id: str | None = None
    error: str | None = None


def error_name(response: httpx.Response) -> str:
    """Resend's short error name, never its full message."""

    try:

        name = response.json().get("name")

    except (ValueError, AttributeError):

        name = None

    if isinstance(name, str) and name.replace("_", "").isalnum():
        return name[:60]

    return f"http_{response.status_code}"


def send_email(job: dict) -> SendResult:
    """Send one alert. Never raises."""

    recipients = [
        address for address in job.get("recipients") or []
        if isinstance(address, str) and address.strip()
    ]

    if not recipients:

        # Nobody to tell: needs a person to add a recipient.
        return SendResult("failed", error="no_recipients")

    email = build_email(job)

    try:

        response = httpx.post(
            RESEND_URL,
            headers={
                "Authorization": f"Bearer {api_key()}",
                # Resend sends an email with this key
                # once, however often it is asked.
                "Idempotency-Key": f"corestore-alert/{job['send_key']}",
            },
            json={
                "from": sender(),
                "to": recipients,
                "subject": email["subject"],
                "text": email["text"],
                "html": email["html"],
            },
            timeout=SEND_TIMEOUT_SECONDS,
        )

    except httpx.ConnectError:

        # Never reached the provider.
        return SendResult("retry", error="provider_unreachable")

    except httpx.HTTPError:

        # A timeout or a dropped connection: the email
        # may or may not have been sent.
        return SendResult("retry_ambiguous", error="provider_timeout")

    status = response.status_code

    if 200 <= status < 300:

        try:

            provider_id = response.json().get("id")

        except (ValueError, AttributeError):

            provider_id = None

        if not isinstance(provider_id, str) or not provider_id:

            return SendResult(
                "retry_ambiguous", error="provider_reply_unreadable"
            )

        return SendResult("accepted", provider_id=provider_id)

    name = error_name(response)

    # 409: an earlier attempt with this key is still in
    # progress, or was sent with different content.
    if status == 409:
        return SendResult("retry_ambiguous", error=name)

    # Fixable without changing the alert: a wrong or
    # missing key, an unverified sender, a rate limit,
    # or the provider being down.
    if status in (401, 403, 429) or status >= 500:
        return SendResult("retry", error=name)

    # 400, 422 and the rest: this request will never work.
    return SendResult("failed", error=name)


def retry_delay(attempt: int) -> int:
    """Seconds to wait after the given attempt failed."""

    index = min(max(attempt, 1), len(RETRY_DELAYS_SECONDS)) - 1

    return RETRY_DELAYS_SECONDS[index]


# =========================================
# THE QUEUE
# =========================================

def claim(batch_size: int = BATCH_SIZE) -> list[dict]:

    result = (
        get_database()
        .rpc(
            "claim_notifications",
            {
                "batch_size": batch_size,
                "lease_seconds": LEASE_SECONDS,
            }
        )
        .execute()
    )

    return result.data or []


def complete(job: dict, result: SendResult) -> str:

    recorded = (
        get_database()
        .rpc(
            "complete_notification",
            {
                "target": job["id"],
                "lease": job["lease_token"],
                "outcome": result.outcome,
                "provider_id": result.provider_id,
                "error": result.error,
                "retry_seconds": retry_delay(job.get("attempt", 1)),
                "recipients": len(job.get("recipients") or []),
            }
        )
        .execute()
    )

    return recorded.data


def process_batch(batch_size: int = BATCH_SIZE) -> int:
    """
    Send every alert that is due. Returns how many
    were handled. One alert failing does not stop
    the others.
    """

    jobs = claim(batch_size)

    for job in jobs:

        result = send_email(job)

        try:

            state = complete(job, result)

        except Exception as error:

            # The lease runs out and the alert is
            # claimed again, with the same send key.
            logger.warning(
                "Alert %s: result not recorded (%s)",
                job.get("id"),
                type(error).__name__
            )

            continue

        logger.info(
            "Alert %s: attempt %s, %s%s",
            job.get("id"),
            job.get("attempt"),
            state,
            f" ({result.error})" if result.error else ""
        )

    return len(jobs)


# =========================================
# DELIVERY REPORTS FROM RESEND
# =========================================
# Resend signs each report (Svix format):
#   signature = base64(HMAC-SHA256(secret,
#       "{svix-id}.{svix-timestamp}.{body}"))

REPORTS = {
    "email.delivered": "delivered",
    "email.bounced": "bounced",
    "email.complained": "bounced",
}


def webhook_secret() -> str:

    return os.getenv("RESEND_WEBHOOK_SECRET", "").strip()


def webhook_signature_valid(
    secret: str,
    message_id: str | None,
    timestamp: str | None,
    signatures: str | None,
    body: bytes,
    now: float | None = None
) -> bool:
    """Is this report really from Resend, and recent?"""

    if not (secret and message_id and timestamp and signatures):
        return False

    try:

        sent_at = int(timestamp)

        key = base64.b64decode(secret.removeprefix("whsec_"))

    except ValueError:

        return False

    current = time.time() if now is None else now

    if abs(current - sent_at) > WEBHOOK_TOLERANCE_SECONDS:
        return False

    expected = base64.b64encode(
        hmac.new(
            key,
            f"{message_id}.{timestamp}.".encode() + body,
            hashlib.sha256
        ).digest()
    ).decode()

    # The header may list several: "v1,abc v1,def"
    for candidate in signatures.split():

        version, _, value = candidate.partition(",")

        if version == "v1" and hmac.compare_digest(value, expected):
            return True

    return False


def record_delivery_report(event: dict) -> bool:
    """Apply one report. Returns True if an alert changed."""

    report = REPORTS.get(event.get("type"))

    data = event.get("data")

    provider_id = data.get("email_id") if isinstance(data, dict) else None

    if report is None or not isinstance(provider_id, str):
        return False

    result = (
        get_database()
        .rpc(
            "record_delivery_report",
            {"provider_id": provider_id, "report": report}
        )
        .execute()
    )

    return bool(result.data)
