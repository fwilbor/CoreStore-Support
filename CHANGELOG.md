# CoreStore Support — Changelog

All notable development milestones for CoreStore Support are documented in this file.

## [0.7.0] — Commercial pilot — 2026-12-29

Deployed on 2026-12-29: the website at https://www.corestoreai.com (Render static site), the API at `api.corestoreai.com` (Render web service) and the alert worker (Render background worker), against the development Supabase project. The release gates, the onboarding and the self-service sign-up below are all part of this version. The API's `/health` now reports `0.7.0`.

### Added

- IMP-015: One-click human hand-off from escalated AI answers, with an optional chat transcript attached to the support ticket and shown in the Business Operations Center. Requires migration `002_ticket_transcripts.sql`.
- IMP-016: Multi-turn conversation context. The latest 10 turns are sent with each question so follow-up questions are understood. The assistant does not treat earlier turns as verified facts.
- IMP-016: Improved knowledge retrieval. It now searches document content as well as keywords and titles, matches related word forms (price/prices/pricing), ignores common words, gives less weight to terms found in every document, and uses recent customer messages to resolve follow-ups.

- IMP-017: Knowledge gap reporting.
  - The assistant flags questions asking for business information it doesn't have (`knowledge_gap` in chat responses).
  - Flagged questions are recorded in the background after the response is sent. Email addresses and long numbers are redacted first.
  - The Business Operations Center has a new Knowledge Gaps tab, with the most-asked open questions at the top and statuses Open, Added to knowledge base and Dismissed. The overview shows an open-gap count.
  - Requires migration `003_knowledge_gaps.sql`.
- IMP-012: Individual administrator accounts with Supabase Auth email and password sign-in. Adds `GET /api/admin/me`, and the dashboard shows the signed-in business and role.
  - The shared `CORESTORE_ADMIN_TOKEN` still works as an optional development sign-in, chosen with a toggle on the sign-in form. It acts as the owner of `CORESTORE_BUSINESS_ID` and is not covered by row-level security, so leave it unset in public deployments.
  - The **Development token** toggle is shown only when the page is served from `localhost` or `127.0.0.1` (or the frontend was built with `VITE_DEV_TOKEN_SIGNIN=on`). On the public site the sign-in form shows the account fields alone.
- IMP-013: Verified tenant isolation.
  - A `business_members` table links users to businesses with the roles owner, admin and agent.
  - Administrator API requests query the database as the signed-in user, so row-level security limits each user to their own business's leads, tickets and knowledge gaps.
  - Members can update only the `status` column.
  - Users who belong to several businesses choose one from a picker in the dashboard. Adds `GET /api/admin/businesses`, and the browser can now send the `X-CoreStore-Business` header (CORS).
  - Requires migration `004_business_members.sql`, plus the `SUPABASE_PUBLISHABLE_KEY` setting in the backend and the `VITE_SUPABASE_*` settings in the frontend.

- v0.7 foundation: database-managed business profiles and knowledge.
  - Each business's profile and knowledge documents now live in the database instead of JSON files. The bundled JSON files remain only as a fallback for the default business when the database can't be reached.
  - The customer API is tenant-aware: a request names its business with the `X-CoreStore-Business` header, or gets the default (`CORESTORE_BUSINESS_ID`). The customer workspace accepts `?business=<business id>`.
  - New Knowledge Base and Business Profile tabs in the Business Operations Center, with add, edit, publish and archive. Every knowledge change is versioned and the previous version is kept.
  - Roles now matter: owners and administrators edit, agents read. Enforced in the API and in the database.
  - New endpoints: `GET/POST /api/admin/knowledge`, `PATCH /api/admin/knowledge/{id}`, `GET/PATCH /api/admin/business`.
  - Database security tests (`test_database_security.py`) run every migration on a temporary local Postgres and check tenant isolation, role permissions and versioning with 62 checks.
  - Requires migration `005_business_knowledge.sql`.

- IMP-014: Privacy and abuse safeguards.
  - Rate limits on the public endpoints: 20 chat messages a minute per visitor, 3,000 a day per business, and 5 contact form submissions per 10 minutes per visitor. Requests over a limit get `429` with `Retry-After`, and customers see a "please wait" message.
  - Failed administrator sign-ins are limited to 10 per 5 minutes per visitor.
  - Data retention: each business sets how long customer records are kept (30 to 1,095 days, default 365). A daily job deletes older leads, tickets with their transcripts, and knowledge gaps.
  - Customer erasure: owners and administrators can permanently delete one customer's leads and tickets by email address. New Privacy tab in the Business Operations Center.
  - The development token is refused when `CORESTORE_ENV=production`.
  - Allowed websites (CORS) are configurable with `CORESTORE_ALLOWED_ORIGINS`.
  - New endpoints: `GET/PATCH /api/admin/privacy`, `POST /api/admin/customers/erase`.
  - Requires migration `006_privacy_safeguards.sql`.

- v0.7 spec FR-05: the "attach chat transcript" box on the human assistance form is now unchecked by default.

- v0.7 step 1: visitor sessions and server-side conversations.
  - New public API under `/api/v1/public/{slug}/…` (`sessions`, `chat`, `leads`, `tickets`). A visitor opens a session and gets a signed token tied to one business and one conversation. Sessions end after 30 minutes without a message, or after 24 hours.
  - Conversations are stored on the server. The assistant's context comes from the server's copy, so a browser can no longer supply earlier turns. Conversations are deleted after they expire.
  - A message sent twice is answered once: the original answer is returned without another OpenAI request.
  - Ticket transcripts are attached from the server's copy when the customer chooses to share them.
  - Each business has a public slug, an active flag, a timezone and a list of websites allowed to open sessions.
  - Extra rate limits per session: 10 chat messages a minute, 5 contact requests an hour.
  - `/api/v1` errors use one format with a stable code and a request ID. Every response carries `X-Request-ID`.
  - The customer workspace now uses sessions. `?business=` takes a slug (a business ID still works).
  - Fixed: the customer workspace refused to load for any business other than the default, because it compared the business name with the health check.
  - The earlier `/api/...` routes are unchanged.
  - Requires migration `007_public_sessions.sql`.

- v0.7 step 2: intelligent intake.
  - The assistant's answer now carries an intent, the facts the customer stated (what they want, when, where, budget) and proposed actions. A fact is kept only when it is a word-for-word quote from a message the customer sent, so what wasn't said stays unknown.
  - Callback proposals: when a customer wants to buy, book or be contacted, the chat offers **Review callback request**. The form opens with the details already filled in, the customer edits and confirms, and gets a receipt. The assistant can't create anything itself. A proposal lasts 15 minutes and works once.
  - Lead qualification: each lead gets a score and a priority (high, medium, low or not enough information) from fixed, versioned rules, with the evidence for each criterion. The AI model does not score. Staff can set their own priority with a reason; the calculated one is kept.
  - Leads gain an optional phone number and a source (contact form or callback requested in chat).
  - Duplicate protection: `/api/v1` leads and tickets need an `Idempotency-Key` header. The same request sent twice creates one record and returns the same receipt; the same key with a different body gets `409`.
  - Leads and tickets from the public API are each created in one database transaction, together with their qualification and consent records.
  - Consent is recorded as separate events: contact, transcript sharing, and an optional marketing choice on the lead form (off by default).
  - Token use is recorded for each chat message, per business.
  - New endpoint: `PATCH /api/admin/leads/{id}/qualification`.
  - Fixed: the Leads and Tickets lists in the Operations Center would have failed after migration 007, because the API rejected the new `conversation_id` column when reading stored records.
  - Tests can no longer reach the real database by accident.
  - Requires migration `008_intelligent_intake.sql`.

- v0.7 step 3: owner alerts and follow-up tasks.
  - Every new lead and support ticket gets a follow-up task and an owner alert, saved by the database in the same transaction as the lead or ticket. This covers the older `/api/leads` and `/api/tickets` routes too.
  - A task is due after a number of working minutes that depends on the lead's priority, counted inside the business's working hours and timezone. Moving a lead off "New" or a ticket off "Open" completes it. Staff can mark it done or reopen it.
  - Alert emails are sent through Resend by a separate worker (`python worker.py`). An email links to the dashboard and never contains the customer's details.
  - An alert is sent once: workers claim alerts with a lease, an interrupted send is recovered with the same send key, and attempts are limited to 5. After that an alert is Failed, or Unknown if it may have been sent.
  - New Alerts tab in the Business Operations Center: delivery state of each alert, who receives alerts, and **Send again** for owners and administrators. Lead and ticket cards show when the follow-up is due.
  - Optional Resend webhook (`POST /api/v1/webhooks/resend`) for Delivered and Bounced states, with signature and age checks.
  - New endpoints: `GET /api/admin/tasks`, `PATCH /api/admin/tasks/{id}`, `GET /api/admin/notifications`, `POST /api/admin/notifications/{id}/retry`, `GET/PATCH /api/admin/alert-settings`.
  - New settings: `RESEND_API_KEY`, `CORESTORE_ALERT_FROM`, `CORESTORE_DASHBOARD_URL`, `CORESTORE_ALERT_WORKER`, `RESEND_WEBHOOK_SECRET`.
  - Requires migration `009_alerts_and_tasks.sql`.

- v0.7 step 4: website widget.
  - A business puts its assistant on its own website with one line of code that carries only its public slug. The assistant runs in an isolated frame with the business's name, colour and greeting, and "Powered by CoreStore AI".
  - The widget uses the same chat, callback review and support request parts as the customer workspace. No session is started until a visitor opens it.
  - Each business's allowed-websites list is enforced for the widget: on any other website it shows nothing.
  - Usable by keyboard, with focus moved in on opening and returned on closing, and it fills the screen on a phone.
  - New Website Widget tab in the Business Operations Center: the install line, allowed websites, colour, greeting, a live preview, and the timezone, working hours and service areas that were set with SQL until now.
  - New endpoints: `GET /api/v1/public/{slug}/widget`, `GET/PATCH /api/admin/settings`.
  - Fixed: a browser would have blocked the lead and ticket forms from step 2, because the `Idempotency-Key` header was missing from the list the API allows browsers to send.
  - Requires migration `010_website_widget.sql`.

- v0.7 step 5: owner command center.
  - New Action Center tab: every open follow-up in one list, overdue first, with its lead or ticket and assignee.
  - Lead outcomes: Won (with an optional value) and Lost (with a reason) were added. "Closed" was kept and renamed "Closed (outcome not recorded)". Reopening a closed lead needs an owner or administrator and a reason.
  - Each lead has its own page with an assignee, notes, contact attempts and a history of every change. Tickets can be assigned too.
  - Two people can no longer overwrite each other's change: an edit based on an out-of-date record is refused, and the dashboard shows the latest version.
  - The Overview shows results for the last 7, 30 or 90 days in the business's timezone, each with what it is a share of. Values nobody entered are shown as missing.
  - Leads and tickets load 50 at a time with a status filter.
  - Switching business clears the previous business's records at once and discards late answers meant for it.
  - A currency setting was added beside the timezone.
  - New endpoints: `GET /api/admin/leads/{id}`, `POST /api/admin/leads/{id}/activities`, `GET /api/admin/members`, `GET /api/admin/metrics`. The lead and ticket lists accept `limit`, `cursor` and `status`. Lead, ticket and task edits accept `If-Match`.
  - Requires migration `011_command_center.sql`. Until it is run the dashboard keeps working with the earlier lists and statuses.

- v0.7 step 6: knowledge workflow.
  - Any member can write a draft of a new document or of a change. Customers keep getting the published wording until an owner or administrator publishes the draft.
  - A draft is reviewed beside the published wording, and a test question shows how the assistant would answer with it.
  - Each document has a history. An owner or administrator can restore an earlier published version.
  - Editing a document directly was kept for owners and administrators, with "Save as draft" added.
  - Knowledge gaps are grouped: the same question asked again raises a count. A gap is marked answered by naming the published document that answers it, or by publishing a draft written for it.
  - Changed: marking a gap answered now needs a document. Gaps are kept by the retention clean-up while customers are still asking them.
  - New endpoints: `GET/POST /api/admin/knowledge/drafts`, `PATCH/DELETE /api/admin/knowledge/drafts/{id}`, `POST /api/admin/knowledge/drafts/{id}/publish`, `GET /api/admin/knowledge/{id}/versions`, `POST /api/admin/knowledge/{id}/rollback`, `POST /api/admin/knowledge/preview`.
  - Requires migration `012_knowledge_workflow.sql`, which also folds existing duplicate open gaps into one. Until it is run the knowledge base and gaps work as before, without drafts.

- v0.7 step 7: team and privacy requests.
  - New **Team** tab. Owners invite people by email with a role, re-send or cancel an invitation, change a member's role and remove a member. Everyone else can see the team.
  - An invited person opens the emailed link, chooses a password and joins. A person who already has an account joins the next time they sign in.
  - A business always keeps one owner: the database refuses to remove or demote the last.
  - Customers can ask for their information to be deleted from the customer page and the widget. Requests wait in the Privacy tab for an owner or administrator to approve or decline.
  - Deleting a customer's records now also deletes their conversations and cancels alerts about them that haven't been sent.
  - An activity log of sensitive actions, written by the database, shown in the Privacy tab to owners and administrators.
  - Changed: `erase_customer_records()` refuses callers who aren't an owner or administrator, where it used to answer with zeros.
  - New endpoints: `GET /api/admin/invitations`, `POST /api/admin/members/invite`, `POST /api/admin/invitations/{id}/resend`, `DELETE /api/admin/invitations/{id}`, `PATCH/DELETE /api/admin/members/{user_id}`, `GET /api/admin/privacy-requests`, `POST /api/admin/privacy-requests/{id}/complete`, `POST /api/admin/privacy-requests/{id}/decline`, `GET /api/admin/audit-log`, `POST /api/v1/public/{locator}/privacy-requests`.
  - Requires migration `013_team_and_privacy.sql`. Until it is run the dashboard keeps working: the team is read-only and the Privacy tab has no requests or log.

- v0.7 step 8: release gates.
  - Changed: with `CORESTORE_ENV=production` the backend and the alert worker now refuse to start while the development token is set, where they used to start and ignore it. They also refuse while an allowed website or the dashboard address isn't `https`, a secret is missing, or limits aren't shared. `python config_check.py` reports the same. Local development is unchanged.
  - In production, requests received over plain http are refused and `Strict-Transport-Security` is sent.
  - Changed: in production the older public routes `/api/business`, `/api/chat`, `/api/leads` and `/api/tickets` are closed and answer `410 ENDPOINT_RETIRED`. They lack the `/api/v1` safeguards, and the customer page and widget no longer use them. They still work in local development.
  - Rate limits can be counted in the database (`CORESTORE_RATE_LIMIT_STORE=database`), so several backend processes share them.
  - A daily AI allowance per business, and optionally for the whole deployment. When it is used up the AI model isn't called and customers are offered a person. Shown in the activity log at 80% and when reached.
  - At most 10 AI requests at once per process.
  - New: `GET /ready`, one log line per request, `nosniff` and `no-referrer` headers.
  - New: `npm run check:bundle` (no secret in the browser files), `python restore_drill.py` (backup restore drill), a CI workflow, `backend/Dockerfile`.
  - New: a privacy notice page at `/privacy`, linked from the customer page and the widget.
  - New documents: `docs/deployment.md`, `docs/runbooks.md`, `docs/legal/` (drafts), `docs/acceptance-v0.7.md`.
  - Requires migration `014_release_gates.sql` for shared limits and the shared allowance. Until it is run, limits and the allowance are counted per process, as before.
- Customer experience fixes (MVE review).
  - Changed: "New chat" now opens a new session on the server. Before, the assistant still remembered the cleared messages, and "Include my chat conversation" attached them to a support request. When a conversation reaches its limit, customers are told to choose "New chat" instead of reloading.
  - Changed: the customer page names the business in its header and browser tab, and plain wording replaces technical wording ("We can't connect right now", "Assistant available"). Answers say how many of the business's articles they used instead of showing internal codes such as KB001. Receipts show an 8-character reference instead of the full record ID.
  - Accessibility: focus moves to the contact form's heading when it opens, to the confirmation when it appears, and back to the question box when it closes (customer page and widget). Fields the server rejects are marked, with the reason under the field, tied to it for screen readers.
  - The support request confirmation says the team will reply to the customer's email address.
  - New: guided onboarding (FR-17). A "Set up your assistant" guide at the top of the Overview for owners and administrators: profile, knowledge, hours and areas, try it, website address, install, alert recipients and (owners) team. Steps tick themselves off from the business's records; the rest can be marked done by hand, remembered in that browser. Each step opens the right tab and section.
  - Changed: the Website Widget tab is laid out as four numbered steps, with where to paste the code in WordPress, Wix, Squarespace, Shopify, GoDaddy Website Builder, Webflow and other websites, how to check it works, and what to do if the button doesn't appear.
  - New: "Is it on your website?" shows when the widget last loaded on each listed website (`GET /api/admin/widget-sightings`). Requires migration `015_widget_sightings.sql`; until it is run the rest works and the install step is ticked by hand.
  - Changed: when a website is refused, `widget.js` prints a one-line explanation in the browser console.
  - New document: `docs/owner-guide.md`, the getting-started guide for business owners.
  - New: a marketing page and self-service sign-up (v0.7).
    - The site's front page (`/`) now explains what CoreStore is, how it works, what it costs and answers common questions, with a "Create your account" button. The customer assistant moved from `/` to `/chat` (`/chat?business=<slug>`); older `/?business=<slug>` links still open it. The host must serve `index.html` for `/chat` and `/signup` as well as `/admin` and `/privacy`.
    - `/signup` creates a business from its name, industry, the owner's email address and (optional) website. `POST /api/v1/public/signups` calls `sign_up_business()` (migration `016_self_service_signup.sql`), which creates the business with a readable address, lists the website, sends alerts to the owner's address, and leaves an owner invitation; Supabase Auth then emails the link, and the existing invitation flow makes the person the owner when they choose a password. Signing up again with the same address returns the same business and sends the email again. The answer never says whether an address already has an account.
    - Safeguards: 3 sign-ups an hour per connection and 50 a day for the deployment (`CORESTORE_SIGNUP_LIMIT_PER_HOUR`, `CORESTORE_SIGNUP_LIMIT_PER_DAY`), a hidden field that quietly ignores form-filling programs, and `CORESTORE_SIGNUPS=off` to close the page. Businesses nobody claims within 7 days are deleted by the daily clean-up (`purge_abandoned_signups()`), unless a lead or request already refers to them.
    - Prices on the page are placeholders from the specification's pilot hypothesis, in one file: `frontend/src/content/landing.js`.
    - The plan a visitor chooses is kept. A plan button on the front page pre-selects it on the sign-up form (`/signup?plan=<id>`), where it can be changed or left as "Not sure yet"; the request carries `plan`, `sign_up_business()` records it in `businesses.requested_plan` (migration `017_requested_plan.sql`, which also replaces the function with a five-argument version), `GET /api/admin/settings` returns it, and the dashboard's setup guide tells the owner which plan they chose. The runbook's sign-ups query shows it to the operator. A preference only: there is still no billing.
    - The dashboard sign-in offers "New to CoreStore? Create your account".
  - New: the front page carries the real widget for the deployment's default business, so visitors can try the product on the site itself. "Try it live" opens it; a "Try it yourself" section lists four claims (no made-up answers, cited sources, consent before details, a person on request), each with a button that opens the assistant and sends a question that tests the claim. Beside it, a "Where we are, honestly" note says the product is in its first pilot and shows no logos or testimonials it does not have. Wording in `frontend/src/content/landing.js`.
  - New: the widget loader offers a small page API for a business's own buttons: `CoreStoreWidget.open()` and `CoreStoreWidget.ask(question)`. Requests made before the frame is ready are held and delivered; the frame accepts them only from the page it is embedded in. `CoreStoreWidget.available` becomes `false` when the assistant cannot be shown on that website.
  - Changed: one top bar for the whole site. The customer page and the Business Operations Center now use the same bar as the front page (brand, page title, theme switch), in place of their older header cards; the sign-in card matches the sign-up card; the dashboard's browser tab reads "Sign in" or "Business Operations Center" rather than the front page's title. Small text on the customer page was raised to at least 12px (13px for anything a visitor reads), and footer links and the chat's action buttons are at least 40px tall.
  - New: "Send it again" on the sign-up page's "Check your email" step, once a minute from the page (the server still allows three an hour per address), in place of asking people to sign up again.
  - Changed: the customer page (`/chat`) on a phone shows the chat first; the business profile folds into an "About <business>" section below it. The chat scrolls its own message list rather than the page, so loading no longer jumps the visitor down the screen. The profile shows only what the business has filled in: an empty description, an empty service list or unset hours ("Not specified") are left out instead of shown.
  - Changed: the bundled fallback files for the default business, `backend/business_config.json` and `backend/knowledge_base.json`, now describe CoreStore AI as it is in v0.7 (the website assistant, lead capture, hand-off, dashboard, pricing and privacy) rather than planned products. They are used only when the database can't be reached; the live profile is edited in the dashboard.
  - New: "Forgot password?" on the dashboard sign-in. Supabase Auth emails a link back to `/admin`, where the person chooses a new password and is signed in. The same message is shown whether or not the address has an account. An expired link explains how to get a new one. Uses the existing redirect address; for real use, custom SMTP must be set up in Supabase (`docs/deployment.md` section 7).

### Proposed

- Commercial differentiation and customer experience enhancements.
- Intelligent lead qualification.
- Automated customer follow-up.
- Business owner notifications.
- Production authentication and role-based access.
- Verified tenant isolation.
- Rate limiting and abuse prevention.
- Controlled cloud deployment.
- Real-world customer validation.

## [0.6.0] — Business Automation

### Added

- Supabase and PostgreSQL database integration.
- Business-specific record ownership.
- Persistent customer lead creation.
- Persistent support ticket creation.
- Consent-based customer submissions.
- Modular business service architecture.
- Protected administrator API endpoints.
- Business Operations Center.
- Customer lead lifecycle management.
- Support ticket lifecycle management.
- Derived business metrics.
- Lead pipeline visualization.
- Administrator refresh and sign-out workflows.
- Responsive administrator styling.
- 19 automated business API tests.
- 20 final MVE acceptance scenarios.

### Verified

- 30 combined automated regression tests passed.
- 20 manual MVE acceptance scenarios passed.
- Frontend lint and production build passed.
- Customer records survived application restarts.
- Controlled backend outage recovery succeeded.

### Known Limitations

- Shared development administrator token.
- Single active business configuration.
- Limited record retrieval and historical analytics.
- No automated customer or business owner notifications.
- No verified commercial adoption or customer ROI.
- Internal commercial value assessment requires improvement.

## [0.5.0] — Branded Customer Experience

- React customer application.
- CoreStore AI branding.
- Responsive layout.
- Light and dark themes.
- AI conversation interface.
- Business information display.
- Knowledge source references.
- Escalation indicators.

## [0.4.0] — REST API Platform

- FastAPI backend.
- Health endpoint.
- Public business profile endpoint.
- AI conversation endpoint.
- Request validation.
- Swagger API documentation.
- 11 automated API tests.

## [0.3.0] — Business Knowledge Engineering

- Structured business knowledge base.
- Keyword-based knowledge retrieval.
- Pydantic Structured Outputs.
- Knowledge source validation.
- Configuration mismatch protection.

## [0.2.0] — Reusable AI Engine

- Configurable business profiles.
- Reusable assistant instructions.
- Cross-industry portability.
- Responsible response and escalation rules.

## [0.1.0] — Initial AI Assistant

- Python development environment.
- OpenAI API connectivity.
- Initial command-line AI assistant.