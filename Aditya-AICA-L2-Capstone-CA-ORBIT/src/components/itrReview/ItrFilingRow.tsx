"use client";

import { useActionState, useEffect, useState } from "react";
import { Badge } from "@/components/ui/Badge";
import { AIInsightCard } from "@/components/ui/AIInsightCard";
import { updateItrFiling, type UpdateItrFilingState } from "@/app/actions/itrReview";
import type { ItrFilingRow as ItrFilingRowData } from "@/lib/itrReview";

const STATUS_BADGE: Record<ItrFilingRowData["status"], { tone: "success" | "danger" | "neutral"; label: string }> = {
  filed: { tone: "success", label: "Filed" },
  "overdue-unfiled": { tone: "danger", label: "Overdue — not filed" },
  pending: { tone: "neutral", label: "Not yet due" },
};

const inputClass =
  "rounded-md border border-(--color-border) bg-(--color-surface) px-2 py-1 text-xs focus:border-navy-600 focus:outline-none";

function EditItrFilingForm({
  itemId,
  initialFiled,
  onDone,
}: {
  itemId: string;
  initialFiled: boolean;
  onDone: () => void;
}) {
  const updateWithId = updateItrFiling.bind(null, itemId);
  const [state, formAction, pending] = useActionState<UpdateItrFilingState, FormData>(updateWithId, undefined);

  useEffect(() => {
    if (state?.success) onDone();
    // onDone is a stable setter from the parent, safe to omit
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [state]);

  return (
    <form action={formAction} className="flex flex-wrap items-center gap-2">
      <select name="filed" defaultValue={initialFiled ? "YES" : "NO"} className={inputClass}>
        <option value="YES">Filed</option>
        <option value="NO">Not filed</option>
      </select>
      <button
        type="submit"
        disabled={pending}
        className="rounded bg-gold-500 px-2 py-1 text-xs font-semibold text-navy-950 hover:bg-gold-400 disabled:opacity-60"
      >
        {pending ? "Saving…" : "Save"}
      </button>
      <button type="button" onClick={onDone} className="text-xs text-(--color-text-soft) hover:text-(--color-text)">
        Cancel
      </button>
      {state?.error && <p className="w-full text-xs text-(--color-danger)">{state.error}</p>}
    </form>
  );
}

export function ItrFilingRow({ row, canManage }: { row: ItrFilingRowData; canManage: boolean }) {
  const [editing, setEditing] = useState(false);
  const badge = STATUS_BADGE[row.status];

  return (
    <tr>
      <td className="px-4 py-2.5 font-medium text-(--color-text)">{row.clientName}</td>
      <td className="px-4 py-2.5 text-(--color-text-muted)">{row.period}</td>
      <td className="px-4 py-2.5 text-(--color-text-muted)">{row.dueDateLabel}</td>

      {editing ? (
        <td className="px-4 py-2.5">
          <EditItrFilingForm itemId={row.id} initialFiled={row.filed} onDone={() => setEditing(false)} />
        </td>
      ) : (
        <td className="px-4 py-2.5">
          <Badge tone={badge.tone}>{badge.label}</Badge>
        </td>
      )}

      <td className="px-4 py-2.5">
        {row.reviewNote ? (
          <AIInsightCard headline={badge.label} body={row.reviewNote} />
        ) : (
          <span className="text-xs text-(--color-text-soft)">—</span>
        )}
      </td>

      {canManage && (
        <td className="px-4 py-2.5">
          {!editing && (
            <button
              onClick={() => setEditing(true)}
              className="rounded border border-(--color-border) px-1.5 py-0.5 text-xs font-medium text-navy-700 hover:bg-(--color-surface-alt) hover:underline"
            >
              Edit
            </button>
          )}
        </td>
      )}
    </tr>
  );
}
