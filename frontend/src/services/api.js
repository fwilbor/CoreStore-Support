
const API_URL = (
  import.meta.env.VITE_API_URL ||
  "http://127.0.0.1:8000"
).replace(/\/$/, "");


// ==========================================
// 1. REUSABLE HTTP REQUEST FUNCTION
// ==========================================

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
// 2. BACKEND HEALTH CHECK
// ==========================================

export function getHealth(signal) {

  return request("/health", { signal });
}


// ==========================================
// 3. BUSINESS PROFILE
// ==========================================

export function getBusiness(signal) {

  return request("/api/business", { signal });
}


// ==========================================
// 4. CUSTOMER CHAT
// ==========================================

export function sendMessage(question) {

  return request("/api/chat", {

    method: "POST",

    body: JSON.stringify({
      question: question,
    }),

    signal: AbortSignal.timeout(90000),

  });
}
