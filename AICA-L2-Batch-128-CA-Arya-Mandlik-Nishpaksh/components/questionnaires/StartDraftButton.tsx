"use client";

import { useState, useTransition } from "react";
import { useRouter } from "next/navigation";
import { Icon } from "@/components/icons";
import { startDraftAction } from "@/app/(app)/compliance/questionnaires/actions";

/** Opens the next version's draft (a copy of the published one), or the draft already open. */
export function StartDraftButton({ kind, label = "Start new version", className = "btn btn-secondary btn-sm" }: { kind: string; label?: string; className?: string }) {
  const router = useRouter();
  const [pending, start] = useTransition();
  const [error, setError] = useState<string | null>(null);
  return (
    <>
      <button type="button" className={className} disabled={pending} onClick={() => start(async () => {
        setError(null);
        const r = await startDraftAction(kind);
        if (r.ok) router.push(`/compliance/questionnaires/${r.data}`); else setError(r.error);
      })}>
        <Icon name="plus" size={16} />{pending ? "Opening…" : label}
      </button>
      {error && <div className="err" role="alert" style={{ marginTop: 8 }}><Icon name="alert" size={18} /><div style={{ fontWeight: 600 }}>{error}</div></div>}
    </>
  );
}
