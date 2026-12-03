"""
CoreStore Support: invitation emails (v0.7 step 7).

An invitation is a row in business_invitations
(migration 013). It becomes a membership when the
invited person signs in with that email address.

This module only gets the person to the sign-in
page:

  * Someone without an account is invited through
    Supabase Auth, which emails them a link to
    choose a password.

  * Someone who already has an account is sent a
    short notice through Resend, if email sending
    is set up (see notification_service.py).

Neither email is needed for the invitation to
work, so a failure here never undoes it.
"""

import logging

from dataclasses import dataclass
from typing import Literal

import httpx

import notification_service

from database import get_database


logger = logging.getLogger("corestore.invitations")

# Supabase Auth's codes for "this address already
# has an account".
EXISTING_ACCOUNT_CODES = ("email_exists", "user_already_exists")


@dataclass(frozen=True)
class Delivery:
    """What happened to the invitation email."""

    # sent: Supabase emailed a link to choose a password.
    # existing_account: the person already has an
    #     account and only needs to sign in.
    # failed: no email could be sent.
    status: Literal["sent", "existing_account", "failed"]

    # An email of some kind went out.
    emailed: bool


def sign_in_address() -> str:

    return f"{notification_service.dashboard_url().rstrip('/')}/admin"


def has_existing_account(error: Exception) -> bool:

    if getattr(error, "code", None) in EXISTING_ACCOUNT_CODES:
        return True

    message = str(getattr(error, "message", "")).lower()

    return (
        getattr(error, "status", None) == 422
        and "already" in message
        and "registered" in message
    )


def send_notice(email: str, business_name: str) -> bool:
    """Tell someone with an account that they were invited."""

    if notification_service.missing_settings():
        return False

    try:

        response = httpx.post(
            notification_service.RESEND_URL,
            headers={
                "Authorization": (
                    f"Bearer {notification_service.api_key()}"
                ),
            },
            json={
                "from": notification_service.sender(),
                "to": [email],
                "subject": f"You have been invited to {business_name}",
                "text": (
                    f"You have been invited to join {business_name} "
                    "on CoreStore Support.\n\n"
                    "Sign in with your existing account to accept:\n"
                    f"{sign_in_address()}\n\n"
                    "The invitation runs out in 7 days. If you were "
                    "not expecting it, you can ignore this email."
                ),
            },
            timeout=notification_service.SEND_TIMEOUT_SECONDS
        )

        return response.status_code < 300

    except httpx.HTTPError as error:

        logger.warning(
            "Invitation notice not sent: %s", type(error).__name__
        )

        return False


def send_invitation(email: str, business_name: str) -> Delivery:
    """Email the invited person. Never raises."""

    try:

        get_database().auth.admin.invite_user_by_email(
            email,
            {"redirect_to": sign_in_address()}
        )

        return Delivery("sent", True)

    except Exception as error:

        if has_existing_account(error):

            return Delivery(
                "existing_account",
                send_notice(email, business_name)
            )

        # The address is not logged.
        logger.warning(
            "Invitation email not sent: %s (%s)",
            type(error).__name__,
            getattr(error, "code", None)
        )

        return Delivery("failed", False)
