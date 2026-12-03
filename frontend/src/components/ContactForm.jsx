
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
  transcript = [],
  // A callback the assistant proposed: its ID and
  // the details it understood, for the customer to
  // review. Nothing is sent until they submit.
  proposal = null,
  onClose,
}) {

  const isLead = mode === "lead";

  const isCallback = isLead && Boolean(proposal);

  // IMP-015: support requests can carry the
  // chat conversation so staff have context.
  const canShareTranscript =
    !isLead && transcript.length > 0;

  const lastCustomerMessage = transcript
    .filter((entry) => entry.role === "customer")
    .at(-1)?.text ?? "";

  const [name, setName] = useState("");

  const [email, setEmail] = useState("");

  const [phone, setPhone] = useState("");

  const [message, setMessage] = useState(
    isLead
      ? proposal?.prefill?.interest ?? ""
      : lastCustomerMessage
  );

  // A separate, optional choice. Off unless chosen.
  const [marketing, setMarketing] = useState(false);

  const [consent, setConsent] = useState(false);

  // Off by default: the customer chooses to share
  // the conversation (v0.7 spec FR-05, AT-22).
  const [includeTranscript, setIncludeTranscript] =
    useState(false);

  const [busy, setBusy] = useState(false);

  const [receipt, setReceipt] = useState(null);

  const [error, setError] = useState("");

  const submittingRef = useRef(false);

  // One request key per distinct request. Sending
  // the same details again (a double click, a retry
  // after a lost connection) reuses the key, so the
  // server creates one record.
  const requestRef = useRef({ body: "", key: "" });

  function requestKeyFor(payload) {

    const body = JSON.stringify(payload);

    if (requestRef.current.body !== body) {

      requestRef.current = {
        body,
        key: crypto.randomUUID(),
      };

    }

    return requestRef.current.key;

  }


  async function sendLead(proposalId) {

    const payload = {

      name: name.trim(),

      email: email.trim(),

      phone: phone.trim() || null,

      interest: message.trim(),

      consent,

      marketing_consent: marketing,

      ...(proposalId ? { proposal_id: proposalId } : {}),

    };

    return createLead(payload, requestKeyFor(payload));

  }


  async function sendTicket() {

    const payload = {

      email: email.trim(),

      subject: "Human assistance request",

      description: message.trim(),

      consent,

      // The server attaches its own copy of
      // the conversation (v0.7 sessions).
      attach_transcript:
        canShareTranscript && includeTranscript,

    };

    return createTicket(payload, requestKeyFor(payload));

  }


  async function handleSubmit(event) {

    event.preventDefault();

    if (!consent || submittingRef.current) {
      return;
    }

    submittingRef.current = true;

    setBusy(true);

    setError("");

    try {

      let result;

      if (!isLead) {

        result = await sendTicket();

      } else {

        try {

          result = await sendLead(proposal?.proposal_id);

        } catch (requestError) {

          // The proposal expired while the form was
          // open (15 minutes), or the session was
          // renewed. The customer has reviewed and
          // agreed to these details, so send them as
          // an ordinary request.
          if (requestError.code !== "PROPOSAL_INVALID") {
            throw requestError;
          }

          result = await sendLead(null);

        }

      }

      setReceipt(result);

    } catch (requestError) {

      // 429: too many requests from this visitor
      // (IMP-014).
      setError(
        requestError.status === 429
          ? "You've sent several requests recently. " +
            "Please try again in a few minutes."
          : requestError.status === 422
            ? "Please check your details. A phone number " +
              "may contain digits, spaces and + - ( ) only."
            : "We could not submit your request. " +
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
          {isLead
            ? `Your request has been passed to ${businessName}. ` +
              "A member of the team will follow up. " +
              "No time has been booked."
            : "Your request has been recorded."}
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

        {isCallback
          ? "Request a callback"
          : isLead
            ? "Request a consultation"
            : "Request human assistance"}

      </h3>

      <p>
        {isCallback
          ? "Check the details below and change anything " +
            "that isn't right. Nothing is sent to " +
            `${businessName} until you submit.`
          : `Share your contact information with ${businessName}.`}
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

      {isLead && (

        <label>

          Phone number (optional)

          <input

            type="tel"

            value={phone}

            onChange={(e) =>
              setPhone(e.target.value)
            }

            maxLength={30}

            autoComplete="tel"

            disabled={busy}

          />

        </label>

      )}

      <label>

        {isCallback
          ? "What would you like to talk about?"
          : "How can we help?"}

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

      {canShareTranscript && (

        <label className="consent-label">

          <input

            type="checkbox"

            checked={includeTranscript}

            onChange={(e) =>
              setIncludeTranscript(e.target.checked)
            }

            disabled={busy}

          />

          <span>

            Include my chat conversation
            ({transcript.length}{" "}
            {transcript.length === 1
              ? "message"
              : "messages"})
            so I don't have to repeat myself.

          </span>

        </label>

      )}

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

      {isLead && (

        <label className="consent-label">

          <input

            type="checkbox"

            checked={marketing}

            onChange={(e) =>
              setMarketing(e.target.checked)
            }

            disabled={busy}

          />

          <span>

            Optional: {businessName} may also send me
            occasional news and offers.

          </span>

        </label>

      )}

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
