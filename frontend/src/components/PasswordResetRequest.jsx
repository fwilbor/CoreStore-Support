// ==========================================
// CORESTORE SUPPORT v0.7
// Forgotten password: ask for a reset link
// ==========================================
//
// Supabase Auth emails a link back to /admin. The
// dashboard reads it like an invitation link
// (type "recovery") and asks for a new password.
//
// The same message is shown whether or not the
// address has an account, so this form cannot be
// used to find out who has one.

import { useEffect, useRef, useState } from "react";

import { KeyRound, LoaderCircle } from "lucide-react";

import { supabase } from "../services/supabase";


// Where the emailed link leads. Must be in the
// Supabase redirect addresses (docs/deployment.md).
function returnAddress() {

  return `${window.location.origin}/admin`;

}


export default function PasswordResetRequest({
  initialEmail = "",
  onBack,
}) {

  const [email, setEmail] = useState(initialEmail);

  const [busy, setBusy] = useState(false);

  const [sentTo, setSentTo] = useState("");

  const [error, setError] = useState("");

  const headingRef = useRef(null);

  // Keyboard and screen-reader users start at the
  // heading, and again when the result is shown.
  useEffect(() => {

    headingRef.current?.focus();

  }, [sentTo]);


  async function submit(event) {

    event.preventDefault();

    const address = email.trim();

    if (!address || busy || !supabase) return;

    setBusy(true);

    setError("");

    try {

      const { error: resetError } =
        await supabase.auth.resetPasswordForEmail(address, {
          redirectTo: returnAddress(),
        });

      if (resetError) throw resetError;

      setSentTo(address);

    } catch (resetError) {

      setError(
        resetError?.status === 429
          ? "Too many reset emails have been requested. " +
            "Please wait a few minutes and try again."
          : "We couldn't send a reset email right now. " +
            "Please try again in a moment."
      );

    } finally {

      setBusy(false);

    }

  }


  if (sentTo) {

    return (

      <div className="admin-login-form" role="status">

        <KeyRound size={36} aria-hidden="true" />

        <h2 ref={headingRef} tabIndex={-1}>Check your email</h2>

        <p>
          If {sentTo} has a CoreStore account, we've sent it a
          link to choose a new password. The link can be used
          once, and only for a limited time.
        </p>

        <p>
          Nothing there after a few minutes? Check your spam
          folder, or make sure this is the address you sign in
          with.
        </p>

        <button
          type="button"
          className="contact-action"
          onClick={onBack}
        >
          Back to sign in
        </button>

      </div>

    );

  }


  return (

    <form className="admin-login-form" onSubmit={submit}>

      <KeyRound size={36} aria-hidden="true" />

      <h2 ref={headingRef} tabIndex={-1}>Reset your password</h2>

      <p>
        Enter the email address you sign in with. We'll
        send you a link to choose a new password.
      </p>

      <label>
        Email address
        <input
          type="email"
          value={email}
          onChange={(event) => setEmail(event.target.value)}
          autoComplete="username"
          maxLength={254}
          disabled={busy}
          aria-describedby={error ? "reset-error" : undefined}
          required
        />
      </label>

      {error && (
        <p id="reset-error" role="alert" className="form-error">
          {error}
        </p>
      )}

      <button
        type="submit"
        className="contact-action"
        disabled={busy || !email.trim()}
      >
        {busy
          ? <><LoaderCircle size={16} className="spinner" /> Sending...</>
          : "Send reset link"}
      </button>

      <button
        type="button"
        className="contact-secondary"
        onClick={onBack}
        disabled={busy}
      >
        Back to sign in
      </button>

    </form>

  );

}
