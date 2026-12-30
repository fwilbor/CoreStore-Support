// ==========================================
// CORESTORE SUPPORT
// Does the window match a CSS media query?
// ==========================================
//
// Used where the markup itself must differ between
// wide and narrow screens, not only its styling.
// Follows the window as it is resized.

import { useEffect, useState } from "react";


export function useMediaQuery(query) {

  const [matches, setMatches] = useState(
    () => window.matchMedia(query).matches
  );

  useEffect(() => {

    const media = window.matchMedia(query);

    const update = () => setMatches(media.matches);

    update();

    media.addEventListener("change", update);

    return () => media.removeEventListener("change", update);

  }, [query]);

  return matches;

}
