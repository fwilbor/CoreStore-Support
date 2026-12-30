// ==========================================
// CORESTORE SUPPORT
// Website widget: which page is it embedded in?
// ==========================================
//
// The widget runs in a frame on a business's own
// website. The loader on that website (widget.js)
// sends a "hello" message. The browser attaches the
// sending page's real origin to it, which that page
// cannot change. That origin is what the widget
// reports to the API, where it is checked against
// the business's allowed websites.
//
// Messages to the embedding page carry no content:
// only "ready", "open", "close" and "unavailable".

const FRAMED = window.parent !== window;

const HELLO_WAIT_MS = 1500;

// The frame could not tell which page it is in.
export const UNKNOWN_ORIGIN = "unknown";

let parentOrigin = null;

let settle;


// Resolves with the embedding page's origin, null
// when the widget is not in a frame, or "unknown".

export const embedOrigin = new Promise((resolve) => {
  settle = resolve;
});


function decide(origin) {

  if (parentOrigin !== null) return;

  parentOrigin =
    typeof origin === "string" && /^https?:\/\//.test(origin)
      ? origin
      : UNKNOWN_ORIGIN;

  settle(parentOrigin);

}


// The preview in the Business Operations Center is
// on this same site, so its address can be read.

function sameSiteParent() {

  try {

    return window.parent.location.origin;

  } catch {

    return null;

  }

}


if (!FRAMED) {

  settle(null);

} else if (sameSiteParent()) {

  decide(sameSiteParent());

} else {

  window.addEventListener("message", (event) => {

    if (
      event.source === window.parent &&
      event.data?.source === "corestore-embed" &&
      event.data.type === "hello"
    ) {
      decide(event.origin);
    }

  });

  // Ask the loader to say hello. Nothing is
  // disclosed, so any page may receive this.
  window.parent.postMessage(
    { source: "corestore-widget", type: "ready" },
    "*"
  );

  // Framed without the loader: use what the browser
  // reports, or give up.
  window.setTimeout(() => {

    let reported = window.location.ancestorOrigins?.[0];

    if (!reported && document.referrer) {

      try {
        reported = new URL(document.referrer).origin;
      } catch {
        reported = null;
      }

    }

    decide(reported);

  }, HELLO_WAIT_MS);

}


// Tells the loader the widget is listening, so
// requests it has been holding (an ask() made
// before the frame was ready) are delivered. Sent
// once the request listener below is in place, in
// a frame on any site: it discloses nothing.

export function announceReady() {

  if (FRAMED) {

    window.parent.postMessage(
      { source: "corestore-widget", type: "ready" },
      "*"
    );

  }

}


// The embedding page may ask the assistant to open,
// or to open and send a question (a "Chat with us"
// button, or the try-it buttons on CoreStore's own
// front page). Only the page the frame is in, and
// only once its origin is known, is listened to.
// The question is the visitor's own text, treated
// like anything typed into the box.

export function onParentRequest(handler) {

  function listen(event) {

    if (
      event.source !== window.parent ||
      event.origin !== parentOrigin ||
      parentOrigin === UNKNOWN_ORIGIN ||
      event.data?.source !== "corestore-embed"
    ) {
      return;
    }

    if (event.data.type === "open") {

      handler({ type: "open" });

    } else if (
      event.data.type === "ask" &&
      typeof event.data.question === "string"
    ) {

      handler({ type: "ask", question: event.data.question });

    }

  }

  window.addEventListener("message", listen);

  return () => window.removeEventListener("message", listen);

}


// Tell the embedding page to resize or hide the
// frame. Sent to that page only.

export function notifyParent(type) {

  if (
    FRAMED &&
    parentOrigin &&
    parentOrigin !== UNKNOWN_ORIGIN
  ) {

    window.parent.postMessage(
      { source: "corestore-widget", type },
      parentOrigin
    );

  }

}
