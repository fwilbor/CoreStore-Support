// ==========================================
// CORESTORE SUPPORT v0.7
// Lead priority and what the customer stated
// ==========================================
//
// The score is calculated by fixed rules from what
// the customer said. It is not a probability of a
// sale. Staff may set their own priority with a
// reason; the calculated one is kept beside it.

import { useState } from "react";


const PRIORITY_LABELS = {
  high: "High priority",
  medium: "Medium priority",
  low: "Low priority",
  unassessed: "Not enough information to score",
  not_fit: "Not a fit",
};

const OVERRIDE_OPTIONS = ["high", "medium", "low", "not_fit"];

const FACT_LABELS = {
  service_type: "Wants",
  timeline: "When",
  location: "Where",
  budget: "Budget",
};

const CRITERION_LABELS = {
  service_fit: "Service fit",
  service_area: "Service area",
  timing: "Requested timing",
  contact_intent: "Asked to be contacted",
  contact_details: "Contact details",
};

const SOURCE_LABELS = {
  assistant_callback: "Callback requested in chat",
  web_form: "Contact form",
};


export default function LeadQualification({
  lead,
  busy,
  onOverride,
}) {

  const qualification = lead.qualification;

  const [editing, setEditing] = useState(false);

  const [priority, setPriority] = useState("high");

  const [reason, setReason] = useState("");


  if (!qualification) {

    return (

      <p className="admin-record-date">

        Source: {SOURCE_LABELS[lead.source] ?? lead.source}
        {lead.phone ? ` · Phone: ${lead.phone}` : ""}

      </p>

    );

  }

  const overridden = Boolean(qualification.override_priority);

  const shownPriority =
    qualification.override_priority ?? qualification.priority;

  const facts = Object.entries(FACT_LABELS).filter(
    ([name]) => qualification[name]
  );

  const missing = qualification.missing_fields
    .map((name) => FACT_LABELS[name]?.toLowerCase())
    .filter(Boolean);


  async function save(event) {

    event.preventDefault();

    const saved = await onOverride(
      lead.id,
      priority,
      reason.trim()
    );

    if (saved) {

      setEditing(false);

      setReason("");

    }

  }


  return (

    <div className="lead-qualification">

      <p>

        <span
          className={
            `admin-status priority-${shownPriority}`
          }
        >
          {PRIORITY_LABELS[shownPriority]}
        </span>

        {" "}

        {qualification.score !== null && (
          <span>
            Score {qualification.score} of 100
            {overridden ? " (calculated)" : ""}
          </span>
        )}

      </p>

      {overridden && (

        <p className="admin-record-date">

          Set by staff: "{qualification.override_reason}".
          Calculated priority:{" "}
          {PRIORITY_LABELS[qualification.priority].toLowerCase()}.

        </p>

      )}

      <p className="admin-record-date">

        Source: {SOURCE_LABELS[lead.source] ?? lead.source}
        {lead.phone ? ` · Phone: ${lead.phone}` : ""}

      </p>

      {facts.length > 0 && (

        <ul className="lead-facts">

          {facts.map(([name, label]) => (

            <li key={name}>
              <strong>{label}:</strong>{" "}
              "{qualification[name]}"
            </li>

          ))}

        </ul>

      )}

      {missing.length > 0 && (

        <p className="admin-record-date">
          Not stated by the customer: {missing.join(", ")}.
        </p>

      )}

      <details className="message-sources">

        <summary>How this was scored</summary>

        <ul className="lead-facts">

          {Object.entries(CRITERION_LABELS).map(
            ([name, label]) => {

              const criterion =
                qualification.evidence?.[name];

              if (!criterion) return null;

              return (

                <li key={name}>
                  <strong>{label}:</strong>{" "}
                  {criterion.assessed
                    ? `${criterion.points} of ${criterion.max_points}`
                    : "not assessed"}
                  . {criterion.note}
                </li>

              );

            }
          )}

        </ul>

        <p className="admin-record-date">
          Rules version {qualification.rule_version}. Facts are
          quoted from the customer's own messages. The score is
          not a prediction of a sale.
        </p>

      </details>

      {editing ? (

        <form className="admin-form" onSubmit={save}>

          <label>

            Your priority for this lead

            <select
              value={priority}
              disabled={busy}
              onChange={(event) =>
                setPriority(event.target.value)
              }
            >

              {OVERRIDE_OPTIONS.map((option) => (

                <option key={option} value={option}>
                  {PRIORITY_LABELS[option]}
                </option>

              ))}

            </select>

          </label>

          <label>

            Reason

            <input
              value={reason}
              maxLength={500}
              disabled={busy}
              required
              onChange={(event) =>
                setReason(event.target.value)
              }
            />

          </label>

          <div className="contact-actions">

            <button
              className="contact-action"
              type="submit"
              disabled={busy || !reason.trim()}
            >
              Save priority
            </button>

            <button
              className="contact-secondary"
              type="button"
              disabled={busy}
              onClick={() => setEditing(false)}
            >
              Cancel
            </button>

          </div>

        </form>

      ) : (

        <div className="contact-actions">

          <button
            className="contact-secondary"
            type="button"
            disabled={busy}
            onClick={() => setEditing(true)}
          >
            {overridden ? "Change priority" : "Set priority"}
          </button>

          {overridden && (

            <button
              className="contact-secondary"
              type="button"
              disabled={busy}
              onClick={() => onOverride(lead.id, null, null)}
            >
              Use calculated priority
            </button>

          )}

        </div>

      )}

    </div>

  );

}
