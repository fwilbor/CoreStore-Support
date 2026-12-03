// ==========================================
// CORESTORE SUPPORT v0.7
// Knowledge gaps (IMP-017, v0.7 step 6)
// ==========================================
//
// Questions customers asked that the assistant
// could not answer. The same question asked again
// is counted on one gap. A gap is marked answered
// by naming the published document that answers
// it, or by writing a draft answer: publishing
// that draft marks the gap answered.

import { useState } from "react";

import {
  AlertCircle,
  FilePen,
  MessageCircleQuestion,
} from "lucide-react";


const STATUS_LABELS = {
  open: "Open",
  resolved: "Answered",
  dismissed: "Dismissed",
};

function formatDate(value) {

  const date = new Date(value);

  return Number.isNaN(date.getTime())
    ? ""
    : date.toLocaleString(undefined, {
        dateStyle: "medium",
        timeStyle: "short",
      });

}

function timesAsked(gap) {

  return gap.occurrence_count ?? 1;

}

function lastAsked(gap) {

  return gap.last_seen_at ?? gap.created_at;

}

// Open gaps first, the most asked at the top.
function inOrder(gaps) {

  return [...gaps].sort((a, b) => {

    if ((a.status === "open") !== (b.status === "open")) {
      return a.status === "open" ? -1 : 1;
    }

    if (a.status === "open" && timesAsked(a) !== timesAsked(b)) {
      return timesAsked(b) - timesAsked(a);
    }

    return lastAsked(b).localeCompare(lastAsked(a));

  });

}


// ==========================================
// ONE GAP
// ==========================================

function GapCard({
  gap,
  publishedDocuments,
  waitingDraft,
  canDraft,
  busy,
  onSave,
  onDraftAnswer,
  onOpenKnowledge,
}) {

  const [documentId, setDocumentId] = useState("");

  // Gaps recorded before migration 012 have no
  // count and cannot be linked to a document.
  const linkable = gap.last_seen_at != null;

  const linked = gap.linked_document;

  const count = timesAsked(gap);

  return (

    <article className="admin-record">

      <div className="admin-record-heading">

        <div>
          <h3>{gap.question}</h3>
          <p>Topic: {gap.category}</p>
        </div>

        <span className="admin-status" data-status={gap.status}>
          {STATUS_LABELS[gap.status] ?? gap.status}
        </span>

      </div>

      <p className="admin-record-date">
        {count > 1
          ? `Asked ${count} times · first ${formatDate(gap.created_at)} ` +
            `· last ${formatDate(lastAsked(gap))}`
          : `Asked once · ${formatDate(gap.created_at)}`}
      </p>

      {gap.status === "resolved" && linked && (

        <p className="gap-answer">
          Answered by <strong>{linked.title}</strong> ({linked.ref}
          {gap.linked_document_version
            ? `, version ${gap.linked_document_version}`
            : ""}
          ).
          {linked.status !== "published" &&
            " That document is no longer published, so " +
            "customers are not getting this answer."}
          {linked.status === "published" &&
            gap.linked_document_version &&
            linked.version !== gap.linked_document_version &&
            ` The document has changed since: it is now version ${linked.version}.`}
        </p>

      )}

      {gap.status === "resolved" && !linked && (
        <p className="admin-form-note">
          Marked as answered without naming a document.
        </p>
      )}

      {gap.status === "open" && waitingDraft && (

        <p className="admin-form-note">
          A draft answer, "{waitingDraft.title}", is waiting
          for approval. Publishing it marks this question
          as answered.
        </p>

      )}

      {gap.status === "open" && linkable && (

        <div className="gap-link">

          <label>
            Answered by
            <select
              value={documentId}
              onChange={(event) => setDocumentId(event.target.value)}
              disabled={busy || publishedDocuments.length === 0}
            >
              <option value="">
                {publishedDocuments.length === 0
                  ? "No published documents yet"
                  : "Choose a published document"}
              </option>
              {publishedDocuments.map((document) => (
                <option key={document.id} value={document.id}>
                  {document.title} ({document.ref})
                </option>
              ))}
            </select>
          </label>

          <button
            type="button"
            className="contact-secondary"
            onClick={() =>
              onSave(gap, {
                status: "resolved",
                linked_document_id: documentId,
              })
            }
            disabled={busy || !documentId}
          >
            Mark as answered
          </button>

        </div>

      )}

      <div className="admin-form-actions">

        {gap.status === "open" && !linkable && (
          <button
            type="button"
            className="contact-secondary"
            onClick={() => onSave(gap, { status: "resolved" })}
            disabled={busy}
          >
            Added to knowledge base
          </button>
        )}

        {gap.status === "open" && waitingDraft && (
          <button
            type="button"
            className="contact-secondary"
            onClick={onOpenKnowledge}
            disabled={busy}
          >
            Open the draft
          </button>
        )}

        {gap.status === "open" && canDraft && !waitingDraft && (
          <button
            type="button"
            className="contact-secondary"
            onClick={() => onDraftAnswer(gap)}
            disabled={busy}
          >
            <FilePen size={15} />
            Draft an answer
          </button>
        )}

        {gap.status === "open" && (
          <button
            type="button"
            className="contact-secondary"
            onClick={() => onSave(gap, { status: "dismissed" })}
            disabled={busy}
          >
            Dismiss
          </button>
        )}

        {gap.status !== "open" && (
          <button
            type="button"
            className="contact-secondary"
            onClick={() => onSave(gap, { status: "open" })}
            disabled={busy}
          >
            Reopen
          </button>
        )}

      </div>

    </article>

  );

}


// ==========================================
// KNOWLEDGE GAPS TAB
// ==========================================

export default function KnowledgeGaps({
  gaps,
  unavailable,
  documents,
  drafts,
  canDraft,
  busy,
  onSave,
  onDraftAnswer,
  onOpenKnowledge,
}) {

  const publishedDocuments = documents
    .filter((document) => document.status === "published")
    .sort((a, b) => a.title.localeCompare(b.title));

  const ordered = inOrder(gaps);

  // The most asked open questions, at a glance.
  const mostAsked = ordered
    .filter((gap) => gap.status === "open" && timesAsked(gap) > 1)
    .slice(0, 5);

  return (

    <section className="admin-records">

      <h2>Knowledge gaps</h2>

      <p>
        Questions customers asked that your assistant
        could not answer. Add the missing information
        to your knowledge base, then mark the question
        as answered by the document that covers it.
      </p>

      {unavailable && (

        <div className="error-notice" role="alert">
          <AlertCircle size={20} />
          <span>
            Knowledge gaps could not be loaded. Check
            that database migration 003 has been applied.
          </span>
        </div>

      )}

      {!unavailable && gaps.length === 0 && (

        <div className="admin-empty-state">
          <MessageCircleQuestion size={30} />
          <p>No unanswered questions recorded yet.</p>
        </div>

      )}

      {mostAsked.length > 0 && (

        <section className="admin-gap-summary">

          <h3>Most asked open questions</h3>

          <ol>
            {mostAsked.map((gap) => (
              <li key={gap.id}>
                <span>{gap.question}</span>
                <strong aria-label={`Asked ${timesAsked(gap)} times`}>
                  {timesAsked(gap)}×
                </strong>
              </li>
            ))}
          </ol>

        </section>

      )}

      {ordered.map((gap) => (

        <GapCard
          key={gap.id}
          gap={gap}
          publishedDocuments={publishedDocuments}
          waitingDraft={drafts.find((draft) => draft.gap_id === gap.id)}
          canDraft={canDraft}
          busy={busy}
          onSave={onSave}
          onDraftAnswer={onDraftAnswer}
          onOpenKnowledge={onOpenKnowledge}
        />

      ))}

    </section>

  );

}
