"use client";

import { useActionState, useState } from "react";
import { createComplianceItem, type CreateComplianceItemState } from "@/app/actions/compliance";

const TYPE_OPTIONS = [
  ["GSTR1", "GSTR-1"],
  ["GST", "GSTR-3B"],
  ["INCOME_TAX", "Income Tax"],
  ["TDS", "TDS"],
  ["ROC", "ROC / MCA"],
  ["TAX_AUDIT", "Tax Audit"],
  ["STATUTORY_AUDIT", "Statutory Audit"],
  ["OTHER", "Other"],
] as const;

const inputClass =
  "w-full rounded-md border border-(--color-border) bg-(--color-surface) px-3 py-1.5 text-sm focus:border-navy-600 focus:outline-none";
const labelClass = "mb-1 block text-xs font-medium text-(--color-text-muted)";

export function NewComplianceForm({
  clients,
  users,
}: {
  clients: { id: string; name: string }[];
  users: { id: string; name: string }[];
}) {
  const [open, setOpen] = useState(false);
  const [state, formAction, pending] = useActionState<CreateComplianceItemState, FormData>(
    createComplianceItem,
    undefined
  );

  if (!open) {
    return (
      <button
        onClick={() => setOpen(true)}
        className="rounded-md bg-gold-500 px-4 py-2 text-sm font-semibold text-navy-950 hover:bg-gold-400"
      >
        + Add Compliance Item
      </button>
    );
  }

  return (
    <form
      action={async (fd) => {
        await formAction(fd);
        setOpen(false);
      }}
      className="rounded-lg border border-(--color-border) bg-(--color-surface) p-4"
    >
      <div className="mb-3 flex items-center justify-between">
        <h3 className="text-sm font-semibold text-(--color-text)">New Compliance Item</h3>
        <button type="button" onClick={() => setOpen(false)} className="text-xs text-(--color-text-soft) hover:text-(--color-text)">
          Cancel
        </button>
      </div>

      <div className="grid grid-cols-2 gap-3 md:grid-cols-5">
        <div>
          <label className={labelClass}>Client *</label>
          <select name="clientId" required className={inputClass} defaultValue="">
            <option value="" disabled>
              Select…
            </option>
            {clients.map((c) => (
              <option key={c.id} value={c.id}>
                {c.name}
              </option>
            ))}
          </select>
        </div>
        <div>
          <label className={labelClass}>Type *</label>
          <select name="type" required className={inputClass} defaultValue="GST">
            {TYPE_OPTIONS.map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </select>
        </div>
        <div>
          <label className={labelClass}>Period *</label>
          <input name="period" required className={inputClass} placeholder="e.g. Aug 2026" />
        </div>
        <div>
          <label className={labelClass}>Due Date *</label>
          <input type="date" name="dueDate" required className={inputClass} />
        </div>
        <div>
          <label className={labelClass}>Assignee</label>
          <select name="assigneeId" className={inputClass} defaultValue="">
            <option value="">Unassigned</option>
            {users.map((u) => (
              <option key={u.id} value={u.id}>
                {u.name}
              </option>
            ))}
          </select>
        </div>
      </div>

      {state?.error && <p className="mt-3 text-sm text-(--color-danger)">{state.error}</p>}

      <button
        type="submit"
        disabled={pending}
        className="mt-4 rounded-md bg-gold-500 px-4 py-1.5 text-sm font-semibold text-navy-950 hover:bg-gold-400 disabled:opacity-60"
      >
        {pending ? "Saving…" : "Save Compliance Item"}
      </button>
    </form>
  );
}
