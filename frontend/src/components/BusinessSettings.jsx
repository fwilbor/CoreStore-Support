// ==========================================
// CORESTORE SUPPORT v0.7
// Business Profile settings
// ==========================================
//
// The facts and tone the assistant uses for
// every answer. Owners and administrators can
// edit. Agents can read.

import { useState } from "react";

import { AlertCircle } from "lucide-react";


// Form text <-> API values

function toForm(business) {

  return {
    name: business.name ?? "",
    industry: business.industry ?? "",
    description: business.description ?? "",
    products_and_services:
      (business.products_and_services ?? []).join("\n"),
    business_hours: business.business_hours ?? "",
    contact_email: business.contact_email ?? "",
    website: business.website ?? "",
    pricing_policy: business.pricing_policy ?? "",
    tone: business.tone ?? "",
    escalation_policy: business.escalation_policy ?? "",
  };

}

function toApi(form) {

  return {
    name: form.name.trim(),
    industry: form.industry.trim(),
    description: form.description.trim(),
    products_and_services: form.products_and_services
      .split("\n")
      .map((line) => line.trim().slice(0, 120))
      .filter(Boolean)
      .slice(0, 20),
    business_hours: form.business_hours.trim(),
    contact_email: form.contact_email.trim() || null,
    website: form.website.trim() || null,
    pricing_policy: form.pricing_policy.trim(),
    tone: form.tone.trim(),
    escalation_policy: form.escalation_policy.trim(),
  };

}

// Only the fields that actually changed
function changedFields(before, after) {

  return Object.fromEntries(
    Object.entries(after).filter(
      ([field, value]) =>
        JSON.stringify(value) !== JSON.stringify(before[field])
    )
  );

}


function SettingsForm({ business, canEdit, busy, onSave }) {

  const [form, setForm] = useState(() => toForm(business));

  const changes = changedFields(
    toApi(toForm(business)),
    toApi(form)
  );

  const hasChanges = Object.keys(changes).length > 0;

  const disabled = busy || !canEdit;

  function field(name) {

    return {
      value: form[name],
      onChange: (event) =>
        setForm({ ...form, [name]: event.target.value }),
      disabled,
    };

  }

  function submit(event) {

    event.preventDefault();

    if (hasChanges) onSave(changes);

  }

  return (

    <form className="admin-form" onSubmit={submit}>

      <div className="admin-form-row">

        <label>
          Business name
          <input type="text" maxLength={120} required {...field("name")} />
        </label>

        <label>
          Industry
          <input type="text" maxLength={120} required {...field("industry")} />
        </label>

      </div>

      <label>
        Description
        <textarea rows={3} maxLength={1000} {...field("description")} />
      </label>

      <label>
        Products and services
        <textarea rows={5} {...field("products_and_services")} />
        <small>One per line. Up to 20.</small>
      </label>

      <div className="admin-form-row">

        <label>
          Business hours
          <input type="text" maxLength={200} {...field("business_hours")} />
        </label>

        <label>
          Contact email
          <input type="email" maxLength={254} {...field("contact_email")} />
        </label>

      </div>

      <label>
        Website
        <input type="text" maxLength={200} {...field("website")} />
      </label>

      <label>
        Pricing policy
        <textarea rows={2} maxLength={500} {...field("pricing_policy")} />
        <small>
          What the assistant may say about prices.
        </small>
      </label>

      <label>
        Tone of voice
        <input type="text" maxLength={200} {...field("tone")} />
      </label>

      <label>
        When to hand over to a person
        <textarea rows={2} maxLength={500} {...field("escalation_policy")} />
      </label>

      {canEdit && (

        <div className="admin-form-actions">

          <button
            type="submit"
            className="contact-action"
            disabled={
              busy ||
              !hasChanges ||
              !form.name.trim() ||
              !form.industry.trim()
            }
          >
            {busy ? "Saving..." : "Save changes"}
          </button>

          <button
            type="button"
            className="contact-secondary"
            onClick={() => setForm(toForm(business))}
            disabled={busy || !hasChanges}
          >
            Discard changes
          </button>

        </div>

      )}

    </form>

  );

}


export default function BusinessSettings({
  business,
  unavailable,
  canEdit,
  busy,
  onSave,
}) {

  return (

    <section className="admin-records">

      <h2>Business profile</h2>

      <p>
        The facts and tone your assistant uses in
        every answer. Changes reach customers
        straight away.
      </p>

      {(unavailable || !business) && (

        <div className="error-notice" role="alert">
          <AlertCircle size={20} />
          <span>
            The business profile could not be loaded. Check
            that database migration 005 has been applied.
          </span>
        </div>

      )}

      {!unavailable && business && !canEdit && (

        <p className="admin-form-note">
          Only owners and administrators can change the
          business profile.
        </p>

      )}

      {!unavailable && business && (

        <article className="admin-record">

          {/* Remount when a saved profile or another
              business is loaded, so the form resets. */}
          <SettingsForm
            key={JSON.stringify(business)}
            business={business}
            canEdit={canEdit}
            busy={busy}
            onSave={onSave}
          />

        </article>

      )}

    </section>

  );

}
