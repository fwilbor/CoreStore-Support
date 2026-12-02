
import { useRef, useState } from "react";

import {
  CheckCircle,
  LoaderCircle,
} from "lucide-react";

import {
  createLead,
  createTicket,
} from "../services/api";


export default function ContactForm({
  mode,
  businessName,
  onClose,
}) {

  const isLead = mode === "lead";

  const [name, setName] = useState("");

  const [email, setEmail] = useState("");

  const [message, setMessage] = useState("");

  const [consent, setConsent] = useState(false);

  const [busy, setBusy] = useState(false);

  const [receipt, setReceipt] = useState(null);

  const [error, setError] = useState("");

  const submittingRef = useRef(false);


  async function handleSubmit(event) {

    event.preventDefault();

    if (!consent || submittingRef.current) {
      return;
    }

    submittingRef.current = true;

    setBusy(true);

    setError("");

    try {

      const result = isLead

        ? await createLead({

            name: name.trim(),

            email: email.trim(),

            interest: message.trim(),

            consent,

          })

        : await createTicket({

            email: email.trim(),

            subject: "Human assistance request",

            description: message.trim(),

            consent,

          });

      setReceipt(result);

    } catch {

      setError(
        "We could not submit your request. " +
        "Please try again."
      );

    } finally {

      submittingRef.current = false;

      setBusy(false);

    }

  }


  if (receipt) {

    return (

      <section
        className="contact-form-panel"
        role="status"
      >

        <CheckCircle size={32} />

        <h3>Request received</h3>

        <p>
          Your request has been recorded.
        </p>

        <p className="receipt-id">
          Reference: {receipt.id}
        </p>

        <button
          className="contact-action"
          onClick={onClose}
        >
          Return to chat
        </button>

      </section>

    );

  }


  return (

    <form

      className="contact-form-panel"

      onSubmit={handleSubmit}

    >

      <h3>

        {isLead
          ? "Request a consultation"
          : "Request human assistance"}

      </h3>

      <p>
        Share your contact information
        with {businessName}.
      </p>

      {isLead && (

        <label>

          Your name

          <input

            value={name}

            onChange={(e) =>
              setName(e.target.value)
            }

            maxLength={120}

            disabled={busy}

            required

          />

        </label>

      )}

      <label>

        Email address

        <input

          type="email"

          value={email}

          onChange={(e) =>
            setEmail(e.target.value)
          }

          maxLength={254}

          disabled={busy}

          required

        />

      </label>

      <label>

        How can we help?

        <textarea

          value={message}

          onChange={(e) =>
            setMessage(e.target.value)
          }

          maxLength={isLead ? 500 : 2000}

          rows={4}

          disabled={busy}

          required

        />

      </label>

      <label className="consent-label">

        <input

          type="checkbox"

          checked={consent}

          onChange={(e) =>
            setConsent(e.target.checked)
          }

          disabled={busy}

          required

        />

        <span>

          I agree to share this information
          with {businessName} so that it can
          respond to my request.

        </span>

      </label>

      {error && (

        <p role="alert">
          {error}
        </p>

      )}

      <div className="contact-actions">

        <button

          className="contact-action"

          type="submit"

          disabled={busy || !consent}

        >

          {busy

            ? <LoaderCircle
                size={18}
                className="spinner"
              />

            : "Submit request"}

        </button>

        <button

          className="contact-secondary"

          type="button"

          disabled={busy}

          onClick={onClose}

        >

          Cancel

        </button>

      </div>

    </form>

  );

}
