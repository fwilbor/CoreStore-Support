// ==========================================
// CORESTORE SUPPORT
// Website widget entry point (v0.7 step 4)
// ==========================================

// Imported first: it starts listening for the
// embedding page before anything is drawn.
import "./embed.js";

import { StrictMode } from "react";
import { createRoot } from "react-dom/client";

import "../index.css";
import "../App.css";
import "./widget.css";

import WidgetApp from "./WidgetApp.jsx";


createRoot(
  document.getElementById("widget-root")
).render(

  <StrictMode>
    <WidgetApp />
  </StrictMode>

);
