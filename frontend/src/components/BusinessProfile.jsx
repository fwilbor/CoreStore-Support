// ==========================================
// CORESTORE SUPPORT
// The business panel on the customer page
// ==========================================
//
// Beside the chat on a wide screen. On a phone the
// chat comes first and this folds into an "About"
// section below it, so the conversation is the
// first thing a visitor sees.
//
// Only what the business has filled in is shown:
// an empty description, an empty service list or
// unset hours leave no gap and no "Not specified".

import {
  Building2,
  ChevronDown,
  Clock,
  Layers,
  ShieldCheck,
} from "lucide-react";

import BrandLogo from "./BrandLogo";

import { useMediaQuery } from "../useMediaQuery";


// Must match the breakpoint in App.css where the
// workspace becomes one column.
const NARROW = "(max-width: 900px)";

// The database's default before an owner sets hours.
const UNSET = new Set(["", "not specified", "n/a", "none"]);


function hasText(value) {

  return Boolean(value) && !UNSET.has(String(value).trim().toLowerCase());

}


function ProfileBody({ business }) {

  const services = (business.products_and_services ?? []).filter(hasText);

  return (

    <>

      {hasText(business.description) && (
        <p className="business-description">
          {business.description}
        </p>
      )}

      {services.length > 0 && (

        <section className="business-section">

          <h3>

            <Layers size={17} />

            Products & Services

          </h3>

          <ul>

            {services.map((service) => (

              <li key={service}>
                {service}
              </li>

            ))}

          </ul>

        </section>

      )}

      {hasText(business.business_hours) && (

        <section className="business-section">

          <h3>

            <Clock size={17} />

            Business Hours

          </h3>

          <p>{business.business_hours}</p>

        </section>

      )}

      <div className="business-disclaimer">

        <ShieldCheck size={20} />

        <p>
          Service availability and pricing
          may require human confirmation.
        </p>

      </div>

      <div className="sidebar-branding">

        <BrandLogo size="small" />

        <div>

          <span>Powered by</span>

          <strong>CoreStore AI</strong>

        </div>

      </div>

    </>

  );

}


export default function BusinessProfile({
  business,
}) {

  const narrow = useMediaQuery(NARROW);

  if (!business) {
    return null;
  }

  // Phone: folded below the chat.
  if (narrow) {

    return (

      <aside className="business-panel business-panel--folded">

        <details className="business-details">

          <summary>

            <span className="business-details-icon" aria-hidden="true">
              <Building2 size={18} />
            </span>

            <span className="business-details-title">

              <strong>About {business.business_name}</strong>

              {hasText(business.industry) && (
                <span>{business.industry}</span>
              )}

            </span>

            <ChevronDown
              size={18}
              className="business-details-chevron"
              aria-hidden="true"
            />

          </summary>

          <div className="business-details-body">

            <ProfileBody business={business} />

          </div>

        </details>

      </aside>

    );

  }

  return (

    <aside className="business-panel">

      <div className="business-avatar">

        <Building2 size={30} />

      </div>

      <span className="section-eyebrow">
        BUSINESS WORKSPACE
      </span>

      <h2>{business.business_name}</h2>

      {hasText(business.industry) && (
        <p className="industry">
          {business.industry}
        </p>
      )}

      <ProfileBody business={business} />

    </aside>

  );

}
