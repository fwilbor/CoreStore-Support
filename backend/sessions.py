"""
CoreStore Support: public sessions and server-side
conversations (v0.7 step 1, migration 007).

A visitor who opens the assistant gets a session:
a conversation row in the database and a signed
token naming that conversation and its business.

* The token is proof that this visitor started this
  conversation with this business. It is not an
  identity and gives no access to stored records.
* A session ends after 30 minutes without a message,
  or 24 hours after it started, whichever is first.
* The conversation is stored on the server. The
  assistant's context comes from that copy, so a
  browser cannot invent earlier turns.
* Conversations are deleted after they expire
  (retention.py).

Leads and tickets sent from a session are created
in intake_service.py.
"""

import hashlib
import hmac
import logging
import os

from dataclasses import dataclass
from datetime import datetime, timezone
from uuid import UUID

import jwt

from database import get_database
from rate_limit import setting
from schemas import MAX_HISTORY_TURNS


logger = logging.getLogger("corestore.sessions")

TOKEN_AUDIENCE = "corestore-public-session"

TOKEN_ALGORITHM = "HS256"

MIN_SECRET_LENGTH = 32

# A session ends after this long without a message.
IDLE_SECONDS = 60 * setting("CORESTORE_SESSION_IDLE_MINUTES", 30)

# Messages (both sides) kept in one conversation.
MAX_MESSAGES = setting("CORESTORE_CONVERSATION_MESSAGE_LIMIT", 200)

MAX_STORED_TEXT = 8000

MAX_TURN_TEXT = 2000

TRANSCRIPT_MESSAGES = 20


@dataclass(frozen=True)
class SessionClaims:
    """What a valid session token says."""

    conversation_id: str

    business_id: str


# =========================================
# SIGNING KEY
# =========================================

def signing_key() -> bytes:
    """
    The key session tokens are signed with.

    CORESTORE_SESSION_SECRET if set. Otherwise a key
    derived from the Supabase secret key, so local
    development needs no extra setting. Changing
    either ends every open session.
    """

    configured = os.getenv("CORESTORE_SESSION_SECRET", "")

    if configured:

        if len(configured) < MIN_SECRET_LENGTH:

            raise RuntimeError(
                "CORESTORE_SESSION_SECRET is too short."
            )

        return configured.encode()

    supabase_secret = os.getenv("SUPABASE_SECRET_KEY", "")

    if not supabase_secret:

        raise RuntimeError(
            "No session signing key is configured."
        )

    return hmac.new(
        supabase_secret.encode(),
        TOKEN_AUDIENCE.encode(),
        hashlib.sha256
    ).digest()


# =========================================
# TOKENS
# =========================================

def issue_token(
    conversation_id: str,
    business_id: str,
    expires_at: datetime
) -> str:

    return jwt.encode(
        {
            "sub": str(conversation_id),
            "biz": str(business_id),
            "aud": TOKEN_AUDIENCE,
            "iat": datetime.now(timezone.utc),
            "exp": expires_at,
        },
        signing_key(),
        algorithm=TOKEN_ALGORITHM
    )


def read_token(token: str) -> SessionClaims | None:
    """The token's claims, or None if it is not valid."""

    try:

        claims = jwt.decode(
            token,
            signing_key(),
            algorithms=[TOKEN_ALGORITHM],
            audience=TOKEN_AUDIENCE,
            options={"require": ["exp", "sub", "biz", "aud"]}
        )

        return SessionClaims(
            conversation_id=str(UUID(claims["sub"])),
            business_id=str(UUID(claims["biz"]))
        )

    except (jwt.PyJWTError, ValueError, TypeError, AttributeError):

        return None


# =========================================
# CONVERSATIONS
# =========================================

def parse_time(value: str) -> datetime:

    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def start_conversation(business_id: str) -> dict:
    """Create a conversation. Returns its id and expires_at."""

    result = (
        get_database()
        .table("conversations")
        .insert({"business_id": business_id})
        .execute()
    )

    row = result.data[0]

    return {
        "id": row["id"],
        "expires_at": parse_time(row["expires_at"]),
    }


def begin_turn(
    conversation_id: str,
    business_id: str,
    message_id: UUID,
    question: str
) -> dict:
    """
    Store the customer's message and get the earlier
    ones, with what is understood so far ("intake").
    See begin_chat_turn in migration 008 for the
    possible results.
    """

    result = (
        get_database()
        .rpc(
            "begin_chat_turn",
            {
                "target_conversation": conversation_id,
                "target_business": business_id,
                "client_message": str(message_id),
                "message_content": question,
                "idle_seconds": IDLE_SECONDS,
                "history_limit": MAX_HISTORY_TURNS,
                "max_messages": MAX_MESSAGES,
            }
        )
        .execute()
    )

    return result.data


def complete_turn(
    conversation_id: str,
    business_id: str,
    sequence_no: int,
    response: dict,
    intake: dict | None = None
) -> None:
    """
    Store the assistant's answer to one message, and
    what is now understood about the request
    (intake.py). None leaves the intake unchanged.
    """

    (
        get_database()
        .rpc(
            "complete_chat_turn",
            {
                "target_conversation": conversation_id,
                "target_business": business_id,
                "answered_sequence": sequence_no,
                "message_content": (
                    response["answer"][:MAX_STORED_TEXT] or "(no answer)"
                ),
                "full_response": response,
                "new_intake": intake,
            }
        )
        .execute()
    )
