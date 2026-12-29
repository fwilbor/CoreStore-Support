// ==========================================
// CORESTORE AI: top bar of the public pages
// ==========================================

import { Moon, Sun } from "lucide-react";

import BrandLogo from "./BrandLogo";


export default function SiteNav({
  theme,
  onToggleTheme,
  // Section links, shown on the landing page only.
  sections = [],
}) {

  return (

    <header className="lp-nav">

      <a className="lp-skip" href="#main">
        Skip to content
      </a>

      <a className="lp-brand" href="/">

        <BrandLogo size="small" />

        <span>CoreStore AI</span>

      </a>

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

        <a className="lp-button lp-button--quiet" href="/admin">
          Sign in
        </a>

        <a className="lp-button lp-button--primary" href="/signup">
          Sign up
        </a>

      </div>

    </header>

  );

}
