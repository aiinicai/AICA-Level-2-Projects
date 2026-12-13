"use client";

import { useActionState, useEffect, useState } from "react";
import { Badge } from "@/components/ui/Badge";
import { AIInsightCard } from "@/components/ui/AIInsightCard";
import { updateGstFiling, type UpdateGstFilingState } from "@/app/actions/gstReview";
import type { GstFilingRow as GstFilingRowData } from "@/lib/gstReview";

const STATUS_BADGE: Record<GstFilingRowData["status"], { tone: "success" | "danger" | "warning" | "neutral"; label: string }> = {
  "filed-on-time": { tone: "success", label: "Filed on time" },
  "filed-late": { tone: "warning", label: "Filed late" },
  "overdue-unfiled": { tone: "danger", label: "Overdue — not filed" },
  pending: { tone: "neutral", label: "Not yet due" },
};

const inputClass =
  "rounded-md border border-(--color-border) bg-(--color-surface) px-2 py-1 text-xs focus:border-navy-600 focus:outline-none";

function EditGstFilingForm({
  itemId,
  initialFiled,
  initialDate,
  initialArn,
  onDone,
}: {
  itemId: string;
  initialFiled: boolean;
  initialDate: string;
  initialArn: string;
  onDone: () => void;
}) {
  const updateWithId = updateGstFiling.bind(null, itemId);
  const [state, formAction, pending] = useActionState<UpdateGstFilingState, FormData>(updateWithId, undefined);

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
      <input
        type="text"
        name="filingDate"
        defaultValue={initialDate !== "—" ? initialDate : ""}
        placeholder="DD/MM/YYYY"
        pattern="\d{1,2}(\/|-|\.)\d{1,2}(\/|-|\.)\d{4}"
        title="Filing date as DD/MM/YYYY"
        className={`${inputClass} w-28`}
      />
      <input
        type="text"
        name="arn"
        defaultValue={initialArn !== "—" ? initialArn : ""}
        placeholder="ARN"
        title="Acknowledgement Reference Number"
        className={`${inputClass} w-40`}
      />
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

export function GstFilingRow({ row, canManage }: { row: GstFilingRowData; canManage: boolean }) {
  const [editing, setEditing] = useState(false);
  const badge = STATUS_BADGE[row.status];

  return (
    <tr>
      <td className="px-4 py-2.5 font-medium text-(--color-text)">{row.clientName}</td>
      <td className="px-4 py-2.5 text-(--color-text-muted)">{row.typeLabel}</td>
      <td className="px-4 py-2.5 text-(--color-text-muted)">{row.period}</td>
      <td className="px-4 py-2.5 text-(--color-text-muted)">{row.dueDateLabel}</td>

      {editing ? (
        <td colSpan={4} className="px-4 py-2.5">
          <EditGstFilingForm
            itemId={row.id}
            initialFiled={row.filed}
            initialDate={row.filingDateLabel}
            initialArn={row.arn}
            onDone={() => setEditing(false)}
          />
        </td>
      ) : (
        <>
          <td className="px-4 py-2.5">
            <Badge tone={badge.tone}>{badge.label}</Badge>
          </td>
          <td className="px-4 py-2.5 text-(--color-text-muted)">{row.filingDateLabel}</td>
          <td className="px-4 py-2.5 text-(--color-text-muted)">{row.arn}</td>
          <td className="px-4 py-2.5">
            {row.reviewNote ? (
              <AIInsightCard headline={badge.label} body={row.reviewNote} />
            ) : (
              <span className="text-xs text-(--color-text-soft)">—</span>
            )}
          </td>
        </>
      )}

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
