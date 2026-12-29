# CoreStore Support — Technical Architecture

## 1. System Overview

CoreStore Support uses a layered full-stack architecture separating customer presentation, business management, application services, artificial intelligence and persistent data storage.

## 2. Architecture Diagram

```mermaid
flowchart TD
    C[Customer Workspace] --> API[Frontend API Service]
    O[Administrator Workspace] --> API
    API --> F[FastAPI Backend]
    F --> A[AI Intelligence Service]
    F --> B[Business Workflow Service]
    K[Business Knowledge Base] --> A
    P[Business Configuration] --> A
    A --> AI[OpenAI Responses API]
    B --> D[Supabase PostgreSQL]
    D --> L[Customer Leads]
    D --> T[Support Tickets]
    D --> E[Business Profiles]
```

## 3. Frontend Architecture

The React frontend contains two workspaces.

### Customer Workspace

Responsible for:

- AI conversation presentation.
- Business profile presentation.
- Consultation requests.
- Human assistance requests.
- Consent collection.
- Loading, success and error feedback.

### Business Operations Center

Responsible for:

- Administrator sign-in with a Supabase account or the optional development token.
- Customer lead retrieval.
- Support ticket retrieval.
- Record status management.
- Derived business metrics.
- Lead pipeline visualization.
- Session state management.
- Team management: invitations, roles and removal by owners, and a choose-a-password step for people arriving from an invitation email (v0.7 step 7).
- Customers' deletion requests and the activity log, for owners and administrators (v0.7 step 7).

The frontend communicates with FastAPI through a centralized API service module.

## 4. Backend Architecture

| Module | Responsibility |
|---|---|
| main.py | FastAPI application and route registration |
| tenant_service.py | Per-business profile and knowledge loading, cache and fallback |
| auth.py | Administrator sign-in, memberships and business choice |
| public_routes.py | Version 1 public customer API (`/api/v1/public/{slug}/…`) |
| sessions.py | Visitor session tokens and the server-side conversation store |
| api_errors.py | Standard error format and request IDs for `/api/v1` |
| origins.py | Websites allowed to call the API and to open sessions |
| rate_limit.py | Rate limits for chat, contact forms and failed sign-ins |
| retention.py | Daily deletion of expired customer records |
| assistant.py | OpenAI interaction and response generation |
| knowledge_service.py | Weighted knowledge retrieval with word-form matching |
| schemas.py | AI request and response contracts |
| business_routes.py | Business API endpoints |
| business_service.py | Persistent business operations |
| business_schemas.py | Business request and response validation |
| database.py | Supabase client initialization |
| business_config.json | Fallback profile for the default business |
| knowledge_base.json | Fallback knowledge for the default business |

## 5. AI Response Pipeline

1. Receive the customer question.
2. Validate the request.
3. Retrieve relevant business knowledge.
4. Construct business-specific instructions.
5. Request a structured OpenAI response.
6. Validate the returned response.
7. Return the answer and response metadata.
8. Display the response in the customer workspace.

The current retrieval engine uses weighted term matching rather than vector embeddings:

- It searches keywords (weight 3), titles (weight 2) and content (weight 1).
- It reduces words to simple stems, so price, prices and pricing match.
- It removes common words.
- It gives less weight to terms that appear in many documents.
- Words from the latest two customer messages count at half weight, so follow-up questions retrieve the right documents.

The client sends the latest 10 conversation turns with each question. Clients can alter those turns, so the assistant uses them only to understand the question and never treats them as verified facts.

## 6. Database Design

### businesses

Stores the identity of each configured business.

### leads

Stores customer consultation requests, contact information, consent, business ownership and lead status.

### support_tickets

Stores requests requiring human assistance, contact information, descriptions, consent, business ownership and ticket status.

```mermaid
erDiagram
    BUSINESSES ||--o{ LEADS : owns
    BUSINESSES ||--o{ SUPPORT_TICKETS : owns

    BUSINESSES {
        uuid id PK
        text name
        text industry
        timestamptz created_at
    }

    LEADS {
        uuid id PK
        uuid business_id FK
        text name
        text email
        text interest
        boolean consent
        text status
        timestamptz created_at
    }

    SUPPORT_TICKETS {
        uuid id PK
        uuid business_id FK
        text email
        text subject
        text description
        boolean consent
        text status
        timestamptz created_at
    }
```

## 7. API Endpoints

| Method | Endpoint | Access |
|---|---|---|
| GET | / | Public |
| GET | /health | Public |
| GET | /api/business | Public |
| POST | /api/chat | Public |
| POST | /api/leads | Public |
| POST | /api/tickets | Public |
| GET | /api/admin/businesses | Signed-in administrator |
| GET | /api/admin/me | Signed-in administrator |
| GET | /api/admin/leads | Signed-in administrator |
| GET | /api/admin/tickets | Signed-in administrator |
| PATCH | /api/admin/leads/{lead_id} | Signed-in administrator |
| PATCH | /api/admin/tickets/{ticket_id} | Signed-in administrator |
| GET | /api/admin/knowledge-gaps | Signed-in administrator |
| PATCH | /api/admin/knowledge-gaps/{gap_id} | Signed-in administrator |
| GET | /api/admin/knowledge | Signed-in administrator |
| POST | /api/admin/knowledge | Owner or administrator role |
| PATCH | /api/admin/knowledge/{document_id} | Owner or administrator role |
| GET, POST | /api/admin/knowledge/drafts | Signed-in administrator |
| PATCH | /api/admin/knowledge/drafts/{draft_id} | Signed-in administrator |
| DELETE | /api/admin/knowledge/drafts/{draft_id} | Author, owner or administrator |
| POST | /api/admin/knowledge/drafts/{draft_id}/publish | Owner or administrator role |
| GET | /api/admin/knowledge/{document_id}/versions | Signed-in administrator |
| POST | /api/admin/knowledge/{document_id}/rollback | Owner or administrator role |
| POST | /api/admin/knowledge/preview | Signed-in administrator |
| GET | /api/admin/business | Signed-in administrator |
| PATCH | /api/admin/business | Owner or administrator role |
| GET | /api/admin/privacy | Signed-in administrator |
| PATCH | /api/admin/privacy | Owner or administrator role |
| POST | /api/admin/customers/erase | Owner or administrator role |

The older public endpoints above accept an optional `X-CoreStore-Business` header naming the business. Without it, the default business (`CORESTORE_BUSINESS_ID`) is used. They remain for local development.

Version 1 public endpoints (used by the customer workspace):

| Method | Endpoint | Access |
|---|---|---|
| POST | /api/v1/public/{slug}/sessions | Public |
| POST | /api/v1/public/{slug}/chat | Visitor session |
| POST | /api/v1/public/{slug}/leads | Visitor session |
| POST | /api/v1/public/{slug}/tickets | Visitor session |

A visitor session is a signed, short-lived token tied to one business and one conversation. The conversation is stored in Postgres and is the only source of chat context.

## 8. Security Architecture

The current development implementation includes:

- Backend request validation.
- Customer consent validation.
- Rejection of unexpected request fields.
- Server-controlled business identifiers.
- Individual administrator accounts through Supabase Auth (IMP-012).
- Business membership (`business_members`) determines which business an administrator acts for. The browser can only choose among the user's own memberships, using the `X-CoreStore-Business` header. `GET /api/admin/businesses` lists them for the dashboard's business picker.
- Administrator database requests run as the signed-in user with the publishable key, so Row Level Security policies enforce tenant isolation in Postgres (IMP-013).
- Administrators can read their business's records and update only the `status` column (column-level grants).
- Business-specific query filtering is kept in application code as a second layer.
- The privileged secret key is stored only on the backend and is used only for public customer submissions and token verification.
- No direct browser database access.
- Visitor sessions (v0.7): signed tokens bound to a business and a conversation, 30 minutes idle and 24 hours absolute. A token is refused at any other business's address.
- Conversations are stored server-side, readable only by the backend, and deleted after expiry. Browser-supplied history is not accepted by `/api/v1`.
- Each business can list the websites allowed to open sessions. This is a signal against abuse, not authentication.
- Rate limits on chat, contact forms and failed sign-ins, held in the backend process's memory (IMP-014).
- Per-business retention period with a daily clean-up, and customer erasure by email address (IMP-014).
- The development token is refused when `CORESTORE_ENV=production`.
- Allowed browser origins are set with `CORESTORE_ALLOWED_ORIGINS`.
- Optional development token (`CORESTORE_ADMIN_TOKEN`), checked first with a constant-time comparison and never sent to Supabase Auth. It acts as the owner of `CORESTORE_BUSINESS_ID` through the secret key, so row-level security does not apply. It is disabled when unset and must stay unset in public deployments.

Since migration 005, business profiles and knowledge documents are stored per business in the database. Owners and administrators can edit them; agents can read. The rule is enforced by the API and by row-level security (`has_business_role`). Knowledge changes are versioned by a database trigger. Since migration 012, any member can write a draft, which is stored apart from the document; only owners and administrators can publish it or roll a document back, and customers are answered from published documents only.

Since migration 013, owners manage memberships through the API. The database enforces who may invite, change roles and remove members, keeps at least one owner per business, turns an invitation into a membership only for a signed-in account with the invited, confirmed email address, and writes an activity log of sensitive actions from triggers. A customer's deletion request is recorded by the public API and carried out only when an owner or administrator approves it.

Since v0.7 step 8, production settings are checked at start-up (`config_check.py`), rate limits and a daily AI allowance can be shared between processes through the database (migration 014, `rate_limit.py`, `spend.py`), and a backup can be proven restorable with `restore_drill.py`. Deployment and operations are described in `deployment.md` and `runbooks.md`.

The customer-facing API serves the business named in the address (`/api/v1/public/{slug}/...`). The website widget (`public/widget.js` and `widget.html`, in a frame on the business's own site) and per-business allowed websites were built in v0.7 step 4; the front page and self-service sign-up (`/signup`, migration 016) were added on 2026-12-29. The current page map and API are in `specification.md`.

## 9. Testing Architecture

- 827 automated backend tests (`python -m pytest -q`): API routes with OpenAI, Supabase and email as stand-ins; and `test_database_security.py`, which applies every migration to a temporary Postgres and runs about 500 checks on tenant isolation, roles and the database functions.
- Frontend: lint, production build and a check that no secret reached the bundle. Browser checks are run by hand in headless Chrome during a change (see `acceptance-v0.7.md`); there are no automated frontend tests.
- CI (`.github/workflows/ci.yml`) runs all of the above on every push.

## 10. Future Architecture Requirements

- Production identity management.
- Business membership verification.
- Role-based permissions.
- Verified tenant isolation.
- Rate limiting and abuse prevention.
- Notification services.
- Idempotent customer submissions.
- Persistent conversation history.
- Pagination and analytics.
- Data retention and deletion workflows.
- Continuous integration and deployment.
- Application observability.

## 11. Architecture Status

Version 0.7.0 is deployed for a controlled pilot (Render, see `deployment.md` section 11). Multi-tenant isolation, rate limits, retention and the release gates are built and tested; independent commercial validation, billing and a production-only database project remain outstanding. Sections 1 to 8 above describe the v0.6 foundation and are kept for history; `specification.md` is current.