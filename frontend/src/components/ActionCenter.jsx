// ==========================================
// CORESTORE SUPPORT
// Action Center (v0.7 step 5)
// ==========================================
//
// Every open follow-up for the business, the most
// urgent first: overdue ones, then by when they are
// due. Each names the lead or ticket it is about.

import { useState } from "react";

import {
  AlertCircle,
  CalendarClock,
  Check,
  ListChecks,
} from "lucide-react";

import { memberName } from "../services/leadStatuses";


function formatWhen(value) {

  const date = new Date(value);

  if (!value || Number.isNaN(date.getTime())) {
    return "time unavailable";
  }

  return date.toLocaleString([], {
    weekday: "short",
    day: "numeric",
    month: "short",
    hour: "numeric",
    minute: "2-digit",
  });

}


const FILTERS = [
  { value: "all", label: "Everyone's" },
  { value: "mine", label: "Assigned to me" },
  { value: "unassigned", label: "Unassigned" },
];


export default function ActionCenter({
  tasks,
  unavailable,
  members,
  userId,
  busy,
  onDone,
  onOpen,
}) {

  const [filter, setFilter] = useState("all");

  // The time this list was first shown. Refreshing
  // the records shows it again.
  const [shownAt] = useState(() => Date.now());

  const filters = userId
    ? FILTERS
    : FILTERS.filter((option) => option.value !== "mine");

  const shown = tasks
    .filter((task) => {

      const assignee = task.subject?.assignee_id ?? null;

      if (filter === "mine") return assignee === userId;

      if (filter === "unassigned") return assignee === null;

      return true;

    })
    .sort(
      (first, second) =>
        new Date(first.due_at) - new Date(second.due_at)
    );

  const isOverdue = (task) =>
    new Date(task.due_at).getTime() < shownAt;

  const overdueCount = shown.filter(isOverdue).length;

  return (

    <section className="admin-records">

      <h2>Action Center</h2>

      <p>
        Follow-ups that are still open, the most urgent first.
        Working a lead or ticket completes its follow-up.
      </p>

      {unavailable && (

        <div className="error-notice" role="alert">

          <AlertCircle size={20} />

          <span>
            Follow-ups could not be loaded. Check that database
            migrations 009 and 011 have been applied.
          </span>

        </div>

      )}

      {!unavailable && (

        <div className="action-center-bar">

          <label>

            Show

            <select
              value={filter}
              onChange={(event) => setFilter(event.target.value)}
            >

              {filters.map((option) => (
                <option key={option.value} value={option.value}>
                  {option.label}
                </option>
              ))}

            </select>

          </label>

          <span role="status">
            {shown.length} open
            {overdueCount > 0 && (
              <strong className="follow-up-overdue">
                {" "}· {overdueCount} overdue
              </strong>
            )}
          </span>

        </div>

      )}

      {!unavailable && shown.length === 0 && (

        <div className="admin-empty-state">

          <ListChecks size={30} />

          <p>
            {tasks.length === 0
              ? "Nothing is waiting for a follow-up."
              : "No follow-ups match this filter."}
          </p>

        </div>

      )}

      {shown.map((task) => {

        const subject = task.subject;

        const overdue = isOverdue(task);

        const kind = task.lead_id ? "lead" : "ticket";

        return (

          <article
            key={task.id}
            className={
              "admin-record action-task" +
              (overdue ? " action-task-overdue" : "")
            }
          >

            <div className="admin-record-heading">

              <div>

                <h3>
                  {subject?.title ??
                    `A ${kind} that could not be loaded`}
                </h3>

                <p>
                  {kind === "lead" ? "Lead" : "Support ticket"}
                  {" · "}
                  {memberName(members, subject?.assignee_id)}
                </p>

              </div>

              <span
                className={
                  "admin-status" + (overdue ? " alert-failed" : "")
                }
              >
                {overdue ? "Overdue" : "Due"}
              </span>

            </div>

            <p
              className={
                "follow-up" + (overdue ? " follow-up-overdue" : "")
              }
            >

              <CalendarClock size={16} aria-hidden="true" />

              <span>
                {overdue ? "Was due " : "Follow up by "}
                {formatWhen(task.due_at)}
              </span>

            </p>

            <div className="admin-form-actions">

              {subject && (

                <button
                  type="button"
                  className="contact-secondary"
                  disabled={busy}
                  onClick={() => onOpen(kind, subject.id)}
                >
                  Open {kind}
                </button>

              )}

              <button
                type="button"
                className="contact-secondary"
                disabled={busy}
                onClick={() => onDone(task)}
              >
                <Check size={14} aria-hidden="true" /> Mark done
              </button>

            </div>

          </article>

        );

      })}

    </section>

  );

}
