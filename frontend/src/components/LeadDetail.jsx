// ==========================================
// CORESTORE SUPPORT
// One lead: outcome, assignee, notes, history
// (v0.7 step 5)
// ==========================================
//
// Every change is sent with the version of the lead
// it was based on, so two people cannot overwrite
// each other (see AdminDashboard).

import { useState } from "react";

import { AlertCircle, ArrowLeft, LoaderCircle } from "lucide-react";

import FollowUpTask from "./FollowUpTask";

import LeadQualification from "./LeadQualification";

import {
  LEAD_STATUSES,
  formatMoney,
  isClosed,
  leadStatusLabel,
  leadStatusValue,
  memberName,
  parseMoney,
} from "../services/leadStatuses";


const PRIORITY_LABELS = {
  high: "high",
  medium: "medium",
  low: "low",
  not_fit: "not a fit",
};


function formatWhen(value) {

  const date = new Date(value);

  if (!value || Number.isNaN(date.getTime())) {
    return "time unavailable";
  }

  return date.toLocaleString();

}


// One line of the history, in plain words

function describeActivity(activity, members) {

  const details = activity.metadata ?? {};

  switch (activity.type) {

    case "created":
      return details.source === "assistant_callback"
        ? "Lead received: callback requested in chat"
        : "Lead received from the contact form";

    case "status_changed":
      return (
        `Status changed from ${leadStatusLabel(details.from)} ` +
        `to ${leadStatusLabel(details.to)}`
      );

    case "reopened":
      return (
        `Reopened: ${leadStatusLabel(details.from)} ` +
        `to ${leadStatusLabel(details.to)}`
      );

    case "assigned":
      return details.to
        ? `Assigned to ${memberName(members, details.to)}`
        : "Unassigned";

    case "priority_overridden":
      return details.priority
        ? "Priority set by staff: " +
          (PRIORITY_LABELS[details.priority] ?? details.priority)
        : "Calculated priority restored";

    case "contact_attempt":
      return "Contact attempt";

    case "note":
      return "Note";

    default:
      return activity.type;

  }

}


// ==========================================
// STATUS AND OUTCOME
// ==========================================

function OutcomeForm({
  lead,
  currency,
  canReopen,
  initialStatus,
  busy,
  onSave,
}) {

  const current = leadStatusValue(lead.status);

  const [status, setStatus] = useState(initialStatus ?? current);

  const [reason, setReason] = useState("");

  const [value, setValue] = useState("");

  const wasClosed = isClosed(current);

  const reopening = wasClosed && !isClosed(status);

  const changed = status !== current;

  const needsReason = status === "lost" || reopening;

  const amount =
    value.trim() === "" ? undefined : parseMoney(value, currency);

  const valid =
    (changed || (status === "won" && amount !== undefined)) &&
    (!needsReason || reason.trim().length > 0) &&
    amount !== null &&
    (!reopening || canReopen);

  function submit(event) {

    event.preventDefault();

    if (!valid) return;

    const changes = {};

    if (changed) changes.status = status;

    if (reason.trim()) changes.outcome_reason = reason.trim();

    if (status === "won" && amount !== undefined) {
      changes.won_value_minor = amount;
    }

    onSave(changes);

  }

  return (

    <form className="admin-form" onSubmit={submit}>

      <label>

        Lead status

        <select
          value={status}
          disabled={busy}
          onChange={(event) => setStatus(event.target.value)}
        >

          {LEAD_STATUSES.map((option) => (
            <option key={option.value} value={option.value}>
              {option.label}
            </option>
          ))}

        </select>

      </label>

      {status === "won" && (

        <label>

          Value of the sale ({currency}), optional

          <input
            type="text"
            inputMode="decimal"
            value={value}
            placeholder={
              lead.won_value_minor === null ||
              lead.won_value_minor === undefined
                ? "For example 1250.00"
                : formatMoney(lead.won_value_minor, lead.currency)
            }
            disabled={busy}
            aria-invalid={amount === null}
            onChange={(event) => setValue(event.target.value)}
          />

          <small>
            {amount === null
              ? "Enter an amount such as 1250 or 1250.50."
              : "Leave empty if you do not know it. It is then " +
                "left out of the totals, not counted as zero."}
          </small>

        </label>

      )}

      {(needsReason || status === "won") && (

        <label>

          {reopening
            ? "Why is this lead being reopened?"
            : status === "lost"
              ? "Why was it lost?"
              : "Remark, optional"}

          <input
            type="text"
            value={reason}
            maxLength={300}
            disabled={busy}
            required={needsReason}
            onChange={(event) => setReason(event.target.value)}
          />

        </label>

      )}

      {reopening && !canReopen && (

        <p role="alert" className="admin-record-date">
          Only owners and administrators can reopen a closed lead.
        </p>

      )}

      <div className="admin-form-actions">

        <button
          type="submit"
          className="contact-action"
          disabled={busy || !valid}
        >
          Save status
        </button>

      </div>

    </form>

  );

}


// ==========================================
// NOTES AND CONTACT ATTEMPTS
// ==========================================

function NoteForm({ busy, onAdd }) {

  const [type, setType] = useState("note");

  const [note, setNote] = useState("");

  async function submit(event) {

    event.preventDefault();

    if (!note.trim()) return;

    if (await onAdd(type, note.trim())) {
      setNote("");
    }

  }

  return (

    <form className="admin-form" onSubmit={submit}>

      <div className="admin-form-row">

        <label>

          Add to the history

          <select
            value={type}
            disabled={busy}
            onChange={(event) => setType(event.target.value)}
          >
            <option value="note">Note</option>
            <option value="contact_attempt">Contact attempt</option>
          </select>

        </label>

      </div>

      <label>

        {type === "note" ? "Note" : "What happened?"}

        <textarea
          rows={3}
          value={note}
          maxLength={1000}
          disabled={busy}
          placeholder={
            type === "note"
              ? "For example: prefers to be called after 5pm."
              : "For example: called, left a voicemail."
          }
          onChange={(event) => setNote(event.target.value)}
        />

      </label>

      <div className="admin-form-actions">

        <button
          type="submit"
          className="contact-secondary"
          disabled={busy || !note.trim()}
        >
          Add to history
        </button>

      </div>

    </form>

  );

}


// ==========================================
// THE LEAD
// ==========================================

export default function LeadDetail({
  lead,
  state,
  members,
  currency,
  canReopen,
  initialStatus,
  busy,
  onBack,
  onSave,
  onAddActivity,
  onOverride,
  onTaskChange,
}) {

  return (

    <section className="admin-records">

      <button
        type="button"
        className="contact-secondary lead-back"
        onClick={onBack}
        disabled={busy}
      >
        <ArrowLeft size={16} aria-hidden="true" /> All leads
      </button>

      {state === "loading" && (

        <p role="status" className="metrics-note">
          <LoaderCircle size={16} className="spinner" /> Loading
          the lead...
        </p>

      )}

      {state === "unavailable" && (

        <div className="error-notice" role="alert">

          <AlertCircle size={20} />

          <span>
            This lead could not be loaded. It may have been
            deleted. Go back and refresh your records.
          </span>

        </div>

      )}

      {state === "ready" && lead && (

        <>

          <article className="admin-record">

            <div className="admin-record-heading">

              <div>

                <h2>{lead.name}</h2>

                <p>
                  {lead.email}
                  {lead.phone ? ` · ${lead.phone}` : ""}
                </p>

              </div>

              <span className="admin-status">
                {leadStatusLabel(lead.status)}
              </span>

            </div>

            <p className="admin-record-description">{lead.interest}</p>

            <p className="admin-record-date">
              Received: {formatWhen(lead.created_at)}
              {lead.closed_at
                ? ` · Closed: ${formatWhen(lead.closed_at)}`
                : ""}
            </p>

            {lead.status === "won" && (

              <p className="admin-record-date">
                Value:{" "}
                {lead.won_value_minor === null ||
                lead.won_value_minor === undefined
                  ? "not entered"
                  : formatMoney(lead.won_value_minor, lead.currency)}
              </p>

            )}

            {lead.outcome_reason && (

              <p className="admin-record-date">
                {lead.status === "lost" ? "Reason: " : "Remark: "}
                {lead.outcome_reason}
              </p>

            )}

            <LeadQualification
              lead={lead}
              busy={busy}
              onOverride={onOverride}
            />

            <FollowUpTask
              task={lead.task}
              busy={busy}
              onChange={onTaskChange}
            />

          </article>

          <article className="admin-record">

            <h3>Status and owner</h3>

            {/* key: a saved change starts the form again */}
            <OutcomeForm
              key={`${lead.id}-${lead.version}`}
              lead={lead}
              currency={currency}
              canReopen={canReopen}
              initialStatus={initialStatus}
              busy={busy}
              onSave={onSave}
            />

            <div className="admin-form">

              <label>

                Assigned to

                <select
                  value={lead.assignee_id ?? ""}
                  disabled={busy || members.length === 0}
                  onChange={(event) =>
                    onSave({ assignee_id: event.target.value || null })
                  }
                >

                  <option value="">Unassigned</option>

                  {lead.assignee_id &&
                    !members.some(
                      (member) => member.user_id === lead.assignee_id
                    ) && (
                      <option value={lead.assignee_id}>
                        {memberName(members, lead.assignee_id)}
                      </option>
                    )}

                  {members.map((member) => (
                    <option key={member.user_id} value={member.user_id}>
                      {member.email}
                    </option>
                  ))}

                </select>

                {members.length === 0 && (
                  <small>The team list could not be loaded.</small>
                )}

              </label>

            </div>

          </article>

          <article className="admin-record">

            <h3>History</h3>

            <NoteForm busy={busy} onAdd={onAddActivity} />

            {lead.activities.length === 0 ? (

              <p className="admin-record-date">
                Nothing recorded yet.
              </p>

            ) : (

              <ol className="lead-timeline">

                {[...lead.activities].reverse().map((activity) => (

                  <li key={activity.id}>

                    <strong>
                      {describeActivity(activity, members)}
                    </strong>

                    {activity.note && <p>{activity.note}</p>}

                    <span>
                      {formatWhen(activity.occurred_at)}
                      {" · "}
                      {activity.actor_id
                        ? memberName(members, activity.actor_id)
                        : activity.type === "created"
                          ? "Customer"
                          : "System"}
                    </span>

                  </li>

                ))}

              </ol>

            )}

          </article>

        </>

      )}

    </section>

  );

}
