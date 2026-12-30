// ==========================================
// CORESTORE AI: sign-up at /signup
// ==========================================
//
// A business owner creates their business. The
// backend emails them a link to choose a password;
// following it they arrive in the dashboard as the
// owner (the invitation flow). The answer is the
// same whether or not the address already has an
// account, so the page says so.

import { useEffect, useId, useRef, useState } from "react";

import { MailCheck, Sparkles } from "lucide-react";

import SiteNav from "./SiteNav";

import { useTheme } from "../theme";

import { signUp } from "../services/api";

import { INDUSTRIES, PLANS } from "../content/landing";

import "../Landing.css";


const money = new Intl.NumberFormat("en-US", {
  style: "currency",
  currency: "USD",
  maximumFractionDigits: 0,
});

// A plan button on the front page brings the
// visitor here as /signup?plan=<id>. Only a plan
// the page knows is pre-selected.
function planFromAddress() {

  const wanted = new URLSearchParams(window.location.search).get("plan");

  return PLANS.some((plan) => plan.id === wanted) ? wanted : "";

}

// What the "check your email" page says about the
// plan, so the choice is acknowledged at once.
function planFollowUp(planId) {

  const plan = PLANS.find((candidate) => candidate.id === planId);

  if (!plan) return null;

  if (plan.id === "assisted") {
    return `You chose the ${plan.name} plan, so a CoreStore specialist ` +
      "will get in touch to set up your assistant with you.";
  }

  return `You chose the ${plan.name} plan. We'll confirm it with you ` +
    "before anything is charged.";

}


// Server field names -> plain wording.
const FIELD_PROBLEMS = {
  business_name: "Please enter your business's name (2 to 120 characters).",
  industry: "Please choose an industry.",
  email: "Please enter an email address you can read now.",
  website: "Please enter a website address such as www.example.com.",
};

const FIELDS = ["business_name", "industry", "email", "website"];


function fieldProblems(details) {

  const problems = {};

  for (const detail of details ?? []) {

    const field = String(detail.field ?? "").split(".").pop();

    if (FIELDS.includes(field) && !problems[field]) {
      problems[field] = FIELD_PROBLEMS[field];
    }

  }

  return problems;

}


export default function SignUpPage() {

  const { theme, toggleTheme } = useTheme();

  const ids = {
    name: useId(),
    industry: useId(),
    email: useId(),
    website: useId(),
    company: useId(),
  };

  const [form, setForm] = useState({
    business_name: "",
    industry: "",
    email: "",
    website: "",
    company: "",
  });

  // "starter", "assisted" or "" (not sure yet).
  const [plan, setPlan] = useState(planFromAddress);

  const [problems, setProblems] = useState({});

  const [error, setError] = useState("");

  const [busy, setBusy] = useState(false);

  // The address the email went to, once sent.
  const [sentTo, setSentTo] = useState("");

  // "Send it again": the same request once more.
  // The server returns the same business and sends
  // the email again. One request a minute from the
  // page; the server allows three an hour.
  const RESEND_WAIT = 60;

  const lastRequestRef = useRef(null);

  const [resendWait, setResendWait] = useState(0);

  const [resendState, setResendState] = useState("");

  const headingRef = useRef(null);

  const errorRef = useRef(null);

  useEffect(() => {

    document.title = "Create your account | CoreStore AI";

  }, []);

  // Focus follows the outcome, so it is read out.
  useEffect(() => {

    if (sentTo) headingRef.current?.focus();

  }, [sentTo]);

  useEffect(() => {

    if (error) errorRef.current?.focus();

  }, [error]);

  // Counts the resend wait down, a second at a time.
  useEffect(() => {

    if (resendWait <= 0) return undefined;

    const timer = setTimeout(
      () => setResendWait((seconds) => seconds - 1),
      1000
    );

    return () => clearTimeout(timer);

  }, [resendWait]);

  async function sendAgain() {

    if (!lastRequestRef.current || resendWait > 0) return;

    setResendState("sending");

    try {

      await signUp(lastRequestRef.current);

      setResendState("sent");

      setResendWait(RESEND_WAIT);

    } catch (failure) {

      setResendState(
        failure.status === 429
          ? "Too many requests for now. Please try again in an hour, " +
            "or check your spam folder meanwhile."
          : "We couldn't send it just now. Please try again in a minute."
      );

      setResendWait(RESEND_WAIT);

    }

  }

  function update(field) {

    return (event) => {

      const value = event.target.value;

      setForm((previous) => ({ ...previous, [field]: value }));

      if (problems[field]) {

        setProblems((previous) => {

          const next = { ...previous };

          delete next[field];

          return next;

        });

      }

    };

  }

  // Checked before asking the server, so a
  // visitor is told at once.
  function localProblems() {

    const found = {};

    if (form.business_name.trim().length < 2) {
      found.business_name = FIELD_PROBLEMS.business_name;
    }

    if (!form.industry) {
      found.industry = FIELD_PROBLEMS.industry;
    }

    if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(form.email.trim())) {
      found.email = FIELD_PROBLEMS.email;
    }

    return found;

  }

  async function submit(event) {

    event.preventDefault();

    if (busy) return;

    setError("");

    const found = localProblems();

    if (Object.keys(found).length > 0) {

      setProblems(found);

      document.getElementById(
        ids[Object.keys(found)[0] === "business_name" ? "name" : Object.keys(found)[0]]
      )?.focus();

      return;

    }

    setBusy(true);

    const email = form.email.trim().toLowerCase();

    try {

      const request = {
        business_name: form.business_name.trim().replace(/\s+/g, " "),
        industry: form.industry,
        email,
        website: form.website.trim() || null,
        plan: plan || null,
        company: form.company,
      };

      await signUp(request);

      lastRequestRef.current = request;

      setResendWait(RESEND_WAIT);

      setSentTo(email);

    } catch (failure) {

      if (failure.status === 422) {

        const fromServer = fieldProblems(failure.details);

        if (Object.keys(fromServer).length > 0) {

          setProblems(fromServer);

        } else {

          setError("Please check the details and try again.");

        }

      } else if (failure.status === 429) {

        setError(
          "Too many sign-ups from this connection for now. " +
          "Please try again in an hour."
        );

      } else if (failure.status === 404) {

        setError(
          "Sign-up is closed at the moment. Please contact " +
          "CoreStore to get started."
        );

      } else if (failure.code === "EMAIL_NOT_SENT") {

        setError(
          "Your business was saved, but we couldn't send the " +
          "email just now. Sign up again with the same address " +
          "in a few minutes and we'll send it then."
        );

      } else {

        setError(
          "We couldn't create your account right now. Please " +
          "try again in a few minutes."
        );

      }

    } finally {

      setBusy(false);

    }

  }

  return (

    <div className="lp">

      <SiteNav theme={theme} onToggleTheme={toggleTheme} />

      <main id="main" className="lp-main lp-main--form">

        {sentTo ? (

          <section className="lp-card" aria-labelledby="sent-title">

            <MailCheck size={36} className="lp-card-icon" aria-hidden="true" />

            <h1 id="sent-title" ref={headingRef} tabIndex={-1}>
              Check your email
            </h1>

            <p>
              We've sent a link to <strong>{sentTo}</strong>. Open
              it to choose your password and go straight to your
              dashboard.
            </p>

            <ol className="lp-next-steps">
              <li>Open the email from CoreStore and follow the link.</li>
              <li>Choose a password.</li>
              <li>Follow the checklist on your dashboard to set up your assistant.</li>
            </ol>

            {planFollowUp(plan) && (
              <p className="lp-plan-followup">{planFollowUp(plan)}</p>
            )}

            <div className="lp-resend">

              <p className="lp-small">
                Nothing there after a few minutes? Check your spam
                folder, then ask for it again.
              </p>

              <button
                type="button"
                className="lp-button lp-button--quiet"
                onClick={sendAgain}
                disabled={resendWait > 0 || resendState === "sending"}
              >
                {resendState === "sending"
                  ? "Sending..."
                  : resendWait > 0
                    ? `Send it again (${resendWait}s)`
                    : "Send it again"}
              </button>

              <p className="lp-small" role="status">
                {resendState === "sent"
                  ? `Sent again to ${sentTo}.`
                  : resendState && resendState !== "sending"
                    ? resendState
                    : ""}
              </p>

            </div>

            <p className="lp-small">
              Already have a CoreStore account with this address?
              Just <a href="/admin">sign in</a>: your new business
              will be waiting for you there.
            </p>

          </section>

        ) : (

          <form
            className="lp-card"
            onSubmit={submit}
            noValidate
            aria-labelledby="signup-title"
          >

            <Sparkles size={36} className="lp-card-icon" aria-hidden="true" />

            <h1 id="signup-title">Create your account</h1>

            <p>
              Tell us about your business and we'll email you a
              link to choose your password. Nothing is charged
              when you sign up.
            </p>

            {error && (

              <p
                className="form-error"
                role="alert"
                ref={errorRef}
                tabIndex={-1}
              >
                {error}
              </p>

            )}

            <label htmlFor={ids.name}>Business name</label>
            <input
              id={ids.name}
              type="text"
              autoComplete="organization"
              maxLength={120}
              value={form.business_name}
              onChange={update("business_name")}
              aria-invalid={problems.business_name ? "true" : undefined}
              aria-describedby={
                problems.business_name ? `${ids.name}-problem` : undefined
              }
              disabled={busy}
            />
            {problems.business_name && (
              <p id={`${ids.name}-problem`} className="field-error">
                {problems.business_name}
              </p>
            )}

            <label htmlFor={ids.industry}>Industry</label>
            <select
              id={ids.industry}
              value={form.industry}
              onChange={update("industry")}
              aria-invalid={problems.industry ? "true" : undefined}
              aria-describedby={
                problems.industry ? `${ids.industry}-problem` : undefined
              }
              disabled={busy}
            >
              <option value="">Choose one</option>
              {INDUSTRIES.map((industry) => (
                <option key={industry} value={industry}>
                  {industry}
                </option>
              ))}
            </select>
            {problems.industry && (
              <p id={`${ids.industry}-problem`} className="field-error">
                {problems.industry}
              </p>
            )}

            <label htmlFor={ids.email}>Your email address</label>
            <input
              id={ids.email}
              type="email"
              autoComplete="email"
              inputMode="email"
              maxLength={254}
              value={form.email}
              onChange={update("email")}
              aria-invalid={problems.email ? "true" : undefined}
              aria-describedby={
                problems.email ? `${ids.email}-problem` : `${ids.email}-hint`
              }
              disabled={busy}
            />
            {problems.email ? (
              <p id={`${ids.email}-problem`} className="field-error">
                {problems.email}
              </p>
            ) : (
              <p id={`${ids.email}-hint`} className="lp-hint">
                You'll sign in with this address. Lead alerts go
                here too, until you change them.
              </p>
            )}

            <label htmlFor={ids.website}>
              Your website <span className="lp-optional">(optional)</span>
            </label>
            <input
              id={ids.website}
              type="text"
              autoComplete="url"
              inputMode="url"
              placeholder="www.example.com"
              maxLength={200}
              value={form.website}
              onChange={update("website")}
              aria-invalid={problems.website ? "true" : undefined}
              aria-describedby={
                problems.website ? `${ids.website}-problem` : `${ids.website}-hint`
              }
              disabled={busy}
            />
            {problems.website ? (
              <p id={`${ids.website}-problem`} className="field-error">
                {problems.website}
              </p>
            ) : (
              <p id={`${ids.website}-hint`} className="lp-hint">
                Where the assistant will live. You can add it later.
              </p>
            )}

            <fieldset className="lp-plan-choice" disabled={busy}>

              <legend>
                Plan <span className="lp-optional">(you can change this later)</span>
              </legend>

              {PLANS.map((option) => (

                <label
                  key={option.id}
                  className={
                    plan === option.id
                      ? "lp-plan-option lp-plan-option--selected"
                      : "lp-plan-option"
                  }
                >
                  <input
                    type="radio"
                    name="plan"
                    value={option.id}
                    checked={plan === option.id}
                    onChange={() => setPlan(option.id)}
                  />
                  <span className="lp-plan-option-text">
                    <strong>{option.name}</strong>
                    <span>
                      {money.format(option.monthly)} a month, plus a
                      one-time {money.format(option.setup)} setup
                    </span>
                  </span>
                </label>

              ))}

              <label
                className={
                  plan === ""
                    ? "lp-plan-option lp-plan-option--selected"
                    : "lp-plan-option"
                }
              >
                <input
                  type="radio"
                  name="plan"
                  value=""
                  checked={plan === ""}
                  onChange={() => setPlan("")}
                />
                <span className="lp-plan-option-text">
                  <strong>Not sure yet</strong>
                  <span>We'll help you choose once you've tried it.</span>
                </span>
              </label>

              <p className="lp-hint">
                Nothing is charged at sign-up. We confirm your plan
                with you before billing starts.
              </p>

            </fieldset>

            {/* Left empty by people. Programs that fill
                every field give themselves away. */}
            <div className="lp-trap" aria-hidden="true">
              <label htmlFor={ids.company}>Company</label>
              <input
                id={ids.company}
                type="text"
                tabIndex={-1}
                autoComplete="off"
                value={form.company}
                onChange={update("company")}
              />
            </div>

            <button
              type="submit"
              className="lp-button lp-button--primary lp-button--large"
              disabled={busy}
            >
              {busy ? "Creating your account..." : "Create my account"}
            </button>

            <p className="lp-small">
              By continuing you agree to CoreStore handling your
              details as described in the{" "}
              <a href="/privacy">privacy notice</a>.
              Already have an account? <a href="/admin">Sign in</a>.
            </p>

          </form>

        )}

      </main>

    </div>

  );

}
