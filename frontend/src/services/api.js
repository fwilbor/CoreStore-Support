// ==========================================
// CORESTORE SUPPORT v0.6
// Centralized API Service Layer
// ==========================================


// 1. BACKEND CONFIGURATION

const API_URL = (
  import.meta.env.VITE_API_URL ||
  "http://127.0.0.1:8000"
).replace(/\/$/, "");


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

  return request("/api/business", { signal });

}


// Submit a customer question to AI, with earlier
// turns so follow-up questions keep their context

export function sendMessage(question, history = []) {

  return request("/api/chat", {

    method: "POST",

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

    body: JSON.stringify(payload),

    signal: AbortSignal.timeout(15000),

  });

}


// Create a support ticket

export function createTicket(payload) {

  return request("/api/tickets", {

    method: "POST",

    body: JSON.stringify(payload),

    signal: AbortSignal.timeout(15000),

  });

}


// ==========================================
// 5. NEW ADMINISTRATOR WORKFLOWS
// ==========================================


// Retrieve all loaded business leads

export function getLeads(token) {

  return request("/api/admin/leads", {

    method: "GET",

    headers: {
      Authorization: `Bearer ${token}`,
    },

    signal: AbortSignal.timeout(15000),

  });

}


// Retrieve business support tickets

export function getTickets(token) {

  return request("/api/admin/tickets", {

    method: "GET",

    headers: {
      Authorization: `Bearer ${token}`,
    },

    signal: AbortSignal.timeout(15000),

  });

}


// Update an existing lead's status

export function updateLeadStatus(
  id,
  status,
  token
) {

  return request(`/api/admin/leads/${id}`, {

    method: "PATCH",

    headers: {
      Authorization: `Bearer ${token}`,
    },

    body: JSON.stringify({ status }),

    signal: AbortSignal.timeout(15000),

  });

}


// Update an existing support ticket's status

export function updateTicketStatus(
  id,
  status,
  token
) {

  return request(`/api/admin/tickets/${id}`, {

    method: "PATCH",

    headers: {
      Authorization: `Bearer ${token}`,
    },

    body: JSON.stringify({ status }),

    signal: AbortSignal.timeout(15000),

  });

}


// Signed-in administrator and their business (IMP-012)

export function getAdminProfile(token) {

  return request("/api/admin/me", {

    method: "GET",

    headers: {
      Authorization: `Bearer ${token}`,
    },

    signal: AbortSignal.timeout(15000),

  });

}


// ==========================================
// 6. KNOWLEDGE GAPS (IMP-017)
// ==========================================


// Retrieve questions the assistant could not answer

export function getKnowledgeGaps(token) {

  return request("/api/admin/knowledge-gaps", {

    method: "GET",

    headers: {
      Authorization: `Bearer ${token}`,
    },

    signal: AbortSignal.timeout(15000),

  });

}


// Mark a knowledge gap as resolved or dismissed

export function updateKnowledgeGapStatus(
  id,
  status,
  token
) {

  return request(`/api/admin/knowledge-gaps/${id}`, {

    method: "PATCH",

    headers: {
      Authorization: `Bearer ${token}`,
    },

    body: JSON.stringify({ status }),

    signal: AbortSignal.timeout(15000),

  });

}
