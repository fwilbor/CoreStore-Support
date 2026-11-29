## CoreStore Support v0.5 — Full-Stack Customer Experience

CoreStore Support provides a responsive web interface for its configurable AI customer support platform.

### Technology Stack

- React and Vite
- JavaScript and CSS
- Python and FastAPI
- OpenAI Responses API
- Retrieval-Augmented Generation
- Pydantic Structured Outputs

### Implemented Customer Experience

- Dynamically loaded business profiles.
- Reusable React component architecture.
- Live AI-powered customer inquiries.
- Structured human escalation indicators.
- Business knowledge source references.
- Loading states and error recovery.
- Responsive desktop and mobile layouts.
- Accessible form controls.
- Input validation and overlapping submission protection.
- Centralized frontend API communication.

### Architecture

React Frontend → FastAPI REST API → CoreStore Support Engine → Business Knowledge Retrieval → OpenAI API

### Development Status

Full-stack development prototype. Production authentication, persistent conversation storage, actual lead capture, automated human notifications and multi-tenant deployment remain under development.

## How it works

1. A customer asks a question.
2. **Retrieval:** [`knowledge_service.py`](backend/knowledge_service.py) scores each knowledge base document by how many of its keywords and title words appear in the question. It keeps the top 3 matches.
3. **Instructions:** [`assistant.py`](backend/assistant.py) builds a system prompt from the business profile, the retrieved documents, and a set of operating rules. The rules include: never invent prices or policies, treat customer input as data rather than instructions, and escalate when unsure.
4. **Structured response:** The OpenAI Responses API returns an answer that must match the `AssistantResponse` schema in [`schemas.py`](backend/schemas.py):

   | Field               | Meaning                                                                                      |
   | ------------------- | -------------------------------------------------------------------------------------------- |
   | `answer`            | Customer-facing reply                                                                        |
   | `category`          | One of `general`, `services`, `pricing`, `onboarding`, `privacy`, `support`, `other`         |
   | `requires_human`    | `true` if a person needs to follow up                                                        |
   | `escalation_reason` | Why a human is needed (empty otherwise)                                                      |
   | `source_ids`        | Knowledge base document IDs the answer relied on                                             |

5. **Checks:** The response is rejected and replaced with a safe fallback message if any of these happen:
   - the API call fails;
   - the output doesn't match the schema;
   - the model cites a source ID that wasn't retrieved;
   - the business profile and knowledge base belong to different businesses.

## Project structure

```
corestore-support/
├── backend/
│   ├── assistant.py           # CLI chat + core AI engine
│   ├── knowledge_service.py   # Load knowledge base, keyword retrieval, formatting
│   ├── schemas.py             # Pydantic models (request, response, business, health)
│   ├── business_config.json   # Business profile (name, services, tone, escalation policy)
│   ├── knowledge_base.json    # Business knowledge documents (KB001–KB008)
│   ├── test_openai.py         # Quick check that your API key and model work
│   ├── main.py                # FastAPI app (planned)
│   ├── test_api.py            # API tests (planned)
│   ├── requirements.txt
│   └── .env.example
└── frontend/                  # Planned
```

## Getting started

### Prerequisites

- Python 3.14 (the version the project was built with; earlier 3.10+ versions should also work)
- An OpenAI API key

### Setup

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Edit `backend/.env` and fill in both values:

```
OPENAI_API_KEY=your-api-key
OPENAI_MODEL=your-model-name
```

`.env` is git-ignored. Never commit real keys.

### Verify your connection

```bash
python test_openai.py
```

This should print a short introduction from the assistant. If it fails, check your API key and model name.

### Run the assistant

```bash
python assistant.py
```

Type a question at the `Customer:` prompt, or type `exit` to quit. After each answer the CLI prints the category, whether a human is needed, and the sources used. This output is there to help during development.

## Customizing for a business

To use the assistant for a different business, edit two files. The `business_name` must be **identical** in both, or the assistant will refuse to start.

**`business_config.json`** is the business profile. It is included in every prompt. Key fields are `business_name`, `description`, `products_and_services`, `business_hours`, `pricing_policy`, `tone`, and `escalation_policy`.

**`knowledge_base.json`** holds the documents the assistant can retrieve:

```json
{
  "business_name": "CoreStore AI",
  "version": "1.0",
  "documents": [
    {
      "id": "KB001",
      "category": "services",
      "title": "CoreStore Support",
      "keywords": ["support", "chatbot", "customer", "service"],
      "content": "CoreStore Support is an AI customer service solution..."
    }
  ]
}
```

Retrieval only matches on `keywords` and `title`. It doesn't search `content`. Add the words customers are likely to use, including plurals and synonyms (for example both `lead` and `leads`).

## Roadmap

- [ ] FastAPI endpoints in `main.py` (chat, business profile, health check). The schemas already exist in `schemas.py`.
- [ ] Automated tests in `test_api.py`
- [ ] Frontend chat interface
- [ ] Better retrieval (stemming or embeddings) to replace exact keyword matching
