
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


import {
  getHealth,
  getBusiness,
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

// IMP-016: earlier turns sent with each question
const MAX_HISTORY_TURNS = 10;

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

  const [online, setOnline] = useState(false);

  const [initializing, setInitializing] =
    useState(true);

  const [messages, setMessages] = useState([]);

  const [input, setInput] = useState("");

  const [busy, setBusy] = useState(false);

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

        const [health, profile] =
          await Promise.all([

            getHealth(controller.signal),

            getBusiness(controller.signal),

          ]);

        if (!active) return;

        if (
          health.status !== "healthy" ||
          health.business !== profile.business_name
        ) {
          throw new Error(
            "Backend configuration is not ready."
          );
        }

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
          "Unable to connect to CoreStore Support. " +
          "Please verify that the backend is running."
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


  // ========================================
  // 4. CHAT SCROLLING
  // ========================================

  useEffect(() => {

    bottomRef.current?.scrollIntoView({
      behavior: "auto",
    });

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

    // Conversation so far, before this question
    const history = buildTranscript(
      messages,
      MAX_HISTORY_TURNS
    );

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
        await sendMessage(cleanQuestion, history);

      const assistantMessage = {

        id: crypto.randomUUID(),

        role: "assistant",

        text: response.answer,

        category: response.category,

        requiresHuman: response.requires_human,

        sources: response.source_ids,

      };

      setMessages((previous) => [
        ...previous,
        assistantMessage,
      ]);

    } catch (error) {

      console.error(error);

      // 429: the visitor or the business reached
      // a message limit (IMP-014).
      setError(
        error.message?.includes("429")
          ? "You're sending messages very quickly. " +
            "Please wait a moment and try again."
          : "Unable to retrieve a response. " +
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
  // 6. RESET CONVERSATION
  // ========================================

 
function resetChat() {

  if (sendingRef.current || !business) {
    return;
  }

  setMessages([
    createWelcomeMessage(
      business.business_name
    ),
  ]);

  setInput("");

  setError("");

  // Reset the contact form
  setContactMode(null);

}



  // ========================================
  // 7. CUSTOMER EXPERIENCE
  // ========================================

  return (

    <div className="app">

      <Header

        online={online}

        onReset={resetChat}

        busy={busy || !online || Boolean(contactMode)}

        theme={theme}

        onToggleTheme={toggleTheme}

      />

      <main className="workspace">

        <BusinessProfile business={business} />

        <section
          className="chat-panel"
          aria-label="Customer support chat"
        >

          <div className="chat-heading">

            <BrandLogo size="small" />

            <div>

              <span className="section-eyebrow">
                INTELLIGENT CUSTOMER ENGAGEMENT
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

            {messages.map((message) => (

              <ChatMessage
                key={message.id}
                message={message}
                onRequestHuman={
                  online && !busy && !contactMode
                    ? () => setContactMode("ticket")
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

                CoreStore AI is preparing
                a response...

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

                  Retry connection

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
            disabled={busy}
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
      key={contactMode}
      mode={contactMode}
      businessName={business.business_name}
      transcript={buildTranscript(messages)}
      onClose={() => setContactMode(null)}
    />

  ) : (

    <>

      {/* Business action buttons */}

      <div className="contact-actions">

        <button
          type="button"
          className="contact-secondary"
          disabled={!online || busy}
          onClick={() => setContactMode("lead")}
        >
          Request consultation
        </button>

        <button
          type="button"
          className="contact-secondary"
          disabled={!online || busy}
          onClick={() => setContactMode("ticket")}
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
        disabled={!online || initializing}
      />

    </>

  )}

</div>


        </section>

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

    </div>
  );
}



