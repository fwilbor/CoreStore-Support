// ==========================================
// CORESTORE SUPPORT v0.7
// Knowledge Base management
// ==========================================
//
// The documents the assistant answers from.
// Owners and administrators can add, edit,
// publish and archive them. Agents can read.

import { useState } from "react";

import {
  AlertCircle,
  BookOpen,
  Pencil,
  Plus,
} from "lucide-react";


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
// ADD / EDIT FORM
// ==========================================

function DocumentForm({ document, busy, onSave, onCancel }) {

  const [title, setTitle] = useState(document.title);

  const [category, setCategory] = useState(document.category);

  const [keywords, setKeywords] = useState(
    document.keywords.join(", ")
  );

  const [content, setContent] = useState(document.content);

  const [status, setStatus] = useState(document.status);

  async function submit(event) {

    event.preventDefault();

    await onSave({
      title: title.trim(),
      category,
      keywords: parseKeywords(keywords),
      content: content.trim(),
      status,
    });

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

      <div className="admin-form-actions">

        <button
          type="submit"
          className="contact-action"
          disabled={busy || !title.trim() || !content.trim()}
        >
          {busy ? "Saving..." : "Save document"}
        </button>

        <button
          type="button"
          className="contact-secondary"
          onClick={onCancel}
          disabled={busy}
        >
          Cancel
        </button>

      </div>

    </form>

  );

}


// ==========================================
// KNOWLEDGE BASE TAB
// ==========================================

export default function KnowledgeManager({
  documents,
  unavailable,
  canEdit,
  busy,
  onCreate,
  onUpdate,
}) {

  // null, "new" or the ID of the document being edited
  const [editing, setEditing] = useState(null);

  const published = documents.filter(
    (document) => document.status === "published"
  ).length;

  async function save(documentId, values) {

    const saved = documentId
      ? await onUpdate(documentId, values)
      : await onCreate(values);

    if (saved) setEditing(null);

  }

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
          Only owners and administrators can change the
          knowledge base.
        </p>

      )}

      {!unavailable && canEdit && editing !== "new" && (

        <div className="admin-form-actions">
          <button
            type="button"
            className="contact-action"
            onClick={() => setEditing("new")}
            disabled={busy}
          >
            <Plus size={16} />
            Add document
          </button>
        </div>

      )}

      {editing === "new" && (

        <article className="admin-record">
          <h3>New document</h3>
          <DocumentForm
            document={EMPTY_DOCUMENT}
            busy={busy}
            onSave={(values) => save(null, values)}
            onCancel={() => setEditing(null)}
          />
        </article>

      )}

      {!unavailable && documents.length === 0 && editing !== "new" && (

        <div className="admin-empty-state">
          <BookOpen size={30} />
          <p>
            No knowledge documents yet. Until you add
            some, the assistant can only answer from
            your business profile.
          </p>
        </div>

      )}

      {documents.map((document) => (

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

          {editing === document.id ? (

            <DocumentForm
              document={document}
              busy={busy}
              onSave={(values) => save(document.id, values)}
              onCancel={() => setEditing(null)}
            />

          ) : (

            <>

              <p className="admin-record-description">
                {document.content}
              </p>

              {document.keywords.length > 0 && (
                <p className="admin-record-date">
                  Keywords: {document.keywords.join(", ")}
                </p>
              )}

              {canEdit && (

                <div className="admin-form-actions">

                  <button
                    type="button"
                    className="contact-secondary"
                    onClick={() => setEditing(document.id)}
                    disabled={busy}
                  >
                    <Pencil size={15} />
                    Edit
                  </button>

                  {document.status !== "published" && (
                    <button
                      type="button"
                      className="contact-secondary"
                      onClick={() =>
                        onUpdate(document.id, { status: "published" })
                      }
                      disabled={busy}
                    >
                      Publish
                    </button>
                  )}

                  {document.status !== "archived" && (
                    <button
                      type="button"
                      className="contact-secondary"
                      onClick={() =>
                        onUpdate(document.id, { status: "archived" })
                      }
                      disabled={busy}
                    >
                      Archive
                    </button>
                  )}

                </div>

              )}

            </>

          )}

        </article>

      ))}

    </section>

  );

}
