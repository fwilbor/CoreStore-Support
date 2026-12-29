// ==========================================
// CORESTORE AI: the landing page at /
// ==========================================
//
// What CoreStore is, how it works, what it costs,
// and the way in. The wording and prices are in
// content/landing.js.

import { useEffect } from "react";

import {
  ArrowRight,
  BellRing,
  BookOpenCheck,
  Check,
  Code2,
  Handshake,
  ShieldCheck,
  UserRoundPlus,
} from "lucide-react";

import SiteNav from "./SiteNav";

import { useTheme } from "../theme";

import {
  FEATURES,
  PLANS,
  PRICING_NOTE,
  QUESTIONS,
  STEPS,
} from "../content/landing";

import "../Landing.css";


const ICONS = {
  BellRing,
  BookOpenCheck,
  Code2,
  Handshake,
  ShieldCheck,
  UserRoundPlus,
};

const SECTIONS = [
  { href: "#how-it-works", label: "How it works" },
  { href: "#features", label: "What you get" },
  { href: "#pricing", label: "Pricing" },
  { href: "#questions", label: "Questions" },
];

const money = new Intl.NumberFormat("en-US", {
  style: "currency",
  currency: "USD",
  maximumFractionDigits: 0,
});


// A still picture of a conversation, so visitors
// see what their customers would.

function ChatPreview() {

  return (

    <figure className="lp-preview" aria-label="Example conversation">

      <div className="lp-preview-bar">

        <span className="lp-preview-dot" aria-hidden="true" />

        <span>Sunny Side Roofing</span>

        <span className="lp-preview-status">Assistant available</span>

      </div>

      <div className="lp-preview-chat">

        <p className="lp-bubble lp-bubble--visitor">
          Do you repair flat roofs, and roughly what does it cost?
        </p>

        <p className="lp-bubble lp-bubble--assistant">
          Yes, we repair flat and low-slope roofs. Small repairs
          start at $350; a full inspection is free within our
          service area. Would you like someone to call you about
          yours?
          <small>Based on 2 articles from Sunny Side Roofing</small>
        </p>

        <p className="lp-bubble lp-bubble--visitor">
          Yes please, tomorrow morning if possible.
        </p>

        <p className="lp-bubble lp-bubble--assistant">
          I'll pass that on. Please check these details and tell
          me it's OK to send them to the team: a callback tomorrow
          morning about a flat roof repair.
        </p>

      </div>

    </figure>

  );

}


export default function LandingPage() {

  const { theme, toggleTheme } = useTheme();

  useEffect(() => {

    document.title =
      "CoreStore AI | An AI assistant for your website " +
      "that captures leads";

  }, []);

  return (

    <div className="lp">

      <SiteNav
        theme={theme}
        onToggleTheme={toggleTheme}
        sections={SECTIONS}
      />

      <main id="main" className="lp-main">

        {/* ---------- HERO ---------- */}

        <section className="lp-hero" aria-labelledby="hero-title">

          <div className="lp-hero-copy">

            <p className="lp-eyebrow">For small businesses</p>

            <h1 id="hero-title">
              Your website, answering customers around the clock.
            </h1>

            <p className="lp-lead">
              CoreStore AI chats with your visitors using only the
              information you approve, captures leads with their
              permission, and hands everything else to you.
            </p>

            <div className="lp-actions">

              <a className="lp-button lp-button--primary lp-button--large" href="/signup">
                Create your account
                <ArrowRight size={18} aria-hidden="true" />
              </a>

              <a className="lp-button lp-button--quiet lp-button--large" href="#how-it-works">
                See how it works
              </a>

            </div>

            <ul className="lp-trust" aria-label="What you can count on">
              <li><Check size={16} aria-hidden="true" /> Answers only from approved information</li>
              <li><Check size={16} aria-hidden="true" /> Asks permission before collecting details</li>
              <li><Check size={16} aria-hidden="true" /> Emails you about every lead</li>
            </ul>

          </div>

          <ChatPreview />

        </section>

        {/* ---------- HOW IT WORKS ---------- */}

        <section
          id="how-it-works"
          className="lp-section"
          aria-labelledby="how-title"
        >

          <p className="lp-eyebrow">How it works</p>

          <h2 id="how-title">Live on your website in under an hour</h2>

          <ol className="lp-steps">

            {STEPS.map((step, index) => (

              <li key={step.title} className="lp-step">

                <span className="lp-step-number" aria-hidden="true">
                  {index + 1}
                </span>

                <h3>{step.title}</h3>

                <p>{step.text}</p>

              </li>

            ))}

          </ol>

        </section>

        {/* ---------- FEATURES ---------- */}

        <section
          id="features"
          className="lp-section"
          aria-labelledby="features-title"
        >

          <p className="lp-eyebrow">What you get</p>

          <h2 id="features-title">
            Fewer missed enquiries, and a record of every one
          </h2>

          <ul className="lp-features">

            {FEATURES.map((feature) => {

              const Icon = ICONS[feature.icon];

              return (

                <li key={feature.title} className="lp-feature">

                  <span className="lp-feature-icon" aria-hidden="true">
                    <Icon size={22} />
                  </span>

                  <h3>{feature.title}</h3>

                  <p>{feature.text}</p>

                </li>

              );

            })}

          </ul>

        </section>

        {/* ---------- PRICING ---------- */}

        <section
          id="pricing"
          className="lp-section"
          aria-labelledby="pricing-title"
        >

          <p className="lp-eyebrow">Pricing</p>

          <h2 id="pricing-title">Simple monthly pricing</h2>

          <p className="lp-section-note">{PRICING_NOTE}</p>

          <ul className="lp-plans">

            {PLANS.map((plan) => (

              <li
                key={plan.id}
                className={
                  plan.highlight
                    ? "lp-plan lp-plan--highlight"
                    : "lp-plan"
                }
              >

                {plan.highlight && (
                  <span className="lp-plan-badge">Most help</span>
                )}

                <h3>{plan.name}</h3>

                <p className="lp-plan-price">
                  <strong>{money.format(plan.monthly)}</strong>
                  <span> a month</span>
                </p>

                <p className="lp-plan-setup">
                  plus a one-time {money.format(plan.setup)} setup
                </p>

                <p className="lp-plan-summary">{plan.summary}</p>

                <ul className="lp-plan-list">

                  {plan.includes.map((item) => (

                    <li key={item}>
                      <Check size={16} aria-hidden="true" />
                      {item}
                    </li>

                  ))}

                </ul>

                <a
                  className={
                    plan.highlight
                      ? "lp-button lp-button--primary"
                      : "lp-button lp-button--quiet"
                  }
                  href={`/signup?plan=${plan.id}`}
                >
                  {plan.action}
                </a>

              </li>

            ))}

          </ul>

        </section>

        {/* ---------- QUESTIONS ---------- */}

        <section
          id="questions"
          className="lp-section lp-section--narrow"
          aria-labelledby="questions-title"
        >

          <p className="lp-eyebrow">Questions</p>

          <h2 id="questions-title">Things owners ask us</h2>

          <div className="lp-questions">

            {QUESTIONS.map((item) => (

              <details key={item.question} className="lp-question">

                <summary>{item.question}</summary>

                <p>{item.answer}</p>

              </details>

            ))}

          </div>

        </section>

        {/* ---------- FINAL CALL ---------- */}

        <section className="lp-cta" aria-labelledby="cta-title">

          <h2 id="cta-title">Ready to try it on your website?</h2>

          <p>
            Create your account, set up your assistant with the
            guided checklist, and see it answer before anyone
            else does.
          </p>

          <a className="lp-button lp-button--primary lp-button--large" href="/signup">
            Create your account
            <ArrowRight size={18} aria-hidden="true" />
          </a>

        </section>

      </main>

      <footer className="lp-footer">

        <p>
          <strong>CoreStore AI</strong> &middot; The Core of Your
          Business, Powered by AI.
        </p>

        <nav aria-label="Footer">
          <a href="/admin">Sign in</a>
          <a href="/signup">Sign up</a>
          <a href="/privacy">Privacy</a>
        </nav>

      </footer>

    </div>

  );

}
