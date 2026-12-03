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
// Add ?business=<business id> to the page address
// to serve a business other than the deployment's
// default (sent as X-CoreStore-Business).

const UUID_PATTERN =
  /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

const requestedBusiness = new URLSearchParams(
  window.location.search
).get("business");

const PUBLIC_HEADERS =
  requestedBusiness && UUID_PATTERN.test(requestedBusiness)
    ? { "X-CoreStore-Business": requestedBusiness }
    : {};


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

    throw new Error(
      `API request failed: ${response.status}`
    );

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


// Retrieve business information

export function getBusiness(signal) {

  return request("/api/business", {
    headers: PUBLIC_HEADERS,
    signal,
  });

}


// Submit a customer question to AI, with earlier
// turns so follow-up questions keep their context

export function sendMessage(question, history = []) {

  return request("/api/chat", {

    method: "POST",

    headers: PUBLIC_HEADERS,

    body: JSON.stringify({ question, history }),

    signal: AbortSignal.timeout(90000),

  });

}


// ==========================================
// 4. EXISTING CUSTOMER CONTACT WORKFLOWS
// ==========================================


// Create a customer lead

export function createLead(payload) {

  return request("/api/leads", {

    method: "POST",

    headers: PUBLIC_HEADERS,

    body: JSON.stringify(payload),

    signal: AbortSignal.timeout(15000),

  });

}


// Create a support ticket

export function createTicket(payload) {

  return request("/api/tickets", {

    method: "POST",

    headers: PUBLIC_HEADERS,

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
