// ==========================================
// CORESTORE SUPPORT
// Privacy: retention and customer erasure (IMP-014)
// ==========================================
//
// Owners and administrators choose how long
// customer records are kept, and can delete
// everything held about one customer.
// Agents can read the retention period.
//
// v0.7 step 7 (FR-13): customers can ask for
// deletion themselves. Their requests wait here for
// an owner or administrator to approve or decline.
// Below them is the record of sensitive actions.

import { useState } from "react";

import { AlertCircle, Trash2 } from "lucide-react";

import { memberName } from "../services/leadStatuses";


const MIN_DAYS = 30;

const MAX_DAYS = 1095;


function formatDate(value) {

  const date = new Date(value);

  return Number.isNaN(date.getTime())
    ? ""
    : date.toLocaleString(undefined, {
        dateStyle: "medium",
        timeStyle: "short",
      });

}

function plural(count, word) {

  return `${count} ${word}${count === 1 ? "" : "s"}`;

}

// "2 leads, 1 support ticket and 1 chat transcript"
function deletedSummary(outcome) {

  const parts = [
    plural(outcome?.leads ?? 0, "lead"),
    plural(outcome?.support_tickets ?? 0, "support ticket"),
  ];

  if (outcome?.conversations != null) {
    parts.push(plural(outcome.conversations, "chat transcript"));
  }

  const last = parts.pop();

  return `${parts.join(", ")} and ${last}`;

}

function nothingHeld(outcome) {

  return (
    (outcome?.leads ?? 0) +
    (outcome?.support_tickets ?? 0) +
    (outcome?.conversations ?? 0)
  ) === 0;

}


function RetentionForm({ retentionDays, canEdit, busy, onSave }) {

  const [days, setDays] = useState(String(retentionDays));

  const value = Number(days);

  const valid =
    Number.isInteger(value) &&
    value >= MIN_DAYS &&
    value <= MAX_DAYS;

  function submit(event) {

    event.preventDefault();

    if (valid && value !== retentionDays) onSave(value);

  }

  return (

    <form className="admin-form" onSubmit={submit}>

      <label>
        Keep customer records for (days)
        <input
          type="number"
          min={MIN_DAYS}
          max={MAX_DAYS}
          step={1}
          value={days}
          onChange={(event) => setDays(event.target.value)}
          disabled={busy || !canEdit}
          required
        />
        <small>
          Between {MIN_DAYS} and {MAX_DAYS} days. Leads,
          support tickets (with their chat transcripts)
          and knowledge gaps older than this are deleted
          automatically, once a day.
        </small>
      </label>

      {canEdit && (

        <div className="admin-form-actions">
          <button
            type="submit"
            className="contact-action"
            disabled={busy || !valid || value === retentionDays}
          >
            {busy ? "Saving..." : "Save retention period"}
          </button>
        </div>

      )}

    </form>

  );

}


function ErasureForm({ busy, onErase }) {

  const [email, setEmail] = useState("");

  const [confirmed, setConfirmed] = useState(false);

  const [result, setResult] = useState(null);

  async function submit(event) {

    event.preventDefault();

    setResult(null);

    const deleted = await onErase(email.trim());

    if (deleted) {

      setResult({ ...deleted, email: email.trim() });

      setEmail("");

      setConfirmed(false);

    }

  }

  return (

    <form className="admin-form" onSubmit={submit}>

      <label>
        Customer's email address
        <input
          type="email"
          value={email}
          onChange={(event) => setEmail(event.target.value)}
          maxLength={254}
          autoComplete="off"
          disabled={busy}
          required
        />
      </label>

      <label className="admin-form-check">
        <input
          type="checkbox"
          checked={confirmed}
          onChange={(event) => setConfirmed(event.target.checked)}
          disabled={busy}
        />
        <span>
          I understand this permanently deletes this
          customer's leads, support tickets and chat
          transcripts, and cannot be undone.
        </span>
      </label>

      <div className="admin-form-actions">
        <button
          type="submit"
          className="contact-action admin-danger"
          disabled={busy || !email.trim() || !confirmed}
        >
          <Trash2 size={15} />
          {busy ? "Deleting..." : "Delete this customer's records"}
        </button>
      </div>

      {result && (

        <p className="admin-form-note" role="status">
          Deleted {deletedSummary(result)} for {result.email}.
          {nothingHeld(result) &&
            " Nothing was held under that address."}
          {result.alerts_cancelled > 0 &&
            ` ${plural(result.alerts_cancelled, "unsent alert")} ` +
            "about them will not be sent."}
        </p>

      )}

    </form>

  );

}


// ==========================================
// CUSTOMERS' DELETION REQUESTS
// ==========================================

function DeletionRequest({ request, members, busy, onApprove, onDecline }) {

  const [confirming, setConfirming] = useState(false);

  const waiting = request.status === "pending";

  return (

    <article className="admin-record">

      <div className="admin-record-heading">

        <div>
          <h3>
            {waiting
              ? request.email
              : "Email address removed"}
          </h3>
          <p>Asked {formatDate(request.created_at)}</p>
        </div>

        <span className="admin-status" data-status={request.status}>
          {{
            pending: "Waiting",
            completed: "Deleted",
            declined: "Declined",
          }[request.status] ?? request.status}
        </span>

      </div>

      {!waiting && (

        <p className="admin-record-date">
          {request.status === "completed"
            ? `Deleted ${deletedSummary(request.outcome)}`
            : "Declined: nothing was deleted"}
          {request.handled_at &&
            ` · ${formatDate(request.handled_at)}`}
          {request.handled_by &&
            ` · ${memberName(members, request.handled_by)}`}
        </p>

      )}

      {waiting && !confirming && (

        <div className="admin-form-actions">

          <button
            type="button"
            className="contact-action admin-danger"
            onClick={() => setConfirming(true)}
            disabled={busy}
          >
            <Trash2 size={15} />
            Delete their records
          </button>

          <button
            type="button"
            className="contact-secondary"
            onClick={() => onDecline(request)}
            disabled={busy}
          >
            Decline
          </button>

        </div>

      )}

      {waiting && confirming && (

        <div className="team-confirm" role="group">

          <span>
            Permanently delete every lead, support ticket
            and chat transcript held for {request.email}?
            This cannot be undone.
          </span>

          <button
            type="button"
            className="contact-action admin-danger"
            onClick={() => {
              setConfirming(false);
              onApprove(request);
            }}
            disabled={busy}
          >
            Yes, delete
          </button>

          <button
            type="button"
            className="contact-secondary"
            onClick={() => setConfirming(false)}
            disabled={busy}
          >
            Cancel
          </button>

        </div>

      )}

    </article>

  );

}


// ==========================================
// ACTIVITY LOG
// ==========================================

const ROLE_NAMES = {
  owner: "owner",
  admin: "administrator",
  agent: "agent",
};

function roleName(role) {

  return ROLE_NAMES[role] ?? role ?? "member";

}

// What happened, in a sentence. The log holds no
// customer details, so neither do these.
function describe(entry, members) {

  const data = entry.metadata ?? {};

  const person = () => memberName(members, entry.object_id);

  switch (entry.action) {

    case "member.added":
      return `${person()} joined as ${roleName(data.role)}`;

    case "member.role_changed":
      return (
        `${person()} changed from ${roleName(data.from)} ` +
        `to ${roleName(data.to)}`
      );

    case "member.removed":
      return `A member (${roleName(data.role)}) was removed from the team`;

    case "invitation.created":
      return `Someone was invited as ${roleName(data.role)}`;

    case "invitation.accepted":
      return `An invitation (${roleName(data.role)}) was accepted`;

    case "invitation.revoked":
      return `An invitation (${roleName(data.role)}) was cancelled`;

    case "invitation.expired":
      return `An invitation (${roleName(data.role)}) expired`;

    case "privacy.request_received":
      return "A customer asked for their information to be deleted";

    case "privacy.request_completed":
      return "A customer's deletion request was approved";

    case "privacy.request_declined":
      return "A customer's deletion request was declined";

    case "privacy.customer_erased":
      return `A customer's records were deleted: ${deletedSummary(data)}`;

    case "privacy.retention_changed":
      return (
        `Retention period changed from ${data.from} ` +
        `to ${data.to} days`
      );

    case "knowledge.published":
      return (
        `Knowledge document ${data.ref ?? ""} published` +
        (data.version ? ` (version ${data.version})` : "")
      );

    case "knowledge.unpublished":
      return (
        `Knowledge document ${data.ref ?? ""} taken out of use` +
        (data.status ? ` (${data.status})` : "")
      );

    case "settings.allowed_websites_changed":
      return (
        `Allowed websites changed (${data.from} before, ` +
        `${data.to} now)`
      );

    case "usage.cap_warning":
      return "The assistant has used 80% of today's AI allowance";

    case "usage.cap_reached":
      return (
        "The assistant reached today's AI allowance and " +
        "offered customers a person instead"
      );

    case "alerts.recipients_changed":
      return (
        `Alert recipients changed (${data.from} before, ` +
        `${data.to} now)`
      );

    default:
      return entry.action;

  }

}

function actor(entry, members) {

  if (entry.actor_type === "customer") return "A customer";

  if (entry.actor_type === "member" && entry.actor_id) {
    return memberName(members, entry.actor_id);
  }

  return "CoreStore system";

}

function ActivityLog({ entries, members, more, busy, onLoadOlder }) {

  if (entries.length === 0) {

    return (
      <p className="admin-form-note">
        Nothing recorded yet.
      </p>
    );

  }

  return (

    <>

      <ol className="audit-log">

        {entries.map((entry) => (

          <li key={entry.id}>
            <span>{describe(entry, members)}</span>
            <small>
              {formatDate(entry.created_at)} · {actor(entry, members)}
            </small>
          </li>

        ))}

      </ol>

      {more && (

        <div className="admin-form-actions">
          <button
            type="button"
            className="contact-secondary"
            onClick={onLoadOlder}
            disabled={busy}
          >
            Show older activity
          </button>
        </div>

      )}

    </>

  );

}


export default function PrivacySettings({
  retentionDays,
  unavailable,
  canEdit,
  busy,
  members = [],
  requests = [],
  auditLog = [],
  // False before migration 013 is run.
  requestsAvailable = false,
  auditMore = false,
  onSaveRetention,
  onErase,
  onApproveRequest,
  onDeclineRequest,
  onLoadOlderActivity,
}) {

  const waiting = requests.filter(
    (request) => request.status === "pending"
  );

  const handled = requests.filter(
    (request) => request.status !== "pending"
  );

  const loaded = !unavailable && retentionDays !== null;

  return (

    <section className="admin-records">

      <h2>Privacy</h2>

      <p>
        How long customer information is kept, and how
        to delete it when a customer asks.
      </p>

      {!loaded && (

        <div className="error-notice" role="alert">
          <AlertCircle size={20} />
          <span>
            Privacy settings could not be loaded. Check
            that database migration 006 has been applied.
          </span>
        </div>

      )}

      {loaded && !canEdit && (

        <p className="admin-form-note">
          Only owners and administrators can change
          privacy settings or delete customer records.
        </p>

      )}

      {loaded && (

        <article className="admin-record">

          <h3>Retention period</h3>

          <RetentionForm
            key={retentionDays}
            retentionDays={retentionDays}
            canEdit={canEdit}
            busy={busy}
            onSave={onSaveRetention}
          />

        </article>

      )}

      {loaded && canEdit && (

        <article className="admin-record">

          <h3>Delete a customer's records</h3>

          <p className="admin-record-description">
            Use this when a customer asks for their
            information to be deleted. The email address
            must match exactly.
          </p>

          <ErasureForm busy={busy} onErase={onErase} />

        </article>

      )}

      {canEdit && !requestsAvailable && (

        <div className="error-notice" role="alert">
          <AlertCircle size={20} />
          <span>
            Customers' deletion requests and the activity
            log need database migration 013. Run it, then
            choose "Refresh records".
          </span>
        </div>

      )}

      {canEdit && requestsAvailable && (

        <>

          <h3 className="team-subheading">
            Customers asking for deletion ({waiting.length})
          </h3>

          <p className="admin-form-note">
            Customers can ask from your assistant's page
            or widget. Anyone can type any email address,
            so check a request is genuine before you
            approve it: for example, reply to that address
            and ask them to confirm. Nothing is deleted
            until you approve.
          </p>

          {waiting.length === 0 && (
            <p className="admin-form-note">
              No requests are waiting.
            </p>
          )}

          {[...waiting, ...handled].map((request) => (

            <DeletionRequest
              key={request.id}
              request={request}
              members={members}
              busy={busy}
              onApprove={onApproveRequest}
              onDecline={onDeclineRequest}
            />

          ))}

          <h3 className="team-subheading">Activity log</h3>

          <p className="admin-form-note">
            A record of sensitive actions: team changes,
            deletions, published knowledge and changes to
            privacy settings. It holds no customer
            details and is kept for one year.
          </p>

          <ActivityLog
            entries={auditLog}
            members={members}
            more={auditMore}
            busy={busy}
            onLoadOlder={onLoadOlderActivity}
          />

        </>

      )}

    </section>

  );

}
