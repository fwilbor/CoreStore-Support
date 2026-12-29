// ==========================================
// CORESTORE SUPPORT
// Light and dark theme, saved per browser
// ==========================================
//
// The customer page (App.jsx) and the dashboard
// keep their own copies of this logic. The public
// pages (landing, sign-up) share this one. All use
// the same storage key, so the choice carries
// across the whole site.

import { useEffect, useState } from "react";


const STORAGE_KEY = "corestore-theme";


export function useTheme() {

  const [theme, setTheme] = useState(() => {

    try {

      return localStorage.getItem(STORAGE_KEY) === "light"
        ? "light"
        : "dark";

    } catch {

      return "dark";

    }

  });

  useEffect(() => {

    document.documentElement.dataset.theme = theme;

    try {

      localStorage.setItem(STORAGE_KEY, theme);

    } catch {

      // The theme still works without storage.

    }

  }, [theme]);

  function toggleTheme() {

    setTheme((previous) =>
      previous === "dark" ? "light" : "dark"
    );

  }

  return { theme, toggleTheme };

}
