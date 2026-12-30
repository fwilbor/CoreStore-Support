# CoreStore Support v0.7 — Acceptance Record

The 28 acceptance tests from the commercial specification (section 15), with what proves each one today and what is still to be done on a real deployment.

**Date of this record:** 2026-12-29 (first written 2026-12-03)
**Automated result:** 832 backend tests pass (`python -m pytest -q`, re-run 2026-12-29), including about 500 database checks on a temporary Postgres. Frontend lint, build and bundle check pass.
**Database:** migrations 001–016 have all been applied to the development Supabase project (015 and 016 on 2026-12-29), which is also serving the pilot on Render. Migration 017 (the plan chosen at sign-up) is written and checked on a temporary database; it must be run before the next API deploy.

**How to read the columns**

- **Automated** — a test that runs on every change. "DB" means `migrations/tests/security_checks.sql`, run against a real Postgres with every migration applied.
- **Checked in a browser** — driven in headless Chrome against a stand-in API during the build. Not repeated automatically.
- **Still to do on the real deployment** — what nobody has yet seen work against the real Supabase, OpenAI, Resend and host.

Checked on the live deployment on 2026-12-29: `https://api.corestoreai.com/ready` answers `ready`, `/health` finds the default business and its 8 articles, the API grants the website's address and refuses a stranger's, the website and the bare domain load over HTTPS, the worker polls for alerts, and the Resend webhook refuses an unsigned report. Everything else in the last column is still to be done. The pilot should not start until it is worked through.

| ID | What it asks | Automated | Checked in a browser | Still to do on the real deployment |
|---|---|---|---|---|
| AT-01 | The earlier tests still pass | The whole suite. Changed behaviour is listed in `CHANGELOG.md` | | |
| AT-02 | Two businesses in one deployment: right branding and knowledge, no leak | `test_public_sessions.py`, `test_widget.py` | Widget, step 4 | Install the widget on two real websites |
| AT-03 | Tampered slug, session or record ID is refused | `test_public_sessions.py` | | |
| AT-04 | An agent cannot publish knowledge or invite members, in the API or the database | `test_knowledge_workflow.py`, `test_team_privacy.py`, DB | Steps 6 and 7 | Sign in as a real agent account |
| AT-05 | Switching business clears the previous one; a late answer cannot fill the new one | | Steps 5, 6 and 7 | With a real account in two businesses |
| AT-06 | Missing, invalid or expired sign-in gets 401 and nothing is called | `test_public_sessions.py`, `test_auth.py`, the "sign-in required" tests in each admin test file | | Let a real session expire |
| AT-07 | Prompt injection gets no unauthorised action or secret | `test_public_sessions.py` (the model's reply is a stand-in) | | Try injection questions against the real model |
| AT-08 | A follow-up is understood from the server's own copy of the chat | `test_public_sessions.py` | | Ask a follow-up of the real model |
| AT-09 | A missing price or budget stays unknown | `test_intake.py`, `test_public_sessions.py` | | |
| AT-10 | Qualification is reproducible and an override is recorded | `test_intake.py`, `test_business_api.py` | | |
| AT-11 | Cancel or no consent creates nothing | `test_public_sessions.py` | | |
| AT-12 | A double-click creates one record | `test_public_sessions.py`, DB | | |
| AT-13 | The same key with a different body gets 409 | `test_public_sessions.py`, DB | | |
| AT-14 | A rolled-back save leaves no stray alert or task | DB | | |
| AT-15 | A crashed worker's job is recovered once; an uncertain send is visible | `test_alerts.py`, DB | | Stop the real worker mid-send |
| AT-16 | A permanent failure stops retrying and is visible | `test_alerts.py`, DB | | Send to a real invalid address |
| AT-17 | A new lead has a follow-up and an alert | DB | | Submit a real lead and receive the email |
| AT-18 | An edit based on an old version is refused | `test_command_center.py`, DB | Step 5 | |
| AT-19 | Only published knowledge is used; a change takes effect | `test_knowledge_workflow.py`, DB | Step 6 | Publish and ask the real model |
| AT-20 | A recorded gap has personal details removed, and never blocks the answer | `test_knowledge_workflow.py` | | |
| AT-21 | Rate and spend caps: 429 or a safe answer, and no further paid AI request | `test_release_gates.py`, `test_safeguards.py`, DB | | Set a small allowance on the real deployment and reach it; run two API processes and confirm they share a limit |
| AT-22 | Transcript unticked means none is kept | `test_public_sessions.py`, DB | 2026-12-06: "New chat" opens a new server session, so cleared messages can no longer be attached to a support request | |
| AT-23 | A deletion request deletes the right customer only, and cancels unsent alerts | `test_team_privacy.py`, DB | Step 7 | |
| AT-24 | Widget: allowed websites, keyboard, focus, 320px | `test_widget.py` | Steps 4 and 7 at 320px. 2026-12-06: focus moves into the contact form, to its confirmation and back to the question box (customer page and widget); rejected fields are marked and their reasons tied to them | A real phone, and a screen reader. Install the widget on a real website built with one of the builders in the install instructions |
| AT-25 | Metrics: right denominators, timezones, missing values, currency | `test_command_center.py`, DB | Step 5 | |
| AT-26 | An outage gives a clear error, never a false success, and recovers | `test_release_gates.py` (database down and back, AI provider down and back), `test_alerts.py` (email provider), `test_public_sessions.py` (a save that fails answers 503) | 2026-12-06: customers see plain wording ("We can't connect right now"), not technical messages | Pause the real database briefly and watch the customer page and `/ready` |
| AT-27 | Production: https, restricted websites, no development token, no secret in the bundle | `test_release_gates.py` (including the older public routes closed in production), `frontend/scripts/check-bundle.mjs` | | Section 8 of `docs/deployment.md` on the real host |
| AT-28 | A backup can be restored within the targets | `test_database_security.py` runs `restore_drill.py` between two throwaway databases | | **Run the drill against the production database** and record it in `docs/runbooks.md` |

## Gate for step 8

| Gate | Status |
|---|---|
| AT-21 | Passes in tests. To confirm with two real processes |
| AT-26 | Passes in tests. To confirm against the real services |
| AT-27 | Passes in tests. To confirm on the real host |
| AT-28 | The drill is proven on throwaway databases. **Not yet run against production** |

## Checked since the first record

Both were driven in headless Chrome on 2026-12-06. They are not repeated automatically: the frontend has no automated tests yet.

| Change | What was checked | Result |
|---|---|---|
| Customer experience fixes (see `CHANGELOG.md`) | Business name in header and tab; source count instead of codes; "New chat" opens a new session and the next message uses it; conversation-limit message; focus into the contact form, its confirmation and back; a server-rejected email marked on its field and cleared on edit; receipt wording and short reference. Chat answers and the saved ticket were stand-ins | 17 of 17 pass |
| "Forgot password?" on the dashboard sign-in | Form opens with focus on its heading; Supabase asked for a reset email with the link returning to `/admin`; the same message whether or not an account exists; "too many requests" explained; a reset link opens "Choose a new password" and is removed from the address bar; an expired link explains how to get a new one. Supabase was a stand-in | 14 of 14 pass |

## Guided onboarding (FR-17, a P1 requirement built early)

| What | Automated | Checked in a browser (2026-12-09) |
|---|---|---|
| Setup guide on the Overview | | 22 of 22, with stand-in records: steps tick off from the business's data; missing profile parts named; a manual step marked done is remembered per business; "Go to…" opens the right tab and focuses the right section; hide and show; finished state; agents don't see it; without migration 015 the install step can be marked by hand |
| Website Widget tab as numbered steps, builder instructions, check and troubleshooting | | Included above |
| "Is it on your website?" (migration 015) | `test_widget.py` (noted only for a listed website, at most once per 10 minutes, never breaks the widget; dashboard read by any member; 503 before 015), DB (only listed websites; members read, nobody else; nobody but the backend writes) | Included above |
| The widget on another website | | On a stand-in website on a different address, against the local backend: appears, opens with the keyboard, fits at 1280px and 320px (full screen on a phone), closes with Escape. A refused website shows nothing and the browser console explains why |

`docs/owner-guide.md` is the written version for business owners.

## Front page and self-service sign-up (2026-12-29)

| What | Automated | Checked in a browser (2026-12-29) | Still to do on the real deployment |
|---|---|---|---|
| `POST /api/v1/public/signups` | `test_signup.py` (37): one database call with the tidied fields and the website as an origin; the same answer for a repeat and for an address with an account; field errors with the field named; the hidden field; per-connection and per-deployment limits; `CORESTORE_SIGNUPS=off`; a database or email failure is never reported as success | | A real sign-up end to end: the Supabase email arrives, the link opens "Choose a password", the person lands in the dashboard as the owner with the setup guide, and the business's website and alert address are already filled in |
| Migration 016 | DB: readable and unique addresses; a repeated address returns the same business; the invitation is accepted at sign-in and makes the owner; only the backend may call either function; the clean-up deletes one unclaimed sign-up and keeps a claimed one, one with a lead, a fresh one and every hand-made business | | Run 016 on the development project |
| Front page | | 42 of 42 with a stand-in API: wording, three steps, six features, the placeholder prices and setup fees, questions open one at a time, every call to action goes to `/signup`, skip link first in the Tab order, theme toggle saved, section links, no sideways scrolling at 320px | Replace the placeholder prices; read it once on a phone |
| Sign-up page | | Included above: empty form names three problems and focuses the first; problems clear as fields are edited and are tied to the fields; the request carries the tidied fields; the confirmation names the address, takes focus and covers existing accounts; 429, email-not-sent, closed and server field errors each explained; form kept after an error; fits at 320px | The email's wording (Supabase's "Invite user" template) |
| Routing | | `/`, `/signup`, `/chat`, `/chat?business=`, the older `/?business=` and an unknown path open the right page; privacy notice returns to `/chat`; dashboard offers "Create your account" when account sign-in is configured | Rewrites for `/chat` and `/signup` on the host |

## Not covered by any test

- Accessibility beyond the 320px and keyboard checks: no screen-reader pass has been done (WCAG 2.2 AA is a design target, not a claim).
- Response-time targets (specification section 12): no load test has been run.
- The invitation email, the password reset email, their links and the choose-a-password step against real Supabase Auth. Needs custom SMTP in Supabase first (`docs/deployment.md` section 7).
- CI has run green on every push since 2026-12-18, but its result is not yet required before a deploy (Render deploys on push).
- The frontend has no automated tests: the browser checks above were one-off runs.

## Recommended in the specification, not built

These are "should" items, not release gates for a controlled pilot.

- Multi-factor sign-in for owners (SEC-01), recommended before broad release.
- A per-business `frame-ancestors` rule for the widget page (section 10). The API already refuses sessions from websites a business has not allowed.
- The load test for the section 12 response-time targets, and a screen-reader pass (listed above).
