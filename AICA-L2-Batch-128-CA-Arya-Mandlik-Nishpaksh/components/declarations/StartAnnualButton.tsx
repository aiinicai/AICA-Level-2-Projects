"use client";

import { useState, useTransition } from "react";
import { useRouter } from "next/navigation";
import { Icon } from "@/components/icons";
import { startAnnualAction } from "@/app/(app)/my/actions";

/** For someone without an annual request this year (the campaign has not reached them yet). */
export function StartAnnualButton({ fy }: { fy: string }) {
  const router = useRouter();
  const [pending, start] = useTransition();
  const [error, setError] = useState<string | null>(null);
  return (
    <>
      {error && <span className="form-error">{error}</span>}
      <button className="btn btn-primary" type="button" disabled={pending}
        onClick={() => start(async () => {
          setError(null);
          const r = await startAnnualAction();
          if (!r.ok) setError(r.error); else router.push(`/my/declarations/request/${r.data}`);
        })}>
        <Icon name="declarations" size={16} />Start annual declaration {fy}
      </button>
    </>
  );
}
