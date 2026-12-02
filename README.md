# CoreStore Support

### The Core of Your Business, Powered by AI.

**Version:** 0.6.0  
**Product:** CoreStore AI  
**Status:** Validated development prototype

## Overview

CoreStore Support is an AI-powered customer engagement and business automation platform designed to help small and medium-sized businesses respond to customer inquiries, capture prospective customers and manage requests requiring human assistance.

The platform combines artificial intelligence, configurable business knowledge, persistent customer workflows and a branded business operations dashboard.

## The Business Problem

Small businesses frequently struggle with:

- Missed customer inquiries.
- Repetitive customer support questions.
- Inconsistent customer follow-up.
- Fragmented lead management.
- Limited visibility into customer opportunities.
- Insufficient resources for dedicated customer support teams.

CoreStore Support is designed to address these challenges through a centralized AI-enabled customer experience.

## Implemented Features

### AI Customer Intelligence

- OpenAI API integration.
- Configurable business profiles.
- Weighted knowledge retrieval across keywords, titles and content, with word-form matching.
- Multi-turn conversation context for follow-up questions.
- One-click human hand-off with optional chat transcript.
- Knowledge gap reporting: unanswered questions, with personal details redacted, are listed for business owners.
- Structured AI responses.
- Responsible pricing and escalation behavior.
- Knowledge source references.
- Cross-industry configuration architecture.

### Customer Experience

- Branded React interface.
- Official CoreStore AI logo and visual identity.
- Light and dark theme support.
- Responsive desktop and mobile layouts.
- Customer consultation forms.
- Human assistance request forms.
- Consent-based contact information submission.
- Database-generated submission receipts.

### Business Operations Center

- Protected development administrator access.
- Customer lead management.
- Support ticket management.
- Lead qualification workflows.
- Persistent status updates.
- Business metrics calculated from loaded records.
- Lead pipeline visualization.
- Record refresh and sign-out functionality.

### Reliability Engineering

- 11 automated AI API tests.
- 19 automated business API tests.
- 30 combined passing automated regression tests.
- 20 passing manual MVE acceptance scenarios.
- Successful frontend lint and production build checks.
- Manually verified database persistence and backend restart recovery.

## Technology Stack

| Layer | Technology |
|---|---|
| Frontend | React, Vite, JavaScript, CSS |
| Backend | Python, FastAPI |
| Artificial intelligence | OpenAI Responses API |
| Validation | Pydantic |
| Database | Supabase, PostgreSQL |
| Testing | Pytest, FastAPI TestClient |
| Version control | Git |

## Architecture

Customer and Administrator Interfaces → FastAPI → AI Intelligence and Business Services → OpenAI and Supabase/PostgreSQL

The application separates AI intelligence, business logic, API communication, data persistence and presentation responsibilities.

Additional technical documentation is available in `docs/architecture.md`.

## Local Development

### Backend

From the project root:

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

Create a local `.env` file using `.env.example` as a reference. Configure the required OpenAI and Supabase credentials, active business identifier and development administrator token.

Initialize a dedicated development database by running the SQL migrations in `backend/migrations/` in numeric order (`001_…`, `002_…`, `003_…`) in the Supabase SQL Editor.

Start the API:

```bash
python -m uvicorn main:app --reload --host 127.0.0.1 --port 8000
```

### Frontend

From the project root in a separate terminal:

```bash
cd frontend
npm ci
npm run dev -- --port 5173 --strictPort
```

The frontend defaults to the local backend at port 8000. Use `VITE_API_URL` if a different backend URL is required.

### Local Application URLs

- Customer workspace: http://localhost:5173/
- Business Operations Center: http://localhost:5173/admin
- API documentation: http://127.0.0.1:8000/docs
- Health endpoint: http://127.0.0.1:8000/health

## Automated Testing

From the backend directory with the Python virtual environment activated:

```bash
python -m pytest test_api.py test_business_api.py -v
```

Reported development milestone result: 30 passed.

The business API tests use mocked external service operations. They do not establish comprehensive database security or production tenant isolation.

Frontend verification:

```bash
npm run lint
npm run build
```

Run these commands from the frontend directory.

## Development Limitations

CoreStore Support v0.6.0 is a development prototype, not a production-ready commercial SaaS platform.

Outstanding requirements include:

- Production user authentication.
- Role-based authorization.
- Verified multi-tenant data isolation.
- Abuse prevention and rate limiting.
- Automated business notifications.
- Intelligent lead qualification and follow-up.
- Persistent conversation management.
- Record pagination and comprehensive analytics.
- Customer data retention and privacy safeguards.
- Production monitoring and deployment.
- Independent customer validation.

The current administrator interface uses a temporary shared development token. It must not be exposed through an unrestricted public deployment.

## Product Evaluation

The developer-conducted MVE evaluation produced:

- Technical acceptance: 20/20.
- Automated regression: 30/30.
- Internal experience assessment: 44/70.
- Perceived commercial value: 2/10.

The technical foundation is functional, but commercial differentiation and customer validation remain important development priorities.

No verified customer revenue, production adoption or return-on-investment claims are made.

## Additional Documentation

- `docs/architecture.md`
- `docs/acceptance-testing.md`
- `docs/demo-script.md`
- `docs/product-improvements.md`
- `CHANGELOG.md`

---

**CoreStore AI**

The Core of Your Business, Powered by AI.