import { useEffect, useSyncExternalStore } from "react";

import { KEYS, useLocal, writeLocal } from "./local-store";

export const THEMES = [
  { id: "ivory", name: "Ivory Navy", mode: "Light" },
  { id: "sage", name: "Sage Garden", mode: "Light" },
  { id: "midnight", name: "Midnight", mode: "Dark" },
  { id: "emerald", name: "Emerald Night", mode: "Dark" },
];

const DARK = new Set(["midnight", "emerald"]);

/** Runs before the first paint so the saved (or system) theme shows without a flash. */
export const THEME_INIT_SCRIPT = `(function(){try{var t=localStorage.getItem("${KEYS.theme}");if(["ivory","sage","midnight","emerald"].indexOf(t)<0){t=matchMedia("(prefers-color-scheme: dark)").matches?"midnight":"ivory"}var d=document.documentElement;d.setAttribute("data-theme",t);if(t==="midnight"||t==="emerald")d.classList.add("dark")}catch(e){}})();`;

function subscribeSystem(listener: () => void): () => void {
  const query = window.matchMedia("(prefers-color-scheme: dark)");
  query.addEventListener("change", listener);
  return () => query.removeEventListener("change", listener);
}

export function applyTheme(theme: string): void {
  const root = document.documentElement;
  root.setAttribute("data-theme", theme);
  root.classList.toggle("dark", DARK.has(theme));
  const background = getComputedStyle(root).getPropertyValue("--background").trim();
  const meta = document.querySelector('meta[name="theme-color"]');
  if (meta && background) meta.setAttribute("content", background);
}

/** The chosen theme; the first time, the device's light or dark preference decides. */
export function useTheme(): { theme: string; setTheme: (id: string) => void } {
  const saved = useLocal(KEYS.theme);
  const systemDark = useSyncExternalStore(
    subscribeSystem,
    () => window.matchMedia("(prefers-color-scheme: dark)").matches,
    () => false,
  );
  const valid = THEMES.some((t) => t.id === saved);
  const theme = valid && saved ? saved : systemDark ? "midnight" : "ivory";

  useEffect(() => {
    applyTheme(theme);
  }, [theme]);

  return { theme, setTheme: (id) => writeLocal(KEYS.theme, id) };
}
