// ==========================================
// CORESTORE SUPPORT v0.7
// Team (FR-11, v0.7 step 7)
// ==========================================
//
// Everyone sees who is on the team. Owners invite
// people by email, change roles and remove
// members. A business always keeps one owner: the
// database refuses to remove or demote the last.

import { useState } from "react";

import {
  AlertCircle,
  MailPlus,
  Send,
  UserMinus,
} from "lucide-react";


const ROLES = [
  {
    value: "agent",
    label: "Agent",
    can: "Works on leads, support tickets and follow-ups.",
  },
  {
    value: "admin",
    label: "Administrator",
    can:
      "Everything an agent can, plus the knowledge base, " +
      "settings, alerts and privacy.",
  },
  {
    value: "owner",
    label: "Owner",
    can: "Everything, including managing this team.",
  },
];

const ROLE_LABELS = Object.fromEntries(
  ROLES.map(({ value, label }) => [value, label])
);

function formatDay(value) {

  const date = new Date(value);

  return Number.isNaN(date.getTime())
    ? ""
    : date.toLocaleDateString(undefined, { dateStyle: "medium" });

}


// ==========================================
// ONE MEMBER
// ==========================================

function MemberRow({
  member,
  isYou,
  isOwner,
  onlyOwner,
  busy,
  onChangeRole,
  onRemove,
}) {

  const [confirming, setConfirming] = useState(false);

  const name = member.email ?? "A team member";

  return (

    <article className="admin-record team-member">

      <div className="admin-record-heading">

        <div>
          <h3>
            {name}
            {isYou && <span className="team-you"> (you)</span>}
          </h3>
        </div>

        <span className="admin-status" data-status={member.role}>
          {ROLE_LABELS[member.role] ?? member.role}
        </span>

      </div>

      {isOwner && onlyOwner && (

        <p className="admin-form-note">
          The only owner. To change this role or leave,
          make someone else an owner first.
        </p>

      )}

      {isOwner && !onlyOwner && (

        <div className="team-member-actions">

          <label>
            Role
            <select
              value={member.role}
              onChange={(event) =>
                onChangeRole(member, event.target.value)
              }
              disabled={busy}
              aria-label={`Role for ${name}`}
            >
              {ROLES.map(({ value, label }) => (
                <option key={value} value={value}>{label}</option>
              ))}
            </select>
          </label>

          {!confirming && (

            <button
              type="button"
              className="contact-secondary"
              onClick={() => setConfirming(true)}
              disabled={busy}
            >
              <UserMinus size={15} />
              {isYou ? "Leave this business" : "Remove"}
            </button>

          )}

          {confirming && (

            <div className="team-confirm" role="group">

              <span>
                {isYou
                  ? "Leave this business? You will lose access."
                  : `Remove ${name}? They lose access at once. ` +
                    "Their leads and tickets become unassigned."}
              </span>

              <button
                type="button"
                className="contact-action admin-danger"
                onClick={() => {
                  setConfirming(false);
                  onRemove(member);
                }}
                disabled={busy}
              >
                {isYou ? "Yes, leave" : "Yes, remove"}
              </button>

              <button
                type="button"
                className="contact-secondary"
                onClick={() => setConfirming(false)}
                disabled={busy}
              >
                Cancel
              </button>

            </div>

          )}

        </div>

      )}

    </article>

  );

}


// ==========================================
// INVITE SOMEONE
// ==========================================

function InviteForm({ busy, onInvite }) {

  const [email, setEmail] = useState("");

  const [role, setRole] = useState("agent");

  async function submit(event) {

    event.preventDefault();

    if (await onInvite(email.trim(), role)) {

      setEmail("");

      setRole("agent");

    }

  }

  return (

    <form className="admin-form" onSubmit={submit}>

      <label>
        Email address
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

      <label>
        Role
        <select
          value={role}
          onChange={(event) => setRole(event.target.value)}
          disabled={busy}
        >
          {ROLES.map(({ value, label }) => (
            <option key={value} value={value}>{label}</option>
          ))}
        </select>
        <small>
          {ROLES.find(({ value }) => value === role).can}
        </small>
      </label>

      <div className="admin-form-actions">
        <button
          type="submit"
          className="contact-action"
          disabled={busy || !email.trim()}
        >
          <MailPlus size={15} />
          {busy ? "Sending..." : "Send invitation"}
        </button>
      </div>

    </form>

  );

}


// ==========================================
// TEAM TAB
// ==========================================

export default function TeamSettings({
  members,
  invitations,
  invitationsAvailable,
  isOwner,
  userId,
  busy,
  onInvite,
  onResend,
  onRevoke,
  onChangeRole,
  onRemove,
}) {

  const owners = members.filter(
    (member) => member.role === "owner"
  ).length;

  const rank = { owner: 0, admin: 1, agent: 2 };

  const ordered = [...members].sort(
    (a, b) =>
      (rank[a.role] ?? 3) - (rank[b.role] ?? 3) ||
      (a.email ?? "").localeCompare(b.email ?? "")
  );

  return (

    <section className="admin-records">

      <h2>Team</h2>

      <p>
        The people who can sign in to this business's
        dashboard, and what each of them can do.
      </p>

      {!isOwner && (

        <p className="admin-form-note">
          Only owners can invite people, change roles
          or remove members.
        </p>

      )}

      {members.length === 0 && (

        <div className="error-notice" role="alert">
          <AlertCircle size={20} />
          <span>
            The team could not be loaded. Check that
            database migration 011 has been applied.
          </span>
        </div>

      )}

      {ordered.map((member) => (

        <MemberRow
          key={member.user_id}
          member={member}
          isYou={member.user_id === userId}
          isOwner={isOwner && invitationsAvailable}
          onlyOwner={member.role === "owner" && owners <= 1}
          busy={busy}
          onChangeRole={onChangeRole}
          onRemove={onRemove}
        />

      ))}

      {isOwner && !invitationsAvailable && (

        <div className="error-notice" role="alert">
          <AlertCircle size={20} />
          <span>
            Inviting and managing members needs database
            migration 013. Run it, then choose "Refresh
            records".
          </span>
        </div>

      )}

      {isOwner && invitationsAvailable && (

        <>

          <article className="admin-record">

            <h3>Invite someone</h3>

            <p className="admin-record-description">
              They are emailed a link to join. The
              invitation lasts 7 days, and only works for
              the person who owns that email address.
            </p>

            <InviteForm busy={busy} onInvite={onInvite} />

          </article>

          <h3 className="team-subheading">
            Waiting to be accepted ({invitations.length})
          </h3>

          {invitations.length === 0 && (
            <p className="admin-form-note">
              No invitations are waiting.
            </p>
          )}

          {invitations.map((invitation) => (

            <article className="admin-record" key={invitation.id}>

              <div className="admin-record-heading">

                <div>
                  <h3>{invitation.email}</h3>
                  <p>
                    Invited {formatDay(invitation.created_at)} ·
                    expires {formatDay(invitation.expires_at)}
                  </p>
                </div>

                <span className="admin-status" data-status="pending">
                  {ROLE_LABELS[invitation.role] ?? invitation.role}
                </span>

              </div>

              <div className="admin-form-actions">

                <button
                  type="button"
                  className="contact-secondary"
                  onClick={() => onResend(invitation)}
                  disabled={busy}
                >
                  <Send size={15} />
                  Send again
                </button>

                <button
                  type="button"
                  className="contact-secondary"
                  onClick={() => onRevoke(invitation)}
                  disabled={busy}
                >
                  Cancel invitation
                </button>

              </div>

            </article>

          ))}

        </>

      )}

    </section>

  );

}
