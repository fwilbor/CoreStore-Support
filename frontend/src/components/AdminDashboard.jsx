
import { useEffect, useRef, useState } from "react";

import {
  LayoutDashboard,
  Users,
  Ticket,
  Target,
  ShieldCheck,
  RefreshCw,
  LogOut,
  LoaderCircle,
  AlertCircle,
  ArrowLeft,
  MessageCircleQuestion,
} from "lucide-react";

import BrandLogo from "./BrandLogo";

import {
  getAdminProfile,
  getLeads,
  getTickets,
  getKnowledgeGaps,
  updateLeadStatus,
  updateTicketStatus,
  updateKnowledgeGapStatus,
} from "../services/api";

import {
  authConfigured,
  getAccessToken,
  supabase,
} from "../services/supabase";


// ==========================================
// 1. DASHBOARD CONFIGURATION
// ==========================================

const LEAD_STATUSES = [
  { value: "new", label: "New" },
  { value: "contacted", label: "Contacted" },
  { value: "qualified", label: "Qualified" },
  { value: "closed", label: "Closed" },
];

const TICKET_STATUSES = [
  { value: "open", label: "Open" },
  { value: "in_progress", label: "In progress" },
  { value: "resolved", label: "Resolved" },
];

// IMP-017
const GAP_STATUSES = [
  { value: "open", label: "Open" },
  { value: "resolved", label: "Added to knowledge base" },
  { value: "dismissed", label: "Dismissed" },
];

const ROLE_LABELS = {
  owner: "Owner",
  admin: "Administrator",
  agent: "Agent",
};

const NAV_ITEMS = [
  {
    value: "overview",
    label: "Overview",
    Icon: LayoutDashboard,
  },
  {
    value: "leads",
    label: "Customer Leads",
    Icon: Users,
  },
  {
    value: "tickets",
    label: "Support Tickets",
    Icon: Ticket,
  },
  {
    value: "gaps",
    label: "Knowledge Gaps",
    Icon: MessageCircleQuestion,
  },
];


// ==========================================
// 2. REUSABLE HELPER FUNCTIONS
// ==========================================

function formatDate(value) {

  const date = new Date(value);

  if (!value || Number.isNaN(date.getTime())) {
    return "Date unavailable";
  }

  return date.toLocaleString();

}


function formatStatus(status, options) {

  return options.find(
    (option) => option.value === status
  )?.label || status;

}


// Group open gaps by question so repeated
// questions rise to the top (IMP-017).

function normalizeQuestion(question) {

  return question
    .toLowerCase()
    .replace(/[^\p{L}\p{N}\s]/gu, "")
    .replace(/\s+/g, " ")
    .trim();

}

function summarizeGaps(gaps, limit = 5) {

  const groups = new Map();

  for (const gap of gaps) {

    if (gap.status !== "open") continue;

    const key = normalizeQuestion(gap.question);

    const group = groups.get(key);

    if (group) {
      group.count += 1;
    } else {
      groups.set(key, { question: gap.question, count: 1 });
    }

  }

  return [...groups.values()]
    .sort((a, b) => b.count - a.count)
    .slice(0, limit);

}


// ==========================================
// 3. REUSABLE METRIC CARD
// ==========================================

function MetricCard({ label, value, Icon }) {

  return (

    <article className="admin-metric-card">

      <div className="admin-metric-heading">

        <span>{label}</span>

        <Icon size={22} />

      </div>

      <strong>{value}</strong>

    </article>

  );

}


// ==========================================
// 4. MAIN DASHBOARD COMPONENT
// ==========================================

export default function AdminDashboard() {

  // Administrator sign-in (IMP-012)

  const [email, setEmail] = useState("");

  const [password, setPassword] = useState("");

  // "account" (Supabase Auth) or "token" (the
  // optional CORESTORE_ADMIN_TOKEN for development)
  const [signInMethod, setSignInMethod] = useState(
    authConfigured ? "account" : "token"
  );

  const [devToken, setDevToken] = useState("");

  const [profile, setProfile] = useState(null);

  const [authorized, setAuthorized] =
    useState(false);


  // Business records

  const [leads, setLeads] = useState([]);

  const [tickets, setTickets] = useState([]);

  const [gaps, setGaps] = useState([]);

  const [gapsUnavailable, setGapsUnavailable] =
    useState(false);


  // Dashboard interface state

  const [activeTab, setActiveTab] =
    useState("overview");

  const [busy, setBusy] = useState(false);

  const [error, setError] = useState("");

  const [success, setSuccess] = useState("");


  // Prevent overlapping requests

  const requestRef = useRef(false);


  // Restore the existing CoreStore theme

  useEffect(() => {

    try {

      const savedTheme =
        localStorage.getItem("corestore-theme");

      document.documentElement.dataset.theme =
        savedTheme === "light" ? "light" : "dark";

    } catch {

      document.documentElement.dataset.theme =
        "dark";

    }

  }, []);


// ==========================================
// 5. CLEAR ADMINISTRATOR SESSION
// ==========================================

  function clearSession() {

    setPassword("");

    setDevToken("");

    setProfile(null);

    setAuthorized(false);

    // End the Supabase session (in memory only)
    supabase?.auth.signOut({ scope: "local" })
      .catch(() => {});

    setLeads([]);

    setTickets([]);

    setGaps([]);

    setGapsUnavailable(false);

    setActiveTab("overview");

    setSuccess("");

  }


// ==========================================
// 6. AUTHENTICATE AND LOAD RECORDS
// ==========================================

  // The token sent to the API for this session
  async function currentToken() {

    if (signInMethod === "token") {
      return devToken.trim() || null;
    }

    return getAccessToken();

  }

  const credentialsEntered =
    signInMethod === "token"
      ? Boolean(devToken.trim())
      : Boolean(email.trim() && password);

  async function loadRecords(event) {

    event?.preventDefault();

    if (
      requestRef.current ||
      (!authorized && !credentialsEntered)
    ) {
      return;
    }

    requestRef.current = true;

    setBusy(true);

    setError("");

    setSuccess("");

    try {

      // Sign in with Supabase Auth on first load
      if (!authorized && signInMethod === "account") {

        if (!supabase) {
          throw new Error("AUTH_NOT_CONFIGURED");
        }

        const { error: signInError } =
          await supabase.auth.signInWithPassword({
            email: email.trim(),
            password,
          });

        setPassword("");

        if (signInError) {
          throw new Error("SIGN_IN_FAILED");
        }

      }

      const token = await currentToken();

      if (!token) {
        throw new Error("API request failed: 401");
      }

      const [profileData, leadData, ticketData] =
        await Promise.all([

          getAdminProfile(token),

          getLeads(token),

          getTickets(token),

        ]);

      if (
        !Array.isArray(leadData) ||
        !Array.isArray(ticketData)
      ) {

        throw new Error(
          "Unexpected API response."
        );

      }

      setProfile(profileData);

      setLeads(leadData);

      setTickets(ticketData);

      // Knowledge gaps are optional: the rest of
      // the dashboard works if they fail to load
      // (for example before migration 003 is run).
      try {

        const gapData =
          await getKnowledgeGaps(token);

        setGaps(Array.isArray(gapData) ? gapData : []);

        setGapsUnavailable(!Array.isArray(gapData));

      } catch {

        setGaps([]);

        setGapsUnavailable(true);

      }

      setAuthorized(true);

      setSuccess(
        "Business records loaded successfully."
      );

    } catch (requestError) {

      const message = requestError.message ?? "";

      const signInProblem = {
        AUTH_NOT_CONFIGURED:
          "Sign-in is not configured. Set VITE_SUPABASE_URL " +
          "and VITE_SUPABASE_PUBLISHABLE_KEY.",
        SIGN_IN_FAILED: "Incorrect email or password.",
      }[message] ||
        (signInMethod === "token" && !authorized &&
          message.includes("401")
          ? "Incorrect development token, or the token " +
            "is not enabled on the backend."
          : undefined);

      const notLinked = message.includes("403");

      const expired = message.includes("401");

      if (signInProblem || notLinked || expired || !authorized) {

        clearSession();

        setError(
          signInProblem ||
          (notLinked
            ? "Your account is not linked to a business. " +
              "Ask the business owner to add you."
            : expired
              ? "Your session has expired. Please sign in again."
              : "Unable to connect. Check your backend and try again.")
        );

      } else {

        setError(
          "Unable to refresh records. " +
          "Displayed information may be outdated."
        );

      }

    } finally {

      requestRef.current = false;

      setBusy(false);

    }

  }


// ==========================================
// 7. UPDATE BUSINESS RECORD STATUS
// ==========================================

  async function changeStatus(
    recordId,
    newStatus,
    recordType
  ) {

    if (
      !authorized ||
      requestRef.current
    ) {
      return;
    }

    requestRef.current = true;

    setBusy(true);

    setError("");

    setSuccess("");

    try {

      const updaters = {
        lead: [updateLeadStatus, setLeads],
        ticket: [updateTicketStatus, setTickets],
        gap: [updateKnowledgeGapStatus, setGaps],
      };

      const [updateStatus, setRecords] =
        updaters[recordType];

      const token = await currentToken();

      if (!token) {
        throw new Error("API request failed: 401");
      }

      const updatedRecord = await updateStatus(
        recordId,
        newStatus,
        token
      );


      // Update React state only after
      // the backend confirms success.


      setRecords((previousRecords) =>

        previousRecords.map((record) =>

          record.id === updatedRecord.id

            ? updatedRecord

            : record

        )

      );


      setSuccess({
        lead: "Lead status updated successfully.",
        ticket: "Support ticket updated successfully.",
        gap: "Knowledge gap updated successfully.",
      }[recordType]);

    } catch (requestError) {

      const accessDenied =
        requestError.message?.includes("401") ||
        requestError.message?.includes("403");

      if (accessDenied) {

        clearSession();

        setError(
          "Administrator access expired or was revoked."
        );

      } else {

        setError(
          "Unable to confirm the status update. " +
          "Refresh your records before trying again."
        );

      }

    } finally {

      requestRef.current = false;

      setBusy(false);

    }

  }


// ==========================================
// 8. SIGN OUT
// ==========================================

  function logout() {

    if (requestRef.current) {
      return;
    }

    clearSession();

    setError("");

  }


// ==========================================
// 9. DERIVED BUSINESS METRICS
// ==========================================

  const newLeads = leads.filter(
    (lead) => lead.status === "new"
  ).length;

  const qualifiedLeads = leads.filter(
    (lead) => lead.status === "qualified"
  ).length;

  const unresolvedTickets = tickets.filter(
    (ticket) => ticket.status !== "resolved"
  ).length;

  const openGaps = gaps.filter(
    (gap) => gap.status === "open"
  ).length;


// ==========================================
// 10A. KNOWLEDGE GAPS (IMP-017)
// ==========================================

  function renderKnowledgeGaps() {

    const topQuestions = summarizeGaps(gaps);

    return (

      <section className="admin-records">

        <h2>Knowledge gaps</h2>

        <p>
          Questions customers asked that your
          assistant could not answer. Add the
          missing information to your knowledge
          base, then mark the question as added.
        </p>

        {gapsUnavailable && (

          <div className="error-notice" role="alert">

            <AlertCircle size={20} />

            <span>
              Knowledge gaps could not be loaded.
              Check that database migration 003
              has been applied.
            </span>

          </div>

        )}

        {!gapsUnavailable && gaps.length === 0 && (

          <div className="admin-empty-state">

            <MessageCircleQuestion size={30} />

            <p>
              No unanswered questions recorded yet.
            </p>

          </div>

        )}

        {topQuestions.length > 0 && (

          <section className="admin-gap-summary">

            <h3>Most asked open questions</h3>

            <ol>

              {topQuestions.map((group) => (

                <li key={group.question}>

                  <span>{group.question}</span>

                  <strong
                    aria-label={`Asked ${group.count} times`}
                  >
                    {group.count}×
                  </strong>

                </li>

              ))}

            </ol>

          </section>

        )}

        {gaps.map((gap) => (

          <article
            key={gap.id}
            className="admin-record"
          >

            <div className="admin-record-heading">

              <div>

                <h3>{gap.question}</h3>

                <p>Topic: {gap.category}</p>

              </div>

              <span className="admin-status">

                {formatStatus(
                  gap.status,
                  GAP_STATUSES
                )}

              </span>

            </div>

            <p className="admin-record-date">

              Asked: {formatDate(gap.created_at)}

            </p>

            <label>

              Gap status

              <select

                value={gap.status}

                disabled={busy}

                onChange={(event) =>

                  changeStatus(
                    gap.id,
                    event.target.value,
                    "gap"
                  )

                }

              >

                {GAP_STATUSES.map((status) => (

                  <option
                    key={status.value}
                    value={status.value}
                  >
                    {status.label}
                  </option>

                ))}

              </select>

            </label>

          </article>

        ))}

      </section>

    );

  }


// ==========================================
// 10. CUSTOMER LEAD MANAGEMENT
// ==========================================

  function renderLeads() {

    return (

      <section className="admin-records">

        <h2>Customer leads</h2>

        <p>
          Review and manage customer opportunities.
        </p>

        {leads.length === 0 && (

          <div className="admin-empty-state">

            <Users size={30} />

            <p>No customer leads recorded yet.</p>

          </div>

        )}

        {leads.map((lead) => (

          <article
            key={lead.id}
            className="admin-record"
          >

            <div className="admin-record-heading">

              <div>

                <h3>{lead.name}</h3>

                <p>{lead.email}</p>

              </div>

              <span className="admin-status">

                {formatStatus(
                  lead.status,
                  LEAD_STATUSES
                )}

              </span>

            </div>

            <p className="admin-record-description">

              {lead.interest}

            </p>

            <p className="admin-record-date">

              Received: {formatDate(lead.created_at)}

            </p>

            <label>

              Lead status

              <select

                value={lead.status}

                disabled={busy}

                onChange={(event) =>

                  changeStatus(

                    lead.id,

                    event.target.value,

                    "lead"

                  )

                }

              >

                {LEAD_STATUSES.map((status) => (

                  <option

                    key={status.value}

                    value={status.value}

                  >

                    {status.label}

                  </option>

                ))}

              </select>

            </label>

          </article>

        ))}

      </section>

    );

  }


// ==========================================
// 11. SUPPORT TICKET MANAGEMENT
// ==========================================

  function renderTickets() {

    return (

      <section className="admin-records">

        <h2>Support tickets</h2>

        <p>
          Manage inquiries requiring human assistance.
        </p>

        {tickets.length === 0 && (

          <div className="admin-empty-state">

            <Ticket size={30} />

            <p>No support tickets recorded yet.</p>

          </div>

        )}

        {tickets.map((ticket) => (

          <article

            key={ticket.id}

            className="admin-record"

          >

            <div className="admin-record-heading">

              <div>

                <h3>{ticket.subject}</h3>

                <p>{ticket.email}</p>

              </div>

              <span className="admin-status">

                {formatStatus(
                  ticket.status,
                  TICKET_STATUSES
                )}

              </span>

            </div>

            <p className="admin-record-description">

              {ticket.description}

            </p>

            {ticket.transcript?.length > 0 && (

              <details className="admin-transcript">

                <summary>

                  Chat conversation
                  ({ticket.transcript.length}{" "}
                  {ticket.transcript.length === 1
                    ? "message"
                    : "messages"})

                </summary>

                <ol>

                  {ticket.transcript.map(
                    (entry, index) => (

                      <li
                        key={index}
                        className={
                          `transcript-${entry.role}`
                        }
                      >

                        <strong>
                          {entry.role === "customer"
                            ? "Customer"
                            : "AI assistant"}
                        </strong>

                        <p>{entry.text}</p>

                      </li>

                    )
                  )}

                </ol>

              </details>

            )}

            <p className="admin-record-date">

              Received: {formatDate(ticket.created_at)}

            </p>

            <label>

              Ticket status

              <select

                value={ticket.status}

                disabled={busy}

                onChange={(event) =>

                  changeStatus(

                    ticket.id,

                    event.target.value,

                    "ticket"

                  )

                }

              >

                {TICKET_STATUSES.map((status) => (

                  <option

                    key={status.value}

                    value={status.value}

                  >

                    {status.label}

                  </option>

                ))}

              </select>

            </label>

          </article>

        ))}

      </section>

    );

  }


// ==========================================
// 12. BUSINESS OVERVIEW
// ==========================================

  function renderOverview() {

    return (

      <section className="admin-overview">

        <h2>Business overview</h2>

        <p>
          Monitor your loaded customer opportunities
          and support requests.
        </p>

        <div className="admin-metrics">

          <MetricCard

            label="Loaded customer leads"

            value={leads.length}

            Icon={Users}

          />

          <MetricCard

            label="New opportunities"

            value={newLeads}

            Icon={Target}

          />

          <MetricCard

            label="Qualified leads"

            value={qualifiedLeads}

            Icon={ShieldCheck}

          />

          <MetricCard

            label="Unresolved tickets"

            value={unresolvedTickets}

            Icon={Ticket}

          />

          <MetricCard

            label="Open knowledge gaps"

            value={gapsUnavailable ? "—" : openGaps}

            Icon={MessageCircleQuestion}

          />

        </div>


        {/* Lead pipeline */}

        <section className="admin-pipeline">

          <h3>Lead pipeline</h3>

          {LEAD_STATUSES.map((status) => {

            const count = leads.filter(

              (lead) =>
                lead.status === status.value

            ).length;

            const percentage =
              leads.length === 0

                ? 0

                : (count / leads.length) * 100;

            return (

              <div

                className="pipeline-row"

                key={status.value}

              >

                <span>{status.label}</span>

                <progress

                  value={percentage}

                  max={100}

                  aria-label={
                    `${status.label} lead percentage`
                  }

                />

                <strong>{count}</strong>

              </div>

            );

          })}

        </section>


        {/* Recent customer opportunities */}

        <section className="admin-records">

          <h3>Recent customer opportunities</h3>

          {leads.length === 0 && (

            <p>No customer opportunities yet.</p>

          )}

          {leads.slice(0, 5).map((lead) => (

            <article

              key={lead.id}

              className="admin-record"

            >

              <h3>{lead.name}</h3>

              <p>{lead.interest}</p>

              <span className="admin-status">

                {formatStatus(
                  lead.status,
                  LEAD_STATUSES
                )}

              </span>

            </article>

          ))}

        </section>

      </section>

    );

  }


// ==========================================
// 13. MAIN USER INTERFACE
// ==========================================

  return (

    <main className="admin-workspace">


      {/* Official CoreStore branding */}

      <header className="admin-header">

        <BrandLogo size="medium" />

        <div>

          <span className="section-eyebrow">

            CORESTORE AI

          </span>

          <h1>Business Operations Center</h1>

          <p>

            The Core of Your Business, Powered by AI.

          </p>

        </div>

      </header>


      {/* Error feedback */}

      {error && (

        <div

          className="error-notice"

          role="alert"

        >

          <AlertCircle size={20} />

          <span>{error}</span>

        </div>

      )}


      {/* Success feedback */}

      {success && (

        <div

          className="admin-success-notice"

          role="status"

        >

          <ShieldCheck size={20} />

          <span>{success}</span>

        </div>

      )}


      {/* Administrator authentication */}

      {!authorized ? (

        <section className="admin-login">

          <form

            className="admin-login-form"

            onSubmit={loadRecords}

          >

            <ShieldCheck size={36} />

            <h2>Sign in</h2>

            <div
              className="admin-signin-methods"
              role="group"
              aria-label="Sign-in method"
            >

              <button
                type="button"
                aria-pressed={signInMethod === "account"}
                onClick={() => {
                  setSignInMethod("account");
                  setError("");
                }}
                disabled={busy}
              >
                Account
              </button>

              <button
                type="button"
                aria-pressed={signInMethod === "token"}
                onClick={() => {
                  setSignInMethod("token");
                  setError("");
                }}
                disabled={busy}
              >
                Development token
              </button>

            </div>

            {signInMethod === "account" ? (

              <>

                <p>

                  Sign in with your CoreStore account
                  to manage your business records.

                </p>

                <label>

                  Email address

                  <input

                    type="email"

                    value={email}

                    onChange={(event) =>
                      setEmail(event.target.value)
                    }

                    autoComplete="username"

                    disabled={busy || !authConfigured}

                    required

                  />

                </label>

                <label>

                  Password

                  <input

                    type="password"

                    value={password}

                    onChange={(event) =>
                      setPassword(event.target.value)
                    }

                    autoComplete="current-password"

                    disabled={busy || !authConfigured}

                    required

                  />

                </label>

              </>

            ) : (

              <>

                <p>

                  Enter the CORESTORE_ADMIN_TOKEN from the
                  backend .env file. For local development
                  only.

                </p>

                <label>

                  Development token

                  <input

                    type="password"

                    value={devToken}

                    onChange={(event) =>
                      setDevToken(event.target.value)
                    }

                    autoComplete="off"

                    disabled={busy}

                    required

                  />

                </label>

              </>

            )}

            <button

              type="submit"

              className="contact-action"

              disabled={
                busy ||
                (signInMethod === "account" && !authConfigured) ||
                !credentialsEntered
              }

            >

              {busy

                ? "Signing in..."

                : "Sign in"}

            </button>

            {signInMethod === "account" && !authConfigured && (

              <p role="alert">

                Account sign-in is not configured for
                this deployment.

              </p>

            )}

          </form>

        </section>

      ) : (


        /* Authorized business workspace */

        <>

          <div className="admin-toolbar">

            <span className="admin-authenticated">

              <ShieldCheck size={17} />

              {profile
                ? `${profile.business_name} · ${
                    profile.auth_method === "development_token"
                      ? "Development token"
                      : ROLE_LABELS[profile.role] ?? profile.role
                  }`
                : "Signed in"}

            </span>

            <div className="admin-toolbar-actions">

              <button

                type="button"

                className="contact-secondary"

                onClick={() => loadRecords()}

                disabled={busy}

              >

                <RefreshCw size={16} />

                Refresh records

              </button>

              <button

                type="button"

                className="contact-secondary"

                onClick={logout}

                disabled={busy}

              >

                <LogOut size={16} />

                Sign out

              </button>

            </div>

          </div>


          {/* Dashboard navigation */}

          <nav

            className="admin-navigation"

            aria-label="Business dashboard"

          >

            {NAV_ITEMS.map(
              ({ value, label, Icon }) => (

                <button

                  key={value}

                  type="button"

                  className={
                    activeTab === value
                      ? "admin-tab active"
                      : "admin-tab"
                  }

                  aria-pressed={
                    activeTab === value
                  }

                  disabled={busy}

                  onClick={() =>
                    setActiveTab(value)
                  }

                >

                  <Icon size={18} />

                  {label}

                </button>

              )
            )}

          </nav>


          {/* Loading feedback */}

          {busy && (

            <div

              className="loading-state"

              role="status"

            >

              <LoaderCircle

                size={20}

                className="spinner"

              />

              Processing business records...

            </div>

          )}


          {/* Render the selected view */}

          <div

            className="admin-content"

            aria-busy={busy}

          >

            {activeTab === "overview" &&
              renderOverview()}

            {activeTab === "leads" &&
              renderLeads()}

            {activeTab === "tickets" &&
              renderTickets()}

            {activeTab === "gaps" &&
              renderKnowledgeGaps()}

          </div>

        </>

      )}


      {/* Customer workspace navigation */}

      <footer className="admin-footer">

        <a href="/">

          <ArrowLeft size={16} />

          Return to customer workspace

        </a>

        <span>

          Powered by CoreStore AI

        </span>

      </footer>

    </main>

  );

}
