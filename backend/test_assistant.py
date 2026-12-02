# ==========================================
# CORESTORE SUPPORT
# IMP-016: Conversation Context and Retrieval Tests
# ==========================================

import os

from types import SimpleNamespace
from unittest.mock import patch

import pytest

os.environ.setdefault("OPENAI_API_KEY", "test-key")
os.environ.setdefault("OPENAI_MODEL", "test-model")

import assistant

from knowledge_service import retrieve_knowledge, stem, tokenize
from schemas import AssistantResponse, ChatTurn


# ==========================================
# FICTIONAL TEST KNOWLEDGE BASE
# ==========================================

DOCUMENTS = [
    {
        "id": "DOC1",
        "title": "Acme Phone Answering",
        "keywords": ["voice", "phone", "call"],
        "content": "Acme answers telephone calls after hours."
    },
    {
        "id": "DOC2",
        "title": "Acme Pricing",
        "keywords": ["price", "cost", "quote"],
        "content": "Pricing is confirmed by a representative."
    },
    {
        "id": "DOC3",
        "title": "Acme Onboarding",
        "keywords": ["setup", "start"],
        "content": "Onboarding includes a CRM integration review."
    },
]

BUSINESS = {"business_name": "Acme"}

KNOWLEDGE_BASE = {
    "business_name": "Acme",
    "documents": DOCUMENTS
}


def ids(documents):
    return [document["id"] for document in documents]


# ==========================================
# RETRIEVAL
# ==========================================

@pytest.mark.parametrize(
    "words",
    [
        ("price", "prices", "pricing"),
        ("lead", "leads"),
        ("integrate", "integrates"),
    ]
)
def test_word_forms_share_a_stem(words):

    assert len({stem(word) for word in words}) == 1


def test_stopwords_are_ignored():

    assert tokenize("What is the price?") == {"pric"}


def test_plural_and_verb_forms_match_keywords():

    assert ids(retrieve_knowledge(
        "What are your prices?", DOCUMENTS
    ))[0] == "DOC2"


def test_document_content_is_searched():

    # "CRM" and "integration" appear only in content
    assert ids(retrieve_knowledge(
        "Do you offer CRM integrations?", DOCUMENTS
    )) == ["DOC3"]


def test_common_terms_do_not_dominate():

    # "Acme" is in every title; "phone" decides it
    assert ids(retrieve_knowledge(
        "Acme phone service", DOCUMENTS
    ))[0] == "DOC1"


def test_follow_up_uses_conversation_context():

    question = "How much is that?"

    assert retrieve_knowledge(question, DOCUMENTS) == []

    assert ids(retrieve_knowledge(
        question,
        DOCUMENTS,
        context=["Tell me about phone answering"]
    ))[0] == "DOC1"


def test_current_question_outweighs_context():

    assert ids(retrieve_knowledge(
        "What does setup cost?",
        DOCUMENTS,
        context=["Tell me about phone answering"]
    ))[0] == "DOC2"


def test_no_match_and_limit():

    assert retrieve_knowledge("weather", DOCUMENTS) == []

    assert retrieve_knowledge("?!", DOCUMENTS) == []

    assert len(retrieve_knowledge(
        "phone price setup", DOCUMENTS, limit=2
    )) == 2


# ==========================================
# ASSISTANT MODEL INPUT
# ==========================================

def parsed_response(source_ids=None):

    return SimpleNamespace(
        status="completed",
        output_parsed=AssistantResponse(
            answer="Pricing is confirmed by a representative.",
            category="pricing",
            requires_human=True,
            escalation_reason="Pricing needs confirmation.",
            source_ids=source_ids or [],
            knowledge_gap=False
        )
    )


HISTORY = [
    ChatTurn(role="customer", text="Tell me about phone answering"),
    ChatTurn(role="assistant", text="Acme answers calls after hours."),
]


def test_history_is_sent_to_the_model():

    with patch.object(
        assistant.client.responses,
        "parse",
        return_value=parsed_response(["DOC1"])
    ) as mock_parse:

        result = assistant.ask_assistant(
            "How much is that?",
            BUSINESS,
            KNOWLEDGE_BASE,
            history=HISTORY
        )

    kwargs = mock_parse.call_args.kwargs

    assert kwargs["input"] == [
        {"role": "user", "content": "Tell me about phone answering"},
        {"role": "assistant", "content": "Acme answers calls after hours."},
        {"role": "user", "content": "How much is that?"},
    ]

    # Context retrieved the phone document, so citing it is valid
    assert "Source ID: DOC1" in kwargs["instructions"]

    assert result.source_ids == ["DOC1"]


def test_no_history_sends_only_the_question():

    with patch.object(
        assistant.client.responses,
        "parse",
        return_value=parsed_response()
    ) as mock_parse:

        assistant.ask_assistant(
            "What are your prices?",
            BUSINESS,
            KNOWLEDGE_BASE
        )

    assert mock_parse.call_args.kwargs["input"] == [
        {"role": "user", "content": "What are your prices?"}
    ]


def test_build_input_preserves_order():

    turns = assistant.build_input("Next?", HISTORY)

    assert [turn["role"] for turn in turns] == [
        "user", "assistant", "user"
    ]


# ==========================================
# IMP-017: KNOWLEDGE GAP FLAG
# ==========================================

def test_instructions_explain_knowledge_gap():

    instructions = assistant.build_instructions(BUSINESS, [])

    assert "knowledge_gap" in instructions


def test_fallbacks_are_not_knowledge_gaps():

    assert assistant.ask_assistant(
        "   ", BUSINESS, KNOWLEDGE_BASE
    ).knowledge_gap is False
