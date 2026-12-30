// ==========================================
// CORESTORE SUPPORT
// Website widget (v0.7 step 4)
// ==========================================
//
// The assistant as it appears on a business's own
// website: a launcher button that opens a chat
// panel. It runs inside a frame (see
// public/widget.js) and uses the same chat, callback
// and support-request parts as the customer
// workspace.
//
// Keyboard: the launcher is a button. Opening moves
// focus into the panel; Escape or the close button
// closes it and returns focus to the launcher.
//
// Nothing is created on the server until a visitor
// opens the widget: only then is a session started.

import { useEffect, useRef, useState } from "react";

import {
  AlertCircle,
  LoaderCircle,
  MessageCircle,
  X,
} from "lucide-react";

import ChatInput from "../components/ChatInput";
import ChatMessage from "../components/ChatMessage";
import ContactForm from "../components/ContactForm";
import DeletionRequestForm
  from "../components/DeletionRequestForm";

import {
  getWidgetConfig,
  sendMessage,
  setEmbedOrigin,
  startSession,
} from "../services/api";

import {
  announceReady,
  embedOrigin,
  notifyParent,
  onParentRequest,
} from "./embed.js";


const DEFAULT_ACCENT = "#176b9b";

const MAX_TRANSCRIPT_MESSAGES = 20;

// ?open=1 starts with the panel open (used by the
// preview in the Business Operations Center).
const START_OPEN =
  new URLSearchParams(window.location.search).get("open") === "1";


// Black or white text, whichever is easier to read
// on the business's colour (WCAG contrast ratio).

function textOn(hex) {

  const channels = [1, 3, 5].map((start) => {

    const value = parseInt(hex.slice(start, start + 2), 16) / 255;

    return value <= 0.03928
      ? value / 12.92
      : ((value + 0.055) / 1.055) ** 2.4;

  });

  const luminance =
    0.2126 * channels[0] +
    0.7152 * channels[1] +
    0.0722 * channels[2];

  const withWhite = 1.05 / (luminance + 0.05);

  const withDark = (luminance + 0.05) / 0.06;

  return withWhite >= withDark ? "#ffffff" : "#141b23";

}


function buildTranscript(messages) {

  return messages
    .filter((message) => !message.isWelcome)
    .slice(-MAX_TRANSCRIPT_MESSAGES)
    .map((message) => ({
      role: message.role === "user" ? "customer" : "assistant",
      text: message.text.slice(0, 2000),
    }));

}


export default function WidgetApp() {

  // null while loading; the widget draws nothing
  // until it knows it may run on this website.
  const [config, setConfig] = useState(null);

  const [open, setOpen] = useState(false);

  // idle | starting | ready | failed
  const [session, setSession] = useState("idle");

  const [messages, setMessages] = useState([]);

  const [input, setInput] = useState("");

  const [busy, setBusy] = useState(false);

  const [error, setError] = useState("");

  const [contactMode, setContactMode] = useState(null);

  const [contactProposal, setContactProposal] = useState(null);

  const launcherRef = useRef(null);

  const panelRef = useRef(null);

  const bottomRef = useRef(null);

  const sendingRef = useRef(false);

  const inputRef = useRef(null);

  // Set when the contact form closes, so focus goes
  // back to the question box.
  const restoreFocusRef = useRef(false);

  const sessionRef = useRef("idle");

  const wasOpen = useRef(false);

  // A request from the page the widget is on (see
  // onParentRequest): a question to send once the
  // conversation is ready, and whether to open as
  // soon as the settings arrive.
  const pendingAskRef = useRef(null);

  const openWhenLoadedRef = useRef(false);

  const configRef = useRef(null);

  const [askTick, setAskTick] = useState(0);

  const online = session === "ready";


  // ========================================
  // 1. SESSION: STARTED WHEN FIRST OPENED
  // ========================================

  async function beginSession(settings) {

    if (
      sessionRef.current === "starting" ||
      sessionRef.current === "ready"
    ) {
      return;
    }

    sessionRef.current = "starting";

    setSession("starting");

    setError("");

    try {

      await startSession();

      sessionRef.current = "ready";

      setSession("ready");

      setMessages([{
        id: crypto.randomUUID(),
        role: "assistant",
        isWelcome: true,
        text:
          settings.greeting ||
          `Hi! I'm the AI assistant for ${settings.business_name}. ` +
          "How can I help you today?",
      }]);

    } catch {

      sessionRef.current = "failed";

      setSession("failed");

      setError(
        "The assistant can't be reached right now. " +
        "Please try again in a moment."
      );

    }

  }


  function openWidget(settings = config) {

    if (!settings) return;

    notifyParent("open");

    setOpen(true);

    beginSession(settings);

  }


  function closeWidget() {

    setOpen(false);

    notifyParent("close");

  }


  useEffect(() => {

    if (!contactMode && restoreFocusRef.current) {

      restoreFocusRef.current = false;

      inputRef.current?.focus();

    }

  }, [contactMode]);


  // ========================================
  // 2. LOAD THE BUSINESS'S WIDGET SETTINGS
  // ========================================

  useEffect(() => {

    const controller = new AbortController();

    let active = true;

    embedOrigin
      .then((origin) => {

        setEmbedOrigin(origin);

        return getWidgetConfig(controller.signal);

      })
      .then((settings) => {

        if (!active) return;

        setConfig(settings);

        configRef.current = settings;

        if (START_OPEN || openWhenLoadedRef.current) {
          openWidget(settings);
        }

      })
      .catch(() => {

        // Not allowed on this website, or the
        // business is unavailable: show nothing.
        if (active) notifyParent("unavailable");

      });

    return () => {

      active = false;

      controller.abort();

    };

    // Runs once: the settings are loaded when the
    // widget is placed on the page.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);


  // ========================================
  // 2b. REQUESTS FROM THE PAGE
  // ========================================
  // "Chat with us" buttons on the business's site
  // (CoreStoreWidget.open / .ask). The question is
  // sent once the conversation is ready and the
  // assistant is not mid-answer.

  useEffect(() => {

    const stop = onParentRequest((request) => {

      if (request.type === "ask") {

        const question = request.question.trim().slice(0, 2000);

        if (question) pendingAskRef.current = question;

      }

      if (configRef.current) {
        openWidget(configRef.current);
      } else {
        openWhenLoadedRef.current = true;
      }

      setAskTick((tick) => tick + 1);

    });

    // Now the loader may deliver what it held.
    announceReady();

    return stop;

    // Registered once; openWidget reaches state
    // through refs and setters only.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);


  useEffect(() => {

    if (online && !busy && pendingAskRef.current) {

      const question = pendingAskRef.current;

      pendingAskRef.current = null;

      handleSend(question);

    }

    // handleSend is recreated each render; what
    // matters is a ready, idle conversation.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [askTick, online, busy]);


  // ========================================
  // 3. FOCUS AND SCROLLING
  // ========================================

  useEffect(() => {

    if (open) {

      panelRef.current?.focus();

    } else if (wasOpen.current) {

      launcherRef.current?.focus();

    }

    wasOpen.current = open;

  }, [open]);


  useEffect(() => {

    bottomRef.current?.scrollIntoView({ behavior: "auto" });

  }, [messages, busy]);


  // ========================================
  // 4. SEND A QUESTION
  // ========================================

  // Sends the box's text, or a question handed in
  // (a suggestion, or a request from the page).
  async function handleSend(text = input) {

    const question = String(text ?? "").trim();

    if (
      !question ||
      question.length > 2000 ||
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
      text: question,
    };

    setMessages((previous) => [...previous, userMessage]);

    try {

      const response = await sendMessage(question);

      setMessages((previous) => [
        ...previous,
        {
          id: crypto.randomUUID(),
          role: "assistant",
          text: response.answer,
          category: response.category,
          requiresHuman: response.requires_human,
          sources: response.source_ids,
          actions: response.proposed_actions ?? [],
        },
      ]);

    } catch (requestError) {

      setError(
        requestError.status === 429
          ? "You're sending messages very quickly. " +
            "Please wait a moment and try again."
          : requestError.status === 409
            ? "This conversation has reached its limit. " +
              "Reload the page to start a new one."
            : "Unable to get an answer. Please try again."
      );

      setInput(question);

      setMessages((previous) =>
        previous.filter((message) => message.id !== userMessage.id)
      );

    } finally {

      sendingRef.current = false;

      setBusy(false);

    }

  }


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
  // 5. THE WIDGET
  // ========================================

  if (!config) return null;

  const accent = config.accent_color || DEFAULT_ACCENT;

  const name = config.business_name;

  return (

    <div
      className="widget"
      style={{
        "--widget-accent": accent,
        "--widget-on-accent": textOn(accent),
      }}
    >

      <button
        ref={launcherRef}
        type="button"
        className="widget-launcher"
        hidden={open}
        aria-haspopup="dialog"
        aria-expanded={open}
        aria-label={`Chat with ${name}`}
        onClick={() => openWidget()}
      >
        <MessageCircle size={26} aria-hidden="true" />
      </button>

      <section
        ref={panelRef}
        className="widget-panel"
        hidden={!open}
        role="dialog"
        aria-label={`${name} assistant`}
        tabIndex={-1}
        onKeyDown={(event) => {
          if (event.key === "Escape") closeWidget();
        }}
      >

        <header className="widget-header">

          <div>

            <h1>{name}</h1>

            <p>AI assistant</p>

          </div>

          <button
            type="button"
            className="widget-close"
            aria-label="Close chat"
            onClick={closeWidget}
          >
            <X size={22} aria-hidden="true" />
          </button>

        </header>

        <div
          className="chat-messages"
          role="log"
          aria-live="polite"
        >

          <p className="widget-notice">{config.notice}</p>

          {session === "starting" && (

            <div className="loading-state">
              <LoaderCircle size={24} className="spinner" />
              Connecting...
            </div>

          )}

          {messages.map((message, index) => (

            <ChatMessage
              key={message.id}
              message={message}
              assistantName={`${name} assistant`}
              businessName={name}
              onRequestHuman={
                online && !busy && !contactMode
                  ? () => openContactForm("ticket")
                  : undefined
              }
              onRequestCallback={
                online &&
                !busy &&
                !contactMode &&
                index === messages.length - 1
                  ? (proposal) => openContactForm("lead", proposal)
                  : undefined
              }
            />

          ))}

          {busy && (

            <div className="typing-indicator">
              <LoaderCircle size={18} className="spinner" />
              Preparing an answer...
            </div>

          )}

          <div ref={bottomRef} />

        </div>

        {error && (

          <div className="error-notice" role="alert">

            <AlertCircle size={20} />

            <span>{error}</span>

            {session === "failed" && (

              <button
                type="button"
                onClick={() => beginSession(config)}
              >
                Try again
              </button>

            )}

          </div>

        )}

        <div className="chat-controls">

          {contactMode ? (

            <ContactForm
              key={`${contactMode}-${contactProposal?.proposal_id ?? ""}`}
              mode={contactMode}
              businessName={name}
              transcript={buildTranscript(messages)}
              proposal={contactProposal}
              onClose={closeContactForm}
            />

          ) : (

            <>

              <div className="contact-actions">

                <button
                  type="button"
                  className="contact-secondary"
                  disabled={!online || busy}
                  onClick={() => openContactForm("lead")}
                >
                  Request a callback
                </button>

                <button
                  type="button"
                  className="contact-secondary"
                  disabled={!online || busy}
                  onClick={() => openContactForm("ticket")}
                >
                  Talk to a person
                </button>

              </div>

              <ChatInput
                value={input}
                onChange={setInput}
                onSubmit={() => handleSend()}
                busy={busy}
                disabled={!online}
                inputRef={inputRef}
              />

            </>

          )}

        </div>

        <footer className="widget-footer">
          <DeletionRequestForm
            businessName={config?.business_name}
          />
          <span>
            <a
              className="deletion-request-link"
              href={`/privacy${window.location.search}`}
              target="_blank"
              rel="noopener noreferrer"
            >
              Privacy
            </a>
            {" · "}Powered by CoreStore AI
          </span>
        </footer>

      </section>

    </div>

  );

}
