"use client";

import { useRouter } from "next/navigation";

/**
 * A table row that opens a record when clicked anywhere on it (or with Enter when focused).
 * Buttons, links and form fields inside the row keep their own action.
 */
export function RowLink({ href, newTab = false, label, children }: { href: string; newTab?: boolean; label: string; children: React.ReactNode }) {
  const router = useRouter();
  const open = (forceNewTab = false) => {
    if (newTab || forceNewTab) window.open(href, "_blank", "noopener");
    else router.push(href);
  };
  return (
    <tr className="row-link" tabIndex={0} aria-label={label} title={label}
      onClick={(e) => {
        if ((e.target as HTMLElement).closest("a, button, input, select, textarea, label")) return;
        open(e.metaKey || e.ctrlKey);
      }}
      onKeyDown={(e) => {
        if (e.key === "Enter" && e.target === e.currentTarget) { e.preventDefault(); open(); }
      }}>
      {children}
    </tr>
  );
}
