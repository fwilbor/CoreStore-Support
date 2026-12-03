// ==========================================
// CORESTORE SUPPORT v0.7
// Ask for your information to be deleted
// (FR-13, v0.7 step 7)
// ==========================================
//
// A customer gives the email address they used.
// The business checks the request and deletes what
// it holds. The answer is the same whether or not
// anything is held under that address.

import { useState } from "react";

import { requestDeletion } from "../services/api";


export default function DeletionRequestForm({ businessName }) {

  const [open, setOpen] = useState(false);

  const [email, setEmail] = useState("");

  // "idle", "sending", "sent" or a message to show
  const [state, setState] = useState("idle");

  async function submit(event) {

    event.preventDefault();

    if (state === "sending") return;

    setState("sending");

    try {

      await requestDeletion(email.trim());

      setEmail("");

      setState("sent");

    } catch (error) {

      setState(
        error.status === 429
          ? "Too many requests. Please try again later."
          : error.status === 422
            ? "Check the email address and try again."
            : "Your request could not be sent. Please try again."
      );

    }

  }

  if (!open) {

    return (

      <button
        type="button"
        className="deletion-request-link"
        onClick={() => setOpen(true)}
      >
        Ask us to delete your information
      </button>

    );

  }

  const sending = state === "sending";

  const problem =
    !["idle", "sending", "sent"].includes(state) ? state : "";

  return (

    <form className="deletion-request" onSubmit={submit}>

      {state === "sent" ? (

        <p role="status">
          Your request has been sent
          {businessName ? ` to ${businessName}` : ""}. If
          information is held under that email address,
          it will be deleted once the request has been
          checked.
        </p>

      ) : (

        <>

          <label>
            Enter the email address you used here.{" "}
            {businessName || "The business"} will check
            your request, then delete the messages and
            contact details held under that address.
            <input
              type="email"
              value={email}
              onChange={(event) => setEmail(event.target.value)}
              maxLength={254}
              autoComplete="email"
              placeholder="you@example.com"
              disabled={sending}
              required
            />
          </label>

          {problem && <p role="alert">{problem}</p>}

        </>

      )}

      <div className="deletion-request-actions">

        {state !== "sent" && (

          <button
            type="submit"
            className="contact-secondary"
            disabled={sending || !email.trim()}
          >
            {sending ? "Sending..." : "Send request"}
          </button>

        )}

        <button
          type="button"
          className="deletion-request-link"
          onClick={() => {
            setOpen(false);
            setState("idle");
          }}
          disabled={sending}
        >
          Close
        </button>

      </div>

    </form>

  );

}
