
import {
  RotateCcw,
  Sun,
  Moon,
} from "lucide-react";

import BrandLogo from "./BrandLogo";


export default function Header({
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
            CORESTORE AI
          </span>

          <h1>CoreStore Support</h1>

          <p>
            The Core of Your Business,
            Powered by AI.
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
            ? "Service connected"
            : "Service unavailable"}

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
