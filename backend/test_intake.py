"""
CoreStore Support: intake rules (v0.7 step 2).

The rules in intake.py are plain functions, so the
same inputs must always give the same result.

  AT-09  what the customer did not say stays unknown
  AT-10  the score is reproducible, with its
         evidence and what is missing
"""

import copy

import pytest

import intake


BUSINESS = {
    "business_name": "Hill Country Remodeling",
    "products_and_services": ["Kitchen remodeling", "Bathroom renovation"],
}

KNOWLEDGE_BASE = {
    "business_name": "Hill Country Remodeling",
    "documents": [
        {
            "id": "KB001",
            "category": "services",
            "title": "Deck building",
            "keywords": ["patio", "pergola"],
        },
        {
            "id": "KB002",
            "category": "pricing",
            "title": "Roofing prices",
            "keywords": ["roof"],
        },
    ],
}

AREAS = ("Austin", "Round Rock")

MESSAGES = [
    (1, "Hi, I'd like a kitchen renovation   next month."),
    (3, "We're in Round Rock. Budget is around $20k."),
]


def fact(value, sequence_no=1):

    return {"value": value, "sequence_no": sequence_no}


FULL = {
    "facts": {
        "service_type": fact("kitchen renovation"),
        "timeline": fact("next month"),
        "location": fact("Round Rock", 3),
        "budget": fact("around $20k", 3),
    },
    "contact_intent": {"intent": "callback", "sequence_no": 3},
}


def qualify(understood, areas=AREAS, has_phone=True):

    return intake.qualify(
        understood, BUSINESS, KNOWLEDGE_BASE, areas, has_phone
    )


# ==========================================
# FACTS
# ==========================================

def test_only_the_customers_words_are_kept():

    kept = intake.validate_facts(
        {
            "service_type": "Kitchen Renovation",
            # Spacing and case may differ
            "timeline": "renovation next   MONTH",
            "location": "Round Rock",
            # A different amount from the one stated
            "budget": "$25k",
        },
        MESSAGES
    )

    assert kept == {
        "service_type": fact("Kitchen Renovation", 1),
        "timeline": fact("renovation next MONTH", 1),
        "location": fact("Round Rock", 3),
    }


@pytest.mark.parametrize(
    "value",
    [None, "", " ", "x", 42, ["kitchen"], "k" * 201, "not said at all"]
)
def test_unusable_values_are_dropped(value):

    assert intake.validate_facts({"service_type": value}, MESSAGES) == {}


def test_unknown_fact_names_are_ignored():

    assert intake.validate_facts({"email": "Round Rock"}, MESSAGES) == {}


def test_the_latest_matching_message_is_the_evidence():

    kept = intake.validate_facts(
        {"location": "Austin"},
        [(1, "I'm in Austin"), (5, "Yes, Austin")]
    )

    assert kept["location"]["sequence_no"] == 5


def test_merge_keeps_earlier_facts_and_takes_newer_ones():

    stored = {"facts": {"timeline": fact("next month")}}

    merged = intake.merge_intake(
        stored,
        {"timeline": fact("in March", 5), "location": fact("Austin", 5)},
        "information",
        5
    )

    assert merged == {
        "facts": {
            "timeline": fact("in March", 5),
            "location": fact("Austin", 5),
        },
    }

    # The stored copy is not changed
    assert stored == {"facts": {"timeline": fact("next month")}}


@pytest.mark.parametrize("intent", sorted(intake.CONTACT_INTENTS))
def test_asking_to_be_contacted_is_remembered(intent):

    merged = intake.merge_intake({}, {}, intent, 7)

    assert merged == {
        "contact_intent": {"intent": intent, "sequence_no": 7},
    }

    # A later ordinary question does not undo it
    assert intake.merge_intake(merged, {}, "information", 9) == merged


@pytest.mark.parametrize(
    "stored",
    [
        None,
        "facts",
        [],
        {"facts": "none"},
        {"facts": {"service_type": "kitchen"}},
        {"facts": {"service_type": {"value": 5, "sequence_no": 1}}},
        {"facts": {"service_type": {"value": "kitchen"}}},
        {"facts": {"password": fact("hunter2")}},
        {"contact_intent": {"intent": "information", "sequence_no": 1}},
        {"contact_intent": "callback"},
        {"anything_else": True},
    ]
)
def test_malformed_stored_intake_is_ignored(stored):

    assert intake.clean_intake(stored) == {}


def test_missing_fields_never_include_budget():

    assert intake.missing_fields({}) == [
        "service_type", "timeline", "location",
    ]

    assert intake.missing_fields(FULL) == []


def test_interest_summary_uses_the_customers_words():

    assert intake.interest_summary(FULL, "ignored") == (
        "kitchen renovation. When: next month. Where: Round Rock"
    )

    assert intake.interest_summary({}, "  Can someone call me?  ") == (
        "Can someone call me?"
    )

    assert len(intake.interest_summary({}, "x" * 2000)) == 500


# ==========================================
# QUALIFICATION (AT-10)
# ==========================================

def test_full_evidence_scores_one_hundred():

    result = qualify(FULL)

    assert (result["score"], result["priority"]) == (100, "high")

    assert result["rule_version"] == intake.RULE_VERSION

    assert result["missing_fields"] == []

    assert result["intent"] == "callback"

    assert {
        name: criterion["points"]
        for name, criterion in result["evidence"].items()
    } == {
        "service_fit": 30,
        "service_area": 20,
        "timing": 20,
        "contact_intent": 20,
        "contact_details": 10,
    }

    # Each scored criterion points at the customer's message
    assert result["evidence"]["service_area"]["sequence_no"] == 3

    # Budget is recorded, never scored
    assert result["budget"] == "around $20k"

    assert "budget" not in result["evidence"]


def test_the_same_inputs_give_the_same_result():

    before = copy.deepcopy(FULL)

    assert qualify(FULL) == qualify(copy.deepcopy(FULL))

    assert FULL == before


def test_too_little_evidence_is_unassessed():
    """A plain contact form: only the contact details are known."""

    result = qualify({}, has_phone=False)

    assert (result["score"], result["priority"]) == (None, "unassessed")

    assert result["missing_fields"] == [
        "service_type", "timeline", "location",
    ]

    assert result["intent"] is None

    assert all(
        result[name] is None
        for name in ("service_type", "timeline", "location", "budget")
    )

    assert [
        name for name, criterion in result["evidence"].items()
        if criterion["assessed"]
    ] == ["contact_details"]

    assert result["evidence"]["contact_details"]["points"] == 5


def without(*names, contact=True):

    understood = copy.deepcopy(FULL)

    for name in names:
        del understood["facts"][name]

    if not contact:
        del understood["contact_intent"]

    return understood


@pytest.mark.parametrize(
    "understood, areas, has_phone, score, priority",
    [
        # No phone: 5 of the 10 contact points
        (FULL, AREAS, False, 95, "high"),
        # Service areas not listed: not assessed, no points
        (FULL, (), True, 80, "high"),
        (without("location"), AREAS, True, 80, "high"),
        (without("timeline"), AREAS, True, 80, "high"),
        (without("timeline", "location"), AREAS, False, 55, "medium"),
        # Three criteria assessed, few points
        (without("service_type", "location", contact=True), AREAS, False, 45, "medium"),
        (without("service_type", "location", contact=False), AREAS, True, None, "unassessed"),
        (without("timeline", "location", contact=False), AREAS, True, None, "unassessed"),
    ]
)
def test_score_and_priority(understood, areas, has_phone, score, priority):

    result = qualify(understood, areas, has_phone)

    assert (result["score"], result["priority"]) == (score, priority)


def test_unlisted_service_and_area_are_assessed_without_points():

    understood = copy.deepcopy(FULL)

    understood["facts"]["service_type"] = fact("swimming pool")

    understood["facts"]["location"] = fact("Dallas", 3)

    result = qualify(understood)

    evidence = result["evidence"]

    assert evidence["service_fit"]["assessed"] is True

    assert evidence["service_fit"]["points"] == 0

    assert "Needs review" in evidence["service_fit"]["note"]

    assert evidence["service_area"]["points"] == 0

    # timing 20, asked for contact 20, contact details 10
    assert (result["score"], result["priority"]) == (50, "medium")


def test_low_priority_needs_evidence_too():

    understood = {
        "facts": {
            "service_type": fact("swimming pool"),
            "location": fact("Dallas", 3),
        },
    }

    result = qualify(understood, has_phone=False)

    assert (result["score"], result["priority"]) == (5, "low")


@pytest.mark.parametrize(
    "service, fits",
    [
        ("kitchen renovation", True),
        ("my bathroom", True),
        # From a "services" knowledge document
        ("a new deck", True),
        ("pergola", True),
        # A pricing document does not make it a service
        ("roof repair", False),
        ("the", False),
    ]
)
def test_service_fit(service, fits):

    understood = {"facts": {"service_type": fact(service)}}

    criterion = qualify(understood)["evidence"]["service_fit"]

    assert criterion["points"] == (30 if fits else 0)
