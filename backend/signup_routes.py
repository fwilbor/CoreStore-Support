"""
CoreStore Support: self-service sign-up (v0.7).

A business owner fills in the sign-up page: the
business's name and industry, their email address
and, if they like, their website. This creates the
business and asks Supabase Auth to email the
address a link. Following it, the person chooses a
password and arrives in their dashboard as the
owner, through the invitation flow from step 7.

Nothing is revealed about existing accounts: the
answer is the same whether or not the address has
one. Someone with an account is sent a notice
instead (if email sending is set up) and joins the
new business the next time they sign in.

Safeguards:

  * rate limits per visitor and for the deployment
    as a whole (each sign-up sends an email and
    creates a business);
  * a hidden field that only automated form fillers
    complete, which quietly does nothing;
  * signing up twice with the same address returns
    the same business (migration 016), so a retry
    never makes two;
  * CORESTORE_SIGNUPS=off closes the page.

Businesses nobody claims within 7 days are removed
by the daily clean-up (retention.py).
"""

import logging
import os

from urllib.parse import urlsplit

from fastapi import APIRouter, Request
from pydantic import BaseModel, ConfigDict, EmailStr, Field
from typing import Literal

import business_service
import invitations
import rate_limit

from api_errors import ApiError
from origins import clean_origin


logger = logging.getLogger("corestore.signup")

router = APIRouter(prefix="/api/v1/public")


def signups_enabled() -> bool:

    return (
        os.getenv("CORESTORE_SIGNUPS", "on").strip().lower()
        not in ("off", "false", "0", "no")
    )


# =========================================
# WHAT THE PAGE SENDS
# =========================================

class SignUpRequest(BaseModel):

    model_config = ConfigDict(extra="forbid")

    business_name: str = Field(min_length=2, max_length=120)

    industry: str = Field(min_length=2, max_length=60)

    email: EmailStr

    # Optional. "www.example.com" and
    # "https://www.example.com/about" both become
    # https://www.example.com.
    website: str | None = Field(default=None, max_length=200)

    # Optional. The plan chosen on the front page or
    # the form ("starter", "assisted"). An identifier
    # only: the names and prices are the page's, so a
    # new plan there needs no change here. Kept with
    # the business (migration 017) as a preference,
    # not a subscription.
    plan: str | None = Field(
        default=None,
        max_length=40,
        pattern=r"^[a-z][a-z0-9-]*$"
    )

    # Left empty by people. Form-filling programs
    # fill every field.
    company: str | None = Field(default=None, max_length=200)


class SignUpReceipt(BaseModel):

    status: Literal["received"] = "received"


# =========================================
# THE ROUTE
# =========================================

def website_origin(website: str | None) -> str | None:
    """The website as an origin, or None if unusable."""

    if not website or not website.strip():
        return None

    address = website.strip()

    if "://" not in address:
        address = "https://" + address

    # Only the scheme and host: a page's path is
    # dropped.
    parts = urlsplit(address)

    if parts.scheme not in ("http", "https") or not parts.netloc:
        return None

    return clean_origin(f"{parts.scheme}://{parts.netloc}")


def limited(wait: int, message: str) -> ApiError:

    return ApiError(
        429,
        "RATE_LIMITED",
        message,
        headers={"Retry-After": str(wait)}
    )


@router.post(
    "/signups",
    response_model=SignUpReceipt,
    status_code=202
)
def sign_up(payload: SignUpRequest, request: Request):

    if not signups_enabled():

        raise ApiError(404, "NOT_FOUND", "Not found.")

    # A filled hidden field: say yes, do nothing.
    if payload.company and payload.company.strip():

        logger.info("Sign-up ignored: hidden field was filled.")

        return SignUpReceipt()

    wait = rate_limit.signup_limiter.hit(
        rate_limit.client_address(request)
    )

    if wait:

        raise limited(
            wait,
            "Too many sign-ups from this connection. "
            "Please try again later."
        )

    wait = rate_limit.deployment_signup_limiter.hit("all")

    if wait:

        raise limited(
            wait,
            "Sign-ups are paused for a short while. "
            "Please try again later."
        )

    name = " ".join(payload.business_name.split())

    email = str(payload.email).strip().lower()

    try:

        outcome = business_service.sign_up_business(
            name,
            payload.industry.strip(),
            email,
            website_origin(payload.website),
            payload.plan
        )

    except Exception as error:

        # 23514 is the database's own validation.
        code = getattr(error, "code", None)

        logger.warning(
            "Sign-up not recorded: %s (%s)",
            type(error).__name__,
            code
        )

        if code == "23514":

            raise ApiError(
                422,
                "VALIDATION_ERROR",
                "Please check the details and try again."
            )

        raise ApiError(
            503,
            "UNAVAILABLE",
            "We couldn't create your account right now. "
            "Please try again in a few minutes."
        )

    delivery = invitations.send_invitation(email, name)

    if delivery.status == "failed":

        # The business waits; signing up again with
        # the same address sends the email again.
        raise ApiError(
            503,
            "EMAIL_NOT_SENT",
            "We couldn't send the confirmation email. "
            "Please try again in a few minutes."
        )

    logger.info(
        "Sign-up %s: business %s (%s)",
        "created" if outcome.get("created") else "repeated",
        outcome.get("new_slug"),
        delivery.status
    )

    return SignUpReceipt()
