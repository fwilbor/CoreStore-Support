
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
} from "lucide-react";

import BrandLogo from "./BrandLogo";

import {
  getLeads,
  getTickets,
  updateLeadStatus,
  updateTicketStatus,
} from "../services/api";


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

  // Administrator access

  const [token, setToken] = useState("");

  const [authorized, setAuthorized] =
    useState(false);


  // Business records

  const [leads, setLeads] = useState([]);

  const [tickets, setTickets] = useState([]);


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

    setToken("");

    setAuthorized(false);

    setLeads([]);

    setTickets([]);

    setActiveTab("overview");

    setSuccess("");

  }


// ==========================================
// 6. AUTHENTICATE AND LOAD RECORDS
// ==========================================

  async function loadRecords(event) {

    event?.preventDefault();

    if (
      requestRef.current ||
      !token.trim()
    ) {
      return;
    }

    requestRef.current = true;

    setBusy(true);

    setError("");

    setSuccess("");

    try {

      const [leadData, ticketData] =
        await Promise.all([

          getLeads(token.trim()),

          getTickets(token.trim()),

        ]);

      if (
        !Array.isArray(leadData) ||
        !Array.isArray(ticketData)
      ) {

        throw new Error(
          "Unexpected API response."
        );

      }

      setLeads(leadData);

      setTickets(ticketData);

      setAuthorized(true);

      setSuccess(
        "Business records loaded successfully."
      );

    } catch (requestError) {

      const accessDenied =
        requestError.message?.includes("401") ||
        requestError.message?.includes("403");

      if (accessDenied || !authorized) {

        clearSession();

        setError(
          accessDenied
            ? "Administrator access denied. Check your token."
            : "Unable to connect. Check your backend and try again."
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

      const updatedRecord =
        recordType === "lead"

          ? await updateLeadStatus(
              recordId,
              newStatus,
              token.trim()
            )

          : await updateTicketStatus(
              recordId,
              newStatus,
              token.trim()
            );


      // Update React state only after
      // the backend confirms success.

      const setRecords =
        recordType === "lead"

          ? setLeads

          : setTickets;


      setRecords((previousRecords) =>

        previousRecords.map((record) =>

          record.id === updatedRecord.id

            ? updatedRecord

            : record

        )

      );


      setSuccess(
        recordType === "lead"

          ? "Lead status updated successfully."

          : "Support ticket updated successfully."
      );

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

            <h2>Administrator access</h2>

            <p>

              Enter your development administrator
              token to access business records.

            </p>

            <label>

              Administrator token

              <input

                type="password"

                value={token}

                onChange={(event) =>
                  setToken(event.target.value)
                }

                autoComplete="off"

                disabled={busy}

                required

              />

            </label>

            <button

              type="submit"

              className="contact-action"

              disabled={
                busy || !token.trim()
              }

            >

              {busy

                ? "Verifying access..."

                : "Access business workspace"}

            </button>

            <p>

              Development access only.

            </p>

          </form>

        </section>

      ) : (


        /* Authorized business workspace */

        <>

          <div className="admin-toolbar">

            <span className="admin-authenticated">

              <ShieldCheck size={17} />

              Administrator access granted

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
