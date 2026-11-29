
import {
  Building2,
  Clock,
  Layers,
  ShieldCheck,
} from "lucide-react";

import BrandLogo from "./BrandLogo";


export default function BusinessProfile({
  business,
}) {

  if (!business) {
    return null;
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

      <p className="industry">
        {business.industry}
      </p>

      <p className="business-description">
        {business.description}
      </p>

      <section className="business-section">

        <h3>

          <Layers size={17} />

          Products & Services

        </h3>

        <ul>

          {business.products_and_services.map(
            (service) => (

              <li key={service}>
                {service}
              </li>

            )
          )}

        </ul>

      </section>

      <section className="business-section">

        <h3>

          <Clock size={17} />

          Business Hours

        </h3>

        <p>{business.business_hours}</p>

      </section>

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

    </aside>
  );
}
