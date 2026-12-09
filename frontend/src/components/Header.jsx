
import {
  RotateCcw,
  Sun,
  Moon,
} from "lucide-react";

import BrandLogo from "./BrandLogo";


export default function Header({
  // The business this support page is for. Empty
  // while the page is connecting.
  businessName,
  online,
  onReset,
  busy,
  theme,
  onToggleTheme,
}) {

  return (

    <header className="app-header">

      <div className="brand">

        <BrandLogo size="medium" />

        <div className="brand-copy">

          <span className="brand-eyebrow">
            CUSTOMER SUPPORT
          </span>

          <h1>{businessName || "Customer support"}</h1>

          <p>
            Ask a question or reach the team.
          </p>

        </div>

      </div>

      <div className="header-actions">

        <span className="connection-status">

          <span
            className={
              online
                ? "status-dot online"
                : "status-dot offline"
            }
          />

          {online
            ? "Assistant available"
            : "Assistant unavailable"}

        </span>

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

          {theme === "dark"
            ? <Sun size={19} />
            : <Moon size={19} />}

        </button>

        <button

          type="button"
          className="reset-button"
          onClick={onReset}
          disabled={busy}

        >

          <RotateCcw size={16} />

          New chat

        </button>

      </div>

    </header>
  );
}
