// ==========================================
// CORESTORE SUPPORT
// Owner alerts (v0.7 step 3)
// ==========================================
//
// Every new lead and support ticket queues an email
// alert. This panel shows what happened to each one
// and who receives them. Owners and administrators
// choose the recipients and can send a failed alert
// again. An alert email never contains the
// customer's details.

import { useState } from "react";

import { AlertCircle, Bell, RefreshCw } from "lucide-react";


const MAX_RECIPIENTS = 10;

const EMAIL_PATTERN = /^[^\s@,;]+@[^\s@,;]+\.[^\s@,;]+$/;

const STATES = {
  queued: "Waiting to send",
  sending: "Sending",
  accepted: "Sent",
  delivered: "Delivered",
  bounced: "Bounced",
  failed: "Failed",
  unknown: "Unknown",
};

const RETRYABLE = ["failed", "bounced", "unknown"];

const REASONS = {
  no_recipients:
    "No one is set to receive alerts. Add a recipient below.",
  validation_error:
    "The email service rejected the message. Check the sender " +
    "and recipient addresses.",
  missing_api_key: "The email service key is missing.",
  invalid_api_key: "The email service key is not valid.",
  restricted_api_key: "The email service key is not allowed to send.",
  invalid_from_address: "The sender address is not valid.",
  rate_limit_exceeded: "The email service was too busy.",
  provider_unreachable: "The email service could not be reached.",
  provider_timeout: "The email service did not answer in time.",
  worker_stopped_mid_send: "Sending was interrupted.",
  bounced: "The email could not be delivered. Check the address.",
};


function formatWhen(value) {

  const date = new Date(value);

  if (!value || Number.isNaN(date.getTime())) {
    return "time unavailable";
  }

  return date.toLocaleString();

}


// What the state means for the person reading it.

function explain(alert) {

  const reason =
    REASONS[alert.error_code] ??
    (alert.error_code
      ? `The email service could not send it (${alert.error_code}).`
      : "");

  switch (alert.state) {

    case "queued":
      return alert.attempts > 0
        ? `${reason} Trying again ${formatWhen(alert.next_attempt_at)} ` +
          `(attempt ${alert.attempts + 1} of ${alert.max_attempts}).`
        : "It will be sent shortly.";

    case "accepted":
      return "Accepted by the email service. Delivery is not confirmed.";

    case "delivered":
      return `Delivered ${formatWhen(alert.delivered_at)}.`;

    case "bounced":
      return REASONS.bounced;

    case "failed":
      return `${reason} No more attempts will be made.`.trim();

    case "unknown":
      return (
        `${reason} It may or may not have been sent. ` +
        "Sending it again could produce a second email."
      ).trim();

    default:
      return "";

  }

}


function RecipientsForm({ recipients, canEdit, busy, onSave }) {

  const [text, setText] = useState(recipients.join("\n"));

  const entered = [
    ...new Set(
      text
        .split(/[\s,;]+/)
        .map((address) => address.trim().toLowerCase())
        .filter(Boolean)
    ),
  ];

  const invalid = entered.filter(
    (address) => !EMAIL_PATTERN.test(address)
  );

  const valid =
    invalid.length === 0 && entered.length <= MAX_RECIPIENTS;

  const changed = entered.join("\n") !== recipients.join("\n");

  function submit(event) {

    event.preventDefault();

    if (valid && changed) onSave(entered);

  }

  return (

    <form className="admin-form" onSubmit={submit}>

      <label>
        Send alerts to
        <textarea
          rows={3}
          value={text}
          onChange={(event) => setText(event.target.value)}
          disabled={busy || !canEdit}
          placeholder="owner@example.com"
          autoComplete="off"
          spellCheck={false}
        />
        <small>
          One email address per line, up to {MAX_RECIPIENTS}.
          Leave empty to send alerts to the owners' sign-in
          email addresses.
        </small>
      </label>

      {invalid.length > 0 && (

        <p className="admin-form-note" role="alert">
          Not an email address: {invalid.join(", ")}
        </p>

      )}

      {entered.length > MAX_RECIPIENTS && (

        <p className="admin-form-note" role="alert">
          At most {MAX_RECIPIENTS} addresses.
        </p>

      )}

      {canEdit && (

        <div className="admin-form-actions">
          <button
            type="submit"
            className="contact-action"
            disabled={busy || !valid || !changed}
          >
            {busy ? "Saving..." : "Save recipients"}
          </button>
        </div>

      )}

    </form>

  );

}


export default function AlertsPanel({
  alerts,
  settings,
  unavailable,
  canEdit,
  busy,
  describeRecord,
  onRetry,
  onSaveRecipients,
}) {

  if (unavailable || !settings) {

    return (

      <section className="admin-records">

        <h2>Alerts</h2>

        <div className="error-notice" role="alert">
          <AlertCircle size={20} />
          <span>
            Alerts could not be loaded. Check that database
            migration 009 has been applied.
          </span>
        </div>

      </section>

    );

  }

  const needsReview = alerts.filter((alert) =>
    RETRYABLE.includes(alert.state)
  ).length;

  return (

    <section className="admin-records">

      <h2>Alerts</h2>

      <p>
        An email is sent when a new lead or support ticket
        arrives. It links to this dashboard and never
        includes the customer's details.
      </p>

      {!settings.sending_configured && (

        <div className="error-notice" role="alert">
          <AlertCircle size={20} />
          <span>
            Email sending is not set up on the server yet, so
            alerts are waiting. Whoever runs the server needs
            to add the email service settings.
          </span>
        </div>

      )}

      {needsReview > 0 && (

        <div className="error-notice" role="alert">
          <AlertCircle size={20} />
          <span>
            {needsReview === 1
              ? "1 alert needs review."
              : `${needsReview} alerts need review.`}
          </span>
        </div>

      )}

      <article className="admin-record">

        <h3>Who receives alerts</h3>

        {!canEdit && (

          <p className="admin-form-note">
            Only owners and administrators can change the
            recipients or send an alert again.
          </p>

        )}

        <RecipientsForm
          key={settings.recipients.join(",")}
          recipients={settings.recipients}
          canEdit={canEdit}
          busy={busy}
          onSave={onSaveRecipients}
        />

      </article>

      {alerts.length === 0 && (

        <div className="admin-empty-state">

          <Bell size={30} />

          <p>No alerts yet.</p>

        </div>

      )}

      {alerts.map((alert) => (

        <article key={alert.id} className="admin-record">

          <div className="admin-record-heading">

            <div>

              <h3>
                {alert.event_type === "ticket_created"
                  ? "New support ticket"
                  : "New lead"}
              </h3>

              <p>{describeRecord(alert)}</p>

            </div>

            <span
              className={`admin-status alert-${alert.state}`}
            >
              {STATES[alert.state] ?? alert.state}
            </span>

          </div>

          <p className="admin-record-description">
            {explain(alert)}
          </p>

          <p className="admin-record-date">
            Created: {formatWhen(alert.created_at)}
            {alert.recipient_count > 0 &&
              ` · ${alert.recipient_count} recipient` +
              (alert.recipient_count === 1 ? "" : "s")}
            {alert.retried_at &&
              ` · Sent again ${formatWhen(alert.retried_at)}`}
          </p>

          {canEdit && RETRYABLE.includes(alert.state) && (

            <div className="admin-form-actions">
              <button
                type="button"
                className="contact-action"
                disabled={busy}
                onClick={() => onRetry(alert)}
              >
                <RefreshCw size={15} />
                Send again
              </button>
            </div>

          )}

        </article>

      ))}

    </section>

  );

}
