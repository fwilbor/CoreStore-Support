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
    try {

      error.code = (await response.json())?.error?.code;

    } catch {

      // Not JSON: the status is enough.

    }

    throw error;

  }

  return response.json();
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
  businessId
) {

  return request(`/api/admin/leads/${id}`, {

    method: "PATCH",

    headers: adminHeaders(token, businessId),

    body: JSON.stringify({ status }),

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
  businessId
) {

  return request(`/api/admin/tickets/${id}`, {

    method: "PATCH",

    headers: adminHeaders(token, businessId),

    body: JSON.stringify({ status }),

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


// Mark a knowledge gap as resolved or dismissed

export function updateKnowledgeGapStatus(
  id,
  status,
  token,
  businessId
) {

  return request(`/api/admin/knowledge-gaps/${id}`, {

    method: "PATCH",

    headers: adminHeaders(token, businessId),

    body: JSON.stringify({ status }),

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
  businessId
) {

  return request(`/api/admin/knowledge/${id}`, {

    method: "PATCH",

    headers: adminHeaders(token, businessId),

    body: JSON.stringify(changes),

    signal: AbortSignal.timeout(15000),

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

export function updateTaskStatus(id, status, token, businessId) {

  return request(`/api/admin/tasks/${id}`, {

    method: "PATCH",

    headers: adminHeaders(token, businessId),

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
