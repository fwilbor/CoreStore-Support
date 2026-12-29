// ==========================================
// CORESTORE SUPPORT v0.7
// Privacy notice for customers (SEC-06, v0.7 step 8)
// ==========================================
//
// What happens to what a customer types into the
// assistant. Linked from the customer page and the
// widget. The wording is a starting draft: it must
// be reviewed for each business before a pilot
// (see docs/legal/).

import { useEffect, useState } from "react";

import { ArrowLeft } from "lucide-react";

import BrandLogo from "./BrandLogo";
import DeletionRequestForm from "./DeletionRequestForm";

import { getWidgetConfig } from "../services/api";


export default function PrivacyNotice() {

  const [businessName, setBusinessName] = useState("");

  useEffect(() => {

    const controller = new AbortController();

    try {

      document.documentElement.dataset.theme =
        localStorage.getItem("corestore-theme") === "light"
          ? "light"
          : "dark";

    } catch {

      document.documentElement.dataset.theme = "dark";

    }

    getWidgetConfig(controller.signal)
      .then((config) => {

        if (typeof config?.business_name === "string") {
          setBusinessName(config.business_name);
        }

      })
      .catch(() => {

        // The notice reads the same without the name.

      });

    return () => controller.abort();

  }, []);

  const business = businessName || "the business";

  const Business = businessName || "The business";

  return (

    <main className="privacy-notice">

      <header>
        <BrandLogo size="avatar" />
        <div>
          <span className="section-eyebrow">PRIVACY</span>
          <h1>How your information is used</h1>
          {businessName && <p>{businessName}</p>}
        </div>
      </header>

      <section>
        <h2>Who you are talking to</h2>
        <p>
          This assistant answers questions for {business}.
          Its answers are written by an AI model from
          information {business} has approved. It can be
          wrong, so check anything important with a
          person. You can ask for a person at any time.
        </p>
        <p>
          The assistant is run for {business} by CoreStore
          AI, which handles your information only on
          their behalf.
        </p>
      </section>

      <section>
        <h2>What is collected</h2>
        <ul>
          <li>
            <strong>Your messages</strong> to the assistant
            and its replies.
          </li>
          <li>
            <strong>Contact details you choose to give</strong>{" "}
            in a form: your name, email address, phone
            number and what you need. Nothing is sent to{" "}
            {business} until you submit a form and agree
            to be contacted.
          </li>
          <li>
            <strong>Technical details</strong> needed to
            run the service and prevent misuse, such as
            your network address. It is used to limit how
            often the assistant can be called and is not
            kept with your messages.
          </li>
        </ul>
        <p>
          Please do not type passwords, payment card
          numbers, or health or other sensitive details
          into the chat.
        </p>
      </section>

      <section>
        <h2>What it is used for</h2>
        <ul>
          <li>To answer your questions.</li>
          <li>
            To let {business} reply to you when you ask
            for a callback, a consultation or help from a
            person.
          </li>
          <li>
            To show {business} which questions the
            assistant could not answer, so its
            information can be improved.
          </li>
        </ul>
        <p>
          Your details are not sold, and are not used for
          marketing unless you separately agree to it.
        </p>
      </section>

      <section>
        <h2>Who receives it</h2>
        <ul>
          <li>The staff of {business} who handle enquiries.</li>
          <li>
            Service providers that process it for this
            purpose only: an AI model provider (to write
            answers), a database host (to store records)
            and an email provider (to tell {business} that
            you got in touch; those emails do not contain
            your details).
          </li>
        </ul>
      </section>

      <section>
        <h2>How long it is kept</h2>
        <p>
          A chat that does not lead to a request is
          deleted within about two days. Requests you
          submit, and the chat attached to them when you
          allow it, are kept for a period set by{" "}
          {business} and then deleted automatically.
        </p>
      </section>

      <section>
        <h2>Your choices</h2>
        <p>
          You can ask {business} to delete what is held
          under your email address. {Business} checks the
          request before deleting. You can also contact
          them directly to see or correct your details.
        </p>
        <DeletionRequestForm businessName={businessName} />
      </section>

      <footer>
        <a href={`/chat${window.location.search}`}>
          <ArrowLeft size={16} />
          Back to the assistant
        </a>
      </footer>

    </main>

  );

}
