"use client";

import { useActionState, useEffect, useState } from "react";
import { updateComplianceItem, type EditComplianceItemState } from "@/app/actions/compliance";
import { formatComplianceType } from "@/lib/complianceLabels";

const STATUS_OPTIONS = [
  ["DATA_REQUIRED", "Data Required"],
  ["DATA_RECEIVED", "Data Received"],
  ["AI_PROCESSING", "AI Processing"],
  ["STAFF_REVIEW", "Staff Review"],
  ["PARTNER_REVIEW", "Partner Review"],
  ["COMPLETED", "Completed"],
] as const;

const inputClass =
  "w-full rounded-md border border-(--color-border) bg-(--color-surface) px-2 py-1 text-xs focus:border-navy-600 focus:outline-none";
const labelClass = "mb-0.5 block text-[10px] font-medium text-(--color-text-muted)";

export function ComplianceCard({
  id,
  clientName,
  type,
  status,
  period,
  dueDate,
  dueDateISO,
  assigneeId,
  users,
}: {
  id: string;
  clientName: string;
  type: string;
  status: string;
  period: string;
  dueDate: string;
  dueDateISO: string;
  assigneeId: string | null;
  users: { id: string; name: string }[];
}) {
  const [editing, setEditing] = useState(false);
  const updateWithId = updateComplianceItem.bind(null, id);
  const [state, formAction, formPending] = useActionState<EditComplianceItemState, FormData>(updateWithId, undefined);

  useEffect(() => {
    if (state?.success) setEditing(false);
  }, [state]);

  if (editing) {
    return (
      <form action={formAction} className="rounded-md border border-navy-600 bg-(--color-surface) p-3 shadow-sm space-y-2">
        <p className="text-sm font-medium text-(--color-text)">{clientName}</p>

        <div>
          <label className={labelClass}>Status</label>
          <select name="status" defaultValue={status} className={inputClass}>
            {STATUS_OPTIONS.map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </select>
        </div>
        <div className="grid grid-cols-2 gap-2">
          <div>
            <label className={labelClass}>Period</label>
            <input name="period" defaultValue={period} required className={inputClass} />
          </div>
          <div>
            <label className={labelClass}>Due Date</label>
            <input type="date" name="dueDate" defaultValue={dueDateISO} required className={inputClass} />
          </div>
        </div>
        <div>
          <label className={labelClass}>Assignee</label>
          <select name="assigneeId" defaultValue={assigneeId ?? ""} className={inputClass}>
            <option value="">Unassigned</option>
            {users.map((u) => (
              <option key={u.id} value={u.id}>
                {u.name}
              </option>
            ))}
          </select>
        </div>

        {state?.error && <p className="text-xs text-(--color-danger)">{state.error}</p>}

        <div className="flex justify-between pt-1">
          <button type="button" onClick={() => setEditing(false)} className="text-xs text-(--color-text-soft) hover:text-(--color-text)">
            Cancel
          </button>
          <button
            type="submit"
            disabled={formPending}
            className="rounded bg-gold-500 px-2 py-0.5 text-xs font-semibold text-navy-950 hover:bg-gold-400 disabled:opacity-60"
          >
            {formPending ? "Saving…" : "Save"}
          </button>
        </div>
      </form>
    );
  }

  return (
    <div className="rounded-md border border-(--color-border) bg-(--color-surface) p-3 shadow-sm">
      <div className="flex items-start justify-between gap-2">
        <p className="text-sm font-medium text-(--color-text)">{clientName}</p>
        <button onClick={() => setEditing(true)} className="text-[10px] font-medium text-navy-700 hover:underline shrink-0">
          Edit
        </button>
      </div>
      <p className="text-xs text-(--color-text-soft)">{formatComplianceType(type)} · Due {dueDate}</p>
    </div>
  );
}
