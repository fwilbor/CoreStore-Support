"""
CoreStore Support: storing intake (v0.7 step 2,
migration 008).

* Callback proposals: what the assistant understood,
  kept for 15 minutes so the customer can review and
  confirm it. A proposal is not a permission.
* Leads and tickets sent from a visitor session.
  Each is created by one database function, in one
  transaction, and a request sent twice creates one
  record.
* Token use per chat message.

Everything here uses the service-role client: these
are public, unauthenticated requests, already tied
to a business by the visitor's session.
"""

import hashlib
import json

from uuid import UUID

import sessions

from database import get_database


# Shown wording of the consent choices on the
# contact forms. Change it when the wording changes.
CONSENT_NOTICE_VERSION = "2026-12-02"


# =========================================
# CALLBACK PROPOSALS
# =========================================

def create_proposal(
    conversation_id: str,
    business_id: str,
    intake: dict
) -> str:
    """Store a callback proposal. Returns its ID."""

    result = (
        get_database()
        .table("action_proposals")
        .insert({
            "business_id": business_id,
            "conversation_id": conversation_id,
            "type": "request_callback",
            "intake": intake,
        })
        .execute()
    )

    return result.data[0]["id"]


def get_proposal_intake(
    proposal_id: UUID,
    conversation_id: str,
    business_id: str
) -> dict | None:
    """
    What a proposal of this conversation carries, or
    None if there is no such proposal. Whether it can
    still be used is decided when the lead is created.
    """

    result = (
        get_database()
        .table("action_proposals")
        .select("intake")
        .eq("id", str(proposal_id))
        .eq("conversation_id", conversation_id)
        .eq("business_id", business_id)
        .eq("type", "request_callback")
        .execute()
    )

    return result.data[0]["intake"] if result.data else None


# =========================================
# DUPLICATE PROTECTION
# =========================================

def key_hash(conversation_id: str, idempotency_key: str) -> str:
    """
    A key only counts within its own conversation, so
    one visitor cannot fetch another's receipt.
    """

    return hashlib.sha256(
        f"{conversation_id}:{idempotency_key}".encode()
    ).hexdigest()


def body_hash(body: dict) -> str:

    return hashlib.sha256(
        json.dumps(body, sort_keys=True, default=str).encode()
    ).hexdigest()


# =========================================
# LEADS AND TICKETS
# =========================================

def submit_lead(
    conversation_id: str,
    business_id: str,
    idempotency_key: str,
    body: dict,
    lead: dict,
    qualification: dict,
    proposal_id: UUID | None,
    marketing_consent: bool
) -> dict:
    """
    Create a lead with its qualification and consent
    events. Returns {"status", "receipt"}: see
    create_public_lead in migration 008.
    """

    result = (
        get_database()
        .rpc(
            "create_public_lead",
            {
                "target_conversation": conversation_id,
                "target_business": business_id,
                "idle_seconds": sessions.IDLE_SECONDS,
                "request_key_hash": key_hash(
                    conversation_id, idempotency_key
                ),
                "request_body_hash": body_hash(body),
                "target_proposal": (
                    str(proposal_id) if proposal_id else None
                ),
                "lead": lead,
                "qualification": qualification,
                "marketing_consent": marketing_consent,
                "consent_notice_version": CONSENT_NOTICE_VERSION,
            }
        )
        .execute()
    )

    return result.data


def submit_ticket(
    conversation_id: str,
    business_id: str,
    idempotency_key: str,
    body: dict,
    ticket: dict,
    attach_transcript: bool
) -> dict:
    """
    Create a support ticket and its consent events.
    The transcript is copied from the server's
    conversation, only when the customer chose to
    share it. See create_public_ticket in migration
    008.
    """

    result = (
        get_database()
        .rpc(
            "create_public_ticket",
            {
                "target_conversation": conversation_id,
                "target_business": business_id,
                "idle_seconds": sessions.IDLE_SECONDS,
                "request_key_hash": key_hash(
                    conversation_id, idempotency_key
                ),
                "request_body_hash": body_hash(body),
                "ticket": ticket,
                "attach_transcript": attach_transcript,
                "transcript_limit": sessions.TRANSCRIPT_MESSAGES,
                "consent_notice_version": CONSENT_NOTICE_VERSION,
            }
        )
        .execute()
    )

    return result.data


# =========================================
# TOKEN USE
# =========================================

def record_usage(
    business_id: str,
    conversation_id: str | None,
    model: str,
    tokens_in: int,
    tokens_out: int
) -> None:
    """Record the tokens one chat message used."""

    (
        get_database()
        .table("usage_events")
        .insert({
            "business_id": business_id,
            "conversation_id": conversation_id,
            "event_type": "chat",
            "model": model[:100],
            "tokens_in": tokens_in,
            "tokens_out": tokens_out,
        })
        .execute()
    )
