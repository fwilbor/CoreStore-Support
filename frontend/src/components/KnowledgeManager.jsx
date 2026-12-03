// ==========================================
// CORESTORE SUPPORT v0.7
// Knowledge Base management
// ==========================================
//
// The documents the assistant answers from.
//
// Any member can write a draft: a new document or
// a change to an existing one. A draft never
// reaches customers. Owners and administrators
// review it, try a test question against it, and
// publish it. They can also edit a document
// directly, and roll one back to an earlier
// version from its history (v0.7 step 6).

import { useEffect, useState } from "react";

import {
  AlertCircle,
  BookOpen,
  FilePen,
  History,
  Pencil,
  Plus,
} from "lucide-react";

import { memberName } from "../services/leadStatuses";


const CATEGORIES = [
  { value: "general", label: "General" },
  { value: "services", label: "Services" },
  { value: "pricing", label: "Pricing" },
  { value: "onboarding", label: "Onboarding" },
  { value: "privacy", label: "Privacy" },
  { value: "support", label: "Support" },
  { value: "other", label: "Other" },
];

const STATUSES = [
  { value: "published", label: "Published" },
  { value: "draft", label: "Draft" },
  { value: "archived", label: "Archived" },
];

const EMPTY_DOCUMENT = {
  title: "",
  category: "general",
  keywords: [],
  content: "",
  status: "published",
};

function labelFor(value, options) {

  return options.find(
    (option) => option.value === value
  )?.label || value;

}

function formatDate(value) {

  const date = new Date(value);

  return Number.isNaN(date.getTime())
    ? ""
    : date.toLocaleString(undefined, {
        dateStyle: "medium",
        timeStyle: "short",
      });

}

function authorName(members, userId) {

  return userId ? memberName(members, userId) : "The team";

}

// "hours, opening times" -> ["hours", "opening times"]
function parseKeywords(text) {

  return [
    ...new Set(
      text
        .split(",")
        .map((keyword) => keyword.trim().slice(0, 40))
        .filter(Boolean)
    ),
  ].slice(0, 20);

}


// ==========================================
// TRY A QUESTION
// ==========================================
// Asks the assistant a test question as if the
// wording were published. Nothing is saved and
// customers are not affected.

function TestQuestion({ wording, documentId, disabled, onPreview }) {

  const [question, setQuestion] = useState("");

  const [state, setState] = useState("idle");

  const [result, setResult] = useState(null);

  const [problem, setProblem] = useState("");

  const ready =
    wording.title.trim() && wording.content.trim();

  async function ask() {

    if (!question.trim() || !ready || state === "loading") return;

    setState("loading");

    setResult(null);

    setProblem("");

    try {

      const answer = await onPreview({
        question: question.trim(),
        title: wording.title.trim(),
        category: wording.category,
        keywords: wording.keywords,
        content: wording.content.trim(),
        ...(documentId ? { document_id: documentId } : {}),
      });

      setResult(answer);

      setState("idle");

    } catch (error) {

      setProblem(
        error.status === 429
          ? "Too many test questions. Wait a few minutes, then try again."
          : "The test question could not be answered. Try again."
      );

      setState("idle");

    }

  }

  return (

    <div className="knowledge-test admin-form">

      <label>
        Try a question
        <input
          type="text"
          value={question}
          onChange={(event) => setQuestion(event.target.value)}
          onKeyDown={(event) => {
            if (event.key === "Enter") {
              event.preventDefault();
              ask();
            }
          }}
          maxLength={500}
          placeholder="A question a customer might ask"
          disabled={disabled || state === "loading"}
        />
        <small>
          See how the assistant would answer with this
          wording. Customers are not affected and nothing
          is saved.
        </small>
      </label>

      <div className="admin-form-actions">
        <button
          type="button"
          className="contact-secondary"
          onClick={ask}
          disabled={
            disabled ||
            state === "loading" ||
            !question.trim() ||
            !ready
          }
        >
          {state === "loading" ? "Asking..." : "Ask the assistant"}
        </button>
      </div>

      <div aria-live="polite">

        {problem && (
          <p className="knowledge-test-problem" role="alert">
            {problem}
          </p>
        )}

        {result && (

          <div className="knowledge-test-result">

            <p className="knowledge-test-answer">{result.answer}</p>

            <p className="admin-record-date">
              {result.sources.length > 0
                ? "Answered from: " +
                  result.sources
                    .map((source) =>
                      source.is_draft
                        ? `${source.title} (this wording)`
                        : `${source.title} (${source.ref})`
                    )
                    .join(", ")
                : "Answered without using a document."}
            </p>

            {!result.draft_used && (
              <p className="admin-form-note">
                {result.draft_matched
                  ? "The assistant read this wording but did " +
                    "not use it for this answer."
                  : "This wording was not matched to the " +
                    "question. Add keywords a customer would " +
                    "use, or try another question."}
              </p>
            )}

          </div>

        )}

      </div>

    </div>

  );

}


// ==========================================
// ADD / EDIT FORM
// ==========================================
// mode "document": an owner or administrator
// edits a document directly (and may save the
// change as a draft instead).
// mode "draft": the wording of a draft.

function DocumentForm({
  document,
  documentId,
  mode,
  canSaveDraft,
  busy,
  onSave,
  onSaveDraft,
  onPreview,
  onCancel,
}) {

  const [title, setTitle] = useState(document.title);

  const [category, setCategory] = useState(document.category);

  const [keywords, setKeywords] = useState(
    document.keywords.join(", ")
  );

  const [content, setContent] = useState(document.content);

  const [status, setStatus] = useState(
    document.status ?? "published"
  );

  const wording = {
    title: title.trim(),
    category,
    keywords: parseKeywords(keywords),
    content: content.trim(),
  };

  const incomplete = !title.trim() || !content.trim();

  async function submit(event) {

    event.preventDefault();

    if (mode === "draft") {
      await onSaveDraft(wording);
    } else {
      await onSave({ ...wording, status });
    }

  }

  return (

    <form className="admin-form" onSubmit={submit}>

      <label>
        Title
        <input
          type="text"
          value={title}
          onChange={(event) => setTitle(event.target.value)}
          maxLength={150}
          disabled={busy}
          required
        />
      </label>

      <div className="admin-form-row">

        <label>
          Topic
          <select
            value={category}
            onChange={(event) => setCategory(event.target.value)}
            disabled={busy}
          >
            {CATEGORIES.map((option) => (
              <option key={option.value} value={option.value}>
                {option.label}
              </option>
            ))}
          </select>
        </label>

        {mode === "document" && (

          <label>
            Status
            <select
              value={status}
              onChange={(event) => setStatus(event.target.value)}
              disabled={busy}
            >
              {STATUSES.map((option) => (
                <option key={option.value} value={option.value}>
                  {option.label}
                </option>
              ))}
            </select>
          </label>

        )}

      </div>

      <label>
        Keywords
        <input
          type="text"
          value={keywords}
          onChange={(event) => setKeywords(event.target.value)}
          placeholder="hours, opening times, weekend"
          disabled={busy}
        />
        <small>
          Words customers are likely to use, separated by
          commas. Up to 20.
        </small>
      </label>

      <label>
        What the assistant should know
        <textarea
          value={content}
          onChange={(event) => setContent(event.target.value)}
          maxLength={4000}
          rows={6}
          disabled={busy}
          required
        />
        <small>
          Write only what is true today. The assistant
          repeats this to customers.
        </small>
      </label>

      {onPreview && (
        <TestQuestion
          wording={wording}
          documentId={documentId}
          disabled={busy}
          onPreview={onPreview}
        />
      )}

      <div className="admin-form-actions">

        <button
          type="submit"
          className="contact-action"
          disabled={busy || incomplete}
        >
          {busy
            ? "Saving..."
            : mode === "draft"
              ? "Save draft"
              : "Save document"}
        </button>

        {mode === "document" && canSaveDraft && (
          <button
            type="button"
            className="contact-secondary"
            onClick={() => onSaveDraft(wording)}
            disabled={busy || incomplete}
          >
            Save as draft
          </button>
        )}

        <button
          type="button"
          className="contact-secondary"
          onClick={onCancel}
          disabled={busy}
        >
          Cancel
        </button>

      </div>

      {mode === "document" && (
        <p className="admin-form-note">
          "Save document" takes effect straight away
          {canSaveDraft
            ? ". \"Save as draft\" keeps the change " +
              "away from customers until it is published."
            : "."}
        </p>
      )}

    </form>

  );

}


// ==========================================
// REVIEW A DRAFT
// ==========================================
// What would change, a test question, and the
// decision.

const COMPARED = [
  { field: "title", label: "Title" },
  { field: "category", label: "Topic" },
  { field: "keywords", label: "Keywords" },
  { field: "content", label: "What the assistant should know" },
];

function shown(field, value) {

  if (field === "category") return labelFor(value, CATEGORIES);

  if (field === "keywords") {
    return value.length > 0 ? value.join(", ") : "None";
  }

  return value;

}

function DraftReview({
  draft,
  document,
  canPublish,
  canDiscard,
  busy,
  onPublish,
  onEdit,
  onDiscard,
  onPreview,
  onClose,
}) {

  const changed = document
    ? COMPARED.filter(
        ({ field }) =>
          shown(field, document[field]) !== shown(field, draft[field])
      )
    : COMPARED;

  const moved =
    document &&
    Number.isInteger(draft.base_version) &&
    document.version !== draft.base_version;

  return (

    <div className="knowledge-review">

      {moved && (
        <p className="knowledge-review-warning" role="status">
          The published document has changed since this
          draft was started. Check the comparison below
          before publishing: publishing replaces the
          current wording with the draft.
        </p>
      )}

      {document && document.status !== "published" && (
        <p className="admin-form-note">
          This document is not published at the moment.
          Publishing the draft publishes the document.
        </p>
      )}

      {document && changed.length === 0 && (
        <p className="admin-form-note">
          This draft is the same as the published wording.
        </p>
      )}

      <dl className="knowledge-compare">

        {changed.map(({ field, label }) => (

          <div key={field}>

            <dt>{label}</dt>

            {document && (
              <dd className="knowledge-compare-before">
                <span>Published now</span>
                {shown(field, document[field])}
              </dd>
            )}

            <dd className="knowledge-compare-after">
              <span>{document ? "Draft" : "New"}</span>
              {shown(field, draft[field])}
            </dd>

          </div>

        ))}

      </dl>

      <TestQuestion
        wording={draft}
        documentId={draft.document_id}
        disabled={busy}
        onPreview={onPreview}
      />

      <div className="admin-form-actions">

        {canPublish && (
          <button
            type="button"
            className="contact-action"
            onClick={onPublish}
            disabled={busy}
          >
            {busy ? "Working..." : "Publish"}
          </button>
        )}

        <button
          type="button"
          className="contact-secondary"
          onClick={onEdit}
          disabled={busy}
        >
          <Pencil size={15} />
          Edit draft
        </button>

        {canDiscard && (
          <button
            type="button"
            className="contact-secondary admin-danger"
            onClick={onDiscard}
            disabled={busy}
          >
            Discard draft
          </button>
        )}

        <button
          type="button"
          className="contact-secondary"
          onClick={onClose}
          disabled={busy}
        >
          Close
        </button>

      </div>

      {!canPublish && (
        <p className="admin-form-note">
          An owner or administrator publishes drafts.
        </p>
      )}

    </div>

  );

}


// ==========================================
// HISTORY AND ROLLBACK
// ==========================================

function DocumentHistory({
  document,
  versions,
  members,
  canRestore,
  busy,
  onRestore,
}) {

  if (versions === "loading") {
    return <p className="admin-form-note">Loading history...</p>;
  }

  if (versions === "failed") {
    return (
      <p className="knowledge-test-problem" role="alert">
        The history could not be loaded. Try again.
      </p>
    );
  }

  if (versions.length === 0) {
    return (
      <p className="admin-form-note">
        This document has not been changed since it was
        added, so there is no earlier version.
      </p>
    );
  }

  return (

    <ol className="knowledge-history">

      {versions.map((earlier) => (

        <li key={earlier.version}>

          <strong>
            Version {earlier.version} ·{" "}
            {labelFor(earlier.status, STATUSES)}
          </strong>

          <span className="admin-record-date">
            {formatDate(earlier.valid_from)} to{" "}
            {formatDate(earlier.valid_to)}
            {earlier.updated_by
              ? ` · ${authorName(members, earlier.updated_by)}`
              : ""}
          </span>

          <p className="knowledge-history-title">{earlier.title}</p>

          <p className="admin-record-description">
            {earlier.content}
          </p>

          {canRestore && earlier.status === "published" && (
            <div className="admin-form-actions">
              <button
                type="button"
                className="contact-secondary"
                onClick={() => onRestore(earlier.version)}
                disabled={busy}
              >
                Restore version {earlier.version}
              </button>
            </div>
          )}

          {canRestore && earlier.status !== "published" && (
            <p className="admin-form-note">
              Not published at the time, so it cannot be
              restored.
            </p>
          )}

        </li>

      ))}

      <li className="admin-form-note">
        Restoring publishes that wording again as version{" "}
        {document.version + 1}. Nothing is deleted.
      </li>

    </ol>

  );

}


// ==========================================
// KNOWLEDGE BASE TAB
// ==========================================

export default function KnowledgeManager({
  documents,
  drafts,
  draftsAvailable,
  unavailable,
  canEdit,
  busy,
  members,
  userId,
  draftSeed,
  onDraftSeedUsed,
  onCreate,
  onUpdate,
  onSaveDraft,
  onDiscardDraft,
  onPublishDraft,
  onLoadVersions,
  onRollback,
  onPreview,
}) {

  // What is open: null, or one of
  //   { kind: "new" }                 add a document
  //   { kind: "new-draft" }           draft a new document
  //   { kind: "edit", id }            edit a document
  //   { kind: "draft-change", id }    draft a change to a document
  //   { kind: "review", id }          review a draft
  //   { kind: "edit-draft", id }      edit a draft
  //   { kind: "history", id }         a document's history
  // The question a new draft is being written for
  // (from the Knowledge Gaps tab), taken once when
  // the tab opens.
  const [seed, setSeed] = useState(
    draftsAvailable ? draftSeed : null
  );

  const [open, setOpen] = useState(
    seed ? { kind: "new-draft" } : null
  );

  useEffect(() => {

    if (draftSeed) onDraftSeedUsed();

    // Once, when the tab opens.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // Earlier versions of the document whose history
  // is open: "loading", "failed" or a list.
  const [versions, setVersions] = useState("loading");

  const published = documents.filter(
    (document) => document.status === "published"
  ).length;

  const draftFor = (documentId) =>
    drafts.find((draft) => draft.document_id === documentId);

  const documentFor = (draft) =>
    draft.document_id
      ? documents.find((document) => document.id === draft.document_id)
      : null;

  const isOpen = (kind, id) =>
    open?.kind === kind && (id === undefined || open.id === id);

  function close() {

    setOpen(null);

    setSeed(null);

  }

  async function saveDocument(document, values) {

    const saved = document
      ? await onUpdate(document.id, values, document.version)
      : await onCreate(values);

    if (saved) close();

  }

  async function saveDraft(draft, values, extra = {}) {

    const saved = await onSaveDraft(draft, { ...values, ...extra });

    if (saved) close();

  }

  async function showHistory(document) {

    setOpen({ kind: "history", id: document.id });

    setVersions("loading");

    const loaded = await onLoadVersions(document.id);

    setVersions(loaded ?? "failed");

  }

  async function restore(document, version) {

    const restored = await onRollback(document, version);

    if (restored) close();

  }

  async function publish(draft) {

    const done = await onPublishDraft(
      draft,
      documentFor(draft)?.version
    );

    if (done) close();

  }

  async function discard(draft) {

    const done = await onDiscardDraft(draft);

    if (done) close();

  }

  const adding = isOpen("new") || isOpen("new-draft");

  return (

    <section className="admin-records">

      <h2>Knowledge base</h2>

      <p>
        What your assistant knows about your business.
        It answers customers only from published
        documents. {published} of {documents.length}{" "}
        published.
      </p>

      {unavailable && (

        <div className="error-notice" role="alert">
          <AlertCircle size={20} />
          <span>
            The knowledge base could not be loaded. Check
            that database migration 005 has been applied.
          </span>
        </div>

      )}

      {!unavailable && !canEdit && (

        <p className="admin-form-note">
          {draftsAvailable
            ? "You can write drafts. An owner or " +
              "administrator publishes them."
            : "Only owners and administrators can change " +
              "the knowledge base."}
        </p>

      )}

      {!unavailable && !adding && (canEdit || draftsAvailable) && (

        <div className="admin-form-actions">

          {canEdit && (
            <button
              type="button"
              className="contact-action"
              onClick={() => setOpen({ kind: "new" })}
              disabled={busy}
            >
              <Plus size={16} />
              Add document
            </button>
          )}

          {draftsAvailable && (
            <button
              type="button"
              className={canEdit ? "contact-secondary" : "contact-action"}
              onClick={() => setOpen({ kind: "new-draft" })}
              disabled={busy}
            >
              <FilePen size={16} />
              Draft a document
            </button>
          )}

        </div>

      )}

      {isOpen("new") && (

        <article className="admin-record">
          <h3>New document</h3>
          <DocumentForm
            document={EMPTY_DOCUMENT}
            mode="document"
            canSaveDraft={draftsAvailable}
            busy={busy}
            onSave={(values) => saveDocument(null, values)}
            onSaveDraft={(values) => saveDraft(null, values)}
            onPreview={draftsAvailable ? onPreview : null}
            onCancel={close}
          />
        </article>

      )}

      {isOpen("new-draft") && (

        <article className="admin-record">
          <h3>New draft</h3>
          {seed && (
            <p className="admin-form-note">
              Answering the question: "{seed.question}"
              Publishing this draft marks the question as
              answered.
            </p>
          )}
          <DocumentForm
            document={{
              ...EMPTY_DOCUMENT,
              ...(seed
                ? {
                    title: seed.title,
                    category: seed.category,
                  }
                : {}),
            }}
            mode="draft"
            busy={busy}
            onSaveDraft={(values) =>
              saveDraft(
                null,
                values,
                seed ? { gap_id: seed.gap_id } : {}
              )
            }
            onPreview={onPreview}
            onCancel={close}
          />
        </article>

      )}

      {/* Drafts waiting for approval */}

      {draftsAvailable && drafts.length > 0 && (

        <section
          className="knowledge-drafts"
          aria-labelledby="knowledge-drafts-heading"
        >

          <h3 id="knowledge-drafts-heading">
            Waiting for approval ({drafts.length})
          </h3>

          <p className="admin-form-note">
            Customers do not see a draft until it is
            published.
          </p>

          {drafts.map((draft) => {

            const document = documentFor(draft);

            return (

              <article key={draft.id} className="admin-record">

                <div className="admin-record-heading">

                  <div>
                    <h4>{draft.title}</h4>
                    <p>
                      {document
                        ? `Change to ${document.ref}`
                        : "New document"}{" "}
                      · {labelFor(draft.category, CATEGORIES)}
                      {draft.gap_id ? " · Answers a customer question" : ""}
                    </p>
                  </div>

                  <span className="admin-status" data-status="draft">
                    Draft
                  </span>

                </div>

                <p className="admin-record-date">
                  Written by {authorName(members, draft.author_id)} ·
                  last changed {formatDate(draft.updated_at)}
                </p>

                {isOpen("review", draft.id) && (
                  <DraftReview
                    draft={draft}
                    document={document}
                    canPublish={canEdit}
                    canDiscard={
                      canEdit ||
                      (userId !== null && draft.author_id === userId)
                    }
                    busy={busy}
                    onPublish={() => publish(draft)}
                    onEdit={() =>
                      setOpen({ kind: "edit-draft", id: draft.id })
                    }
                    onDiscard={() => discard(draft)}
                    onPreview={onPreview}
                    onClose={close}
                  />
                )}

                {isOpen("edit-draft", draft.id) && (
                  <DocumentForm
                    document={draft}
                    documentId={draft.document_id}
                    mode="draft"
                    busy={busy}
                    onSaveDraft={(values) => saveDraft(draft, values)}
                    onPreview={onPreview}
                    onCancel={close}
                  />
                )}

                {!isOpen("review", draft.id) &&
                  !isOpen("edit-draft", draft.id) && (

                  <>

                    <p className="admin-record-description">
                      {draft.content}
                    </p>

                    <div className="admin-form-actions">
                      <button
                        type="button"
                        className="contact-secondary"
                        onClick={() =>
                          setOpen({ kind: "review", id: draft.id })
                        }
                        disabled={busy}
                      >
                        {canEdit ? "Review and publish" : "Review"}
                      </button>
                    </div>

                  </>

                )}

              </article>

            );

          })}

        </section>

      )}

      {!unavailable && documents.length === 0 && !adding && (

        <div className="admin-empty-state">
          <BookOpen size={30} />
          <p>
            No knowledge documents yet. Until you add
            some, the assistant can only answer from
            your business profile.
          </p>
        </div>

      )}

      {documents.map((document) => {

        const waiting = draftsAvailable
          ? draftFor(document.id)
          : null;

        return (

          <article key={document.id} className="admin-record">

            <div className="admin-record-heading">

              <div>
                <h3>{document.title}</h3>
                <p>
                  {document.ref} ·{" "}
                  {labelFor(document.category, CATEGORIES)} ·
                  Version {document.version}
                </p>
              </div>

              <span
                className="admin-status"
                data-status={document.status}
              >
                {labelFor(document.status, STATUSES)}
              </span>

            </div>

            {isOpen("edit", document.id) && (

              <DocumentForm
                document={document}
                documentId={document.id}
                mode="document"
                canSaveDraft={draftsAvailable && !waiting}
                busy={busy}
                onSave={(values) => saveDocument(document, values)}
                onSaveDraft={(values) =>
                  saveDraft(null, values, { document_id: document.id })
                }
                onPreview={draftsAvailable ? onPreview : null}
                onCancel={close}
              />

            )}

            {isOpen("draft-change", document.id) && (

              <DocumentForm
                document={document}
                documentId={document.id}
                mode="draft"
                busy={busy}
                onSaveDraft={(values) =>
                  saveDraft(null, values, { document_id: document.id })
                }
                onPreview={onPreview}
                onCancel={close}
              />

            )}

            {!isOpen("edit", document.id) &&
              !isOpen("draft-change", document.id) && (

              <>

                <p className="admin-record-description">
                  {document.content}
                </p>

                {document.keywords.length > 0 && (
                  <p className="admin-record-date">
                    Keywords: {document.keywords.join(", ")}
                  </p>
                )}

                {waiting && (
                  <p className="admin-form-note">
                    A draft change is waiting for approval.
                    Customers still get the wording above.
                  </p>
                )}

                <div className="admin-form-actions">

                  {canEdit && (
                    <button
                      type="button"
                      className="contact-secondary"
                      onClick={() =>
                        setOpen({ kind: "edit", id: document.id })
                      }
                      disabled={busy}
                    >
                      <Pencil size={15} />
                      Edit
                    </button>
                  )}

                  {!canEdit && draftsAvailable && !waiting && (
                    <button
                      type="button"
                      className="contact-secondary"
                      onClick={() =>
                        setOpen({ kind: "draft-change", id: document.id })
                      }
                      disabled={busy}
                    >
                      <FilePen size={15} />
                      Draft a change
                    </button>
                  )}

                  {waiting && (
                    <button
                      type="button"
                      className="contact-secondary"
                      onClick={() =>
                        setOpen({ kind: "review", id: waiting.id })
                      }
                      disabled={busy}
                    >
                      Review draft
                    </button>
                  )}

                  {canEdit && document.status !== "published" && (
                    <button
                      type="button"
                      className="contact-secondary"
                      onClick={() =>
                        onUpdate(
                          document.id,
                          { status: "published" },
                          document.version
                        )
                      }
                      disabled={busy}
                    >
                      Publish
                    </button>
                  )}

                  {canEdit && document.status !== "archived" && (
                    <button
                      type="button"
                      className="contact-secondary"
                      onClick={() =>
                        onUpdate(
                          document.id,
                          { status: "archived" },
                          document.version
                        )
                      }
                      disabled={busy}
                    >
                      Archive
                    </button>
                  )}

                  {draftsAvailable && (
                    <button
                      type="button"
                      className="contact-secondary"
                      aria-expanded={isOpen("history", document.id)}
                      onClick={() =>
                        isOpen("history", document.id)
                          ? close()
                          : showHistory(document)
                      }
                      disabled={busy}
                    >
                      <History size={15} />
                      History
                    </button>
                  )}

                </div>

                {isOpen("history", document.id) && (
                  <DocumentHistory
                    document={document}
                    versions={versions}
                    members={members}
                    canRestore={canEdit}
                    busy={busy}
                    onRestore={(version) => restore(document, version)}
                  />
                )}

              </>

            )}

          </article>

        );

      })}

    </section>

  );

}
