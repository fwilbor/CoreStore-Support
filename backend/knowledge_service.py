import json
import re

from pathlib import Path


BASE_DIR = Path(__file__).resolve().parent


def load_knowledge_base() -> dict:
    """Load the business knowledge base."""

    knowledge_path = BASE_DIR / "knowledge_base.json"

    with knowledge_path.open(
        "r",
        encoding="utf-8"
    ) as file:

        return json.load(file)


def tokenize(text: str) -> set[str]:
    """Convert text into searchable words."""

    return set(
        re.findall(r"\b\w+\b", text.lower())
    )


def retrieve_knowledge(
    question: str,
    documents: list[dict],
    limit: int = 3
) -> list[dict]:
    """Retrieve knowledge relevant to a question."""

    question_words = tokenize(question)

    scored_documents = []

    for document in documents:

        keywords = " ".join(
            document["keywords"]
        )

        keyword_words = tokenize(keywords)

        title_words = tokenize(
            document["title"]
        )

        keyword_score = len(
            question_words.intersection(
                keyword_words
            )
        )

        title_score = len(
            question_words.intersection(
                title_words
            )
        )

        score = (keyword_score * 2) + title_score

        if score > 0:

            scored_documents.append(
                (score, document)
            )

    scored_documents.sort(
        key=lambda item: item[0],
        reverse=True
    )

    return [
        document
        for score, document
        in scored_documents[:limit]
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
