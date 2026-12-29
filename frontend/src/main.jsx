// ==========================================
// CORESTORE SUPPORT v0.7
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

import LandingPage
  from "./components/LandingPage.jsx";

import PrivacyNotice
  from "./components/PrivacyNotice.jsx";

import SignUpPage
  from "./components/SignUpPage.jsx";


// ==========================================
// 3. DETERMINE THE REQUESTED PAGE
// ==========================================
//
//   /          what CoreStore is, pricing, sign-up
//   /signup    create a business
//   /chat      the customer assistant
//              (?business=<slug> for a business
//              other than the deployment's default)
//   /admin     the Business Operations Center
//   /privacy   the privacy notice
//
// The host serves index.html for each of these.
// An older "try it" link, /?business=<slug>, still
// opens the assistant.

const normalizedPath =
  window.location.pathname.replace(/\/+$/, "") || "/";

const namesBusiness = new URLSearchParams(
  window.location.search
).has("business");

function pageFor(path) {

  switch (path) {

    case "/admin":
      return <AdminDashboard />;

    case "/privacy":
      return <PrivacyNotice />;

    case "/signup":
      return <SignUpPage />;

    case "/chat":
      return <App />;

    case "/":
      return namesBusiness ? <App /> : <LandingPage />;

    default:
      return <LandingPage />;

  }

}


// ==========================================
// 4. RENDER THE APPROPRIATE PAGE
// ==========================================

createRoot(
  document.getElementById("root")
).render(

  <StrictMode>

    {pageFor(normalizedPath)}

  </StrictMode>

);
