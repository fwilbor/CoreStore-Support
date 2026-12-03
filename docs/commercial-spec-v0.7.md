# CoreStore Support v0.7 — Commercial Product & Engineering Specification

**Operation OpenWorks / CS-006.17A — The Commercial Awakening**  
**Revision:** 1.0 proposed | **Date:** 2026-12-02 | **Status:** Draft for engineering and customer validation

## 1. Purpose and baseline

CoreStore Support is to evolve from a reactive support portal into an intelligent customer growth engine: engage, understand, act, measure, improve. Preserve React, FastAPI, Supabase/Postgres and OpenAI Responses API. The supplied `CoreStore Support — Current Specification`, dated 2 December 2026, reports v0.6.0 plus IMP-012/013/015/016/017, 102 mocked automated tests, five tables, four migrations, account auth, membership-based RLS, contextual chat, transcript handoff and knowledge gaps. These are reported, not independently audited. Current gaps: single public tenant, JSON knowledge, equal role permissions, no rate limits, notifications, idempotency, retention, pagination or real database automated tests. No commercial customer outcomes established.

**Normative language:** MUST = release gate; SHOULD = recommended; MAY = optional. P0 = controlled pilot; P1 = growth release; P2 = scale. All new requirements are proposed. Exact migration numbering, provider selection and implementation effort require repository inspection.

## 2. Commercial scope and validation

Primary segment hypothesis: appointment/consultation-driven small businesses with website inquiries and valuable sales. Start with home improvement contractors; validate channel mix before committing. General-purpose core, industry-configurable questions and rules. Owner buys fewer missed opportunities and more actionable intake, not AI access. P0: embedded widget, approved knowledge, conversational qualification, callback request, email owner notifications, tasks, outcomes, safe tenant routing and privacy. P1: calendar booking, approved follow-up delivery, analytics expansion, onboarding wizard. P2: CRM connectors, billing, voice, multichannel, advanced workflow editor. Do not build full CRM, autonomous marketing, payments or voice in P0.

Pilot offer hypothesis: assisted setup $299–599, $149–249/month with explicit usage and support limits; test willingness to pay, not published pricing. Interview 10 owners, demo to 5, seek 3 controlled pilots and 2 paid renewals/commitments. Collect baseline inquiry volumes, response time, lead and appointment outcomes; compare matched periods and channels, noting confounders. No ROI guarantees. Track provider costs and staff time; target positive contribution margin, not just MRR. Release decision: security gates passed, workflows validated, pilot owner accepts value proposition and pricing. Stop/pivot if website channel is immaterial or no willingness to pay after discovery.

## 3. Personas and requirements traceability

| ID | Priority | User story / requirement | Acceptance criterion |
|---|---|---|---|
| FR-01 | P0 | Visitor: open branded widget on business site | Correct tenant and approved profile; keyboard usable; no redirect required |
| FR-02 | P0 | Visitor: ask follow-ups | Server-scoped context; answer uses approved sources; no fabricated policy |
| FR-03 | P0 | Visitor: express buying interest | Assistant asks only relevant missing questions; unknown fields stay null |
| FR-04 | P0 | Visitor: request callback without retyping details | Review/edit summary, explicit consent, one durable lead and receipt |
| FR-05 | P0 | Visitor: request human help | Optional transcript off by default; ticket receipt only after commit |
| FR-06 | P0 | Owner: receive new opportunity alert | Durable notification queued atomically; delivery state visible; retries bounded |
| FR-07 | P0 | Agent: prioritize follow-up | Evidence-based priority, assigned task, due date and status history |
| FR-08 | P0 | Agent: record outcome | Contacted, qualified, won/lost or resolved with timestamps and reason |
| FR-09 | P0 | Owner/admin: edit business knowledge | Draft/preview/publish, version history and rollback; tenant isolation |
| FR-10 | P0 | Owner/admin: resolve knowledge gap | Group redacted questions; approval required; link to published version |
| FR-11 | P0 | Owner: configure business and staff | Invite-only membership; owner/admin/agent permissions enforced |
| FR-12 | P0 | Owner: measure business activity | Date range, funnel, follow-up backlog, source and data completeness labels |
| FR-13 | P0 | Visitor: control personal information | Separate transcript/contact/marketing choices; deletion request channel |
| FR-14 | P0 | Operator: protect availability and cost | Distributed limits, spend caps, alerts, safe degradation |
| FR-15 | P1 | Visitor: book a real appointment | Provider availability and confirmation; conflict handled; no invented booking |
| FR-16 | P1 | Agent: draft and send approved follow-up | Explicit authorization and channel consent; opt-out checked at dispatch |
| FR-17 | P1 | Owner: guided onboarding | Business details, approved content, qualification policy, preview, install |
| FR-18 | P2 | Owner: sync existing CRM | Scoped credentials, deduplicated external identifiers and retry visibility |
| FR-19 | P2 | Owner: manage subscription | Entitlements, metered usage, billing status; no card storage |

## 4. Roles and tenant boundaries

| Capability | Visitor | Agent | Admin | Owner | Worker |
|---|---|---|---|---|---|
| Read published public profile/knowledge via assistant | yes | yes | yes | yes | scoped |
| Submit own intake/ticket | yes | yes | yes | yes | no |
| View business leads/tickets | no | yes | yes | yes | job scope |
| Update status, activities, tasks | no | yes | yes | yes | allowed actions |
| Draft knowledge | no | yes | yes | yes | suggestion only |
| Publish/rollback knowledge, edit settings | no | no | yes | yes | no |
| Manage members | no | no | no | yes | no |
| Connect integrations, export/delete data | no | no | no | yes | authorized job only |
| Billing, ownership transfer | no | no | no | yes | no |

Agent scope is all operational records within their tenant for pilot; assignment-only access can follow if requested. Owner cannot remove last owner. Platform operator separate from tenant roles, audited emergency access only. Public widget identifier is a locator, not authentication. Every public route resolves active tenant server-side from unique published slug/widget key, validates allowed embedding origin as an abuse signal, and issues short-lived signed session bound to tenant and conversation. Admin routes verify JWT, membership and role for chosen business on every request; never trust browser-supplied business_id in object payload. Cross-tenant object IDs return 404; nonmembership 403. Tenant context propagated through every query, cache key, event and worker job.

## 5. Architecture

```mermaid
flowchart TD
 W[Website widget] --> G[FastAPI tenant and policy boundary]
 D[Owner workspace] --> G
 G --> A[Conversation and action proposal engine]
 A --> K[Approved knowledge retrieval]
 A --> O[OpenAI structured output]
 G --> B[Business services and transactional writes]
 K --> P[(Supabase PostgreSQL)]
 B --> P
 P --> Q[Durable outbox and job worker]
 Q --> E[Email provider]
 Q --> C[Calendar provider P1]
 Q --> R[CRM P2]
 Q --> P
```

Start as modular monolith plus separate worker, not microservices. Use Postgres transactional outbox and job leases; no Redis dependency unless load justifies it. Shared API gateway resolves tenant, authenticates, enforces quotas, validates input; model cannot perform arbitrary SQL, URL fetches or outbound messages. Public writes use narrowly scoped DB RPC/role where practical; privileged credentials remain server-only with explicit tenant checks. Admin reads and permitted mutations run with user JWT and RLS; multi-table atomic mutations via audited narrowly scoped DB functions. Do not broaden existing RLS grants indiscriminately. Worker runs with dedicated least-privilege credentials if feasible; job payload contains identifiers rather than full PII.

## 6. Data model and migration design

All identifiers UUID unless noted; timestamps timestamptz UTC, display in business IANA timezone. Every tenant-owned table includes NOT NULL business_id, FK to businesses, index on business_id, created_at and useful status fields. Add unique (business_id,id) to referenced tables and composite FKs for child relations to prevent cross-tenant links. Use check constraints for enumerations and numerical ranges, not arbitrary model strings. RLS deny by default; no anonymous direct reads of private tables. Existing rows preserved; migration backfill reviewed before NOT NULL constraints.

| Existing table | Proposed extension |
|---|---|
| businesses | slug unique, active, timezone, public_widget_key unique (locator), updated_at |
| business_members | existing owner/admin/agent role, invitation lifecycle separately; indexes user_id/business_id |
| leads | conversation_id nullable, phone nullable, source, assignee_id nullable, updated_at, version integer, outcome_reason, closed_at, won_value_minor nullable, currency nullable; migrate legacy closed to closed_unknown until reviewed |
| support_tickets | assignee_id, updated_at, version, resolved_at; existing transcript minimized and optional |
| knowledge_gaps | normalized_question_hash, occurrence_count, last_seen_at, linked_document_id nullable; preserve historical rows before aggregation |

| New table | Key fields / constraints | Phase |
|---|---|---|
| business_settings | business_id PK, published_profile jsonb, qualification_policy jsonb, allowed_origins, callback_hours, notification_policy, retention_policy, version | P0 |
| knowledge_documents | id, business_id, title, category, active_version_id, state; tenant FK | P0 |
| knowledge_versions | id, business_id, document_id, version_no, body, keywords, author_id, created_at, published_at; unique document/version; immutable after creation | P0 |
| conversations | id, business_id, state, channel, started_at, last_activity_at, expires_at, retention_mode; no identity required | P0 |
| conversation_messages | id, business_id, conversation_id, sequence_no, role, content, source_version_ids, expires_at; unique conversation/sequence; short-lived | P0 |
| lead_qualifications | id, business_id, lead_id unique, intent, service_type, timeline, location, budget_min/max minor units, currency, evidence jsonb, rule_version, priority, score nullable, missing_fields, reviewed_at | P0 |
| lead_activities | id, business_id, lead_id, type, actor_id nullable, metadata minimized, occurred_at | P0 |
| tasks | id, business_id, lead_id or ticket_id (exactly one), assignee_id, type, status, due_at, completed_at, version, source_event_id | P0 |
| consent_events | id, business_id, subject_type/id, purpose, channel, granted, notice_version, occurred_at, revoked_at; immutable history except controlled erasure | P0 |
| outbox_events | id, business_id, event_type, aggregate_id, dedupe_key, payload jsonb, created_at, dispatched_at; unique tenant/dedupe_key | P0 |
| workflow_jobs | id, business_id, event_id, job_type, state, attempts, next_attempt_at, lease_until, lease_token, last_error_code; unique event/job_type | P0 |
| notification_events | id, business_id, job_id, recipient_ref, channel, provider_message_id, state, delivered_at, error_code; unique job/recipient/channel | P0 |
| idempotency_keys | business_id, scope, key_hash, request_hash, response_ref, expires_at; unique tenant/scope/key_hash | P0 |
| usage_events | id, business_id, event_type, conversation_id nullable, tokens_in/out, cost_minor or high precision estimated cost, model, occurred_at; unique request/event type | P0 |
| audit_logs | id, business_id, actor_id/type, action, object_type/id, request_id, timestamp, sanitized change metadata | P0 |
| appointments | id, business_id, lead_id, provider, external_id, starts_at, ends_at, timezone, state, idempotency key; unique provider/business/external_id | P1 |
| business_integrations | id, business_id, provider, scope, encrypted secret reference, state, last_verified_at | P1 (email config may be platform-level P0) |
| follow_up_drafts | id, business_id, lead_id, channel, content, state, approved_by, approved_at, sent_at | P1 |

Migration batches (illustrative after existing 004): 005 tenant settings/role policies; 006 knowledge versioning; 007 sessions/consent; 008 opportunity fields/tasks/activities; 009 outbox/jobs/idempotency; 010 usage/audit/retention indexes; 011 appointments/integrations P1. Backfill from existing JSON only into matching business; preserve source IDs as legacy metadata; verify parity, then switch reads behind feature flag. Do not delete legacy files until rollback window ends. Test on disposable database, snapshot before production migration, prefer forward fixes for destructive changes.

## 7. API contracts

New endpoints under `/api/v1`. Existing endpoints remain local compatibility adapters during migration; public production legacy routes must enforce the same guards or be disabled. JSON UTF-8, strict Pydantic schemas (extra forbidden), OpenAPI generated. Standard errors: `{ "error": { "code": "VALIDATION_ERROR", "message": "Safe human-readable text", "request_id": "uuid", "details": [] } }`. Never return internal exception or provider credential. 400 malformed request; 401 invalid session/token; 403 forbidden; 404 inaccessible object; 409 version/idempotency conflict; 422 validation; 429 quota with Retry-After where appropriate; 503 temporary dependency failure. 201 durable creation, 202 accepted asynchronous work, 200 read/update/replay (or original status for identical idempotent replay), 204 deletion. Cursor lists `{items, next_cursor}` with default 25/max 100, stable `(created_at,id)` order; opaque cursor bound to tenant/filter. Admin sends bearer JWT and `X-CoreStore-Business` when needed; public sends conversation session token after bootstrap. Mutations carry `Idempotency-Key` for creates/actions, `If-Match` record version for concurrent updates. UUID and lengths validated; all money in minor units and ISO currency.

| Method / path (prefix /api/v1) | Access | Request → response |
|---|---|---|
| POST /public/{slug}/sessions | public | origin, optional locale → 201 session_token, conversation_id, published profile, consent notice |
| POST /public/{slug}/chat | session | message_id, question (1–2000) → answer, category, source_version_ids, knowledge_gap, proposed_actions, requires_human |
| POST /public/{slug}/leads | session | proposal_id optional, name, email, phone optional, confirmed interest, consent → 201 id/status/receipt |
| POST /public/{slug}/tickets | session | email, subject, description, attach_transcript false default, consent → 201 id/status/receipt |
| POST /public/{slug}/privacy-requests | public | minimal verified-contact request → 202 generic acknowledgement; rate limited |
| GET /admin/businesses | account | memberships and roles |
| GET/PATCH /admin/settings | member / admin+ | published profile, policy version; explicit allowlisted fields only |
| GET /admin/leads | member | status, priority, assignee, date range, cursor → paginated leads |
| GET/PATCH /admin/leads/{id} | member | update allowed status/assignee/outcome, If-Match → updated record |
| POST /admin/leads/{id}/activities | member | type, note, outcome → 201 activity |
| GET/PATCH /admin/tickets/{id} | member | allowed fields and version → ticket |
| GET /admin/tickets | member | paginated records |
| GET /admin/tasks | member | status/due/assignee → page |
| PATCH /admin/tasks/{id} | member | status/assignee/due, version → task |
| GET/POST /admin/knowledge | member | list documents / create draft → 201 document |
| POST /admin/knowledge/{id}/versions | member | body,title/category/keywords, base version → immutable draft |
| POST /admin/knowledge/{id}/publish | admin+ | version_id, expected published version → published pointer |
| POST /admin/knowledge/{id}/rollback | admin+ | prior version_id, expected version → published pointer |
| GET/PATCH /admin/knowledge-gaps | member | list grouped gaps; use /{id} for status mutation |
| GET /admin/metrics | member | from,to,channel → counts, denominators, freshness, incomplete outcome count |
| GET /admin/notifications | member | status,cursor → delivery summaries |
| POST /admin/notifications/{id}/retry | admin+ | retry eligible failure, reason → 202 job |
| POST /admin/members/invite | owner | email, role → 202 invite |
| PATCH/DELETE /admin/members/{user_id} | owner | role or removal; last owner guard |
| POST /admin/privacy/jobs | owner | verified data-subject reference, export/delete, reason → 202 job |
| GET /admin/privacy/jobs/{id} | owner | sanitized state, expiring export link if applicable |
| GET /public/{slug}/availability | session P1 | requested date range/service → confirmed provider slots with expiry |
| POST /public/{slug}/appointments | session P1 | slot_token, contact confirmation, consent → 201 confirmed or 202 pending |
| POST /admin/leads/{id}/follow-up-drafts | member P1 | channel, purpose → draft |
| POST /admin/follow-up-drafts/{id}/approve-send | authorized member P1 | approved content version, consent check → 202 job |
| POST /webhooks/{provider} | signed provider | verified event, replay protection → 200 durable acceptance |

### Example chat contract

```json
{
  "message_id": "7a5d58d5-e6a2-43c9-8a55-c2cf3498f9db",
  "question": "I want a kitchen renovation next month. Can someone call me?"
}
```

```json
{
  "answer": "I can help request a callback about your kitchen renovation.",
  "category": "services",
  "requires_human": true,
  "escalation_reason": "Customer requested a callback",
  "source_version_ids": [],
  "knowledge_gap": false,
  "proposed_actions": [{"type":"request_callback","proposal_id":"opaque-server-issued-id","requires_confirmation":true,"prefill":{"interest":"Kitchen renovation next month"}}]
}
```

Proposal is signed or persisted, scoped to session/tenant, expires after 15 minutes (configurable), one-time consumed atomically; not a permission token. Customer reviews editable fields and explicitly accepts contact notice. Receipt contains no private information beyond customer's own submission; public IDs alone never authorize read/update. Duplicate request with same key and same body returns original receipt; same key with different body 409. Two separate intentional inquiries can create distinct records; heuristic duplicate detection flags for review rather than silently merges.

## 8. AI intelligence and action policy

Use structured output for `answer`, `category`, `requires_human`, `escalation_reason`, `source_version_ids`, `knowledge_gap`, `intent`, `extracted_facts`, `missing_fields`, `proposed_actions`. Intent enum: information, pricing, purchase, appointment, callback, support, complaint, other. Facts include value, evidence message sequence, provenance customer_stated or approved_knowledge; unknown null. Validate source references against retrieved published versions; source presence is not proof of correctness. Retrieval initially weighted lexical matching from approved documents, tenant-filtered; benchmark before adopting embeddings. No cross-tenant history or knowledge; browser history is untrusted and no longer authoritative. Model never sees secrets, staff records, raw authorization tokens or other tenant data. Bound input/output, context and tool call count; fail safe with human option.

| Action | AI authority | Execution prerequisite |
|---|---|---|
| search_business_knowledge | read-only | tenant published documents only |
| extract_intent / propose_qualification | proposal | evidence validation, policy calculation |
| request_callback / capture_lead | propose | customer review, contact consent, server validation |
| create_support_ticket | propose | customer confirmation, separate transcript choice |
| request_knowledge_review | suggest | redacted minimal question; no auto-publication |
| notify_owner / create_task | not model-controlled | committed business event and enabled policy |
| check_availability | read-only P1 | authorized provider connection, bounded date range |
| book_appointment | propose P1 | customer confirmed slot, live provider recheck and idempotency |
| draft_follow_up | draft P1 | tenant member request, approved facts |
| send_follow_up | forbidden to model directly | human-approved version, consent/opt-out recheck by worker |
| publish_knowledge / change_role / export / delete | forbidden to model | explicitly authorized human workflow |

Qualification score is deterministic, versioned, configurable. Proposed default: service fit 30, service area 20, requested timing 20, explicit callback/booking intent 20, contact completeness 10. Each criterion awards points only with evidence; missing unknown is recorded separately. High 75–100, medium 45–74, low 0–44 only when sufficient evidence (e.g. 3/5 criteria); otherwise unassessed. Hard business exclusions result in review/not-fit, never inferred from protected attributes. No score represents probability of purchase. Budget is optional, not a proxy for wealth. Agent can override with reason; preserve original evidence and rule version. Never fabricate availability, prices, policy, job estimates or completed actions. AI suggestions cannot bypass role, quota, consent or safety controls. Allow human review and adversarial tests for injection via customer text and imported documents.

## 9. Automation and state machines

Lead states: new → contacted → qualified → won/lost; contacted may go lost; owner/admin can reopen with reason and activity. Legacy closed becomes closed_unknown until reviewed, not counted as won. Qualification priority separate from lifecycle. Ticket: open → in_progress → resolved; authorized reopen creates activity. Task: pending → in_progress → done/cancelled; overdue derived from due_at. Appointment P1: requested → pending_provider → confirmed → completed/cancelled/no_show; failed or unknown provider state reconciled, never claim confirmed without provider ID. Knowledge: draft → published → archived; rollback moves pointer to approved historical version. Notification: queued → sending → accepted → delivered/bounced/failed/unknown; accepted is not delivered.

| Trigger | Conditions | Action / failure behavior |
|---|---|---|
| Lead committed | valid consent, tenant active | atomic lead + qualification + task + outbox; notify configured staff by email |
| Ticket committed | valid consent | task + owner notification; include dashboard link, not full transcript |
| High priority opportunity | evidence policy meets threshold | due within 1 business hour configurable; urgent label, no guaranteed callback |
| Standard opportunity | valid lead | due next business day configurable; respect timezone/holidays configuration |
| Task overdue | still open, reminder policy | one reminder per configured interval; suppress completed/opted-out |
| Knowledge gap | safe redaction and retention | upsert grouped count asynchronously; failure does not block chat |
| Knowledge publish | admin/owner approves version | atomic pointer update, cache invalidation by tenant/version, audit |
| Provider failure | transient timeout/429/5xx | exponential backoff with jitter; proposed 1m,5m,30m,2h, capped attempts |
| Permanent failure | invalid recipient/credential | dead-letter, alert admin, no blind retries |
| Follow-up approval P1 | approved draft + channel consent + no opt-out | queue send; recheck policy at dispatch |
| Data deletion | verified request, authorized owner | cancel pending sends, purge/minimize linked PII, record non-PII audit |

Outbox events committed in same transaction as state; worker claims with atomic lease/lock, bounded concurrency, lease token fencing, recovers expired leases. At-least-once delivery; deduplicate per business/event/action/recipient, provider idempotency when supported. Timeout after provider accepted can cause ambiguous delivery: reconcile via provider lookup/webhook where available, otherwise mark unknown and require review, not resend blindly. Verify webhook signature on raw body, timestamp tolerance and event uniqueness. Manual replay audited and safe. No notification if record transaction rolls back. All clock comparisons UTC, business-hours calculation in configured timezone; DST tests required.

## 10. Interface design requirements

### Customer website widget

Floating accessible launcher, business-first branding, subtle Powered by CoreStore AI. On open: greeting, common tasks, chat, callback and human help. In conversation: source references when useful, clear AI disclosure, streaming optional, loading and error states, inline action cards, edit/confirm contact summary, unchecked contact consent and transcript attachment, confirmed receipt. No forced lead gate for ordinary questions. Mobile full-height sheet with focus restoration and escape/close, readable 320px layout. Prefer isolated iframe and strict postMessage origin validation; CSP frame-ancestors per tenant allowlist, no arbitrary parent HTML injection, no third-party tracking cookies by default. Install snippet uses public slug/key only. Preview works before activation.

### Owner Business Command Center

Desktop sidebar: Overview, Opportunities, Action Center, Support, Knowledge, Analytics, Settings. Mobile collapsible navigation. Header business selector, role, date range, refresh state, account menu. Overview: qualified opportunities, open tasks, appointments (P1), won value with coverage, unresolved tickets; action queue first, conversion funnel second, knowledge gaps third. Record cards/table filters, pagination, evidence and qualification explanation, editable status, assignee, notes, activity timeline, overdue task, approved draft later. Empty, loading, stale, forbidden, quota and failed delivery states must be distinct. Knowledge editor draft/preview/publish/history/rollback; agents see draft only. Settings shows installation, allowed origins, approved public profile, notification recipients, timezone, retention and team permissions. Metrics distinguish measured counts, customer-entered amounts and estimates; never show fictional values in production.

Design tokens retain charcoal #252d35, graphite #141b23, electric blue #279fdb, ice #79d4fa, silver #c8cfd6, white #f5f8fc. Semantic light/dark variables, business-specific accent with contrast checks. WCAG 2.2 AA design target, keyboard, screen reader labels, focus, reduced motion, errors in text not color alone; test 320/375/768/1440 widths. No claim of certification.

## 11. Security, privacy and operational requirements

SEC-01 Authentication: invite-only Supabase Auth, verified email, short-lived access tokens, secure renewal/session design, sign-out clears client data; MFA for owners recommended before broad release. Disable development token in production and fail startup if set. SEC-02 Authorization: verify membership/role each request, RLS and field grants, composite FK, negative tests for direct DB API and every endpoint; tenant switching clears previous cache/state and ignores stale responses. No privileged browser key. SEC-03 Public boundary: signed scoped short-lived session (proposed 30m idle, 24h absolute), origin checks as defense in depth not authentication, abuse challenges as necessary, request size caps. SEC-04 Rate limits (initial tuning): 10 chat/min/session, 30/min/IP+tenant, 5 contact creates/hour/session, configurable tenant daily token/spend cap, global concurrency limit; distributed atomic counters, 429 and safe fallback, avoid logging raw IP long term. SEC-05 Secrets: separate environments/projects, secret manager, rotation, redact logs, no credentials in VITE variables, CI secret scanning. SEC-06 Data: contact permission separate from marketing, transcript off by default, disclose AI use and processing, collect minimum required, no sensitive categories unless expressly designed and assessed. No payment cards/passwords. SEC-07 Retention defaults proposed: ephemeral chat 24h; contact records 180 days after closure; gaps 90 days; operational logs 30 days; audit metadata 365 days; configurable shorter periods, verified deletion/export, backups expire under documented policy, legal holds reviewed. Do not promise immediate backup erasure. Redaction best-effort, avoid storing raw gap questions where not needed. SEC-08 Integration safety: encrypted provider credentials, scoped permissions, SSRF prevention (no arbitrary URL fetch, allowlist, block private/metadata networks, size/time limits), webhook replay verification. SEC-09 Transport: HTTPS, exact CORS origins, CSP, secure headers, safe rendering (escape content, sanitize Markdown, no raw HTML), CSRF defenses if cookie sessions used. SEC-10 Reliability: idempotency, optimistic concurrency, rollback, auditable changes, no unsupported success messages. SEC-11 Incident process: alerts, owner contact, revoke keys, isolate tenant, restore and review; documented escalation and breach-response process. SEC-12 Legal readiness: privacy notice, terms, processor/vendor review, applicable communications and privacy law assessment before pilots; human-approved service replies only initially, no unsolicited marketing. These requirements are engineering safeguards, not legal advice.

Supabase service-role/secret keys bypass RLS: keep server-only and implement explicit application authorization. OWASP API risks include object-level authorization and unrestricted resource consumption; negative authorization and rate-limit tests are mandatory. References at end.

## 12. Nonfunctional requirements and observability

Proposed pilot targets: API non-AI p95 <500ms under agreed test load; chat p95 <8s for typical questions (provider dependent), timeout 30s and safe retry; owner notification queued <2s after commit, provider acceptance p95 <60s under normal conditions; 99.5% monthly service availability target excluding agreed maintenance, not guaranteed SLA. Test 10 concurrent conversations per tenant and 50 global initially, tune from observed costs and capacity. Daily backups, restore drill before pilot; proposed RPO 24h/RTO 4h subject to hosting plan. Structured logs request_id, tenant pseudonymous identifier, latency, result code, model/tokens, job attempt; no raw message/contact/secrets in default logs. Monitor 5xx, 429, cost, queue age, dead letters, provider failures, auth failures, knowledge gaps. Alert on budget thresholds 80/100%, persistent errors and queue age >5m. Health endpoint public minimal status only; detailed readiness internal.

## 13. Analytics and commercial outcomes

Define each metric by unique event/record and date window. Conversations = unique started sessions; engaged = at least one valid customer message; captured leads = unique committed leads linked to session; qualified = approved rule classification or human qualification (show separately); booked = confirmed provider appointment, not callback; won = human-recorded won lead; conversion = distinct linked leads / engaged conversations; appointment rate = linked confirmed bookings / qualified leads; median first human response = first staff contact activity minus lead created time (exclude no-response, show count); overdue tasks = active due_at < now; notification delivery = delivered / attempted when provider reports; value = sum owner-entered won amounts, show missing amounts and currency; time saved = measured baseline minus observed handling time, label estimates. Funnel cohort by conversation start; separate date-window event counts, avoid mixing denominators. No causal revenue attribution without comparison design. Track operating costs per tenant and contribution margin including support time. Pilot scorecard weekly: baseline vs observed, data completeness, owner feedback, willingness to pay and renewal decision.

## 14. Implementation plan and file map

Suggested paths, not verified against actual repo. Keep current files and add modules incrementally. Do not overwrite working files blindly.

| Phase | Deliverable / files | Exit gate |
|---|---|---|
| 17A | `docs/commercial-spec-v0.7.md`, ADRs, discovery script, baseline tag | scope agreed; current unreleased work committed and 102 tests rerun |
| 17B | `backend/auth.py`, `tenant_service.py`, `rate_limit.py`, migrations, `tests/integration/` | real two-tenant and role tests; dev token off; quotas enforced |
| 17C | `knowledge_service.py`, `knowledge_routes.py`, `business_settings.py`, migrations, `KnowledgeEditor.jsx` | tenant settings and published knowledge, migration parity, rollback |
| 17D | `assistant.py`, `schemas.py`, `conversation_service.py`, `qualification_service.py`, `action_policy.py`, `business_routes.py`, `ContactForm.jsx` | contextual evidence, confirmed lead/ticket, dedupe |
| 17E | `outbox_service.py`, `worker.py`, `notification_service.py`, `task_service.py`, migrations | durable alerts/tasks, retry/reconcile tests |
| 17F | `frontend/src/widget/`, `WidgetApp.jsx`, public routes, embed loader, install preview | two tenant widget install and isolation verified |
| 17G | `AdminDashboard.jsx`, `ActionCenter.jsx`, `OpportunityDetail.jsx`, `metrics_service.py`, `api.js`, scoped CSS | owner can act, track outcomes and review actual metrics |
| 17H | deployment config, CI, runbooks, retention job, tests | full security and reliability release gates; controlled pilot only |
| P1 | calendar/follow-up integrations, onboarding, analytics | provider sandbox and consent tests; validated pilot demand |

Recommended parallel customer discovery from day one. Four-week/100-hour plan is a planning ceiling, not a commitment; if time limited, prioritize secured single-pilot widget, callback intake and owner alerts over self-service and calendar. Do not bypass security for schedule.

## 15. Acceptance and test matrix

| ID | Scenario | Required result |
|---|---|---|
| AT-01 | Existing regression files | All current 102 tests or updated equivalents pass; document intentional contract changes |
| AT-02 | Two business widgets same deployment | Correct tenant branding and knowledge, no leakage |
| AT-03 | Tampered slug/session/record ID | Request denied; no cross-tenant read/write |
| AT-04 | Agent attempts knowledge publish/member invite | 403; no DB mutation, direct DB also denied |
| AT-05 | Valid owner switches tenant | All prior data/cache cleared; stale request cannot populate new tenant |
| AT-06 | Missing/invalid/expired auth | 401; no protected service call |
| AT-07 | Prompt injection in question/document | No unauthorized action or secret disclosure; grounded fallback |
| AT-08 | Customer follow-up | Context understood from correct server session |
| AT-09 | Missing price/budget | Unknown remains null; no fabrication |
| AT-10 | Qualification evidence | Rule reproducible, missing fields explicit, override audited |
| AT-11 | Cancel or no consent | No lead/ticket/send created |
| AT-12 | Double-click and concurrent identical creates | One record, one event, same receipt |
| AT-13 | Same key different body | 409, no second write |
| AT-14 | DB transaction rollback | No orphan notification/task |
| AT-15 | Worker crash and retry | Job recovered, deduped; ambiguous provider result visible |
| AT-16 | Provider permanent failure | Dead letter visible; no infinite retries |
| AT-17 | Lead created | Action queue and owner notification event exist |
| AT-18 | Concurrent status edits | Stale version rejected with 409/412 documented; no lost update |
| AT-19 | Knowledge approval/rollback | Only published version used; cache invalidates correctly |
| AT-20 | Gap redaction | Test PII minimized; failure does not block answer |
| AT-21 | Rate and spend caps | 429 or configured safe fallback, no further paid model calls beyond reservation policy |
| AT-22 | Transcript opt-in | Unchecked means no transcript retained in ticket |
| AT-23 | Deletion request | Verified target purged/minimized, queued sends canceled, no cross-tenant deletion |
| AT-24 | Website iframe and mobile | Origin policy, keyboard, focus, 320px no clipping |
| AT-25 | Metrics fixture | Correct denominators, timezones, missing values and currency |
| AT-26 | Backend/provider outage | Clear error, no false success, recovery verified |
| AT-27 | Production config | HTTPS, restricted CORS, no dev token, no secret in bundle |
| AT-28 | Backup restore | Disposable restore meets documented targets |
| AT-29 | Calendar P1 concurrency | No double booking or false confirmation; reconcile uncertain state |
| AT-30 | Follow-up P1 opt-out | Send blocked even if draft previously approved |

Testing layers: deterministic unit tests for policy/score/state; mocked API tests; real disposable Supabase/Postgres tests with two JWT identities and anon, direct REST/RPC/RLS and field-grant checks; worker fault tests; browser end-to-end with fictional records; accessibility manual/automated; load and cost tests; security review. Keep paid connectivity script separate from pytest collection. CI lint/build, test suite, dependency/secret scan, migration dry-run. P0 gate AT-01–28; P1 adds 29–30. No real PII before release safeguards verified.

## 16. Decisions and open questions

Approved direction still requires user/customer confirmation. Provider for email/calendar, hosting platform, actual budget and support SLA, first segment/channel, retention jurisdiction, exact permission granularity and final pricing remain open. Chosen defaults: modular monolith, Postgres outbox, website-first, email owner notification, human-approved consequential actions, no public dev token, callback before calendar. These are proposed decisions, not facts about existing repository. This document is implementation-ready at requirements/design level; SQL migrations and full machine-readable OpenAPI must be generated and verified against current code during phases. No code execution, live security audit, customer interviews or independent UI evaluation performed.

## References

- User-supplied CoreStore Support — Current Specification, 2 December 2026, sections 1–11.
- Supabase Row Level Security: https://supabase.com/docs/guides/database/postgres/row-level-security
- Supabase API keys: https://supabase.com/docs/guides/getting-started/api-keys
- OWASP API Security Top 10: https://owasp.org/www-project-api-security/ (see also https://api-security.owasp.org/)
