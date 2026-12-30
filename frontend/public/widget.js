/*
 * CoreStore Support: website widget loader (v0.7 step 4).
 *
 * Add to a website, just before </body>:
 *
 *   <script src="https://YOUR-CORESTORE-ADDRESS/widget.js"
 *           data-business="your-business-slug" async></script>
 *
 * Optional: data-position="left" puts the button in
 * the bottom-left corner.
 *
 * The assistant runs inside a frame served by
 * CoreStore, isolated from this page. The script
 * only places the frame and changes its size when
 * the assistant is opened or closed. It reads
 * nothing from the page and adds no cookies.
 */

(function () {

  "use strict";

  var script = document.currentScript;

  if (!script || window.__corestoreWidgetLoaded) return;

  var business = (script.getAttribute("data-business") || "")
    .trim()
    .toLowerCase();

  // A slug or business ID: letters, digits and dashes.
  if (!/^[a-z0-9-]{3,60}$/.test(business)) {

    console.warn(
      "CoreStore widget: add data-business=\"your-business-slug\" " +
      "to the script tag."
    );

    return;

  }

  window.__corestoreWidgetLoaded = true;

  var home = new URL(script.src, window.location.href).origin;

  var side =
    script.getAttribute("data-position") === "left" ? "left" : "right";

  var CLOSED = 88;

  var OPEN_WIDTH = 420;

  var OPEN_HEIGHT = 700;

  // At or below this width the open assistant
  // fills the screen.
  var PHONE_WIDTH = 480;

  var open = false;

  var frame = document.createElement("iframe");

  frame.src =
    home + "/widget.html?business=" + encodeURIComponent(business);

  frame.title = "Chat assistant";

  frame.setAttribute("loading", "lazy");

  frame.style.cssText = [
    "position:fixed",
    "bottom:0",
    side + ":0",
    "border:0",
    "margin:0",
    "padding:0",
    "background:transparent",
    // Matches the frame's own page, so the frame
    // stays see-through around the button.
    "color-scheme:light",
    "z-index:2147483000",
    "max-width:100vw",
    "max-height:100dvh"
  ].join(";");


  function resize() {

    var phone = window.innerWidth <= PHONE_WIDTH;

    if (!open) {

      frame.style.width = CLOSED + "px";

      frame.style.height = CLOSED + "px";

    } else if (phone) {

      frame.style.width = "100vw";

      frame.style.height = "100dvh";

    } else {

      frame.style.width = OPEN_WIDTH + "px";

      frame.style.height =
        "min(" + OPEN_HEIGHT + "px, 100dvh)";

    }

  }


  // Tells the frame which website it is on. The
  // browser attaches this page's real origin to the
  // message; the frame does not trust its contents.

  function hello() {

    if (frame.contentWindow) {

      frame.contentWindow.postMessage(
        { source: "corestore-embed", type: "hello" },
        home
      );

    }

  }


  // The page may open the assistant itself, for
  // example from a "Chat with us" button:
  //
  //   window.CoreStoreWidget.open()
  //   window.CoreStoreWidget.ask("Do you repair flat roofs?")
  //
  // ask() opens the assistant and sends the question
  // for the visitor. Requests made before the frame
  // is ready are kept and sent once it is.
  // CoreStoreWidget.available becomes false when the
  // assistant cannot be shown on this website.

  var ready = false;

  var queued = [];

  function tell(message) {

    if (ready && frame.contentWindow) {

      frame.contentWindow.postMessage(message, home);

    } else {

      queued.push(message);

    }

  }

  window.CoreStoreWidget = {

    available: true,

    open: function () {

      tell({ source: "corestore-embed", type: "open" });

    },

    ask: function (question) {

      tell({
        source: "corestore-embed",
        type: "ask",
        question: String(question || "").slice(0, 2000)
      });

    }

  };


  window.addEventListener("message", function (event) {

    // Only our own frame, only from CoreStore.
    if (
      event.origin !== home ||
      event.source !== frame.contentWindow
    ) {
      return;
    }

    var message = event.data;

    if (!message || message.source !== "corestore-widget") return;

    if (message.type === "ready") {

      hello();

      ready = true;

      while (queued.length) {
        tell(queued.shift());
      }

    } else if (message.type === "open" || message.type === "close") {

      open = message.type === "open";

      resize();

    } else if (message.type === "unavailable") {

      // Not set up for this website: show nothing,
      // and tell whoever is installing it why.
      frame.style.display = "none";

      window.CoreStoreWidget.available = false;

      console.warn(
        "CoreStore widget: the assistant could not be shown on " +
        window.location.origin + ". Check that this exact address " +
        "is listed under \"Websites allowed to show the assistant\" " +
        "in the Website Widget tab of your CoreStore dashboard. If " +
        "it is, the service may be briefly unavailable."
      );

    }

  });

  frame.addEventListener("load", hello);

  window.addEventListener("resize", resize);

  resize();


  function place() {

    document.body.appendChild(frame);

  }

  if (document.body) {
    place();
  } else {
    document.addEventListener("DOMContentLoaded", place);
  }

})();
