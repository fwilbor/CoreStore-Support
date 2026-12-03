// ==========================================
// CORESTORE SUPPORT
// Follow-up task for a lead or ticket (v0.7 step 3)
// ==========================================
//
// The database creates one follow-up with every
// lead and ticket, due within the business's
// working hours. Any member can mark it done or
// reopen it. Working the lead or ticket (changing
// its status) also completes it.

import { useState } from "react";

import { CalendarClock, Check, RotateCcw } from "lucide-react";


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


export default function FollowUpTask({ task, busy, onChange }) {

  // The time this card was first shown. Refreshing
  // the records shows it again.
  const [shownAt] = useState(() => Date.now());

  if (!task) return null;

  const open =
    task.status === "pending" || task.status === "in_progress";

  const overdue =
    open && new Date(task.due_at).getTime() < shownAt;

  return (

    <div
      className={
        "follow-up" +
        (overdue ? " follow-up-overdue" : "") +
        (open ? "" : " follow-up-closed")
      }
    >

      <CalendarClock size={16} aria-hidden="true" />

      <span>

        {open && (overdue ? "Follow-up overdue: was due " : "Follow up by ")}

        {open && formatWhen(task.due_at)}

        {task.status === "done" &&
          `Followed up ${formatWhen(task.completed_at)}`}

        {task.status === "cancelled" && "Follow-up cancelled"}

      </span>

      <button
        type="button"
        className="follow-up-action"
        disabled={busy}
        onClick={() => onChange(task.id, open ? "done" : "pending")}
      >
        {open
          ? <><Check size={14} aria-hidden="true" /> Mark done</>
          : <><RotateCcw size={14} aria-hidden="true" /> Reopen</>}
      </button>

    </div>

  );

}
