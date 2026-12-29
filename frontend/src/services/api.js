// ==========================================
// CORESTORE SUPPORT v0.6
// Centralized API Service Layer
// ==========================================


// 1. BACKEND CONFIGURATION

const API_URL = (
  import.meta.env.VITE_API_URL ||
  "http://127.0.0.1:8000"
).replace(/\/$/, "");


// Which business the customer workspace is for.
// Add ?business=<slug> to the page address to serve
// a business other than the deployment's default.
// A business ID also works in place of the slug.

const requestedBusiness = new URLSearchParams(
  window.location.search
).get("business");

const BUSINESS_LOCATOR =
  requestedBusiness && /^[a-z0-9-]{3,60}$/i.test(requestedBusiness)
    ? requestedBusiness.toLowerCase()
    : "default";

const PUBLIC_API = `/api/v1/public/${BUSINESS_LOCATOR}`;


// 2. REUSABLE HTTP REQUEST FUNCTION

async function request(endpoint, options = {}) {

  return (await send(endpoint, options)).json();

}


// The whole response, for callers that need a
// response header as well as the body.

async function send(endpoint, options = {}) {

  const response = await fetch(
    `${API_URL}${endpoint}`,
    {
      ...options,
      headers: {
        "Content-Type": "application/json",
        ...options.headers,
      },
    }
  );

  if (!response.ok) {

    const error = new Error(
      `API request failed: ${response.status}`
    );

    error.status = response.status;

    // /api/v1 errors carry a code, for example
    // PROPOSAL_INVALID or RATE_LIMITED.
    // Dashboard errors carry a sentence in "detail".
    try {

      const body = await response.json();

      error.code = body?.error?.code;

      // Which fields were not accepted, for
      // VALIDATION_ERROR: [{field, message}].
      if (Array.isArray(body?.error?.details)) {
        error.details = body.error.details;
      }

      if (typeof body?.detail === "string") {
        error.detail = body.detail;
      }

    } catch {

      // Not JSON: the status is enough.

    }

    throw error;

  }

  return response;
}


// ==========================================
// 3. EXISTING AI CUSTOMER WORKFLOWS
// ==========================================


// Check backend health

export function getHealth(signal) {

  return request("/health", { signal });

}


// ==========================================
// 3b. VISITOR SESSION (v0.7)
// ==========================================
//
// The customer workspace opens a session with the
// business. The server keeps the conversation and
// uses its own copy for context, so no chat history
// is sent from the browser.
//
// The session token is held in memory only. A
// session ends after 30 minutes without a message;
// the next request then opens a new one.

let sessionToken = null;


// The website widget (v0.7 step 4) reports which
// website it is embedded in, so the server can
// check it against the business's allowed websites.
// null = not embedded.

let embedOrigin = null;

export function setEmbedOrigin(origin) {

  embedOrigin = origin;

}

function embedHeaders() {

  return embedOrigin
    ? { "X-CoreStore-Embed-Origin": embedOrigin }
    : {};

}


// What the widget shows before it is opened: the
// business's name, colour and greeting. Opens no
// session.

export function getWidgetConfig(signal) {

  return request(`${PUBLIC_API}/widget`, {

    method: "GET",

    headers: embedHeaders(),

    signal: signal ?? AbortSignal.timeout(15000),

  });

}


// Open a session. Returns the business profile
// and the AI notice shown to customers.

export async function startSession(signal) {

  const session = await request(`${PUBLIC_API}/sessions`, {

    method: "POST",

    headers: embedHeaders(),

    signal: signal ?? AbortSignal.timeout(15000),

  });

  sessionToken = session.session_token;

  return session;

}


// Start over: the next messages go to a new
// session, so the assistant no longer remembers the
// earlier conversation and it is not attached to a
// support request. The old session ends on its own
// after 30 minutes without a message.

export async function resetSession(signal) {

  sessionToken = null;

  return startSession(signal);

}


// Send a request with the session token. If the
// session has ended, open a new one and try once
// more.

async function sessionRequest(endpoint, options) {

  if (!sessionToken) {
    await startSession();
  }

  const send = () =>
    request(`${PUBLIC_API}${endpoint}`, {
      ...options,
      headers: {
        ...options.headers,
        Authorization: `Bearer ${sessionToken}`,
      },
    });

  try {

    return await send();

  } catch (error) {

    if (!error.message?.includes("401")) {
      throw error;
    }

    await startSession();

    return send();

  }

}


// Submit a customer question to AI. Follow-up
// questions keep their context on the server.

export function sendMessage(question) {

  return sessionRequest("/chat", {

    method: "POST",

    body: JSON.stringify({
      // The same ID is reused if this message is
      // sent again, so it is answered only once.
      message_id: crypto.randomUUID(),
      question,
    }),

    signal: AbortSignal.timeout(90000),

  });

}


// ==========================================
// 4. EXISTING CUSTOMER CONTACT WORKFLOWS
// ==========================================


// A lead or ticket is sent with a request key
// (Idempotency-Key). If the same request is sent
// twice, for example after a double click or a lost
// connection, the server creates one record and
// returns the same receipt.


// Create a customer lead. payload.proposal_id, when
// present, attaches what the assistant understood.

export function createLead(payload, requestKey) {

  return sessionRequest("/leads", {

    method: "POST",

    headers: { "Idempotency-Key": requestKey },

    body: JSON.stringify(payload),

    signal: AbortSignal.timeout(15000),

  });

}


// A business owner signs up (v0.7). Creates the
// business and emails the owner a link to choose a
// password. The answer is the same whether or not
// the address already has an account.

export function signUp(payload) {

  return request("/api/v1/public/signups", {

    method: "POST",

    body: JSON.stringify(payload),

    signal: AbortSignal.timeout(20000),

  });

}


// Ask the business to delete what it holds about
// this email address. The answer is the same
// whether or not anything is held.

export function requestDeletion(email) {

  return request(`${PUBLIC_API}/privacy-requests`, {

    method: "POST",

    headers: embedHeaders(),

    body: JSON.stringify({ email }),

    signal: AbortSignal.timeout(15000),

  });

}


// Create a support ticket. With attach_transcript,
// the server attaches its own copy of the chat.

export function createTicket(payload, requestKey) {

  return sessionRequest("/tickets", {

    method: "POST",

    headers: { "Idempotency-Key": requestKey },

    body: JSON.stringify(payload),

    signal: AbortSignal.timeout(15000),

  });

}


// ==========================================
// 5. NEW ADMINISTRATOR WORKFLOWS
// ==========================================


// Headers for administrator requests. businessId
// chooses the business for users who belong to
// several (sent as X-CoreStore-Business).

function adminHeaders(token, businessId) {

  return {
    Authorization: `Bearer ${token}`,
    ...(businessId
      ? { "X-CoreStore-Business": businessId }
      : {}),
  };

}


// Retrieve all loaded business leads

export function getLeads(token, businessId) {

  return request("/api/admin/leads", {

    method: "GET",

    headers: adminHeaders(token, businessId),

    signal: AbortSignal.timeout(15000),

  });

}


// Retrieve business support tickets

export function getTickets(token, businessId) {

  return request("/api/admin/tickets", {

    method: "GET",

    headers: adminHeaders(token, businessId),

    signal: AbortSignal.timeout(15000),

  });

}


// Update an existing lead's status

export function updateLeadStatus(
  id,
  status,
  token,
  businessId,
  version
) {

  return updateLead(id, { status }, token, businessId, version);

}


// "version" is the record's version when it was
// shown. If someone else has changed the record
// since, the server answers 409 and changes nothing.

function versionHeader(version) {

  return Number.isInteger(version)
    ? { "If-Match": String(version) }
    : {};

}


// Change a lead's status, outcome or assignee
// (v0.7 step 5). changes may hold: status,
// outcome_reason, won_value_minor, assignee_id.

export function updateLead(
  id,
  changes,
  token,
  businessId,
  version
) {

  return request(`/api/admin/leads/${id}`, {

    method: "PATCH",

    headers: {
      ...adminHeaders(token, businessId),
      ...versionHeader(version),
    },

    body: JSON.stringify(changes),

    signal: AbortSignal.timeout(15000),

  });

}


// Set or remove a staff member's own priority for
// a lead. priority null removes it. The calculated
// priority is kept either way.

export function overrideLeadPriority(
  id,
  priority,
  reason,
  token,
  businessId
) {

  return request(`/api/admin/leads/${id}/qualification`, {

    method: "PATCH",

    headers: adminHeaders(token, businessId),

    body: JSON.stringify(
      priority ? { priority, reason } : { priority: null }
    ),

    signal: AbortSignal.timeout(15000),

  });

}


// Update an existing support ticket's status

export function updateTicketStatus(
  id,
  status,
  token,
  businessId,
  version
) {

  return updateTicket(id, { status }, token, businessId, version);

}


// Change a ticket's status or assignee

export function updateTicket(
  id,
  changes,
  token,
  businessId,
  version
) {

  return request(`/api/admin/tickets/${id}`, {

    method: "PATCH",

    headers: {
      ...adminHeaders(token, businessId),
      ...versionHeader(version),
    },

    body: JSON.stringify(changes),

    signal: AbortSignal.timeout(15000),

  });

}


// Signed-in administrator and their business (IMP-012)

export function getAdminProfile(token, businessId) {

  return request("/api/admin/me", {

    method: "GET",

    headers: adminHeaders(token, businessId),

    signal: AbortSignal.timeout(15000),

  });

}


// ==========================================
// 6. KNOWLEDGE GAPS (IMP-017)
// ==========================================


// Retrieve questions the assistant could not answer

export function getKnowledgeGaps(token, businessId) {

  return request("/api/admin/knowledge-gaps", {

    method: "GET",

    headers: adminHeaders(token, businessId),

    signal: AbortSignal.timeout(15000),

  });

}


// Change a knowledge gap. changes holds status and,
// to mark it answered, linked_document_id: the
// published document that answers the question.

export function updateKnowledgeGap(
  id,
  changes,
  token,
  businessId
) {

  return request(`/api/admin/knowledge-gaps/${id}`, {

    method: "PATCH",

    headers: adminHeaders(token, businessId),

    body: JSON.stringify(changes),

    signal: AbortSignal.timeout(15000),

  });

}


// Businesses the signed-in user can manage.
// Needs no business choice, so it is called first.

export function getAdminBusinesses(token) {

  return request("/api/admin/businesses", {

    method: "GET",

    headers: adminHeaders(token),

    signal: AbortSignal.timeout(15000),

  });

}


// ==========================================
// 7. KNOWLEDGE BASE AND BUSINESS PROFILE (v0.7)
// ==========================================


// Every knowledge document, including drafts

export function getKnowledgeDocuments(token, businessId) {

  return request("/api/admin/knowledge", {

    method: "GET",

    headers: adminHeaders(token, businessId),

    signal: AbortSignal.timeout(15000),

  });

}


export function createKnowledgeDocument(
  payload,
  token,
  businessId
) {

  return request("/api/admin/knowledge", {

    method: "POST",

    headers: adminHeaders(token, businessId),

    body: JSON.stringify(payload),

    signal: AbortSignal.timeout(15000),

  });

}


export function updateKnowledgeDocument(
  id,
  changes,
  token,
  businessId,
  version
) {

  return request(`/api/admin/knowledge/${id}`, {

    method: "PATCH",

    headers: {
      ...adminHeaders(token, businessId),
      ...versionHeader(version),
    },

    body: JSON.stringify(changes),

    signal: AbortSignal.timeout(15000),

  });

}


// ------------------------------------------
// Knowledge workflow (v0.7 step 6)
// ------------------------------------------
// Any member writes a draft. Owners and
// administrators publish it. Until then customers
// keep getting the published wording.

export function getKnowledgeDrafts(token, businessId, signal) {

  return request("/api/admin/knowledge/drafts", {

    method: "GET",

    headers: adminHeaders(token, businessId),

    signal: signal ?? AbortSignal.timeout(15000),

  });

}


// payload: title, category, keywords, content and,
// optionally, document_id (the document the draft
// changes) and gap_id (the question it answers).

export function createKnowledgeDraft(payload, token, businessId) {

  return request("/api/admin/knowledge/drafts", {

    method: "POST",

    headers: adminHeaders(token, businessId),

    body: JSON.stringify(payload),

    signal: AbortSignal.timeout(15000),

  });

}


export function updateKnowledgeDraft(
  id,
  changes,
  token,
  businessId,
  version
) {

  return request(`/api/admin/knowledge/drafts/${id}`, {

    method: "PATCH",

    headers: {
      ...adminHeaders(token, businessId),
      ...versionHeader(version),
    },

    body: JSON.stringify(changes),

    signal: AbortSignal.timeout(15000),

  });

}


export async function deleteKnowledgeDraft(id, token, businessId) {

  // The answer has no body.
  await send(`/api/admin/knowledge/drafts/${id}`, {

    method: "DELETE",

    headers: adminHeaders(token, businessId),

    signal: AbortSignal.timeout(15000),

  });

}


// draftVersion and documentVersion are the versions
// the approver was looking at. If either has moved
// on, the server answers 409 and publishes nothing.

export function publishKnowledgeDraft(
  id,
  draftVersion,
  documentVersion,
  token,
  businessId
) {

  return request(`/api/admin/knowledge/drafts/${id}/publish`, {

    method: "POST",

    headers: {
      ...adminHeaders(token, businessId),
      ...versionHeader(draftVersion),
    },

    body: JSON.stringify(
      Number.isInteger(documentVersion)
        ? { document_version: documentVersion }
        : {}
    ),

    signal: AbortSignal.timeout(15000),

  });

}


// A document's earlier versions, newest first

export function getKnowledgeVersions(id, token, businessId) {

  return request(`/api/admin/knowledge/${id}/versions`, {

    method: "GET",

    headers: adminHeaders(token, businessId),

    signal: AbortSignal.timeout(15000),

  });

}


// Publish the wording of an earlier version again

export function rollbackKnowledgeDocument(
  id,
  version,
  currentVersion,
  token,
  businessId
) {

  return request(`/api/admin/knowledge/${id}/rollback`, {

    method: "POST",

    headers: {
      ...adminHeaders(token, businessId),
      ...versionHeader(currentVersion),
    },

    body: JSON.stringify({ version }),

    signal: AbortSignal.timeout(15000),

  });

}


// Ask the assistant a test question as if a draft
// were published. Nothing is saved. payload:
// question, title, category, keywords, content and,
// optionally, document_id.

export function previewKnowledge(payload, token, businessId) {

  return request("/api/admin/knowledge/preview", {

    method: "POST",

    headers: adminHeaders(token, businessId),

    body: JSON.stringify(payload),

    // The AI model can take a while.
    signal: AbortSignal.timeout(45000),

  });

}


// The full business profile the assistant uses

export function getBusinessSettings(token, businessId) {

  return request("/api/admin/business", {

    method: "GET",

    headers: adminHeaders(token, businessId),

    signal: AbortSignal.timeout(15000),

  });

}


export function updateBusinessSettings(
  changes,
  token,
  businessId
) {

  return request("/api/admin/business", {

    method: "PATCH",

    headers: adminHeaders(token, businessId),

    body: JSON.stringify(changes),

    signal: AbortSignal.timeout(15000),

  });

}


// ==========================================
// 8. PRIVACY (IMP-014)
// ==========================================


// How long customer records are kept

export function getPrivacySettings(token, businessId) {

  return request("/api/admin/privacy", {

    method: "GET",

    headers: adminHeaders(token, businessId),

    signal: AbortSignal.timeout(15000),

  });

}


export function updatePrivacySettings(
  retentionDays,
  token,
  businessId
) {

  return request("/api/admin/privacy", {

    method: "PATCH",

    headers: adminHeaders(token, businessId),

    body: JSON.stringify({ retention_days: retentionDays }),

    signal: AbortSignal.timeout(15000),

  });

}


// Permanently delete one customer's records

export function eraseCustomer(email, token, businessId) {

  return request("/api/admin/customers/erase", {

    method: "POST",

    headers: adminHeaders(token, businessId),

    body: JSON.stringify({ email, confirm: true }),

    signal: AbortSignal.timeout(15000),

  });

}


// ==========================================
// FOLLOW-UPS AND OWNER ALERTS (v0.7 step 3)
// ==========================================

// Mark a follow-up done, or reopen it

export function updateTaskStatus(
  id,
  status,
  token,
  businessId,
  version
) {

  return request(`/api/admin/tasks/${id}`, {

    method: "PATCH",

    headers: {
      ...adminHeaders(token, businessId),
      ...versionHeader(version),
    },

    body: JSON.stringify({ status }),

    signal: AbortSignal.timeout(15000),

  });

}


// What happened to each owner alert

export function getNotifications(token, businessId) {

  return request("/api/admin/notifications", {

    method: "GET",

    headers: adminHeaders(token, businessId),

    signal: AbortSignal.timeout(15000),

  });

}


// Send a failed, bounced or unknown alert again

export function retryNotification(id, token, businessId) {

  return request(`/api/admin/notifications/${id}/retry`, {

    method: "POST",

    headers: adminHeaders(token, businessId),

    signal: AbortSignal.timeout(15000),

  });

}


// Who receives alerts, and whether sending is set up

export function getAlertSettings(token, businessId) {

  return request("/api/admin/alert-settings", {

    method: "GET",

    headers: adminHeaders(token, businessId),

    signal: AbortSignal.timeout(15000),

  });

}


export function updateAlertSettings(recipients, token, businessId) {

  return request("/api/admin/alert-settings", {

    method: "PATCH",

    headers: adminHeaders(token, businessId),

    body: JSON.stringify({ recipients }),

    signal: AbortSignal.timeout(15000),

  });

}


// ==========================================
// WEBSITE WIDGET AND SETTINGS (v0.7 step 4)
// ==========================================

// Public slug, allowed websites, widget colour and
// greeting, timezone, working hours, service areas

// Where the widget has been seen working on the
// business's listed websites (migration 015).

export function getWidgetSightings(token, businessId) {

  return request("/api/admin/widget-sightings", {

    method: "GET",

    headers: adminHeaders(token, businessId),

    signal: AbortSignal.timeout(15000),

  });

}


export function getInstallSettings(token, businessId) {

  return request("/api/admin/settings", {

    method: "GET",

    headers: adminHeaders(token, businessId),

    signal: AbortSignal.timeout(15000),

  });

}


export function updateInstallSettings(changes, token, businessId) {

  return request("/api/admin/settings", {

    method: "PATCH",

    headers: adminHeaders(token, businessId),

    body: JSON.stringify(changes),

    signal: AbortSignal.timeout(15000),

  });

}


// ==========================================
// OWNER COMMAND CENTER (v0.7 step 5)
// ==========================================

// One page of leads or tickets, newest first.
// Returns { rows, nextCursor }. nextCursor is null
// on the last page.

async function getPage(path, token, businessId, options = {}) {

  const params = new URLSearchParams({
    limit: String(options.limit ?? 50),
  });

  if (options.cursor) params.set("cursor", options.cursor);

  if (options.status) params.set("status", options.status);

  const response = await send(`${path}?${params}`, {

    method: "GET",

    headers: adminHeaders(token, businessId),

    signal: options.signal ?? AbortSignal.timeout(15000),

  });

  return {
    rows: await response.json(),
    nextCursor: response.headers.get("X-Next-Cursor"),
  };

}


export function getLeadsPage(token, businessId, options) {

  return getPage("/api/admin/leads", token, businessId, options);

}


export function getTicketsPage(token, businessId, options) {

  return getPage("/api/admin/tickets", token, businessId, options);

}


// One lead with its history

export function getLeadDetail(id, token, businessId, signal) {

  return request(`/api/admin/leads/${id}`, {

    method: "GET",

    headers: adminHeaders(token, businessId),

    signal: signal ?? AbortSignal.timeout(15000),

  });

}


// Add a note or a contact attempt to a lead.
// type: "note" or "contact_attempt"

export function addLeadActivity(id, type, note, token, businessId) {

  return request(`/api/admin/leads/${id}/activities`, {

    method: "POST",

    headers: adminHeaders(token, businessId),

    body: JSON.stringify({ type, note }),

    signal: AbortSignal.timeout(15000),

  });

}


// Open follow-ups, each with the lead or ticket it
// is about

export function getOpenTasks(token, businessId, signal) {

  return request("/api/admin/tasks?open_only=true", {

    method: "GET",

    headers: adminHeaders(token, businessId),

    signal: signal ?? AbortSignal.timeout(15000),

  });

}


// The people a lead or ticket can be assigned to

export function getMembers(token, businessId, signal) {

  return request("/api/admin/members", {

    method: "GET",

    headers: adminHeaders(token, businessId),

    signal: signal ?? AbortSignal.timeout(15000),

  });

}


// Counts for a range of days (YYYY-MM-DD, in the
// business's timezone, both included). Without
// dates: the last 30 days.

export function getMetrics(token, businessId, range = {}, signal) {

  const params = new URLSearchParams();

  if (range.from) params.set("from", range.from);

  if (range.to) params.set("to", range.to);

  const query = params.size ? `?${params}` : "";

  return request(`/api/admin/metrics${query}`, {

    method: "GET",

    headers: adminHeaders(token, businessId),

    signal: signal ?? AbortSignal.timeout(15000),

  });

}


// ==========================================
// TEAM, PRIVACY REQUESTS AND ACTIVITY (v0.7 step 7)
// ==========================================

function adminCall(method, token, businessId, body, signal) {

  return {

    method,

    headers: adminHeaders(token, businessId),

    ...(body === undefined ? {} : { body: JSON.stringify(body) }),

    signal: signal ?? AbortSignal.timeout(15000),

  };

}


// Invitations still waiting to be accepted (owners)

export function getInvitations(token, businessId, signal) {

  return request(
    "/api/admin/invitations",
    adminCall("GET", token, businessId, undefined, signal)
  );

}


// Returns { invitation, delivery, emailed }.
// delivery: "sent", "existing_account" or "failed".

export function inviteMember(email, role, token, businessId) {

  return request(
    "/api/admin/members/invite",
    adminCall("POST", token, businessId, { email, role })
  );

}


export function resendInvitation(id, token, businessId) {

  return request(
    `/api/admin/invitations/${id}/resend`,
    adminCall("POST", token, businessId)
  );

}


export async function revokeInvitation(id, token, businessId) {

  // The answer has no body.
  await send(
    `/api/admin/invitations/${id}`,
    adminCall("DELETE", token, businessId)
  );

}


export function updateMemberRole(userId, role, token, businessId) {

  return request(
    `/api/admin/members/${userId}`,
    adminCall("PATCH", token, businessId, { role })
  );

}


export async function removeMember(userId, token, businessId) {

  await send(
    `/api/admin/members/${userId}`,
    adminCall("DELETE", token, businessId)
  );

}


// Customers' requests to have their information
// deleted (owners and administrators)

export function getPrivacyRequests(token, businessId, signal) {

  return request(
    "/api/admin/privacy-requests",
    adminCall("GET", token, businessId, undefined, signal)
  );

}


// Deletes the customer's records and closes the
// request. Returns how many records were deleted.

export function completePrivacyRequest(id, token, businessId) {

  return request(
    `/api/admin/privacy-requests/${id}/complete`,
    adminCall("POST", token, businessId)
  );

}


export function declinePrivacyRequest(id, token, businessId) {

  return request(
    `/api/admin/privacy-requests/${id}/decline`,
    adminCall("POST", token, businessId)
  );

}


// The record of sensitive actions, newest first.
// before: the created_at of the last entry already
// shown, to read older ones.

export function getAuditLog(token, businessId, before, signal) {

  const query = before
    ? `?before=${encodeURIComponent(before)}`
    : "";

  return request(
    `/api/admin/audit-log${query}`,
    adminCall("GET", token, businessId, undefined, signal)
  );

}
