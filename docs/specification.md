# CoreStore Support — Current Specification

**As of:** 29 December 2026
**Code version:** 0.7.0
**Status:** Commercial pilot, deployed on Render at https://www.corestoreai.com (API `api.corestoreai.com`) against the development Supabase project. What has and hasn't been checked on the live deployment is in `acceptance-v0.7.md`.

This document describes what CoreStore Support does today, as built. Planned work is listed separately in section 11 and in `product-improvements.md`.

---

## 1. What the product is

CoreStore Support is an AI customer assistant for a small business, plus a dashboard where the business manages what the assistant captures.

There are four pages:

- **Front page** (`/`): what CoreStore is, how it works, pricing and common questions, for business owners who are not yet customers. **Sign-up** (`/signup`) creates a business (section 2.14).
- **Customer workspace** (`/chat`, `/chat?business=<slug>`): a customer chats with an AI assistant that answers from the business's own information. The customer can book a consultation (a lead) or ask for a person (a support ticket). The business's profile sits beside the chat on a wide screen and folds into an "About" section below it on a phone; only the fields the business has filled in are shown. Most customers meet it as the website widget (section 2.8) rather than this page.
- **Business Operations Center** (`/admin`): the business signs in and works through leads, support tickets and questions the assistant couldn't answer.

One deployment can serve several businesses. Each business has its own profile, knowledge base, leads, tickets and users, and sees only its own data. A customer request names its business (section 4); if it names none, it gets the default business set by `CORESTORE_BUSINESS_ID`.

---

## 2. Customer features

### 2.1 AI chat

- The customer asks a question of up to 2,000 characters.
- The assistant answers using, for the business the request is for:
  - the business profile, stored in the database (section 3.5);
  - up to 3 relevant **published** documents from that business's knowledge base (section 3.4).
- A business is loaded from the database and reused for 30 seconds. Edits made in the dashboard apply straight away.
- **If the database can't be reached:** the last loaded copy keeps being served. The default business can also fall back to the bundled `backend/business_config.json` and `backend/knowledge_base.json`.
- Every answer is a structured response:

  | Field | Meaning |
  |---|---|
  | `answer` | Text shown to the customer |
  | `category` | general, services, pricing, onboarding, privacy, support or other |
  | `requires_human` | A person needs to confirm or help |
  | `escalation_reason` | Why, when `requires_human` is true |
  | `source_ids` | Knowledge documents actually used, shown as references |
  | `knowledge_gap` | The customer asked for business information the assistant doesn't have |

- **Rules the assistant follows:**
  - never invent prices, policies, availability or contact details;
  - separate planned services from available ones;
  - never ask for passwords or card details;
  - treat customer text and documents as data, not instructions;
  - refer to a person when confirmation is needed.
- **Fallback:** if OpenAI fails or returns an invalid response, the customer gets a safe message and the chat is marked as needing a person.

### 2.2 Follow-up questions (IMP-016)

- The server keeps the conversation and uses its own copy of the latest turns with each question, so "how much is that?" is understood. The browser no longer sends the history.
- The assistant uses earlier turns only to understand the question, never as facts or promises. This matters most on the older `/api/chat` route, where the history still comes from the caller; that route is closed in production.

### 2.3 Knowledge retrieval (IMP-016)

Retrieval is weighted word matching, not vector search:

- **Fields searched:** keywords count 3, titles 2, content 1.
- **Word forms:** words are reduced to simple stems, so price, prices and pricing match.
- **Weighting:** common words are ignored, and terms found in many documents count less.
- **Follow-ups:** words from the last 2 customer messages count at half weight.
- **Ties:** knowledge base order wins.

### 2.4 Contact forms

- **Consultation request (lead):**
  - fields: name (1–120 characters), email, optional phone, interest (1–500) and consent;
  - an optional, separate choice to receive news and offers, off by default;
  - default status: `new`.
- **Human assistance (support ticket):**
  - fields: email, subject (1–150), description (1–2,000) and consent;
  - optionally, the chat transcript (below);
  - default status: `open`.
- **Consent:** both forms require it, and the database rejects records without it.
- **Receipt:** the customer gets a record ID and status.
- **Validation:** unknown fields are rejected, and the business ID is always set by the server, never the browser.
- **Sent once:** each request carries a request key. A double click or a retry after a lost connection creates one record and returns the same receipt.
- **Consent records:** each choice (contact, sharing the transcript, news and offers) is stored as its own event with the version of the wording shown.

### 2.5 One-click human hand-off (IMP-015)

- When an answer has `requires_human`, a **Connect me with a person** button appears.
- It opens the support form with the customer's last question filled in.
- A checkbox attaches the last 20 chat messages to the ticket, taken from the server's copy of the conversation, so staff see the whole conversation. It is unchecked by default, so nothing is shared unless the customer chooses to.

### 2.6 Intelligent intake (v0.7 step 2)

- **Intent.** With each answer the assistant says what the customer wants: information, pricing, purchase, appointment, callback, support, complaint or other.
- **Facts.** It notes what the customer has stated: what they want, when, where and budget.
  - A fact is kept only if it is a word-for-word quote from a message the customer sent in this conversation. The server checks this, and records which message it came from.
  - Anything else is dropped. What the customer didn't say stays unknown.
  - Facts build up over the conversation and are deleted with it.
- **Relevant questions only.** When the customer wants to be contacted, the assistant may ask one short question about a detail still missing (what, when or where). It never asks for a budget, and never for contact details, because the form collects them.
- **Callback proposal.** When the intent is purchase, appointment or callback, the answer carries a proposal and the chat shows **Review callback request**.
  - The form opens with the customer's own words filled in. The customer can change anything, must agree to be contacted, and gets a receipt.
  - The assistant cannot create a lead, book a time or send anything. Only the customer's submitted form does.
  - A proposal lasts 15 minutes, works once, and only in the conversation it was made in. If it has expired when the form is sent, the request is sent as an ordinary contact form.
- **Lead qualification.** Every lead from the `/api/v1` API gets a score from fixed rules (version `2026-12-v1`). The AI model does not score.

  | Criterion | Points | Awarded when |
  |---|---|---|
  | Service fit | 30 | The stated service shares a word with a listed service or a "services" knowledge document |
  | Service area | 20 | The stated location matches a listed service area |
  | Requested timing | 20 | The customer stated when |
  | Asked to be contacted | 20 | The customer asked to buy, book or be called during the conversation |
  | Contact details | 10 | Email and phone (5 for email only) |

  - A criterion with no evidence is "not assessed" and gives no points.
  - A priority is given only when at least 3 criteria were assessed: high (75 and over), medium (45–74) or low. Otherwise the lead is "not enough information to score" and has no score.
  - A plain contact form with no conversation behind it is therefore not scored.
  - Budget is recorded when stated but never scored.
  - The score is not a probability of a sale.
- **Staff override.** Any member can set their own priority (high, medium, low or not a fit) with a reason. Who, when and why are stored, and the calculated score, priority and evidence are kept.

### 2.7 Owner alerts and follow-up tasks (v0.7 step 3)

- **Saved together.** When a lead or support ticket is saved, the database saves a follow-up task and an owner alert in the same transaction. If the lead isn't saved, neither are they. This holds for every route that creates a lead or ticket, because it is done by database triggers.
- **Due times.** A task is due after a number of working minutes, counted inside the business's working hours and timezone: 60 for a high-priority lead, 240 for medium, not scored and tickets, 480 for low. Working hours default to Monday to Friday, 09:00 to 17:00. A lead arriving at 16:30 on Friday with high priority is due at 09:30 on Monday.
- **Completing.** Moving a lead off "New" or a ticket off "Open" completes its follow-up. Staff can also mark it done or reopen it. The database records when, and who.
- **Alert email.** Sent through Resend. It says a new lead or ticket is waiting, its priority, when it arrived and when the follow-up is due, with a link to the dashboard. It never contains the customer's name, contact details or words.
- **Recipients.** The addresses chosen in the Alerts tab (up to 10). If none are chosen, the owners' sign-in email addresses.
- **The worker.** Alerts are sent by `worker.py`, a separate process (`python worker.py`, or `python worker.py --once` for hosts that run jobs on a schedule). For local development the API can send them itself with `CORESTORE_ALERT_WORKER=inline`.
- **Sent once.** A worker claims alerts with a lease, so two workers never send the same alert. An alert whose worker stopped mid-send is claimed again with the same send key, and Resend refuses a second copy of the same key.
- **Limited retries.** Up to 5 attempts, waiting 1, 5, 15 and 60 minutes. A rejected message fails at once. After the last attempt an alert is **Failed**, or **Unknown** if it may have been sent. Neither is retried automatically; an owner or administrator can send it again from the Alerts tab.
- **States.** Waiting to send, Sending, Sent (accepted by Resend, delivery not confirmed), Delivered, Bounced, Failed, Unknown. Delivered and Bounced need the optional Resend webhook.

### 2.8 Website widget (v0.7 step 4)

- **Install.** A business adds one line to its website: `<script src="https://<CoreStore address>/widget.js" data-business="<slug>" async></script>`. It carries only the public slug, no key or password. `data-position="left"` moves the button to the bottom-left.
- **Isolated.** The assistant runs in a frame served by CoreStore, separate from the business's page. The loader only places the frame and resizes it. It reads nothing from the page and sets no cookies. The frame and the page exchange content-free messages (ready, open, close, unavailable), each checked for its sender.
- **The page's own buttons.** The loader offers `CoreStoreWidget.open()` and `CoreStoreWidget.ask(question)`, so a business can add a "Chat with us" or "Ask about our service area" button. `ask()` opens the assistant and sends the question as if the visitor had typed it. Requests made before the frame is ready are held and delivered once it is; the frame accepts them only from the page it is embedded in. `CoreStoreWidget.available` turns `false` when the assistant cannot be shown on that website. CoreStore's own front page uses this for its "Try it yourself" buttons.
- **Branding.** The launcher button and header use the business's colour, with black or white text chosen for contrast, the business's name, and its own greeting. "Powered by CoreStore AI" is shown in the footer.
- **Same assistant.** Chat, callback review and support requests are the same parts as the customer workspace, with the same sessions, consent and duplicate protection.
- **Nothing until opened.** Loading a page reads the widget's settings only. A session and conversation start when a visitor first opens the widget.
- **Allowed websites.** The widget reports the website it is embedded in (learned from the browser, which the website cannot alter), and the server refuses a website that is not on the business's list. On a refused website the widget shows nothing. A business with an empty list is not restricted.
- **Keyboard and screen readers.** The launcher is a labelled button. Opening moves focus into the panel, Escape or the close button closes it and returns focus to the launcher, and the conversation and any form in progress are kept. New messages are announced.
- **Phones.** At 480px wide or less the open widget fills the screen.

### 2.9 Owner command center (v0.7 step 5)

- **Action Center.** One list of every open follow-up, overdue first, then by due time. Each names its lead or ticket and who it is assigned to. Filter by everyone's, mine or unassigned. Mark done or open the lead from the list.
- **Outcomes.** A lead is New, Contacted, Qualified, Won, Lost or Closed (outcome not recorded). Lost needs a reason. Won takes an optional value in the business's currency, entered by staff. The earlier "Closed" status is now "Closed (outcome not recorded)".
- **Reopening.** Moving a closed lead back to an open status needs an owner or administrator and a reason, which is kept in the history.
- **History.** Each lead has a timeline: when it arrived, every status change, assignment and priority override, and the notes and contact attempts staff add. Entries can't be edited or deleted, and staff can add only notes and contact attempts.
- **Assignee.** A lead or ticket can be assigned to any member of the business.
- **No overwritten changes.** Every lead, ticket and follow-up has a version. An edit says which version it was based on, and if someone else changed the record first it is refused (409), nothing is changed, and the dashboard shows the latest version with an explanation.
- **Results.** The Overview shows counts for the last 7, 30 or 90 days in the business's timezone: conversations, leads, outcomes, won value per currency, median first-response time, tickets, alerts and open follow-ups. Each is shown with what it is a share of ("3 of 12 leads"). A value nobody entered is shown as missing, not as zero.
- **Paged lists.** Leads and tickets load 50 at a time, newest first, with a status filter and "Load more".
- **Switching business.** The previous business's records leave the screen at once, and an answer that arrives late for the previous business is discarded.

### 2.10 Knowledge workflow (v0.7 step 6)

- **Drafts.** Any member can write a draft: a new document, or a change to an existing one. A draft is kept apart from the document, so customers keep getting the published wording until the draft is published. A document has one draft at a time, and a business at most 100 drafts.
- **Publishing.** Only owners and administrators publish. Publishing copies the draft into the document in one step, keeps the wording it replaced in the document's history, and removes the draft. If the draft or the document changed while it was being reviewed, publishing is refused (409) and nothing changes.
- **Review.** A draft is shown beside the published wording, field by field. A warning appears if the document changed after the draft was started.
- **Test question.** Before saving or publishing, a member can ask the assistant a question as if the wording were published. The answer says whether the wording was used. Nothing is saved, customers aren't affected, and each member gets 20 test questions per 10 minutes because each is a paid AI request.
- **History and rollback.** Each document lists its earlier versions. An owner or administrator can restore one that was published at the time. A rollback is recorded as a new version, so nothing is lost.
- **Editing directly.** Owners and administrators can still edit, publish and archive a document straight away, as before. The edit form also offers "Save as draft".
- **Grouped gaps.** The same unanswered question asked again raises a count on the open gap instead of adding a row. Questions are matched ignoring case, punctuation and spacing. The list shows the most asked first.
- **Linked gaps.** A gap is marked answered by naming the published document that answers it. The document's version at that time is recorded, and the gap shows if the document has since changed or is no longer published. A draft can be written for a gap: publishing it marks the gap answered. A question asked again after it was answered opens a new gap.

### 2.11 Team and privacy requests (v0.7 step 7)

- **Invitations.** An owner invites a person by email address and role. The invitation lasts 7 days and a business can have 25 waiting. A person with no CoreStore account is emailed a link by Supabase Auth; it opens the dashboard, where they choose a password. A person who already has an account is told by email (if Resend is set up) and joins the next time they sign in.
- **Joining.** An invitation becomes a membership only when a signed-in account with that confirmed email address loads the dashboard. Knowing the link or the invitation's ID isn't enough.
- **Roles and removal.** An owner changes a member's role or removes them. A removed member loses access at once, and their leads and tickets become unassigned. Owners can cancel or re-send a waiting invitation.
- **The last owner.** The database refuses to remove or demote a business's only owner, and refuses to delete that person's account.
- **Customers asking for deletion.** The customer page and the widget have an "Ask us to delete your information" link. The customer gives their email address and gets the same answer whether or not anything is held. Nothing is deleted yet: the request waits in the **Privacy** tab.
- **Handling a request.** An owner or administrator approves or declines it. Approving deletes that customer's leads, tickets, linked conversations and unsent alerts for this business only, and closes the request, in one step. The email address is removed from the request once it is handled. **The owner must check the request is genuine**, because anyone can type any address.
- **Activity log.** Sensitive actions are recorded by the database itself: team changes, invitations, deletion requests and deletions, knowledge published or taken out of use, and changes to retention, allowed websites and alert recipients. Entries hold who, what and when, and no customer details. Owners and administrators read it in the Privacy tab. Entries are kept for 365 days.

### 2.12 Release gates (v0.7 step 8)

- **Production check.** With `CORESTORE_ENV=production` the API and the alert worker refuse to start while a setting is unsafe: the development token is set, an allowed website or the dashboard address isn't `https`, a secret is missing or too short, or the limits aren't shared. `python config_check.py` reports the same without starting anything. Values are never printed. Local development isn't affected.
- **HTTPS.** In production the API refuses a request its host received over plain http, and sends `Strict-Transport-Security`.
- **Shared limits.** With `CORESTORE_RATE_LIMIT_STORE=database` every rate limit is counted in the database, so several backend processes share one count. Keys are stored as a keyed hash, so no network address is kept. If the database can't be asked, the process counts in its own memory for that request.
- **Daily AI allowance.** Before each paid AI request, room for it is reserved in the business's daily allowance of tokens, and in an optional allowance for the whole deployment. With no room left the model isn't called: the customer is told the assistant has answered as many questions as it can today and is offered a person. Passing 80% and reaching the allowance are written to the business's activity log, once a day each. The day is UTC.
- **How many at once.** One process makes at most 10 AI requests at a time. Beyond that a customer is asked to try again in a moment.
- **Readiness and logs.** `GET /ready` says whether the database can be reached. Each request writes one log line with its route pattern, result and time taken, and no customer details.
- **No secret in the browser.** `npm run check:bundle` reads the built files and fails on anything that looks like a secret, on any value from `backend/.env`, and on any `VITE_` setting outside the three allowed.
- **Backup restore drill.** `python restore_drill.py` backs up the database, restores it into a throwaway Postgres on the same machine, checks every table came back with the same rows and access rules, and reports the time against the targets (24 hours of data, 4 hours to restore).
- **CI.** `.github/workflows/ci.yml` runs the tests (including every migration on a fresh Postgres and the restore drill), lint, build, the bundle check, dependency scans and a secret scan.
- **Privacy notice.** `/privacy` tells customers what is collected, why, who receives it and how to ask for deletion. It is linked from the customer page and the widget. The wording is a draft (see `docs/legal/`).
- **Documents.** `docs/deployment.md`, `docs/runbooks.md`, `docs/legal/` and `docs/acceptance-v0.7.md`.

### 2.13 Interface

- Branded React interface with the CoreStore AI logo.
- Light and dark themes, saved per browser.
- Responsive on desktop and mobile.

### 2.14 Front page and self-service sign-up (v0.7)

- The front page (`/`) explains the product, shows the pilot prices (placeholders, kept in `frontend/src/content/landing.js`), answers common questions and leads to `/signup`. The page itself needs no API, but it carries the real widget for the deployment's default business (the same `widget.js` a customer pastes), so visitors can try the product: "Try it live" opens it, and a "Try it yourself" section offers four claims each with a question that is sent for the visitor (`CoreStoreWidget.ask()`, section 2.8). Beside them, a "Where we are, honestly" note says the product is in its first pilot and has no customer logos or testimonials yet; all of this wording is in `landing.js`. For the demo to show, the default business must list the site's address among its allowed websites, and its profile and published articles are what the assistant answers from.
- `/signup` asks for the business's name, industry, the owner's email address and, optionally, its website and a plan (Starter, Assisted or "Not sure yet"; a plan button on the front page pre-selects it through `/signup?plan=<id>`). `POST /api/v1/public/signups` calls `sign_up_business()` (migrations 016 and 017), which creates the business with a readable address (`sunny-side-roofing`, `sunny-side-roofing-2`, …), lists the website as an allowed origin, sets the owner's address as the alert recipient, marks the business `created_via = 'signup'`, records the plan in `businesses.requested_plan` (a preference, not a subscription: there is no billing), and leaves a pending owner invitation with no inviter. The dashboard's setup guide tells the owner which plan they chose, and an Assisted owner to expect a set-up call. Supabase Auth then emails the address (`invite_user_by_email`, as the Team tab does). Choosing a password at `/admin` accepts the invitation (`accept_business_invitations()`), so the person arrives as the owner with the setup guide waiting.
- Signing up again with the same address, before the invitation is accepted or expires, returns the same business and sends the email again. The page's answer is the same whether or not the address already has an account; someone who has one is sent the notice from the Team flow and joins the new business at their next sign-in.
- Safeguards: `CORESTORE_SIGNUP_LIMIT_PER_HOUR` per visitor (default 3), `CORESTORE_SIGNUP_LIMIT_PER_DAY` for the deployment (default 50), a hidden form field that form-filling programs complete (the request is then accepted and ignored), and `CORESTORE_SIGNUPS=off`, which closes the route (404). Sign-ups nobody claims within 7 days are deleted by the daily clean-up (`purge_abandoned_signups()`), unless a lead, ticket or knowledge gap refers to the business.
- Supabase's built-in email sender allows only a few emails an hour, so custom SMTP must be set up there before the page is made public (`docs/deployment.md` section 7).

---

## 3. Business Operations Center

### 3.1 Signing in (IMP-012)

There are two ways to sign in, chosen with a toggle on the sign-in form:

| Method | Who it's for | How it works |
|---|---|---|
| **Account** | Real business users | Email and password through Supabase Auth. Access is limited to the businesses the user is a member of, enforced in the database (section 5). |
| **Development token** | Local development | The shared `CORESTORE_ADMIN_TOKEN` from `backend/.env`. Acts as owner of `CORESTORE_BUSINESS_ID`. Bypasses database row-level security. Switched off when the variable is empty. The choice appears on the sign-in form only when the page is served from `localhost` or `127.0.0.1` (or the frontend was built with `VITE_DEV_TOKEN_SIGNIN=on`); the public site shows the account form alone. |

- Sessions are kept in memory, so reloading the page signs you out.
- The header shows the business name and either the user's role or "Development token".
- **Several businesses:** a user who belongs to more than one business gets a **Business** picker in the toolbar. Switching reloads every tab for the chosen business. The last choice is remembered in that browser.

### 3.2 Tabs and features

| Tab | What it shows | Actions |
|---|---|---|
| **Overview** | 5 counts of the loaded records, results for a chosen period with their denominators (v0.7 step 5), and the lead pipeline | Choose the period: 7, 30 or 90 days |
| **Action Center** (v0.7 step 5) | Every open follow-up, overdue first, with its lead or ticket and assignee | Filter, mark done, open the lead |
| **Customer Leads** | Leads 50 at a time, newest first, with phone, source, priority, score, what the customer stated, how it was scored, the assignee, and when the follow-up is due (overdue ones are marked). Opening a lead shows its outcome, value, notes and history | Status: New, Contacted, Qualified, Won, Lost, Closed (outcome not recorded). Assign. Add a note or contact attempt. Set or remove your own priority, with a reason. Mark the follow-up done or reopen it. Filter by status |
| **Support Tickets** | Tickets 50 at a time, with attached chat transcripts, the assignee and when the follow-up is due | Status: Open → In progress → Resolved. Assign. Mark the follow-up done or reopen it. Filter by status |
| **Alerts** (v0.7 step 3) | Each owner alert and what happened to it, who receives alerts, and a warning if email sending isn't set up | Choose recipients, send a failed alert again (owners and administrators) |
| **Knowledge Gaps** (IMP-017, v0.7 step 6) | Questions the assistant couldn't answer, the most asked first, with how often each was asked and the document that answers it | Mark as answered by a published document, draft an answer, dismiss, reopen |
| **Knowledge Base** (v0.7, step 6) | Drafts waiting for approval, and every knowledge document with reference, topic, version, status and history | Write and edit drafts, ask a test question (any member). Publish or discard a draft, edit, publish, archive, restore an earlier version (owners and administrators) |
| **Business Profile** (v0.7) | The facts and tone the assistant uses | Edit (owners and administrators) |
| **Website Widget** (v0.7 step 4) | The install line, allowed websites, colour and greeting, a live preview, and the timezone, currency, working hours and service areas | Copy the install line. Change the settings (owners and administrators) |
| **Privacy** (IMP-014) | Retention period, customer deletion, customers' deletion requests and the activity log (v0.7 step 7) | Change retention, delete a customer's records, approve or decline a deletion request (owners and administrators) |
| **Team** (v0.7 step 7) | Members and their roles, and invitations waiting to be accepted | Invite, send again, cancel, change a role, remove a member (owners) |

Records are refreshed by hand with the Refresh button.

### 3.3 Knowledge gap reporting (IMP-017)

- When an answer has `knowledge_gap: true`, the question is saved after the customer has their answer. A database problem here never affects the chat.
- Before saving, email addresses become `[email]` and phone or long numbers become `[number]`.
- The dashboard groups identical questions so the most-asked appear first.

### 3.4 Knowledge base (v0.7)

- Each document has a title, topic, up to 20 keywords, content (up to 4,000 characters) and a status.
- **Status:** Published documents reach customers. Draft and Archived documents don't. Documents are archived, never deleted.
- **Reference:** each document gets a short reference such as `KB-A1B2C3`, shown to customers as the source of an answer.
- **Versions:** every change increases the version number, and the database keeps the previous version. There is no screen to view or restore old versions yet.
- **Limit:** 200 documents per business.

### 3.5 Business profile (v0.7)

Name, industry, description, products and services (up to 20), business hours, contact email, website, pricing policy, tone of voice and when to hand over to a person. Customers can see the name, industry, description, products and services, business hours and website through the public profile. The contact email, pricing policy, tone and hand-over rules are used only in the assistant's instructions.

### 3.6 Roles

Users have one of three roles per business:

| Role | Leads, tickets, gaps | Knowledge base and business profile | Team |
|---|---|---|---|
| `owner` | Read, change status | Read and edit | See, invite, change roles, remove |
| `admin` | Read, change status | Read and edit | See |
| `agent` | Read, change status | Read only | See |

Only owners and admins can change the retention period, delete customer records, handle customers' deletion requests, read the activity log, or reopen a closed lead.

The rule is enforced twice: by the API (403) and by the database. Since v0.7 step 7 owners manage memberships from the **Team** tab. The first owner of a business is the person who signed it up (section 2.14); for a business created by hand, the first owner is linked with SQL.

---

## 4. API

Base URL in development: `http://127.0.0.1:8000`. Interactive docs are at `/docs`.

| Method | Endpoint | Access | Purpose |
|---|---|---|---|
| GET | `/` | Public | App name and version |
| GET | `/health` | Public | Status, version, business, document count |
| GET | `/ready` | Public | `ready` (200) or `unavailable` (503): can the database be reached |
| POST | `/api/v1/public/signups` | Public, rate limited | Create a business from the sign-up page (`business_name`, `industry`, `email`, optional `website`). `202 {"status":"received"}` whatever the address's history; `429` over the limit; `503 EMAIL_NOT_SENT` when the email could not go out (sign up again later); `404` when `CORESTORE_SIGNUPS=off` |
| GET | `/api/business` | Public, development only | Public business profile. Closed in production (410) |
| POST | `/api/chat` | Public, development only | Ask the assistant (`question`, optional `history`). Closed in production (410) |
| POST | `/api/leads` | Public, development only | Create a lead. Closed in production (410) |
| POST | `/api/tickets` | Public, development only | Create a support ticket (optional `transcript`). Closed in production (410) |
| GET | `/api/admin/businesses` | Signed in | Businesses the user can manage, with role (no business choice needed) |
| GET | `/api/admin/me` | Signed in | Signed-in user, sign-in method, role and business |
| GET | `/api/admin/leads` | Signed in | List leads |
| PATCH | `/api/admin/leads/{id}` | Signed in | Change lead status |
| PATCH | `/api/admin/leads/{id}/qualification` | Signed in | Set your own priority for a lead (`priority`, `reason`), or remove it (`priority: null`) |
| GET | `/api/admin/tickets` | Signed in | List tickets |
| PATCH | `/api/admin/tickets/{id}` | Signed in | Change ticket status |
| GET | `/api/admin/tasks` | Signed in | List follow-up tasks, soonest due first (`?open_only=true` for unfinished ones) |
| PATCH | `/api/admin/tasks/{id}` | Signed in | Change a follow-up's status (`pending`, `in_progress`, `done`, `cancelled`) |
| GET | `/api/admin/notifications` | Signed in | List owner alerts with their delivery state (latest 100) |
| POST | `/api/admin/notifications/{id}/retry` | Owner or admin | Queue a failed, bounced or unknown alert again. `409` for any other state |
| GET | `/api/admin/alert-settings` | Signed in | Alert recipients, and whether email sending is set up |
| PATCH | `/api/admin/alert-settings` | Owner or admin | Change the alert recipients (`recipients`, up to 10) |
| GET | `/api/admin/knowledge-gaps` | Signed in | List knowledge gaps (latest 200) |
| PATCH | `/api/admin/knowledge-gaps/{id}` | Signed in | Change gap status. Marking it resolved needs `linked_document_id`: a published document of the business |
| GET | `/api/admin/knowledge` | Signed in | List knowledge documents, all statuses |
| POST | `/api/admin/knowledge` | Owner or admin | Add a knowledge document |
| PATCH | `/api/admin/knowledge/{id}` | Owner or admin | Edit, publish or archive a document. Accepts `If-Match` |
| GET | `/api/admin/knowledge/drafts` | Signed in | List drafts waiting for approval |
| POST | `/api/admin/knowledge/drafts` | Signed in | Write a draft: a new document, or a change to `document_id`. Optional `gap_id` |
| PATCH | `/api/admin/knowledge/drafts/{id}` | Signed in | Change a draft. Accepts `If-Match` |
| DELETE | `/api/admin/knowledge/drafts/{id}` | Author, owner or admin | Discard a draft |
| POST | `/api/admin/knowledge/drafts/{id}/publish` | Owner or admin | Publish a draft. `If-Match` is the draft's version and `document_version` the document's; 409 if either has moved on |
| GET | `/api/admin/knowledge/{id}/versions` | Signed in | A document's earlier versions |
| POST | `/api/admin/knowledge/{id}/rollback` | Owner or admin | Publish an earlier version's wording again. Accepts `If-Match` |
| POST | `/api/admin/knowledge/preview` | Signed in | Answer a test question as if a draft were published. Saves nothing. 20 per member per 10 minutes |
| GET | `/api/admin/business` | Signed in | Full business profile |
| PATCH | `/api/admin/business` | Owner or admin | Edit the business profile |
| GET | `/api/admin/settings` | Signed in | Public slug, allowed websites, widget colour and greeting, timezone, working hours, service areas |
| PATCH | `/api/admin/settings` | Owner or admin | Change any of those except the slug |
| GET | `/api/admin/leads?limit&cursor&status` | Signed in | One page of leads, newest first. The `X-Next-Cursor` response header holds the cursor for the next page. Without `limit` the earlier whole list is returned. The same applies to `/api/admin/tickets` |
| GET | `/api/admin/leads/{id}` | Signed in | One lead with its history |
| PATCH | `/api/admin/leads/{id}` | Signed in (reopening: owner or admin) | Change status, outcome reason, won value or assignee. Optional `If-Match: <version>`: 409 if the lead has changed since. Tickets and tasks accept `If-Match` the same way |
| POST | `/api/admin/leads/{id}/activities` | Signed in | Add a note or contact attempt |
| GET | `/api/admin/members` | Signed in | The business's members, for assigning |
| GET | `/api/admin/metrics?from&to` | Signed in | Counts for a range of days (at most 366) in the business's timezone. Default: the last 30 days |
| GET | `/api/admin/privacy` | Signed in | Retention period |
| PATCH | `/api/admin/privacy` | Owner or admin | Change the retention period |
| POST | `/api/admin/customers/erase` | Owner or admin | Permanently delete one customer's leads, tickets, linked conversations and unsent alerts (`email`, `confirm: true`) |
| GET | `/api/admin/invitations` | Owner | Invitations waiting to be accepted |
| POST | `/api/admin/members/invite` | Owner | Invite `email` as `role`. Answers 202 with the invitation and what happened to its email (`sent`, `existing_account` or `failed`). 409 if already a member or invited |
| POST | `/api/admin/invitations/{id}/resend` | Owner | Send the invitation email again |
| DELETE | `/api/admin/invitations/{id}` | Owner | Cancel an invitation |
| PATCH | `/api/admin/members/{user_id}` | Owner | Change a member's role. 409 for the last owner |
| DELETE | `/api/admin/members/{user_id}` | Owner | Remove a member. 409 for the last owner |
| GET | `/api/admin/privacy-requests` | Owner or admin | Customers' deletion requests |
| POST | `/api/admin/privacy-requests/{id}/complete` | Owner or admin | Delete the customer's records and close the request |
| POST | `/api/admin/privacy-requests/{id}/decline` | Owner or admin | Close the request without deleting |
| GET | `/api/admin/audit-log?limit&before` | Owner or admin | The activity log, newest first, up to 100 at a time |
| POST | `/api/v1/public/{locator}/privacy-requests` | Allowed website | A customer asks for deletion (`email`). Always answers 202 `received`. 3 per visitor per hour |

**Version 1 public API (used by the customer workspace):**

| Method | Endpoint | Access | Purpose |
|---|---|---|---|
| GET | `/api/v1/public/{slug}/widget` | Public | What the website widget shows before it is opened: business name, colour, greeting and AI notice. Starts no session |
| POST | `/api/v1/public/{slug}/sessions` | Public | Open a visitor session: returns the session token, business profile and AI notice |
| POST | `/api/v1/public/{slug}/chat` | Visitor session | Ask the assistant (`message_id`, `question`). The answer adds `intent`, `extracted_facts`, `missing_fields` and `proposed_actions` |
| POST | `/api/v1/public/{slug}/leads` | Visitor session | Create a lead with its qualification (`phone`, `marketing_consent` and `proposal_id` are optional). Needs `Idempotency-Key` |
| POST | `/api/v1/public/{slug}/tickets` | Visitor session | Create a support ticket (`attach_transcript` to share the chat). Needs `Idempotency-Key` |

- `Idempotency-Key` is a header chosen by the browser for each new request (8–200 characters). The same key and body again returns the original receipt with `Idempotency-Replayed: true`. The same key with a different body gets `409 IDEMPOTENCY_CONFLICT`. Keys are remembered for 24 hours and only count within their own conversation.
- A lead sent with a used, expired or foreign `proposal_id` gets `409 PROPOSAL_INVALID`.

**Delivery reports:** `POST /api/v1/webhooks/resend` receives Resend's delivered, bounced and complained reports. It answers `404` until `RESEND_WEBHOOK_SECRET` is set, and `401 INVALID_SIGNATURE` unless the report is signed with that secret and at most five minutes old. Reports are safe to receive twice.

- The website widget sends `X-CoreStore-Embed-Origin: <website>` with its settings and session requests. A website not on the business's list gets `403 ORIGIN_NOT_ALLOWED`.

- `{slug}` is the business's public slug. A business ID or `default` (the deployment's default business) also works.
- After opening a session, the browser sends `Authorization: Bearer <session token>`. The token only works at the address of the business it was issued for.
- The customer workspace picks the business from `?business=<slug>` in the page address, and otherwise uses `default`.
- Errors have one shape: `{"error": {"code", "message", "request_id", "details"}}`. Codes include `BUSINESS_NOT_FOUND`, `SESSION_REQUIRED`, `SESSION_EXPIRED`, `ORIGIN_NOT_ALLOWED`, `CONVERSATION_FULL`, `MESSAGE_IN_PROGRESS`, `RATE_LIMITED`, `VALIDATION_ERROR` and `UNAVAILABLE`.

**Older public endpoints** (`/api/business`, `/api/chat`, `/api/leads`, `/api/tickets`) still work for local development. They take the business from an `X-CoreStore-Business: <business id>` header, or use the default, and keep their original error format. They accept chat history and transcripts from the caller, which is why they are closed in production (below).

**In production these four routes are closed.** With `CORESTORE_ENV=production` every request to them is answered `410 ENDPOINT_RETIRED` before any business is looked up, any limit counted, any AI request made or anything saved. They lack the `/api/v1` safeguards (the server's own copy of the conversation, duplicate protection, qualification and consent records), and nothing in the product calls them. The customer page and the widget use `/api/v1` only.

**Admin requests** send `Authorization: Bearer <token>`, which is either a Supabase access token or the development token. A user who belongs to more than one business must also send `X-CoreStore-Business: <business id>`.

**Errors:**

| Code | Meaning |
|---|---|
| 401 | Missing, invalid or expired sign-in |
| 403 | Not a member of the business, or the role can't make this change |
| 400 | Several businesses and none chosen |
| 404 | Record not found in your business, or (public requests) no such business |
| 409 | Knowledge base is full |
| 429 | Rate limit reached; `Retry-After` says how many seconds to wait |
| 503 | Configuration or database unavailable |

Internal error details are never returned.

---

## 5. Security model

**Public requests (customer side):**
- The backend uses the Supabase **secret key**, which is stored on the server only.
- The browser never talks to the database directly.

**Administrator requests with an account:**
1. The backend verifies the token with Supabase Auth.
2. It looks up the user's rows in `business_members`.
3. It queries the database **as that user**, with the publishable key and the user's token.
4. Postgres row-level security then allows only that business's rows.
5. On leads, tickets and knowledge gaps, members can change the `status` column only.
6. Only owners and admins can add or edit knowledge documents and the business profile. They can't move a document to another business, set its version or delete it.
7. Application code also filters by business and checks the role, as a second layer.

**Administrator requests with the development token:**
- The token is checked first with a constant-time comparison and is never sent to Supabase.
- It acts as the owner of `CORESTORE_BUSINESS_ID` through the secret key, so **row-level security does not apply**.
- It can't select a different business.

**Data handling:**
- Consent is required for every contact record.
- Knowledge gaps are redacted before storage.
- Conversations are stored on the server for at most 24 hours, readable only by the backend. Business users can't read them. What a business keeps is a transcript the customer chooses to attach to a ticket.

**Visitor sessions (v0.7):**
- Opening the assistant creates a conversation and a signed token naming that conversation and its business.
- A session ends after 30 minutes without a message, or 24 hours after it started.
- A token is refused at any other business's address, and a tampered, expired or unsigned token is refused before anything else runs.
- A business can list the websites allowed to open sessions. An empty list means not restricted. This is a signal against abuse, not authentication, because a program that isn't a browser can send any website name.
- The signing key is `CORESTORE_SESSION_SECRET`, or is derived from the Supabase secret key when that isn't set.

**Abuse prevention (IMP-014):**

The `/api/v1` routes add limits per session: 10 chat messages a minute, 30 a minute per visitor and business, 5 contact requests an hour, and 60 new sessions per 10 minutes per visitor. A conversation holds at most 200 messages.

| Limit | Default | Counted per |
|---|---|---|
| Chat messages | 20 per minute | Visitor (network address) |
| Chat messages | 3,000 per day | Business |
| Contact forms (leads and tickets together) | 5 per 10 minutes | Visitor |
| Failed administrator sign-ins | 10 per 5 minutes | Visitor |

- A request over a limit gets `429` and makes no OpenAI or database call. Invalid requests count too.
- Successful sign-ins are never limited.
- The counters are held in the backend process's memory. They reset on restart and aren't shared between several backend processes.
- Behind a proxy or load balancer, set `CORESTORE_TRUSTED_PROXIES`, or every visitor looks like the same address.

**Retention and deletion (IMP-014):**
- Each business keeps customer records for a set number of days (30 to 1,095, default 365).
- Once a day the backend deletes leads, tickets (with their transcripts) and knowledge gaps older than that. It can also be run by hand with `python retention.py`.
- Owners and admins can permanently delete one customer's leads and tickets by exact email address. The deletion is logged without the email address.

**Deployment guards (IMP-014):**
- With `CORESTORE_ENV=production`, the development token is refused, and the backend won't start while it is set (v0.7 step 8).
- Only websites listed in `CORESTORE_ALLOWED_ORIGINS` can call the API from a browser. `*` is not accepted.

---

## 6. Database (Supabase / Postgres)

Run the migrations once each, in order, in the Supabase SQL Editor. 001–006 have been applied. **007, 008, 009 and 010 still need to be run, in that order.**

| Migration | Creates |
|---|---|
| `001_business_automation.sql` | `businesses`, `leads`, `support_tickets`, plus RLS and the development business `11111111-1111-4111-8111-111111111111` |
| `002_ticket_transcripts.sql` | `support_tickets.transcript` (JSON array, default empty) |
| `003_knowledge_gaps.sql` | `knowledge_gaps` (question, category, status) |
| `004_business_members.sql` | `business_members`, the `is_business_member()` check, and member read/update-status policies on all business tables |
| `008_intelligent_intake.sql` | `businesses.service_areas`; `leads.phone` and `source`; `conversations.intake`; `action_proposals`, `lead_qualifications`, `consent_events`, `idempotency_keys`, `usage_events`; `create_public_lead()`, `create_public_ticket()`, `purge_expired_idempotency_keys()`; replaces `begin_chat_turn()` and `complete_chat_turn()` |
| `010_website_widget.sql` | `businesses.widget_accent_color` and `widget_greeting` |
| `011_command_center.sql` | Lead outcomes (won, lost, closed_unknown), value, currency, assignee and version; ticket assignee and version; task version; `lead_activities` history; `conversation_stats`; paged list, members and metrics functions; `businesses.currency` |
| `012_knowledge_workflow.sql` | `knowledge_drafts` with its rules (any member writes, author or owner/admin discards); `publish_knowledge_draft()`; `knowledge_gaps` gains a question key, count, last-asked date and a link to the answering document; existing open gaps that ask the same question are folded into one; `record_knowledge_gap()`; retention counts a gap's age from when it was last asked |
| `013_team_and_privacy.sql` | `business_invitations`, `privacy_requests` and `audit_logs` with their rules; owners may change and remove members; the last-owner guard; `accept_business_invitations()`, `record_privacy_request()`, `complete_privacy_request()`; `erase_customer_records()` now also removes conversations, cancels unsent alerts and refuses anyone but an owner or admin; triggers that write the activity log; the daily clean-up also removes handled requests and old log entries |
| `014_release_gates.sql` | `rate_limit_counters` and `hit_rate_limits()`; `businesses.daily_ai_token_cap`; `ai_usage_daily` with `reserve_ai_request()` and `settle_ai_request()`; `purge_operational_records()`. Backend only |
| `015_widget_sightings.sql` | `widget_sightings` (which listed website the widget last loaded on, and when) and `record_widget_sighting()`, which ignores websites the business has not listed. Members read their own business's rows; only the backend writes |
| `016_self_service_signup.sql` | `businesses.created_via` (`manual` or `signup`); `sign_up_business()` creates a business and its owner invitation in one transaction, returning the same business for a repeated address; `purge_abandoned_signups()` deletes unclaimed sign-ups after 7 days. Both callable only by the backend |
| `017_requested_plan.sql` | `businesses.requested_plan` (the plan identifier chosen at sign-up, or null); `sign_up_business()` gains an optional `plan` argument and records it, a repeat sign-up with a new plan replacing the old. Backend only |
| `009_alerts_and_tasks.sql` | `businesses.notification_emails` and `follow_up_hours`; `tasks` and `notifications`; triggers that create a task and an alert with every lead and ticket, set the due time from the lead's priority, and complete the task when the lead or ticket is worked; `follow_up_due_at()`, `claim_notifications()`, `complete_notification()`, `record_delivery_report()`, `retry_notification()` |
| `007_public_sessions.sql` | `businesses.slug`, `active`, `timezone`, `allowed_origins`; `conversations` and `conversation_messages`; `conversation_id` on leads and tickets; `begin_chat_turn()`, `complete_chat_turn()` and `purge_expired_conversations()` |
| `006_privacy_safeguards.sql` | `businesses.retention_days`, delete permission for owners and admins on leads, tickets and gaps, `erase_customer_records()` and `purge_expired_records()` |
| `005_business_knowledge.sql` | Profile columns on `businesses`, `knowledge_documents`, `knowledge_document_versions`, the `has_business_role()` check, role-based edit policies, and the development business's profile and 8 documents copied from the JSON files |

| Table | Key columns |
|---|---|
| `businesses` | id, name, industry, description, products_and_services, business_hours, contact_email, website, pricing_policy, tone, escalation_policy, created_at, updated_at |
| `knowledge_documents` | id, business_id, ref, category, title, keywords, content, status, version, updated_by, created_at, updated_at |
| `knowledge_document_versions` | document_id, version, plus the document's earlier content and when it was current |
| `leads` | id, business_id, name, email, interest, consent, status, created_at |
| `support_tickets` | id, business_id, email, subject, description, consent, transcript, status, created_at |
| `knowledge_gaps` | id, business_id, question, category, status, created_at |
| `business_members` | business_id, user_id, role, created_at (primary key: business_id + user_id) |

Row-level security is enabled on every table. Rows in `business_members` are written by `accept_business_invitations()` when an invited or signed-up person signs in; only a hand-made business's first owner is added with SQL (see the README).

---

## 7. Configuration

Optional safeguard settings (`CORESTORE_ENV`, `CORESTORE_ALLOWED_ORIGINS`, `CORESTORE_TRUSTED_PROXIES`, the rate limits and `CORESTORE_RETENTION_JOB`) are documented in `backend/.env.example`.

### `backend/.env`

| Variable | Required | Purpose |
|---|---|---|
| `OPENAI_API_KEY` | Yes | OpenAI access |
| `OPENAI_MODEL` | Yes | Model used for answers |
| `SUPABASE_URL` | Yes | Supabase project URL |
| `SUPABASE_SECRET_KEY` | Yes | Server-only key for public submissions and token checks |
| `SUPABASE_PUBLISHABLE_KEY` | For account sign-in | Used to query as the signed-in user |
| `CORESTORE_BUSINESS_ID` | Yes | Default business for customer requests that name none |
| `CORESTORE_ADMIN_TOKEN` | Optional | Development sign-in. Leave empty in public deployments. |

| `RESEND_API_KEY` | To send alerts | Resend API key. Alerts stay queued until this and the next one are set |
| `CORESTORE_ALERT_FROM` | To send alerts | Sender of alert emails, on a domain verified in Resend |
| `CORESTORE_DASHBOARD_URL` | Optional | Where an alert's link and an invitation's link go. Default `http://localhost:5173` |
| `CORESTORE_ALERT_WORKER` | Optional | `inline` makes the API send alerts itself (local development). Otherwise run `python worker.py` |
| `RESEND_WEBHOOK_SECRET` | Optional | Signing secret of the Resend webhook, for Delivered and Bounced states |

### `frontend/.env`

| Variable | Required | Purpose |
|---|---|---|
| `VITE_API_URL` | Optional | Backend URL (default `http://127.0.0.1:8000`) |
| `VITE_SUPABASE_URL` | For account sign-in | Supabase project URL |
| `VITE_SUPABASE_PUBLISHABLE_KEY` | For account sign-in | Publishable key only, never the secret key |

---

## 8. Technology

| Layer | Technology |
|---|---|
| Frontend | React 19, Vite 8, lucide-react icons, `@supabase/supabase-js` (sign-in only), oxlint |
| Backend | Python, FastAPI, Pydantic v2, Uvicorn |
| AI | OpenAI Responses API with structured output (`responses.parse`) |
| Database and auth | Supabase (Postgres, row-level security, Supabase Auth) |
| Tests | pytest, FastAPI TestClient, mocked OpenAI and Supabase |

**Backend modules:**

| File | Responsibility |
|---|---|
| `main.py` | App startup, CORS, health, business profile and chat endpoints |
| `tenant_service.py` | Loads each business's profile and published knowledge, with cache and fallback; decides which business a public request is for |
| `assistant.py` | Instructions, model input, OpenAI call and fallback |
| `knowledge_service.py` | Knowledge base loading and retrieval |
| `schemas.py` | Chat request and response shapes |
| `business_routes.py` | Lead, ticket, knowledge gap, knowledge base, business profile and admin endpoints; role checks |
| `business_service.py` | Database operations and redaction |
| `business_schemas.py` | Lead, ticket, gap, knowledge document and profile shapes |
| `auth.py` | Sign-in checks, development token, memberships and choosing the business |
| `public_routes.py` | Version 1 public customer API |
| `intake.py` | Rules for which stated facts are kept and how a lead is scored |
| `intake_service.py` | Callback proposals, creating leads and tickets once, token use |
| `sessions.py` | Visitor session tokens and the conversation store |
| `api_errors.py` | Standard error format and request IDs for `/api/v1` |
| `origins.py` | Websites allowed to call the API and to open sessions |
| `rate_limit.py` | Rate limits for chat, contact forms, sessions and failed sign-ins, in memory or shared through the database |
| `spend.py` | The daily AI allowance: reserve before a request, settle after |
| `config_check.py` | The production settings check |
| `restore_drill.py` | Backup restore drill |
| `retention.py` | Daily deletion of expired customer records, finished limit windows and old usage counts |
| `database.py` | Supabase client using the secret key |

**Frontend files:**
- `App.jsx`: the customer workspace.
- `components/AdminDashboard.jsx`: the Operations Center.
- `components/KnowledgeManager.jsx`: the Knowledge Base tab.
- `components/BusinessSettings.jsx`: the Business Profile tab.
- `components/PrivacySettings.jsx`: the Privacy tab.
- `components/LeadQualification.jsx`: a lead's priority, stated facts and staff override.
- `services/api.js`: all API calls.
- `services/supabase.js`: sign-in.

---

## 9. Testing

Run from `backend/` with the virtual environment active:

```bash
python -m pytest -q
```

**Result: 832 passed.**

| File | Covers |
|---|---|
| `test_api.py` | Chat endpoint, validation, history, knowledge gap recording |
| `test_business_api.py` | Leads, tickets, transcripts, knowledge gaps, redaction, admin endpoints |
| `test_assistant.py` | Retrieval, stemming, follow-up context, model input, fallback |
| `test_auth.py` | Account sign-in, development token, membership, choosing and switching business, cross-business isolation, failures |
| `test_tenants.py` | Which business a customer request is for, per-business knowledge in chat, cache, fallback when the database fails |
| `test_knowledge_admin.py` | Knowledge base and business profile editing, validation, role permissions |
| `test_public_sessions.py` | Sessions, server-side context, two businesses in one deployment, tampered and expired tokens, allowed websites, per-session limits (v0.7 acceptance tests AT-02, AT-03, AT-06, AT-08) |
| `test_intake.py` | Which facts are kept, and the scoring rules: same inputs give the same result, missing evidence is not scored (AT-09, AT-10) |
| `test_command_center.py` | An edit based on an old version is refused and changes nothing, for leads, tickets and tasks (AT-18). Outcomes, reopening by role, notes that can't forge history, assigning, the team list, paging without gaps or repeats, and the date rules for metrics (AT-25) |
| `test_knowledge_workflow.py` | An agent can't publish or roll back, and nothing is written (AT-04). Customers get only published wording, and get a published or rolled-back version straight away (AT-19). A recorded gap has personal details removed and a failure never reaches the customer (AT-20). Drafts, publish conflicts, history, test questions and their limit, gaps linked to documents |
| `test_team_privacy.py` | An agent or administrator can't invite, change roles or remove members, and nothing is written or emailed (AT-04). Invitations, their email, joining at sign-in, the last owner. A customer's deletion request, who may approve it, and that it reaches only their own business (AT-23). The activity log |
| `test_release_gates.py` | Unsafe production settings stop the backend and the worker; plain http refused (AT-27). Shared limits, the limit holding when the database fails, the AI allowance stopping paid requests (AT-21). Database and AI provider outage and recovery (AT-26). The request log holds no details |
| `test_widget.py` | The widget's settings, which websites may embed it, two businesses' branding, the headers a browser must be allowed to send, and the install and settings routes (AT-02, AT-24) |
| `test_alerts.py` | The alert email (no customer details), how each Resend reply is treated, the same send key on a repeated send, the worker loop, signed delivery reports, and the tasks, alerts and recipients routes |
| `test_safeguards.py` | Rate limits, failed sign-in limit, production guard, allowed websites, retention clean-up, customer erasure |
| `test_database_security.py` | Runs every migration on a temporary local Postgres, then about 460 checks of tenant isolation, role permissions, column limits, versioning, deletion, retention, slugs, the conversation store, and intake: one record per repeated request, proposals used once, transcript only when chosen, priority overrides (AT-12, AT-13, AT-22). For alerts and tasks: no task or alert without its lead, due times across weekends and a daylight-saving change, leases, recovery of an interrupted send, limited retries and manual retry (AT-14, AT-15, AT-16, AT-17). For the command center: versions, outcome rules, reopening, history that members can't forge, paging, and a metrics fixture with fixed expected numbers across a timezone boundary, missing values and two currencies (AT-18, AT-25). Skipped if the Postgres tools aren't installed. | Then backs the database up and restores it into a second throwaway Postgres (AT-28)

**Frontend:** `npm run lint` and `npm run build` both pass.

**Browser check of the widget (3 December 2026).** Run by hand in headless Chrome against a stand-in API, with the widget embedded in a page on a different address. Not part of `pytest`.
- At 320px wide and at 1280px: nothing clipped, no sideways scrolling, and the open widget fills a phone screen.
- Keyboard only: Tab reaches the launcher, Enter opens it and moves focus into the panel, Tab reaches the question box, Escape closes it and returns focus to the launcher. The conversation and an open callback form survive closing and reopening.
- Two businesses showed their own name, colour and greeting.
- On a website that is not on the business's list, the widget showed nothing and no session was started.
- The preview inside the dashboard's own site loaded and opened.
- Not checked: other browsers, a real screen reader, and a real phone.

**Not covered:**
- `test_openai.py` is a manual script that makes a real, paid OpenAI call. It is excluded from `pytest`; run it with `python test_openai.py`.
- The database rules are tested on plain Postgres with a stand-in for Supabase's roles and `auth.uid()`. The path through the real Supabase API (sign-in tokens, PostgREST) is still checked by hand (section 11).
- The step 5 screens (Overview results, Action Center, leads, lead detail) were checked in headless Chrome against a stand-in API at 1280px and 320px, including switching business while an answer for the previous one was still on its way (AT-05) and a change made by someone else first (AT-18). The other dashboard tabs haven't been checked in a browser, and nothing has been checked against the real backend and database.
- The step 6 screens (Knowledge Base and Knowledge Gaps) were checked the same way on 3 December 2026, as owner and as agent: review, test question, a publish refused because the document changed, rollback, a gap answered by a draft, and switching business while a test question and a history were still loading. That is a hand check, not part of `pytest`, and not against the real Supabase project or the real AI model.
- The assistant's new answer format (intent and facts) hasn't been tried against the real OpenAI API. The tests use a stand-in.
- No alert email has been sent through the real Resend API, and the delivery webhook hasn't received a real report. The tests use stand-ins.

---

## 10. Known limitations

- **The allowed-websites check is a signal against misuse, not a lock.** It stops a browser showing the widget on another website. A program that is not a browser can still call the public API directly, which is what the rate limits are for. The stricter browser rule (`frame-ancestors`) needs the hosting set-up and is left to build plan step 8.
- **A business with no allowed websites can be embedded anywhere.** Add the business's website in the Website Widget tab before going live.
- **The widget is English only**, and its position and size aren't adjustable beyond left or right.
- **Focus can leave the open widget with Tab** and move on to the page behind it. Escape always closes it.
- **The sign-up email is Supabase's "Invite user" template**, so its wording says "invited" until the template is edited in Supabase (Authentication → Emails). If the person signs up, never follows the link, and signs up again after Supabase already created their account, the second email may not be sent (Supabase treats the address as existing); "Forgot password?" on the sign-in page gets them a working link. Neither has been tried against real Supabase Auth yet.
- **Pricing on the front page is informational.** There is no billing: a sign-up creates an account without payment, and the pilot plan is agreed by hand.
- **Knowledge history can't be viewed or restored** in the dashboard, although every version is kept.
- **A new session starts on every page load.** The conversation isn't restored after a refresh, and if a session ends mid-chat the next message starts a new conversation without the earlier context.
- **Shared rate limits use fixed windows.** A limit of 10 a minute can let up to 20 through across the moment one window ends and the next begins. Limits kept in memory (local development) don't have this.
- **Retention runs inside the backend.** If the backend isn't running, nothing is deleted until it next starts.
- **Until a business lists the places it serves**, the service-area part of the score is not assessed.
- **Service fit is a simple word match** between what the customer asked for and the listed services. It can match too broadly, so treat it as a hint.
- **Budget is stored as the customer's words**, not as an amount.
- **The older `/api/chat`, `/api/leads` and `/api/tickets` routes lack the `/api/v1` safeguards** (caller-supplied history, no duplicate protection, qualification or consent events). They are closed in production and remain only for local development.
- **Token use is recorded but not shown or capped yet.**
- **Alerts need the worker running.** If `worker.py` isn't running (and the inline option is off), alerts wait in the queue. Nothing warns anyone that the queue is growing yet.
- **Changing working hours or the timezone doesn't move follow-ups that already exist.**
- **One follow-up per lead or ticket.** A follow-up has no reminders and its due time can't be edited. It takes its assignee from its lead or ticket.
- **Conversation counts start when migration 011 is run.** Earlier conversations aren't counted. Leads, tickets and alerts from before are.
- **First-response time is what staff record**: the first contact attempt logged or the first move off "New". A call nobody logged isn't counted.
- **Won value is entered by staff** and isn't checked against anything. Totals are per currency and aren't converted.
- **A lead's history holds at most the latest 200 entries on screen.**
- **Tickets have an assignee but no notes or history yet.**
- **The Action Center's "Open ticket" goes to the ticket list**, not to the ticket itself.
- **Knowledge gaps, alerts and knowledge documents are not paged.**
- **Changing a lead's priority by hand doesn't move its due time.**
- **Leads and tickets created before migration 009 have no follow-up task or alert.**
- **All recipients of an alert are on one email**, so they can see each other's addresses.
- **Sending an "Unknown" alert again can produce a second email**, because it may already have been sent. The dashboard asks first.
- **Delivery reports are optional.** Without the Resend webhook, an alert stays at "Sent".
- **Knowledge gaps are capped at 200.**
- **A document's history starts when it was first changed after migration 005.** Rollback offers only versions that were published at the time.
- **Publishing a draft replaces the whole document's wording.** If the document changed after the draft was started, the reviewer is warned and sees the difference, but the two aren't merged.
- **Gaps are matched by wording, not meaning.** "Do you deliver?" and "Is delivery available?" are two gaps.
- **Running migration 012 folds duplicate open gaps into one.** The earliest row is kept with the total count and the first and last dates; the other rows are deleted.
- **A published change reaches customers at once on the process that handled it.** With several backend processes, the others pick it up within 30 seconds.
- **The AI allowance is counted in tokens, not money**, and its day is UTC. Set a monthly spending limit with the AI provider as well.
- **The limit on AI requests at once is per backend process.**
- **Nothing watches the logs yet.** The signals to alert on are listed in `docs/runbooks.md`.
- **The restore drill covers CoreStore's own tables and the list of accounts.** Passwords and Supabase's own settings are covered only by Supabase's backups.
- **The widget page doesn't yet send `frame-ancestors`.**
- **The privacy notice and pilot terms are drafts** and haven't been reviewed by a lawyer.
- **A deletion request isn't verified by email.** The customer isn't sent a confirmation link. The owner or administrator decides whether the request is genuine before approving it.
- **Nobody is alerted when a deletion request arrives.** It appears in the Privacy tab the next time records are loaded.
- **Invitation emails for new people are sent by Supabase Auth**, with its template and its sending limits. The link works only if the dashboard's address is in Supabase's list of allowed redirect addresses.
- **Removing a member doesn't change who receives alerts.** Alert recipients are a separate list in the Alerts tab.
- **The activity log starts when migration 013 is run**, and records actions made with the development token as "CoreStore system".
- **The development token bypasses row-level security.** It works only outside production: with `CORESTORE_ENV=production` the backend won't start while it is set.
- **No real-world customer validation yet.**

---

## 11. Next steps

### Immediately (setup and checks)

0. Run migrations `007_public_sessions.sql`, `008_intelligent_intake.sql`, `009_alerts_and_tasks.sql`, `010_website_widget.sql`, `011_command_center.sql`, `012_knowledge_workflow.sql`, `013_team_and_privacy.sql`, `014_release_gates.sql`, `015_widget_sightings.sql`, `016_self_service_signup.sql` and `017_requested_plan.sql`, in that order, in the Supabase SQL Editor, then restart the backend. Until 007 to 010 are run the customer workspace and the widget can't load a business from the database. Until 011 is run the Action Center, results, lead history and Won/Lost statuses don't work; the rest of the dashboard does.
0. For invitations, in Supabase open **Authentication → URL Configuration** and add the dashboard's address ending in `/admin` (locally `http://localhost:5173/admin`) to the redirect addresses. Set `CORESTORE_DASHBOARD_URL` in `backend/.env` to the dashboard's address. Keep public sign-ups off and email confirmation on.
0. Try the team: as an owner, invite an address you can read, open the emailed link, choose a password and check you arrive in the business with the right role. Change the role, then remove the member. Try to remove yourself as the only owner (refused).
0. Try a deletion request: on the customer page choose "Ask us to delete your information", then approve it in the Privacy tab and check the lead is gone and the activity log shows it.
0. Try the knowledge workflow: sign in as an agent and draft a change, sign in as an owner, ask a test question against it and publish it, then restore the earlier version from History. Mark a knowledge gap as answered by a document.
0. Try the command center: mark a lead won with a value, open the same lead in two browser windows and change it in both (the second is refused), and check the Overview results against what you entered.
0. Try the widget: open the Website Widget tab, check the preview, then paste the install line into a test page on another address and confirm it appears.
0. Set up alert email: verify a sending domain in Resend, put `RESEND_API_KEY` and `CORESTORE_ALERT_FROM` in `backend/.env`, and start `python worker.py` (or set `CORESTORE_ALERT_WORKER=inline`). Then submit a lead and check that the email arrives and the Alerts tab shows it as Sent.
1. Sign up at `/signup` with an address you can read, follow the emailed link, choose a password and check you arrive as the owner of a new business with the setup guide showing. For the development business, create the account in **Authentication → Users** and link it with the SQL in the README (business ID `11111111-1111-4111-8111-111111111111`).
2. Keep public sign-ups off in Supabase Auth (the sign-up page doesn't use them) and set up custom SMTP there.
3. Reword Supabase's "Invite user" email template so it reads as a welcome for sign-ups too.
4. Check the full flow by hand:
   - sign in with the account and with the development token;
   - ask a question, then a follow-up;
   - use the hand-off button and check that the transcript appears on the ticket;
   - ask something the knowledge base doesn't cover and check that it appears under Knowledge Gaps;
   - add a knowledge document that answers it, ask again, and check the assistant now answers from it;
   - sign in as an agent and check the edit buttons are gone.
5. **Isolation check:**
   - create a second business and a second user who is a member of it only;
   - confirm each user sees only their own records.
6. Commit the work, push, and check the CI run on GitHub is green (it has been green on every push since 2026-12-18).
7. The host is Render (`docs/deployment.md`, section 11). Work through the last column of `docs/acceptance-v0.7.md`.
8. Run the restore drill against the real database and record it in `docs/runbooks.md`.
9. Have `docs/legal/` reviewed.

### Backlog (in recommended order)

| ID | Item | Why next |
|---|---|---|
| IMP-014 | Privacy, retention and abuse prevention: rate limits, data deletion and retention | **Built.** Remaining: a legal review of the draft privacy notice |
| IMP-018 | Self-service profile and knowledge base editing | **Built** (v0.7 foundation). Remaining: turn a knowledge gap into a document in one click, and view or restore old versions |
| IMP-005 | Embeddable website assistant | **Built** (v0.7 step 4). Remaining: the `frame-ancestors` browser rule, with hosting (build plan step 8) |
| IMP-003 | Business owner notifications | **Built** (v0.7 step 3). Remaining: reminders for overdue follow-ups, and a warning when the queue stops moving |
| IMP-011 | Duplicate submission prevention | **Built** for the `/api/v1` routes (v0.7 step 2) |
| IMP-001, 002, 004, 006–010 | Intent detection, lead qualification, follow-ups, analytics, CRM and more | See `product-improvements.md` |
