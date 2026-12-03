"""
CoreStore Support: intelligent intake (v0.7 step 2).

What the assistant understood about a customer's
request, and how a lead is scored. Everything here
is plain, repeatable rules. The AI model only
suggests an intent and quotes facts; this module
decides what is kept.

Facts
-----
A fact (service, timing, location, budget) is kept
only if its value is a word-for-word quote from a
message the customer sent in this conversation.
Anything else is dropped, so an unknown stays
unknown and nothing can be invented.

Qualification score
-------------------
Rule version RULE_VERSION. Points are awarded only
with evidence:

    service fit            30
    service area           20
    requested timing       20
    asked to be contacted  20
    contact details        10

A priority (high 75+, medium 45+, low) is given only
when at least MIN_ASSESSED criteria could be
assessed. Otherwise the lead is "unassessed" and has
no score. The score is not a probability of a sale.
Budget is recorded when stated but never scored.
"""

import re

from knowledge_service import tokenize


RULE_VERSION = "2026-12-v1"

FACT_NAMES = ("service_type", "timeline", "location", "budget")

# Asked about when the customer wants to be contacted.
# Budget is never asked for.
ASKABLE_FACTS = ("service_type", "timeline", "location")

# Intents that mean "I want the business to contact me"
CONTACT_INTENTS = frozenset({"purchase", "appointment", "callback"})

SUPPORT_INTENTS = frozenset({"support", "complaint"})

MAX_FACT_LENGTH = 200

MIN_FACT_LENGTH = 2

MAX_INTEREST_LENGTH = 500

MIN_ASSESSED = 3

HIGH_SCORE = 75

MEDIUM_SCORE = 45

POINTS = {
    "service_fit": 30,
    "service_area": 20,
    "timing": 20,
    "contact_intent": 20,
    "contact_details": 10,
}


# =========================================
# FACTS
# =========================================

def normalize(text: str) -> str:
    """Lower case, single spaces: for comparing quotes."""

    return re.sub(r"\s+", " ", text).strip().casefold()


def validate_facts(
    proposed: dict,
    customer_messages: list[tuple[int, str]]
) -> dict:
    """
    Keep only facts quoted from the customer.

    proposed: fact name -> text suggested by the model
    customer_messages: (sequence number, text), oldest
    first.

    Returns fact name -> {"value", "sequence_no"},
    with the latest message containing the quote as
    its evidence.
    """

    searchable = [
        (sequence_no, normalize(text))
        for sequence_no, text in customer_messages
    ]

    kept = {}

    for name in FACT_NAMES:

        value = proposed.get(name)

        if not isinstance(value, str):
            continue

        value = re.sub(r"\s+", " ", value).strip()

        if not MIN_FACT_LENGTH <= len(value) <= MAX_FACT_LENGTH:
            continue

        quote = normalize(value)

        for sequence_no, text in reversed(searchable):

            if quote in text:

                kept[name] = {
                    "value": value,
                    "sequence_no": sequence_no,
                }

                break

    return kept


def clean_intake(stored) -> dict:
    """A stored intake, with anything unexpected removed."""

    if not isinstance(stored, dict):
        return {}

    intake = {}

    facts = stored.get("facts")

    if isinstance(facts, dict):

        kept = {
            name: {
                "value": fact["value"][:MAX_FACT_LENGTH],
                "sequence_no": fact["sequence_no"],
            }
            for name, fact in facts.items()
            if name in FACT_NAMES
            and isinstance(fact, dict)
            and isinstance(fact.get("value"), str)
            and fact["value"]
            and isinstance(fact.get("sequence_no"), int)
        }

        if kept:
            intake["facts"] = kept

    contact = stored.get("contact_intent")

    if (
        isinstance(contact, dict)
        and contact.get("intent") in CONTACT_INTENTS
        and isinstance(contact.get("sequence_no"), int)
    ):

        intake["contact_intent"] = {
            "intent": contact["intent"],
            "sequence_no": contact["sequence_no"],
        }

    return intake


def merge_intake(
    stored,
    new_facts: dict,
    intent: str,
    sequence_no: int
) -> dict:
    """Add this turn's facts and intent to what is known."""

    intake = clean_intake(stored)

    facts = {**intake.get("facts", {}), **new_facts}

    if facts:
        intake["facts"] = facts

    if intent in CONTACT_INTENTS:

        intake["contact_intent"] = {
            "intent": intent,
            "sequence_no": sequence_no,
        }

    return intake


def fact_value(intake: dict, name: str) -> str | None:

    fact = intake.get("facts", {}).get(name)

    return fact["value"] if fact else None


def missing_fields(intake: dict) -> list[str]:
    """Details worth asking for, not yet stated."""

    return [
        name
        for name in ASKABLE_FACTS
        if fact_value(intake, name) is None
    ]


def interest_summary(intake: dict, fallback: str) -> str:
    """
    A starting point for the "what are you interested
    in" box, in the customer's own words. The
    customer can edit it before sending.
    """

    labels = (
        ("service_type", ""),
        ("timeline", "When: "),
        ("location", "Where: "),
    )

    parts = [
        f"{label}{fact_value(intake, name)}"
        for name, label in labels
        if fact_value(intake, name)
    ]

    summary = ". ".join(parts) if parts else fallback.strip()

    return summary[:MAX_INTEREST_LENGTH]


# =========================================
# QUALIFICATION
# =========================================

def _criterion(
    name: str,
    assessed: bool,
    met: bool,
    note: str,
    points: int | None = None,
    sequence_no: int | None = None
) -> dict:

    result = {
        "points": (
            points if points is not None
            else (POINTS[name] if met else 0)
        ),
        "max_points": POINTS[name],
        "assessed": assessed,
        "note": note,
    }

    if sequence_no is not None:
        result["sequence_no"] = sequence_no

    return result


def _matches_any(value: str, candidates: list[str]) -> bool:
    """Do the two share a meaningful word?"""

    words = tokenize(value)

    return any(words & tokenize(candidate) for candidate in candidates)


def offered_services(business: dict, knowledge_base: dict) -> list[str]:
    """What the business says it offers."""

    services = list(business.get("products_and_services") or [])

    for document in knowledge_base.get("documents", []):

        if document.get("category") == "services":

            services.append(document.get("title", ""))

            services.extend(document.get("keywords") or [])

    return services


def qualify(
    intake,
    business: dict,
    knowledge_base: dict,
    service_areas: tuple[str, ...] | list[str],
    has_phone: bool
) -> dict:
    """
    Score a lead. The same inputs always give the
    same result. Returns the qualification record.
    """

    intake = clean_intake(intake)

    facts = intake.get("facts", {})

    evidence = {}

    # Service fit
    service = facts.get("service_type")

    if service is None:

        evidence["service_fit"] = _criterion(
            "service_fit", False, False, "Service not stated."
        )

    else:

        fits = _matches_any(
            service["value"],
            offered_services(business, knowledge_base)
        )

        evidence["service_fit"] = _criterion(
            "service_fit", True, fits,
            (
                "Matches a listed service." if fits
                else "Not matched to a listed service. Needs review."
            ),
            sequence_no=service["sequence_no"]
        )

    # Service area
    location = facts.get("location")

    if not service_areas:

        evidence["service_area"] = _criterion(
            "service_area", False, False,
            "The business has not listed its service areas."
        )

    elif location is None:

        evidence["service_area"] = _criterion(
            "service_area", False, False, "Location not stated."
        )

    else:

        inside = _matches_any(location["value"], list(service_areas))

        evidence["service_area"] = _criterion(
            "service_area", True, inside,
            (
                "Inside a listed service area." if inside
                else "Not matched to a listed service area. Needs review."
            ),
            sequence_no=location["sequence_no"]
        )

    # Requested timing
    timeline = facts.get("timeline")

    evidence["timing"] = (
        _criterion(
            "timing", True, True, "Timing stated.",
            sequence_no=timeline["sequence_no"]
        )
        if timeline else
        _criterion("timing", False, False, "Timing not stated.")
    )

    # Asked to be contacted
    contact = intake.get("contact_intent")

    evidence["contact_intent"] = (
        _criterion(
            "contact_intent", True, True,
            "Asked to be contacted during the conversation.",
            sequence_no=contact["sequence_no"]
        )
        if contact else
        _criterion(
            "contact_intent", False, False,
            "No request for contact was identified in a conversation."
        )
    )

    # Contact details. An email is always present.
    evidence["contact_details"] = _criterion(
        "contact_details", True, True,
        (
            "Email and phone provided." if has_phone
            else "Email provided, no phone."
        ),
        points=POINTS["contact_details"] if has_phone else 5
    )

    assessed = sum(
        1 for criterion in evidence.values() if criterion["assessed"]
    )

    if assessed >= MIN_ASSESSED:

        score = sum(
            criterion["points"] for criterion in evidence.values()
        )

        priority = (
            "high" if score >= HIGH_SCORE
            else "medium" if score >= MEDIUM_SCORE
            else "low"
        )

    else:

        score = None

        priority = "unassessed"

    return {
        "intent": contact["intent"] if contact else None,
        "service_type": fact_value(intake, "service_type"),
        "timeline": fact_value(intake, "timeline"),
        "location": fact_value(intake, "location"),
        "budget": fact_value(intake, "budget"),
        "evidence": evidence,
        "rule_version": RULE_VERSION,
        "score": score,
        "priority": priority,
        "missing_fields": missing_fields(intake),
    }
