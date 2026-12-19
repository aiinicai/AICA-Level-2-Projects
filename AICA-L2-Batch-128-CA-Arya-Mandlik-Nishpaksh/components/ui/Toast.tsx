"use client";

import { useEffect, useState } from "react";
import { usePathname, useSearchParams } from "next/navigation";
import { Icon } from "@/components/icons";

/** Success toast ("Reminder sent to 4 people.") shown from the ?msg= query parameter. */
export function Toast() {
  const params = useSearchParams();
  const pathname = usePathname();
  const msg = params.get("msg");
  const [shown, setShown] = useState<string | null>(null);

  useEffect(() => {
    if (!msg) return;
    setShown(msg);
    const next = new URLSearchParams(params.toString());
    next.delete("msg");
    // Tidy the address bar without a server round trip. A router.replace here used to start a
    // second navigation while the action's own refresh was still running, which could leave the
    // screen stuck on "pending" with the old data (found in the Phase 6 end-to-end run).
    window.history.replaceState(window.history.state, "", pathname + (next.size ? `?${next}` : ""));
  }, [msg, params, pathname]);

  // Fade out after 6 seconds. Kept apart from the effect above, whose clean-up runs as soon as
  // the ?msg= parameter is removed and used to cancel the timer, so the toast never went away.
  useEffect(() => {
    if (!shown) return;
    const t = setTimeout(() => setShown(null), 6000);
    return () => clearTimeout(t);
  }, [shown]);

  if (!shown) return null;
  return (
    <div className="toast modal-fixed" role="status">
      <span className="ok"><Icon name="check" size={14} /></span>
      <span>{shown}</span>
      <button className="ib" type="button" aria-label="Dismiss" onClick={() => setShown(null)}><Icon name="x" size={14} /></button>
    </div>
  );
}
