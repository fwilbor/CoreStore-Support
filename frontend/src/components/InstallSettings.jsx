// ==========================================
// CORESTORE SUPPORT
// Website widget: install, appearance and
// settings (v0.7 step 4)
// ==========================================
//
// Owners and administrators install the assistant
// on the business's website, choose which websites
// may show it and how it looks, and set the
// timezone, working hours and service areas used
// for follow-up due times and lead scoring.
// Agents can read everything here.

import { useState } from "react";

import { AlertCircle, Check, Copy } from "lucide-react";


const DEFAULT_ACCENT = "#176b9b";

const DAYS = [
  ["1", "Monday"],
  ["2", "Tuesday"],
  ["3", "Wednesday"],
  ["4", "Thursday"],
  ["5", "Friday"],
  ["6", "Saturday"],
  ["7", "Sunday"],
];

// Used when a business has not set its own hours.
const DEFAULT_HOURS = {
  1: ["09:00", "17:00"],
  2: ["09:00", "17:00"],
  3: ["09:00", "17:00"],
  4: ["09:00", "17:00"],
  5: ["09:00", "17:00"],
};

const WEBSITE_PATTERN =
  /^https?:\/\/[a-z0-9]([a-z0-9.-]*[a-z0-9])?(:\d{1,5})?$/;


function lines(text) {

  return [
    ...new Set(
      text
        .split(/\n/)
        .map((line) => line.trim())
        .filter(Boolean)
    ),
  ];

}


function timezones() {

  try {

    return Intl.supportedValuesOf("timeZone");

  } catch {

    return [];

  }

}


// ==========================================
// 1. INSTALL
// ==========================================

function InstallSnippet({ slug }) {

  const [copied, setCopied] = useState(false);

  const snippet =
    `<script src="${window.location.origin}/widget.js" ` +
    `data-business="${slug}" async></script>`;

  async function copy() {

    try {

      await navigator.clipboard.writeText(snippet);

      setCopied(true);

    } catch {

      // Copying is blocked: the text can still be
      // selected by hand.
      setCopied(false);

    }

  }

  return (

    <article className="admin-record">

      <h3>Add the assistant to your website</h3>

      <p className="admin-record-description">
        Paste this line into your website, just before
        the closing <code>&lt;/body&gt;</code> tag. Most
        website builders have a place for it called
        "custom code" or "embed code". It contains no
        password or key.
      </p>

      <pre className="install-snippet"><code>{snippet}</code></pre>

      <div className="admin-form-actions">
        <button
          type="button"
          className="contact-action"
          onClick={copy}
        >
          {copied ? <Check size={15} /> : <Copy size={15} />}
          {copied ? "Copied" : "Copy"}
        </button>
      </div>

      <p className="admin-form-note" role="status">
        {copied ? "Copied to the clipboard." : ""}
      </p>

    </article>

  );

}


// ==========================================
// 2. ALLOWED WEBSITES AND APPEARANCE
// ==========================================

function WidgetForm({ settings, canEdit, busy, onSave }) {

  const [websites, setWebsites] = useState(
    settings.allowed_origins.join("\n")
  );

  const [accent, setAccent] = useState(
    settings.widget_accent_color ?? ""
  );

  const [greeting, setGreeting] = useState(
    settings.widget_greeting ?? ""
  );

  const entered = lines(websites).map((website) =>
    website.toLowerCase().replace(/\/+$/, "")
  );

  const invalid = entered.filter(
    (website) => !WEBSITE_PATTERN.test(website)
  );

  const valid = invalid.length === 0 && entered.length <= 20;

  function submit(event) {

    event.preventDefault();

    if (!valid) return;

    onSave({
      allowed_origins: entered,
      widget_accent_color: accent || null,
      widget_greeting: greeting.trim() || null,
    });

  }

  return (

    <form className="admin-form" onSubmit={submit}>

      <label>
        Websites allowed to show the assistant
        <textarea
          rows={3}
          value={websites}
          onChange={(event) => setWebsites(event.target.value)}
          disabled={busy || !canEdit}
          placeholder="https://www.example.com"
          autoComplete="off"
          spellCheck={false}
        />
        <small>
          One per line, up to 20, exactly as it appears in
          the address bar but without anything after the
          domain. Include both https://example.com and
          https://www.example.com if you use both. Leave
          empty to allow any website.
        </small>
      </label>

      {invalid.length > 0 && (

        <p className="admin-form-note" role="alert">
          Not a website address: {invalid.join(", ")}
        </p>

      )}

      <label>
        Button and header colour
        <span className="install-colour">
          <input
            type="color"
            value={accent || DEFAULT_ACCENT}
            onChange={(event) => setAccent(event.target.value)}
            disabled={busy || !canEdit}
          />
          <span>{accent || "Standard blue"}</span>
          {accent && canEdit && (
            <button
              type="button"
              className="contact-secondary"
              disabled={busy}
              onClick={() => setAccent("")}
            >
              Use standard blue
            </button>
          )}
        </span>
        <small>
          Text on this colour is shown in black or white,
          whichever is easier to read.
        </small>
      </label>

      <label>
        Greeting
        <textarea
          rows={2}
          maxLength={300}
          value={greeting}
          onChange={(event) => setGreeting(event.target.value)}
          disabled={busy || !canEdit}
          placeholder="Leave empty for the standard welcome."
        />
        <small>The first message a visitor sees.</small>
      </label>

      {canEdit && (

        <div className="admin-form-actions">
          <button
            type="submit"
            className="contact-action"
            disabled={busy || !valid}
          >
            {busy ? "Saving..." : "Save widget settings"}
          </button>
        </div>

      )}

    </form>

  );

}


// ==========================================
// 3. TIMEZONE, WORKING HOURS, SERVICE AREAS
// ==========================================

function ScheduleForm({ settings, canEdit, busy, onSave }) {

  const usingDefault =
    Object.keys(settings.follow_up_hours).length === 0;

  const [timezone, setTimezone] = useState(settings.timezone);

  // Used for the value of won leads (v0.7 step 5)
  const [currency, setCurrency] = useState(
    settings.currency ?? "USD"
  );

  const currencyValid = /^[A-Za-z]{3}$/.test(currency);

  const [hours, setHours] = useState(
    usingDefault ? DEFAULT_HOURS : settings.follow_up_hours
  );

  const [areas, setAreas] = useState(
    settings.service_areas.join("\n")
  );

  const zones = timezones();

  const zoneValid =
    zones.length === 0 || zones.includes(timezone) || timezone === "UTC";

  const hoursValid = Object.values(hours).every(
    ([opens, closes]) => opens && closes && opens < closes
  );

  const enteredAreas = lines(areas);

  const valid =
    zoneValid && hoursValid && currencyValid &&
    enteredAreas.length <= 50;

  function toggleDay(day, working) {

    setHours((previous) => {

      const next = { ...previous };

      if (working) {
        next[day] = ["09:00", "17:00"];
      } else {
        delete next[day];
      }

      return next;

    });

  }

  function changeTime(day, index, value) {

    setHours((previous) => {

      const times = [...previous[day]];

      times[index] = value;

      return { ...previous, [day]: times };

    });

  }

  function submit(event) {

    event.preventDefault();

    if (!valid) return;

    onSave({
      timezone,
      // Sent only when changed: it needs migration 011.
      ...(currency.toUpperCase() !== (settings.currency ?? "USD")
        ? { currency: currency.toUpperCase() }
        : {}),
      follow_up_hours: hours,
      service_areas: enteredAreas,
    });

  }

  return (

    <form className="admin-form" onSubmit={submit}>

      <label>
        Timezone
        <input
          type="text"
          list="install-timezones"
          value={timezone}
          onChange={(event) => setTimezone(event.target.value.trim())}
          disabled={busy || !canEdit}
          autoComplete="off"
          spellCheck={false}
          required
        />
        <datalist id="install-timezones">
          {zones.map((zone) => (
            <option key={zone} value={zone} />
          ))}
        </datalist>
        <small>
          For example America/Chicago. Used for follow-up
          due times and the times shown in alert emails.
        </small>
      </label>

      {!zoneValid && (

        <p className="admin-form-note" role="alert">
          Choose a timezone from the list.
        </p>

      )}

      <label>
        Currency
        <input
          type="text"
          value={currency}
          onChange={(event) => setCurrency(event.target.value.trim())}
          disabled={busy || !canEdit}
          maxLength={3}
          autoComplete="off"
          spellCheck={false}
          aria-invalid={!currencyValid}
          required
        />
        <small>
          A three-letter code such as USD, CAD or EUR. Used for
          the value your team enters when a lead is won. Leads
          already won keep the currency they were saved with.
        </small>
      </label>

      <fieldset className="install-hours" disabled={busy || !canEdit}>

        <legend>Working hours</legend>

        {DAYS.map(([day, label]) => (

          <div key={day} className="install-hours-row">

            <label className="admin-form-check">
              <input
                type="checkbox"
                checked={Boolean(hours[day])}
                onChange={(event) =>
                  toggleDay(day, event.target.checked)
                }
              />
              <span>{label}</span>
            </label>

            {hours[day] ? (

              <span className="install-hours-times">
                <input
                  type="time"
                  aria-label={`${label} opens`}
                  value={hours[day][0]}
                  onChange={(event) =>
                    changeTime(day, 0, event.target.value)
                  }
                  required
                />
                <span>to</span>
                <input
                  type="time"
                  aria-label={`${label} closes`}
                  value={hours[day][1]}
                  onChange={(event) =>
                    changeTime(day, 1, event.target.value)
                  }
                  required
                />
              </span>

            ) : (

              <span className="install-hours-times">Closed</span>

            )}

          </div>

        ))}

        <small>
          A follow-up is due within these hours. For
          example, a lead that arrives on Friday evening
          is due on the next working morning.
        </small>

      </fieldset>

      {!hoursValid && (

        <p className="admin-form-note" role="alert">
          Each closing time must be after its opening time.
        </p>

      )}

      <label>
        Places you serve
        <textarea
          rows={3}
          value={areas}
          onChange={(event) => setAreas(event.target.value)}
          disabled={busy || !canEdit}
          placeholder={"Austin\nRound Rock"}
        />
        <small>
          One per line, up to 50. Used to score whether a
          lead is in your area. Leave empty and location
          is not scored.
        </small>
      </label>

      {canEdit && (

        <div className="admin-form-actions">
          <button
            type="submit"
            className="contact-action"
            disabled={busy || !valid}
          >
            {busy ? "Saving..." : "Save hours and areas"}
          </button>
        </div>

      )}

    </form>

  );

}


export default function InstallSettings({
  settings,
  canEdit,
  busy,
  onSave,
}) {

  if (!settings) {

    return (

      <section className="admin-records">

        <h2>Website widget</h2>

        <div className="error-notice" role="alert">
          <AlertCircle size={20} />
          <span>
            Widget settings could not be loaded. Check that
            database migrations 007 to 010 have been applied.
          </span>
        </div>

      </section>

    );

  }

  // Saved settings reload the forms and the preview.
  const version = JSON.stringify(settings);

  return (

    <section className="admin-records">

      <h2>Website widget</h2>

      <p>
        Put your assistant on your own website, and set
        the hours and areas it works with.
      </p>

      {!canEdit && (

        <p className="admin-form-note">
          Only owners and administrators can change
          these settings.
        </p>

      )}

      <InstallSnippet slug={settings.slug} />

      <article className="admin-record">

        <h3>Websites and appearance</h3>

        <WidgetForm
          key={version}
          settings={settings}
          canEdit={canEdit}
          busy={busy}
          onSave={onSave}
        />

      </article>

      <article className="admin-record">

        <h3>Preview</h3>

        <p className="admin-record-description">
          This is the real assistant with your saved
          settings. Messages you send here are answered,
          and a form you submit here creates a real lead
          or ticket.
        </p>

        <iframe
          key={version}
          className="install-preview"
          title="Preview of your website assistant"
          src={
            `/widget.html?business=${encodeURIComponent(settings.slug)}` +
            "&open=1"
          }
        />

      </article>

      <article className="admin-record">

        <h3>Timezone, working hours and service areas</h3>

        <ScheduleForm
          key={version}
          settings={settings}
          canEdit={canEdit}
          busy={busy}
          onSave={onSave}
        />

      </article>

    </section>

  );

}
