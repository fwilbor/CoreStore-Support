// ==========================================
// CORESTORE SUPPORT
// Privacy: retention and customer erasure (IMP-014)
// ==========================================
//
// Owners and administrators choose how long
// customer records are kept, and can delete
// everything held about one customer.
// Agents can read the retention period.

import { useState } from "react";

import { AlertCircle, Trash2 } from "lucide-react";


const MIN_DAYS = 30;

const MAX_DAYS = 1095;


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
          Deleted {result.leads} lead
          {result.leads === 1 ? "" : "s"} and{" "}
          {result.support_tickets} support ticket
          {result.support_tickets === 1 ? "" : "s"} for{" "}
          {result.email}.
          {result.leads + result.support_tickets === 0 &&
            " Nothing was held under that address."}
        </p>

      )}

    </form>

  );

}


export default function PrivacySettings({
  retentionDays,
  unavailable,
  canEdit,
  busy,
  onSaveRetention,
  onErase,
}) {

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

    </section>

  );

}
