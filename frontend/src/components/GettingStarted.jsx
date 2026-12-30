// ==========================================
// CORESTORE SUPPORT v0.7
// Setup guide (FR-17 guided onboarding)
// ==========================================
//
// Shown at the top of the Overview to owners and
// administrators. It lists what to do, in order,
// to get the assistant answering customers on the
// business's own website.
//
// Steps tick themselves off from the business's
// real records where that is possible. The others
// ("Try your assistant") are ticked by hand, and
// that choice is remembered in this browser only.
// What each step checks is in setupSteps.js.

import { useState } from "react";

import {
  ArrowRight,
  CheckCircle2,
  Circle,
  ExternalLink,
  PartyPopper,
  Rocket,
} from "lucide-react";

import { PLANS } from "../content/landing";


// What the guide says about the plan chosen at
// sign-up (migration 017). The Assisted plan comes
// with a set-up session, so its owner is told to
// expect a call rather than left to do it all.

function planNote(requestedPlan) {

  if (!requestedPlan) return null;

  const plan = PLANS.find((candidate) => candidate.id === requestedPlan);

  if (!plan) {
    return `You chose the "${requestedPlan}" plan when you signed up. ` +
      "We'll confirm it with you before anything is charged.";
  }

  if (plan.id === "assisted") {
    return `You chose the ${plan.name} plan when you signed up, so a ` +
      "CoreStore specialist will be in touch to set up your assistant " +
      "with you. You're welcome to start on the steps below meanwhile.";
  }

  return `You chose the ${plan.name} plan when you signed up. Nothing ` +
    "is charged until we've confirmed it with you.";

}


function storageKey(businessId) {

  return `corestore-setup:${businessId}`;

}


function loadSaved(businessId) {

  try {

    const saved = JSON.parse(
      localStorage.getItem(storageKey(businessId)) ?? "{}"
    );

    return {
      done: Array.isArray(saved.done) ? saved.done : [],
      hidden: saved.hidden === true,
    };

  } catch {

    return { done: [], hidden: false };

  }

}


function save(businessId, state) {

  try {

    localStorage.setItem(storageKey(businessId), JSON.stringify(state));

  } catch {

    // Storage unavailable: the choice lasts until
    // the page is reloaded.

  }

}


// ==========================================
// THE GUIDE
// ==========================================

export default function GettingStarted({
  businessId,
  steps,
  onGo,
  // "starter", "assisted" or nothing.
  requestedPlan = null,
}) {

  // The dashboard gives the guide a new key when
  // another business is chosen, so this reloads.
  const [saved, setSaved] = useState(() => loadSaved(businessId));

  function update(next) {

    setSaved(next);

    save(businessId, next);

  }

  function markDone(id, done) {

    update({
      ...saved,
      done: done
        ? [...new Set([...saved.done, id])]
        : saved.done.filter((value) => value !== id),
    });

  }

  const isDone = (step) =>
    step.auto || (step.manual && saved.done.includes(step.id));

  const required = steps.filter((step) => !step.optional);

  const finished = required.filter(isDone).length;

  const complete = finished === required.length;

  const next = steps.find((step) => !isDone(step));


  if (saved.hidden) {

    return (

      <div className="setup-guide-hidden">
        <button
          type="button"
          className="admin-text-button"
          onClick={() => update({ ...saved, hidden: false })}
        >
          <Rocket size={15} aria-hidden="true" />
          {complete
            ? "Show setup guide"
            : `Show setup guide (${finished} of ${required.length} done)`}
        </button>
      </div>

    );

  }


  return (

    <section
      className="setup-guide"
      aria-labelledby="setup-guide-heading"
    >

      <div className="setup-guide-heading">

        {complete
          ? <PartyPopper size={26} aria-hidden="true" />
          : <Rocket size={26} aria-hidden="true" />}

        <div>

          <h2 id="setup-guide-heading">
            {complete
              ? "Your assistant is set up"
              : "Set up your assistant"}
          </h2>

          <p>
            {complete
              ? "Customers can now get answers on your website, and " +
                "you'll be emailed about every new lead. Keep adding " +
                "articles as new questions come in: the Knowledge " +
                "Gaps tab lists the ones it couldn't answer."
              : "Work through these steps to get your assistant " +
                "answering customers on your own website. Most take " +
                "a few minutes."}
          </p>

          {!complete && planNote(requestedPlan) && (
            <p className="setup-plan-note">{planNote(requestedPlan)}</p>
          )}

        </div>

      </div>

      <div className="setup-progress">

        <label htmlFor="setup-progress-bar">
          {finished} of {required.length} steps done
        </label>

        <progress
          id="setup-progress-bar"
          max={required.length}
          value={finished}
        />

      </div>

      <ol className="setup-steps">

        {steps.map((step) => {

          const done = isDone(step);

          const current = step === next;

          return (

            <li
              key={step.id}
              className={
                "setup-step" +
                (done ? " done" : "") +
                (current ? " current" : "")
              }
              aria-current={current ? "step" : undefined}
            >

              <span className="setup-step-icon" aria-hidden="true">
                {done ? <CheckCircle2 size={20} /> : <Circle size={20} />}
              </span>

              <div className="setup-step-body">

                <h3>
                  {step.title}
                  {step.optional && (
                    <span className="setup-optional"> (optional)</span>
                  )}
                  <span className="sr-only">
                    {done ? " — done" : " — not done yet"}
                  </span>
                </h3>

                {/* Finished steps stay short. */}
                {(!done || current) && <p>{step.why}</p>}

                {step.detail && (
                  <p className="setup-step-detail">{step.detail}</p>
                )}

                <div className="setup-step-actions">

                  <button
                    type="button"
                    className={current ? "contact-action" : "contact-secondary"}
                    onClick={() => onGo(step.tab, step.section)}
                  >
                    {done ? "Review in " : "Go to "}
                    {step.place}
                    <ArrowRight size={15} aria-hidden="true" />
                  </button>

                  {step.link && (
                    <a
                      className="contact-secondary"
                      href={step.link.href}
                      target="_blank"
                      rel="noopener noreferrer"
                    >
                      {step.link.label}
                      <ExternalLink size={14} aria-hidden="true" />
                      <span className="sr-only"> (opens in a new tab)</span>
                    </a>
                  )}

                  {step.manual && !step.auto && (
                    <button
                      type="button"
                      className="admin-text-button"
                      onClick={() => markDone(step.id, !done)}
                    >
                      {done ? "Mark as not done" : "Mark as done"}
                    </button>
                  )}

                </div>

              </div>

            </li>

          );

        })}

      </ol>

      <div className="setup-guide-footer">

        <button
          type="button"
          className="admin-text-button"
          onClick={() => update({ ...saved, hidden: true })}
        >
          Hide setup guide
        </button>

        <span>
          A link to bring it back stays at the top of the Overview.
        </span>

      </div>

    </section>

  );

}
