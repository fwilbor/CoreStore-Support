# CoreStore Support

### The Core of Your Business, Powered by AI.

**Version:** 0.7.0  
**Product:** CoreStore AI  
**Status:** Commercial pilot, live at https://www.corestoreai.com (API at `api.corestoreai.com`, hosted on Render)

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

## What it does (v0.7)

### For a business's customers

- A chat button on the business's own website (`frontend/public/widget.js`), or the full page at `/chat`.
- Answers only from the business's published knowledge, with the number of articles used shown. When the answer isn't there, the assistant says so and offers a person.
- Intelligent intake: when a visitor wants a quote or a callback, the assistant asks only what's missing, shows a summary and asks consent before creating a lead. Human hand-off creates a support ticket, with the transcript attached if the visitor chooses.
- Server-side visitor sessions, duplicate-safe submissions, a privacy notice at `/privacy` and a deletion-request form.

### For the business (Business Operations Center, `/admin`)

- Sign-up at `/signup` creates a business; the owner then invites a team with owner, admin and agent roles.
- A guided setup checklist: profile, hours, first articles, try it, website, install, alerts, team.
- Leads with qualification scores, outcomes (won with a value, lost with a reason), notes, history and follow-up tasks; support tickets; an Action Center of what's due.
- Email alerts for every lead and request, sent by a separate worker through Resend, with delivery reports.
- Knowledge base with drafts, review, publish, version history and rollback; unanswered questions listed as knowledge gaps.
- Website Widget tab with install steps for the common website builders and an "Is it on your website?" check.
- Privacy tab: retention period, customers' deletion requests, erase a customer, activity log.
- Results for the last 7, 30 or 90 days.

### For whoever runs it

- One deployment serves many businesses; each sees only its own data, enforced by the API and by row-level security in Postgres.
- Rate limits and a daily AI allowance shared across processes, a production settings check that refuses to start with unsafe settings, a bundle check for leaked secrets, a backup restore drill, and CI on every push.
- 832 automated backend tests, including about 500 checks run against a real Postgres with every migration applied.

The front page at `/` explains the product and shows pilot pricing (placeholders in `frontend/src/content/landing.js`).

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

Create a local `.env` file using `.env.example` as a reference. You need:
- your OpenAI credentials;
- the Supabase URL, secret key and publishable key;
- the active business identifier;
- optionally, `CORESTORE_ADMIN_TOKEN` for development sign-in (see below).

Initialize a dedicated development database by running the SQL migrations in `backend/migrations/` in numeric order (`001_…` through `014_…`) in the Supabase SQL Editor.

### Administrator accounts

The Business Operations Center uses Supabase Auth. Each user only sees the businesses they are a member of.

**The usual way: sign-up.** A business owner opens `/signup`, enters the business's name, industry and their email address, and is emailed a link to choose a password. That creates the business and makes them its owner (migration `016_self_service_signup.sql`; the sign-up page can be closed with `CORESTORE_SIGNUPS=off`). Supabase's own email sender allows only a few emails an hour, so set up custom SMTP in Supabase before relying on it.

**By hand**, for example for the development business:

1. In Supabase, go to **Authentication → Users → Add user** and create the account with an email and password.
2. Link the account to its business in the SQL Editor:

   ```sql
   insert into public.business_members (business_id, user_id, role)
   select '<business-id>', id, 'owner'
   from auth.users
   where email = '<user-email>';
   ```

   Roles are `owner`, `admin` and `agent`.

   This is needed only for a business's first owner. After that, the owner invites everyone else from the **Team** tab (see below).

3. Recommended: turn off public sign-ups under **Authentication → Sign In / Providers**, so only accounts you create can sign in. An account that isn't linked to a business can't see any data, but there's no reason to allow open registration.

#### Development token

For local development you can still sign in with a shared token instead of an account:

1. Set `CORESTORE_ADMIN_TOKEN` in `backend/.env` to a long random value.
2. On the sign-in form, choose **Development token** and enter that value.

The token acts as the owner of `CORESTORE_BUSINESS_ID`. It uses the secret key, so row-level security does not apply. Leave it unset in any public deployment. When it is unset, only account sign-in works.

The **Development token** choice is shown only when the page is served from `localhost` or `127.0.0.1`. Visitors to the public site see the account form alone. To offer it on another address (a staging host, say), build with `VITE_DEV_TOKEN_SIGNIN=on`.

Start the API:

```bash
python -m uvicorn main:app --reload --host 127.0.0.1 --port 8000
```

### Owner alerts

Each new lead and support ticket queues an email alert (migration `009_…`). Alerts are sent through [Resend](https://resend.com) by a separate process:

1. In Resend, verify a sending domain and create an API key.
2. In `backend/.env`, set `RESEND_API_KEY`, `CORESTORE_ALERT_FROM` (an address on that domain) and `CORESTORE_DASHBOARD_URL`.
3. From the backend directory, with the virtual environment activated, run:

```bash
python worker.py
```

For local development you can skip the second process: set `CORESTORE_ALERT_WORKER=inline` and the API sends alerts itself. Until the settings are filled in, alerts wait in the queue and the Alerts tab says so.

### Website widget

A business adds its assistant to its own website with one line, shown ready to copy in the **Website Widget** tab of the Business Operations Center:

```html
<script src="https://YOUR-CORESTORE-ADDRESS/widget.js" data-business="your-business-slug" async></script>
```

In local development the address is `http://localhost:5173`. List the business's website under **Websites allowed to show the assistant** in the same tab before going live.

### Owner command center

The **Action Center** tab lists every open follow-up, overdue first. Open a lead from **Customer Leads** to record its outcome (Won with a value, Lost with a reason), assign it, add notes and see its history. The **Overview** shows results for the last 7, 30 or 90 days. These need migration `011_command_center.sql`.

### Knowledge workflow

In the **Knowledge Base** tab any member can draft a new document or a change. Customers keep getting the published wording until an owner or administrator reviews the draft and publishes it. "Try a question" shows how the assistant would answer with the draft. **History** on a document lists earlier versions and lets an owner or administrator restore one. In **Knowledge Gaps**, repeated questions are counted on one gap, and a gap is marked answered by choosing the document that answers it. Needs migration `012_knowledge_workflow.sql`.

### Team and privacy requests

In the **Team** tab an owner invites people by email, changes roles and removes members. A business always keeps at least one owner. For invitation emails to work:

1. In Supabase, open **Authentication → URL Configuration** and add the dashboard's address ending in `/admin` to the redirect addresses (locally `http://localhost:5173/admin`).
2. Set `CORESTORE_DASHBOARD_URL` in `backend/.env` to the dashboard's address.
3. Keep public sign-ups off and email confirmation on.

Someone new gets a link by email, chooses a password and joins. Someone who already has a CoreStore account joins the next time they sign in.

Customers can choose "Ask us to delete your information" on the customer page or in the widget. The request waits in the **Privacy** tab, where an owner or administrator checks it and approves or declines. The same tab shows the activity log of sensitive actions.

### Going to production

Read `docs/deployment.md` first. In short:

- Set `CORESTORE_ENV=production`. The backend then refuses to start while a setting is unsafe, including the development token. Check with `python config_check.py`.
- Set `CORESTORE_RATE_LIMIT_STORE=database` and a daily AI allowance (`CORESTORE_DAILY_TOKEN_CAP`).
- After building the frontend, run `npm run check:bundle`.
- Run the backup restore drill: `python restore_drill.py` (see `docs/runbooks.md`).

`docs/acceptance-v0.7.md` lists what has been proven and what is still to be checked on a real deployment.

### Frontend

From the project root in a separate terminal:

```bash
cd frontend
npm ci
npm run dev -- --port 5173 --strictPort
```

The frontend defaults to the local backend at port 8000. Use `VITE_API_URL` if a different backend URL is required.

### Local Application URLs

- Front page (what CoreStore is, pricing): http://localhost:5173/
- Sign-up: http://localhost:5173/signup
- Customer workspace: http://localhost:5173/chat (add `?business=<slug>` for another business)
- Business Operations Center: http://localhost:5173/admin
- API documentation: http://127.0.0.1:8000/docs
- Health endpoint: http://127.0.0.1:8000/health

## Automated Testing

From the backend directory with the Python virtual environment activated:

```bash
python -m pytest -q
```

Current result: 832 passed.

- The API tests use mocked OpenAI and Supabase, so they never reach the real services.
- `test_database_security.py` runs every migration on a temporary local Postgres and checks tenant isolation, role permissions and knowledge versioning. It needs the Postgres command-line tools (`initdb`, `pg_ctl`, `psql`) and is skipped when they aren't installed.
- `test_openai.py` is a manual script that makes a real OpenAI request. It is excluded from `pytest`; run it with `python test_openai.py`.

Frontend verification:

```bash
npm run lint
npm run build
```

Run these commands from the frontend directory.

## Known limitations

CoreStore Support v0.7 is a controlled pilot, not a finished commercial SaaS platform. The current list is in `docs/specification.md`, section 10. The main ones:

- No billing: pilot plans are agreed by hand, and the prices on the front page are placeholders.
- No calendar booking, follow-up sending or CRM connectors (planned for v0.8 and later).
- The invitation, sign-up and password-reset emails have not yet been exercised against real Supabase Auth; custom SMTP must be set up in Supabase first.
- No screen-reader pass or load test has been done.
- The legal drafts in `docs/legal/` have not been reviewed by a lawyer.
