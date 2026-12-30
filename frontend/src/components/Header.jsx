// ==========================================
// CORESTORE SUPPORT: top bar of the customer page
// ==========================================
//
// The site's shared top bar (SiteNav) with the
// business's name as the page title, the
// assistant's status, and "New chat".

import { RotateCcw } from "lucide-react";

import SiteNav from "./SiteNav";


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

    <SiteNav
      theme={theme}
      onToggleTheme={onToggleTheme}
      title={businessName || "Customer support"}
      brandName={null}
      links={false}
    >

      <span className="connection-status">

        <span
          className={
            online
              ? "status-dot online"
              : "status-dot offline"
          }
        />

        <span className="connection-status-text">
          {online
            ? "Assistant available"
            : "Assistant unavailable"}
        </span>

      </span>

      <button
        type="button"
        className="reset-button"
        onClick={onReset}
        disabled={busy}
      >

        <RotateCcw size={16} />

        New chat

      </button>

    </SiteNav>

  );

}
