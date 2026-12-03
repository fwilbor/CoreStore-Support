// ==========================================
// CORESTORE SUPPORT
// Results for a period (v0.7 step 5)
// ==========================================
//
// Every number is shown with what it is a share of
// ("3 of 12 leads"), the dates it covers and the
// timezone. A value nobody entered is shown as
// missing, never as zero.

import { AlertCircle, LoaderCircle } from "lucide-react";

import { formatMoney } from "../services/leadStatuses";


const METRIC_RANGES = [
  { days: 7, label: "Last 7 days" },
  { days: 30, label: "Last 30 days" },
  { days: 90, label: "Last 90 days" },
];


function formatDay(value) {

  // A calendar date, not a moment: shown as written.
  const date = new Date(`${value}T12:00:00`);

  if (!value || Number.isNaN(date.getTime())) return value;

  return date.toLocaleDateString([], {
    day: "numeric",
    month: "short",
    year: "numeric",
  });

}


function formatDuration(seconds) {

  if (seconds === null || seconds === undefined) return null;

  if (seconds < 60) return "under a minute";

  const minutes = Math.round(seconds / 60);

  if (minutes < 60) {
    return `${minutes} minute${minutes === 1 ? "" : "s"}`;
  }

  const hours = Math.round((seconds / 3600) * 10) / 10;

  if (hours < 48) return `${hours} hour${hours === 1 ? "" : "s"}`;

  const days = Math.round((seconds / 86400) * 10) / 10;

  return `${days} days`;

}


// "3 of 12 (25%)". With nothing to be a share of,
// no percentage is shown.

function Share({ count, total, of }) {

  return (
    <>
      <strong>{count}</strong> of {total} {of}
      {total > 0 && ` (${Math.round((count / total) * 100)}%)`}
    </>
  );

}


function Group({ title, headline, children }) {

  return (

    <article className="metrics-group">

      <h4>{title}</h4>

      <p className="metrics-headline">{headline}</p>

      <ul>{children}</ul>

    </article>

  );

}


export default function MetricsPanel({
  metrics,
  state,
  days,
  onChangeDays,
}) {

  const leads = metrics?.leads;

  return (

    <section className="admin-pipeline metrics-panel">

      <div className="metrics-heading">

        <h3>Results</h3>

        <label>

          Period

          <select
            value={days}
            onChange={(event) =>
              onChangeDays(Number(event.target.value))
            }
          >

            {METRIC_RANGES.map((range) => (
              <option key={range.days} value={range.days}>
                {range.label}
              </option>
            ))}

          </select>

        </label>

      </div>

      {state === "loading" && (

        <p role="status" className="metrics-note">
          <LoaderCircle size={16} className="spinner" /> Loading
          the numbers...
        </p>

      )}

      {state === "unavailable" && (

        <div className="error-notice" role="alert">

          <AlertCircle size={20} />

          <span>
            The numbers could not be loaded. Check that database
            migration 011 has been applied.
          </span>

        </div>

      )}

      {state === "ready" && metrics && (

        <>

          <p className="metrics-note">
            {formatDay(metrics.from)} to {formatDay(metrics.to)},
            both days included, in {metrics.timezone} time. Counts
            are of what started in this period.
          </p>

          <div className="metrics-groups">

            <Group
              title="Conversations"
              headline={`${metrics.conversations.started} started`}
            >

              <li>
                <Share
                  count={metrics.conversations.engaged}
                  total={metrics.conversations.started}
                  of="had a customer message"
                />
              </li>

              <li>
                <Share
                  count={metrics.conversations.with_lead}
                  total={metrics.conversations.started}
                  of="led to a lead"
                />
              </li>

            </Group>

            <Group
              title="Leads"
              headline={`${leads.created} received`}
            >

              <li>
                <Share
                  count={leads.from_assistant}
                  total={leads.created}
                  of="came through the assistant"
                />
              </li>

              <li>
                <Share
                  count={leads.qualified_by_rules}
                  total={leads.created}
                  of="rated high or medium by the rules"
                />
              </li>

              <li>
                <Share
                  count={leads.qualified_by_staff}
                  total={leads.created}
                  of="marked qualified or won by staff"
                />
              </li>

            </Group>

            <Group
              title="Outcomes"
              headline={`${leads.won} won`}
            >

              <li>
                <Share count={leads.won} total={leads.created} of="leads won" />
              </li>

              <li>
                <Share count={leads.lost} total={leads.created} of="lost" />
              </li>

              <li>
                <Share
                  count={leads.closed_unknown}
                  total={leads.created}
                  of="closed, outcome not recorded"
                />
              </li>

              <li>
                <Share count={leads.open} total={leads.created} of="still open" />
              </li>

            </Group>

            <Group
              title="Won value"
              headline={
                metrics.won_value.length === 0
                  ? "No value entered"
                  : metrics.won_value
                      .map((entry) =>
                        formatMoney(entry.total_minor, entry.currency)
                      )
                      .join(" + ")
              }
            >

              {metrics.won_value.map((entry) => (

                <li key={entry.currency}>
                  {formatMoney(entry.total_minor, entry.currency)} from{" "}
                  {entry.leads} won lead{entry.leads === 1 ? "" : "s"}
                </li>

              ))}

              <li>
                {leads.won_without_value === 0
                  ? "Every won lead has a value."
                  : `${leads.won_without_value} of ${leads.won} won ` +
                    `lead${leads.won === 1 ? "" : "s"} ` +
                    (leads.won_without_value === 1
                      ? "has no value entered and is"
                      : "have no value entered and are") +
                    " not in the total."}
              </li>

              <li>Values are entered by your team.</li>

            </Group>

            <Group
              title="First response"
              headline={
                formatDuration(metrics.first_response.median_seconds) ??
                "No responses yet"
              }
            >

              <li>
                {metrics.first_response.median_seconds === null
                  ? "No lead in this period has a response recorded."
                  : "Median time from a lead arriving to the first " +
                    "contact attempt or status change."}
              </li>

              <li>
                <Share
                  count={metrics.first_response.responded}
                  total={leads.created}
                  of="leads have a response"
                />
              </li>

              <li>
                {metrics.first_response.not_yet} still waiting (not
                in the median)
              </li>

            </Group>

            <Group
              title="Support tickets"
              headline={`${metrics.tickets.created} received`}
            >

              <li>
                <Share
                  count={metrics.tickets.resolved}
                  total={metrics.tickets.created}
                  of="resolved"
                />
              </li>

              <li>
                <Share
                  count={metrics.tickets.open}
                  total={metrics.tickets.created}
                  of="still open"
                />
              </li>

            </Group>

            <Group
              title="Owner alerts"
              headline={`${metrics.alerts.created} queued`}
            >

              <li>
                <Share
                  count={metrics.alerts.delivered}
                  total={metrics.alerts.created}
                  of="confirmed delivered"
                />
              </li>

              <li>
                {metrics.alerts.sent_unconfirmed} sent, delivery not
                confirmed
              </li>

              <li>{metrics.alerts.waiting} waiting to send</li>

              <li>
                {metrics.alerts.needs_review} failed, bounced or
                unknown
              </li>

            </Group>

            <Group
              title="Follow-ups right now"
              headline={`${metrics.tasks_now.open} open`}
            >

              <li>
                <Share
                  count={metrics.tasks_now.overdue}
                  total={metrics.tasks_now.open}
                  of="overdue"
                />
              </li>

              <li>As of now, whatever the period.</li>

            </Group>

          </div>

        </>

      )}

    </section>

  );

}
