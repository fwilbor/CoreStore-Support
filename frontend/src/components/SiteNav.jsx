// ==========================================
// CORESTORE AI: the top bar of every page
// ==========================================
//
// The public pages show section links and Sign in /
// Sign up. The dashboard and the customer page use
// the same bar with a page title and their own
// controls instead, so the site reads as one.

import { Moon, Sun } from "lucide-react";

import BrandLogo from "./BrandLogo";

import "../Landing.css";


export default function SiteNav({
  theme,
  onToggleTheme,
  // Section links, shown on the landing page only.
  sections = [],
  // A page name beside the brand, as the page's
  // heading (the dashboard, the customer page).
  title = null,
  // The brand's own name next to the logo. The
  // customer page shows the business's name as the
  // title instead, so it leaves this out.
  brandName = "CoreStore AI",
  // Sign in / Sign up, for the public pages.
  links = true,
  // Extra controls on the right.
  children = null,
}) {

  return (

    <header className="lp-nav">

      <a className="lp-skip" href="#main">
        Skip to content
      </a>

      <a className="lp-brand" href="/" aria-label="CoreStore AI home">

        <BrandLogo size="small" />

        {brandName && <span>{brandName}</span>}

      </a>

      {title && (
        <h1 className="lp-nav-title">{title}</h1>
      )}

      {sections.length > 0 && (

        <nav className="lp-nav-sections" aria-label="Page sections">

          {sections.map((section) => (

            <a key={section.href} href={section.href}>
              {section.label}
            </a>

          ))}

        </nav>

      )}

      <div className="lp-nav-actions">

        {children}

        <button
          type="button"
          className="icon-button"
          aria-label={
            theme === "dark"
              ? "Switch to light mode"
              : "Switch to dark mode"
          }
          onClick={onToggleTheme}
        >
          {theme === "dark" ? <Sun size={18} /> : <Moon size={18} />}
        </button>

        {links && (

          <>

            <a className="lp-button lp-button--quiet" href="/admin">
              Sign in
            </a>

            <a className="lp-button lp-button--primary" href="/signup">
              Sign up
            </a>

          </>

        )}

      </div>

    </header>

  );

}
