import { useEffect } from "react";

/**
 * Makes the organiser screens more compact on a phone. It switches on a class on the page, which
 * shrinks the text size and spacing there (see styles.css). The guest app never uses it.
 */
export function useCompactOrganiser(): void {
  useEffect(() => {
    document.documentElement.classList.add("org-mode");
    return () => document.documentElement.classList.remove("org-mode");
  }, []);
}