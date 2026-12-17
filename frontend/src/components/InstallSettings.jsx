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
// for follow-up due times and lead scoring. The
// page is laid out as numbered install steps, with
// instructions for common website builders and a
// check that the widget is working (FR-17).
// Agents can read everything here.

import { useState } from "react";

import {
  AlertCircle,
  Check,
  CheckCircle2,
  Circle,
  Copy,
} from "lucide-react";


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

// Where to paste the code in common website
// builders. Menus change from time to time, so each
// also says what to search for.
const PLATFORMS = [
  {
    name: "WordPress",
    steps: [
      "Install the free WPCode plugin: Plugins → Add New, search " +
        "for \"WPCode\", then Install and Activate.",
      "Go to Code Snippets → Header & Footer.",
      "Paste the code into the Footer box and choose Save Changes.",
    ],
    note:
      "On WordPress.com, plugins need a plan that allows them. Your " +
      "theme's footer.php also works, but is replaced when the " +
      "theme updates.",
  },
  {
    name: "Wix",
    steps: [
      "In your site's dashboard, go to Settings, then Custom Code " +
        "(under Advanced).",
      "Choose + Add Custom Code and paste the code.",
      "Choose \"All pages\", set \"Place Code in\" to \"Body - end\", " +
        "then Apply.",
    ],
    note: "Wix allows custom code on premium plans with a connected domain.",
  },
  {
    name: "Squarespace",
    steps: [
      "Go to Settings → Developer Tools → Code Injection (on older " +
        "sites: Settings → Advanced → Code Injection).",
      "Paste the code into the Footer box and Save.",
    ],
    note: "Code injection is available on Squarespace's paid plans.",
  },
  {
    name: "Shopify",
    steps: [
      "Go to Online Store → Themes.",
      "Next to your current theme, open the ⋯ menu and choose Edit code.",
      "Open layout/theme.liquid, paste the code on the line just " +
        "above </body>, and Save.",
    ],
    note: null,
  },
  {
    name: "GoDaddy Website Builder",
    steps: [
      "Look in your site's settings for \"Site-wide code\" (it may be " +
        "called header code), paste the code there, and publish.",
      "If your plan doesn't offer it, ask GoDaddy support how to add a " +
        "script to every page.",
    ],
    note:
      "Don't use an \"HTML\" or \"Embed\" section on a page: it puts the " +
      "code inside a box, and the assistant would be shut inside that " +
      "box instead of floating over your site.",
  },
  {
    name: "Webflow",
    steps: [
      "Open Site settings → Custom code.",
      "Paste the code into Footer code and Save.",
      "Publish your site.",
    ],
    note: "Custom code needs a paid Webflow site plan.",
  },
  {
    name: "Any other website",
    steps: [
      "Paste the code just before the closing </body> tag, on every " +
        "page, or once in the footer or template that every page shares.",
      "Upload or publish the change.",
    ],
    note:
      "If your website sets a Content-Security-Policy, allow this " +
      "CoreStore address for scripts and frames. Whoever built your " +
      "website will know what this means.",
  },
];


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

    <article className="admin-record" id="widget-install">

      <h3>3. Add the code to your website</h3>

      <p className="admin-record-description">
        Copy this one line and paste it into your website, so it is on
        every page. It contains no password or key, so it is safe to
        share with whoever looks after your website.
      </p>

      <pre className="install-snippet"><code>{snippet}</code></pre>

      <div className="admin-form-actions">
        <button
          type="button"
          className="contact-action"
          onClick={copy}
        >
          {copied ? <Check size={15} /> : <Copy size={15} />}
          {copied ? "Copied" : "Copy code"}
        </button>
      </div>

      <p className="admin-form-note" role="status">
        {copied ? "Copied to the clipboard." : ""}
      </p>

      <h4 className="install-subheading">Where to paste it</h4>

      <p className="admin-record-description">
        Choose the tool your website is built with. Menu names change
        from time to time: if you can't find one, search your
        builder's help for "custom code" or "footer code".
      </p>

      <div className="install-platforms">

        {PLATFORMS.map((platform) => (

          <details key={platform.name} className="install-platform">

            <summary>{platform.name}</summary>

            <ol>
              {platform.steps.map((step) => (
                <li key={step}>{step}</li>
              ))}
            </ol>

            {platform.note && (
              <p className="admin-form-note">{platform.note}</p>
            )}

          </details>

        ))}

      </div>

      <h4 className="install-subheading">Options</h4>

      <ul className="install-tips">
        <li>
          To show the button in the bottom-left corner instead, add{" "}
          <code>data-position="left"</code> before{" "}
          <code>async</code>.
        </li>
        <li>
          To take the assistant off your website, delete the line. To
          switch it off everywhere at once, remove your websites from
          the list in step 1.
        </li>
      </ul>

    </article>

  );

}


// ==========================================
// IS IT WORKING?
// ==========================================

function sinceText(value) {

  const date = new Date(value);

  if (Number.isNaN(date.getTime())) return "";

  const minutes = Math.round((Date.now() - date.getTime()) / 60000);

  if (minutes < 2) return "just now";

  if (minutes < 60) return `${minutes} minutes ago`;

  const hours = Math.round(minutes / 60);

  if (hours < 24) return hours === 1 ? "an hour ago" : `${hours} hours ago`;

  return date.toLocaleString(undefined, {
    dateStyle: "medium",
    timeStyle: "short",
  });

}


// For each listed website: whether the assistant
// has been seen loading there.

function WidgetStatus({ websites, sightings }) {

  if (websites.length === 0) {

    return (

      <p className="install-status" data-state="waiting">
        <Circle size={16} aria-hidden="true" />
        Not installed yet. Start with step 1 below.
      </p>

    );

  }

  if (sightings === null) {

    return (

      <p className="install-status" data-state="unknown">
        <Circle size={16} aria-hidden="true" />
        Open your website to check the assistant appears. (This page
        can confirm it for you once database migration 015 has been
        run.)
      </p>

    );

  }

  return (

    <ul className="install-status-list">

      {websites.map((website) => {

        const seen = sightings.find(
          (sighting) => sighting.origin === website
        );

        return (

          <li
            key={website}
            className="install-status"
            data-state={seen ? "working" : "waiting"}
          >

            {seen
              ? <CheckCircle2 size={16} aria-hidden="true" />
              : <Circle size={16} aria-hidden="true" />}

            <span>
              <strong>{website}</strong>
              {seen
                ? ` — working. Last seen ${sinceText(seen.last_seen_at)}.`
                : " — not seen yet. Once the code is on this website, " +
                  "open any page of it, then choose \"Refresh records\"."}
            </span>

          </li>

        );

      })}

    </ul>

  );

}


function CheckItWorks() {

  return (

    <article className="admin-record" id="widget-check">

      <h3>4. Check it's working</h3>

      <ol className="install-checklist">
        <li>
          Open your website in a private or incognito window, so you
          see what a visitor sees.
        </li>
        <li>
          A round chat button should appear in the bottom-right
          corner. It can take a few seconds the first time.
        </li>
        <li>
          Open it and ask a question. Then try "Talk to a person" with
          your own email address, and check the lead or ticket appears
          in this dashboard and the alert email arrives.
        </li>
        <li>
          Come back here: the status at the top of this page shows the
          website as working.
        </li>
      </ol>

      <h4 className="install-subheading">If the button doesn't appear</h4>

      <ul className="install-tips">
        <li>
          <strong>The change isn't live yet.</strong> Make sure you
          saved <em>and</em> published it. If your website uses a
          caching plugin or service, clear its cache.
        </li>
        <li>
          <strong>The address isn't listed exactly.</strong> The
          address in step 1 must match the one in your browser's
          address bar: <code>https://www.example.com</code> and{" "}
          <code>https://example.com</code> are different websites, as
          are <code>http</code> and <code>https</code>. List both if
          your site uses both.
        </li>
        <li>
          <strong>The code is inside a box.</strong> An "HTML" or
          "Embed" block puts the code in a small frame on one page. Use
          your builder's site-wide or footer code setting instead.
        </li>
        <li>
          <strong>A browser extension is blocking it.</strong> Ad and
          privacy blockers can hide chat buttons. Try with extensions
          turned off.
        </li>
        <li>
          <strong>Still stuck?</strong> Open your browser's developer
          console on your website (F12 on most computers): a line
          starting "CoreStore widget:" explains what went wrong.
        </li>
      </ul>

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
  sightings = null,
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
        Put your assistant on your own website in four steps. Visitors
        see a chat button in the corner of every page; it answers from
        your Knowledge Base and passes leads and requests to you.
      </p>

      {!canEdit && (

        <p className="admin-form-note">
          Only owners and administrators can change
          these settings.
        </p>

      )}

      <article className="admin-record" aria-labelledby="widget-status-heading">

        <h3 id="widget-status-heading">Is it on your website?</h3>

        <WidgetStatus
          websites={settings.allowed_origins}
          sightings={sightings}
        />

      </article>

      <article className="admin-record" id="widget-websites">

        <h3>1. Your website and how the assistant looks</h3>

        <p className="admin-record-description">
          List the website or websites the assistant will appear on.
          It won't work anywhere else, so nobody can put your assistant
          on their own site.
        </p>

        <WidgetForm
          key={version}
          settings={settings}
          canEdit={canEdit}
          busy={busy}
          onSave={onSave}
        />

      </article>

      <article className="admin-record" id="widget-preview">

        <h3>2. Try it</h3>

        <p className="admin-record-description">
          This is the real assistant with your saved settings, exactly
          as visitors will see it. Ask it what your customers ask. If
          an answer is wrong or missing, add or fix an article in the
          Knowledge Base. A form you submit here creates a real lead or
          ticket.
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

      <InstallSnippet slug={settings.slug} />

      <CheckItWorks />

      <article className="admin-record" id="widget-schedule">

        <h3>Timezone, working hours and service areas</h3>

        <p className="admin-record-description">
          Used to give follow-ups due times inside your working hours,
          and to rank leads from areas you serve higher.
        </p>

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
