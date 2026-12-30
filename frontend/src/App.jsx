
import {
  useEffect,
  useRef,
  useState,
} from "react";

import {
  AlertCircle,
  LoaderCircle,
} from "lucide-react";

import BrandLogo from "./components/BrandLogo";
import Header from "./components/Header";
import BusinessProfile
  from "./components/BusinessProfile";
import ChatMessage
  from "./components/ChatMessage";
import ChatInput
  from "./components/ChatInput";

import ContactForm from "./components/ContactForm";

import DeletionRequestForm
  from "./components/DeletionRequestForm";


import {
  getHealth,
  resetSession,
  startSession,
  sendMessage,
} from "./services/api";

import "./App.css";




const suggestions = [
  "What services do you offer?",
  "What are your business hours?",
  "Can you explain your pricing?",
  "Can I speak with a human?",
];


function createWelcomeMessage(businessName) {

  return {
    id: crypto.randomUUID(),
    role: "assistant",
    isWelcome: true,
    text:
      `Welcome to ${businessName}! ` +
      "I'm your AI customer support assistant. " +
      "How can I help you today?",
  };
}


// IMP-015: Convert chat messages into the
// transcript format accepted by the API
// (most recent 20 messages, welcome excluded).

const MAX_TRANSCRIPT_MESSAGES = 20;

function buildTranscript(
  messages,
  limit = MAX_TRANSCRIPT_MESSAGES
) {

  return messages
    .filter((message) => !message.isWelcome)
    .slice(-limit)
    .map((message) => ({
      role:
        message.role === "user"
          ? "customer"
          : "assistant",
      text: message.text.slice(0, 2000),
    }));
}


export default function App() {

  // ========================================
  // 1. APPLICATION STATE
  // ========================================

  const [business, setBusiness] = useState(null);

  const [contactMode, setContactMode] = useState(null);

  // The callback proposal the contact form was
  // opened from, if any (v0.7 intake).
  const [contactProposal, setContactProposal] =
    useState(null);

  const [online, setOnline] = useState(false);

  const [initializing, setInitializing] =
    useState(true);

  const [messages, setMessages] = useState([]);

  const [input, setInput] = useState("");

  const [busy, setBusy] = useState(false);

  // A new chat is being opened (see resetChat).
  const [resetting, setResetting] = useState(false);

  const [error, setError] = useState("");

  const [connectionAttempt, setConnectionAttempt] =
    useState(0);

  const [theme, setTheme] = useState(() => {

    try {

      return localStorage.getItem(
        "corestore-theme"
      ) === "light"
        ? "light"
        : "dark";

    } catch {

      return "dark";

    }

  });

  const bottomRef = useRef(null);

  const sendingRef = useRef(false);

  const inputRef = useRef(null);

  // Set when the contact form closes, so focus goes
  // back to the question box rather than the page.
  const restoreFocusRef = useRef(false);


  // ========================================
  // 2. THEME MANAGEMENT
  // ========================================

  useEffect(() => {

    document.documentElement.dataset.theme =
      theme;

    try {

      localStorage.setItem(
        "corestore-theme",
        theme
      );

    } catch {

      // Theme still works if browser storage
      // is unavailable.

    }

  }, [theme]);


  function toggleTheme() {

    setTheme((previous) =>
      previous === "dark"
        ? "light"
        : "dark"
    );

  }


  // ========================================
  // 3. INITIALIZE BUSINESS CONNECTION
  // ========================================

  useEffect(() => {

    const controller = new AbortController();

    let active = true;

    async function initialize() {

      setInitializing(true);

      setError("");

      try {

        // Opening a session returns the profile of
        // the business this page is for (v0.7).
        const [health, session] =
          await Promise.all([

            getHealth(controller.signal),

            startSession(controller.signal),

          ]);

        if (!active) return;

        if (health.status !== "healthy") {
          throw new Error(
            "Backend configuration is not ready."
          );
        }

        const profile = session.business;

        setBusiness(profile);

        setOnline(true);

        setMessages([
          createWelcomeMessage(
            profile.business_name
          ),
        ]);

      } catch (error) {

        if (!active) return;

        console.error(error);

        setOnline(false);

        setError(
          "We can't connect right now. " +
          "Please try again in a moment."
        );

      } finally {

        if (active) {
          setInitializing(false);
        }

      }

    }

    initialize();

    return () => {

      active = false;

      controller.abort();

    };

  }, [connectionAttempt]);


  // The browser tab shows whose support page this is.
  useEffect(() => {

    if (business?.business_name) {
      document.title = `${business.business_name} support`;
    }

  }, [business]);


  // Back to the question box after the contact form
  // closes or a new chat opens, for keyboard and
  // screen-reader users. Waits until the box is
  // enabled again.
  useEffect(() => {

    if (!contactMode && !resetting && restoreFocusRef.current) {

      restoreFocusRef.current = false;

      inputRef.current?.focus();

    }

  }, [contactMode, resetting]);


  // ========================================
  // 4. CHAT SCROLLING
  // ========================================

  // Keeps the newest message in view by scrolling
  // the message list itself, never the page: on a
  // phone, scrolling the page would jump the
  // visitor down the screen when the chat loads.
  useEffect(() => {

    const list = bottomRef.current?.parentElement;

    if (list) list.scrollTop = list.scrollHeight;

  }, [messages, busy]);


  // ========================================
  // 5. SEND CUSTOMER QUESTION
  // ========================================

  async function handleSend(question = input) {

    const cleanQuestion = question.trim();

    if (
      !cleanQuestion ||
      cleanQuestion.length > 2000 ||
      !online ||
      sendingRef.current
    ) {
      return;
    }

    sendingRef.current = true;

    setBusy(true);

    setError("");

    setInput("");

    const userMessage = {

      id: crypto.randomUUID(),
      role: "user",
      text: cleanQuestion,

    };

    setMessages((previous) => [
      ...previous,
      userMessage,
    ]);

    try {

      const response =
        await sendMessage(cleanQuestion);

      const assistantMessage = {

        id: crypto.randomUUID(),

        role: "assistant",

        text: response.answer,

        category: response.category,

        requiresHuman: response.requires_human,

        sources: response.source_ids,

        // Things the customer may choose to do next.
        // The assistant only proposes them.
        actions: response.proposed_actions ?? [],

      };

      setMessages((previous) => [
        ...previous,
        assistantMessage,
      ]);

    } catch (error) {

      console.error(error);

      // 429: the visitor or the business reached
      // a message limit (IMP-014).
      // 409: the conversation reached its message
      // limit (v0.7 sessions).
      setError(
        error.status === 429
          ? "You're sending messages very quickly. " +
            "Please wait a moment and try again."
          : error.status === 409
            ? "This conversation has reached its limit. " +
              "Choose \"New chat\" to start a new one."
            : "We couldn't get an answer. " +
              "Please try again."
      );

      setInput(cleanQuestion);

      setMessages((previous) =>
        previous.filter(
          (message) =>
            message.id !== userMessage.id
        )
      );

    } finally {

      sendingRef.current = false;

      setBusy(false);

    }

  }


  // ========================================
  // 5b. CONTACT FORMS
  // ========================================

  function openContactForm(mode, proposal = null) {

    setContactProposal(proposal);

    setContactMode(mode);

  }


  function closeContactForm() {

    restoreFocusRef.current = true;

    setContactMode(null);

    setContactProposal(null);

  }


  // ========================================
  // 6. RESET CONVERSATION
  // ========================================

   // A new chat is a new session on the server too.
  // Otherwise the assistant would still remember the
  // earlier messages, and "Include my chat
  // conversation" would attach them to a support
  // request after the customer cleared them.

  async function resetChat() {

    if (sendingRef.current || !business) {
      return;
    }

    sendingRef.current = true;

    setResetting(true);

    setMessages([
      createWelcomeMessage(
        business.business_name
      ),
    ]);

    setInput("");

    setError("");

    closeContactForm();

    try {

      const session = await resetSession();

      setBusiness(session.business);

    } catch (error) {

      // The old session is already forgotten: the
      // next question opens a new one, or shows
      // its own error.
      console.error(error);

    } finally {

      sendingRef.current = false;

      setResetting(false);

    }

  }



  // ========================================
  // 7. CUSTOMER EXPERIENCE
  // ========================================

  return (

    <div className="app">

      <Header

        online={online}

        onReset={resetChat}

        businessName={business?.business_name}

        busy={
          busy || resetting || !online || Boolean(contactMode)
        }

        theme={theme}

        onToggleTheme={toggleTheme}

      />

      <main id="main" className="workspace">

        {/* The chat comes first in the page; CSS
            places the business panel beside it on
            a wide screen and below it on a phone. */}

        <section
          className="chat-panel"
          aria-label="Customer support chat"
        >

          <div className="chat-heading">

            <BrandLogo size="small" />

            <div>

              <span className="section-eyebrow">
                AI ASSISTANT
              </span>

              <h2>

                {business
                  ? `${business.business_name} Assistant`
                  : "AI Business Assistant"}

              </h2>

              <p>
                Powered by CoreStore Support
              </p>

            </div>

          </div>

          <div
            className="chat-messages"
            role="log"
            aria-live="polite"
          >

            {initializing && (

              <div className="loading-state">

                <LoaderCircle
                  size={30}
                  className="spinner"
                />

                Connecting to CoreStore Support...

              </div>

            )}

            {messages.map((message, index) => (

              <ChatMessage
                key={message.id}
                message={message}
                assistantName={
                  business
                    ? `${business.business_name} assistant`
                    : undefined
                }
                businessName={business?.business_name}
                onRequestHuman={
                  online && !busy && !contactMode
                    ? () => openContactForm("ticket")
                    : undefined
                }
                // Only the latest answer's proposal is
                // offered: earlier ones go out of date.
                onRequestCallback={
                  online &&
                  !busy &&
                  !contactMode &&
                  index === messages.length - 1
                    ? (proposal) =>
                        openContactForm("lead", proposal)
                    : undefined
                }
              />

            ))}

            {busy && (

              <div className="typing-indicator">

                <LoaderCircle
                  size={18}
                  className="spinner"
                />

                Preparing an answer...

              </div>

            )}

            <div ref={bottomRef} />

          </div>

          {error && (

            <div
              className="error-notice"
              role="alert"
            >

              <AlertCircle size={20} />

              <span>{error}</span>

              {!online && !initializing && (

                <button
                  onClick={() =>
                    setConnectionAttempt(
                      (previous) => previous + 1
                    )
                  }
                >

                  Try again

                </button>

              )}

            </div>

          )}

          
{/* CUSTOMER CHAT CONTROLS */}

<div className="chat-controls">

  {/* Suggested questions */}

  {messages.length <= 1 &&
    online &&
    !contactMode && (

      <div className="suggestions">

        {suggestions.map((question) => (

          <button
            key={question}
            type="button"
            disabled={busy || resetting}
            onClick={() => handleSend(question)}
          >
            {question}
          </button>

        ))}

      </div>

  )}


  {/* Display either contact form or chat input */}

  {contactMode && business ? (

    <ContactForm
      key={`${contactMode}-${contactProposal?.proposal_id ?? ""}`}
      mode={contactMode}
      businessName={business.business_name}
      transcript={buildTranscript(messages)}
      proposal={contactProposal}
      onClose={closeContactForm}
    />

  ) : (

    <>

      {/* Business action buttons */}

      <div className="contact-actions">

        <button
          type="button"
          className="contact-secondary"
          disabled={!online || busy || resetting}
          onClick={() => openContactForm("lead")}
        >
          Request consultation
        </button>

        <button
          type="button"
          className="contact-secondary"
          disabled={!online || busy || resetting}
          onClick={() => openContactForm("ticket")}
        >
          Request human assistance
        </button>

      </div>


      {/* Original customer chat input */}

      <ChatInput
        value={input}
        onChange={setInput}
        onSubmit={() => handleSend()}
        busy={busy}
        disabled={!online || initializing || resetting}
        inputRef={inputRef}
      />

    </>

  )}

</div>


        </section>

        <BusinessProfile business={business} />

      </main>

      <footer className="app-footer">

        <BrandLogo size="avatar" />

        <div>

          <strong>Powered by CoreStore AI</strong>

          <p>
            The Core of Your Business,
            Powered by AI.
          </p>

        </div>

      </footer>

      <div className="app-footer-privacy">
        <a
          className="deletion-request-link"
          href={`/privacy${window.location.search}`}
        >
          Privacy
        </a>
        <DeletionRequestForm
          businessName={business?.business_name}
        />
      </div>

    </div>
  );
}



