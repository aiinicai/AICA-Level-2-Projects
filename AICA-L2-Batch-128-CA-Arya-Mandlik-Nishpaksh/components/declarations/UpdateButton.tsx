"use client";

import { useState, useTransition } from "react";
import { useRouter } from "next/navigation";
import { Icon } from "@/components/icons";
import { startChangeAction } from "@/app/(app)/my/actions";

/**
 * "Update my declaration": opens an update to the annual declaration (a 'change' request).
 * When the annual declaration is still open, it goes straight there instead.
 */
export function UpdateDeclarationButton({ openRequestId, small, label = "Update my declaration" }: { openRequestId?: string | null; small?: boolean; label?: string }) {
  const router = useRouter();
  const [pending, start] = useTransition();
  const [error, setError] = useState<string | null>(null);
  const cls = small ? "btn btn-secondary btn-sm" : "btn btn-primary";
  if (openRequestId) {
    return <a className={cls} href={`/my/declarations/request/${openRequestId}`}><Icon name="refresh" size={16} />{label}</a>;
  }
  return (
    <>
      {error && <span className="form-error">{error}</span>}
      <button className={cls} type="button" disabled={pending}
        onClick={() => start(async () => {
          setError(null);
          const r = await startChangeAction();
          if (!r.ok) setError(r.error); else router.push(`/my/declarations/request/${r.data}`);
        })}>
        <Icon name="refresh" size={16} />{label}
      </button>
    </>
  );
}
