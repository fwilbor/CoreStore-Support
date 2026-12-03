// ==========================================
// CORESTORE SUPPORT v0.6
// Application Entry Point
// ==========================================

import { StrictMode } from "react";
import { createRoot } from "react-dom/client";


// ==========================================
// 1. GLOBAL STYLES
// ==========================================

import "./index.css";
import "./App.css";


// ==========================================
// 2. APPLICATION COMPONENTS
// ==========================================

import App from "./App.jsx";

import AdminDashboard
  from "./components/AdminDashboard.jsx";

import PrivacyNotice
  from "./components/PrivacyNotice.jsx";


// ==========================================
// 3. DETERMINE THE REQUESTED WORKSPACE
// ==========================================

// Read the requested URL path.

const currentPath =
  window.location.pathname;


// Remove trailing slashes.

const normalizedPath =
  currentPath.replace(/\/+$/, "") || "/";


// Determine whether the user is
// requesting the administrator workspace.

const isAdmin =
  normalizedPath === "/admin";


// ==========================================
// 4. RENDER THE APPROPRIATE APPLICATION
// ==========================================

createRoot(
  document.getElementById("root")
).render(

  <StrictMode>

    {isAdmin

      ? <AdminDashboard />

      : normalizedPath === "/privacy"

        ? <PrivacyNotice />

        : <App />

    }

  </StrictMode>

);
