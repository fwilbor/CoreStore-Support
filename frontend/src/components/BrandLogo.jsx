
import corestoreLogo
  from "../assets/branding/corestore-logo.jpg";


export default function BrandLogo({
  size = "medium",
}) {

  return (

    <img

      src={corestoreLogo}

      alt="CoreStore AI"

      className={`brand-logo brand-logo--${size}`}

      draggable={false}

    />

  );
}
