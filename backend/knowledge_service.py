import json
import math
import re

from pathlib import Path


BASE_DIR = Path(__file__).resolve().parent


# ==========================================
# RETRIEVAL SETTINGS (IMP-016)
# ==========================================

# How strongly a match in each document field counts.
FIELD_WEIGHTS = {
    "keywords": 3.0,
    "title": 2.0,
    "content": 1.0,
}

# Words from earlier customer messages count for
# less than words in the current question.
CONTEXT_WEIGHT = 0.5

# Common words that carry no meaning for search.
STOPWORDS = frozenset("""
a about above after again all also am an and any are as at be
because been being below between both but by can could did do does
doing down during each few for from further had has have having he
her here hers him his how i if in into is it its itself just let me
more most much my no nor not now of off on once only or other our
ours out over own please same she should so some such than that the
their theirs them then there these they this those through to too
under until up very was we were what when where which while who whom
why will with would you your yours tell know want need get like
""".split())


def load_knowledge_base() -> dict:
    """Load the business knowledge base."""

    knowledge_path = BASE_DIR / "knowledge_base.json"

    with knowledge_path.open(
        "r",
        encoding="utf-8"
    ) as file:

        return json.load(file)


# ==========================================
# TEXT NORMALIZATION
# ==========================================

def stem(word: str) -> str:
    """
    Reduce a word to a simple root so that
    related forms match, for example
    price / prices / pricing -> "pric"
    lead / leads -> "lead".
    """

    for suffix in ("ing", "es", "ed", "s", "e"):

        if (
            word.endswith(suffix)
            and len(word) - len(suffix) >= 3
        ):
            return word[: -len(suffix)]

    return word


def tokenize(text: str) -> set[str]:
    """Convert text into normalized search terms."""

    return {
        stem(word)
        for word in re.findall(r"[a-z0-9]+", text.lower())
        if word not in STOPWORDS and len(word) > 1
    }


# ==========================================
# RETRIEVAL
# ==========================================

def _document_fields(document: dict) -> dict[str, set[str]]:

    return {
        "keywords": tokenize(" ".join(document.get("keywords", []))),
        "title": tokenize(document.get("title", "")),
        "content": tokenize(document.get("content", "")),
    }


def retrieve_knowledge(
    question: str,
    documents: list[dict],
    limit: int = 3,
    context: list[str] | None = None
) -> list[dict]:
    """
    Retrieve the documents most relevant to a question.

    Each query term scores by where it appears in a
    document (keywords > title > content) and by how
    rare it is across the knowledge base, so words that
    appear everywhere (like the business name) count
    for little. Earlier customer messages in `context`
    help resolve follow-ups such as "how much is that?".
    """

    if not documents:
        return []

    query_terms = {
        term: 1.0 for term in tokenize(question)
    }

    for text in context or []:
        for term in tokenize(text):
            query_terms.setdefault(term, CONTEXT_WEIGHT)

    if not query_terms:
        return []

    indexed = [
        (document, _document_fields(document))
        for document in documents
    ]

    # Document frequency: how many documents use each term
    total = len(indexed)

    def rarity(term: str) -> float:

        frequency = sum(
            1 for _, fields in indexed
            if any(term in terms for terms in fields.values())
        )

        return math.log(1 + total / frequency) if frequency else 0.0

    weights = {term: rarity(term) for term in query_terms}

    scored_documents = []

    for position, (document, fields) in enumerate(indexed):

        score = 0.0

        for term, query_weight in query_terms.items():

            field_weight = max(
                (
                    FIELD_WEIGHTS[name]
                    for name, terms in fields.items()
                    if term in terms
                ),
                default=0.0
            )

            score += query_weight * field_weight * weights[term]

        if score > 0:
            scored_documents.append((score, position, document))

    # Highest score first; ties keep knowledge base order
    scored_documents.sort(key=lambda item: (-item[0], item[1]))

    return [
        document
        for _, _, document in scored_documents[:limit]
    ]


def format_knowledge(documents: list[dict]) -> str:
    """Format retrieved documents for the AI model."""

    if not documents:
        return "No matching business knowledge found."

    formatted_documents = []

    for document in documents:

        formatted_documents.append(
            f"Source ID: {document['id']}\n"
            f"Title: {document['title']}\n"
            f"Content: {document['content']}"
        )

    return "\n\n".join(formatted_documents)
