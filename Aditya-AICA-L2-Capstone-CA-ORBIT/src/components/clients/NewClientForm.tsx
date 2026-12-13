"use client";

import { useActionState, useState } from "react";
import { createClient, type CreateClientState } from "@/app/actions/clients";

const ENTITY_OPTIONS = [
  ["INDIVIDUAL", "Individual"],
  ["PROPRIETORSHIP", "Proprietorship"],
  ["PARTNERSHIP", "Partnership"],
  ["LLP", "LLP"],
  ["COMPANY", "Company"],
  ["TRUST", "Trust"],
  ["OTHER", "Other"],
] as const;

const inputClass =
  "w-full rounded-md border border-(--color-border) bg-(--color-surface) px-3 py-1.5 text-sm focus:border-navy-600 focus:outline-none";
const labelClass = "mb-1 block text-xs font-medium text-(--color-text-muted)";

export function NewClientForm({ relationshipManagers }: { relationshipManagers: { id: string; name: string }[] }) {
  const [open, setOpen] = useState(false);
  const [state, formAction, pending] = useActionState<CreateClientState, FormData>(createClient, undefined);

  if (!open) {
    return (
      <button
        onClick={() => setOpen(true)}
        className="rounded-md bg-gold-500 px-4 py-2 text-sm font-semibold text-navy-950 hover:bg-gold-400"
      >
        + Add Client
      </button>
    );
  }

  return (
    <form action={formAction} className="rounded-lg border border-(--color-border) bg-(--color-surface) p-4">
      <div className="mb-3 flex items-center justify-between">
        <h3 className="text-sm font-semibold text-(--color-text)">New Client</h3>
        <button type="button" onClick={() => setOpen(false)} className="text-xs text-(--color-text-soft) hover:text-(--color-text)">
          Cancel
        </button>
      </div>

      <div className="grid grid-cols-2 gap-3 md:grid-cols-3">
        <div className="col-span-2">
          <label className={labelClass}>Client Name *</label>
          <input name="name" required className={inputClass} placeholder="e.g. Everest Foods Pvt Ltd" />
        </div>
        <div>
          <label className={labelClass}>Entity Type *</label>
          <select name="entityType" required className={inputClass} defaultValue="COMPANY">
            {ENTITY_OPTIONS.map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </select>
        </div>
        <div>
          <label className={labelClass}>PAN</label>
          <input name="pan" className={inputClass} />
        </div>
        <div>
          <label className={labelClass}>GSTIN</label>
          <input name="gstin" className={inputClass} />
        </div>
        <div>
          <label className={labelClass}>TAN</label>
          <input name="tan" className={inputClass} />
        </div>
        <div>
          <label className={labelClass}>CIN</label>
          <input name="cin" className={inputClass} />
        </div>
        <div>
          <label className={labelClass}>Industry</label>
          <input name="industry" className={inputClass} />
        </div>
        <div>
          <label className={labelClass}>Mobile</label>
          <input type="tel" name="mobile" className={inputClass} placeholder="9876543210" />
        </div>
        <div>
          <label className={labelClass}>Email</label>
          <input type="email" name="email" className={inputClass} />
        </div>
        <div>
          <label className={labelClass}>Relationship Manager</label>
          <select name="relationshipManagerId" className={inputClass} defaultValue="">
            <option value="">Unassigned</option>
            {relationshipManagers.map((rm) => (
              <option key={rm.id} value={rm.id}>
                {rm.name}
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
        {pending ? "Saving…" : "Save Client"}
      </button>
    </form>
  );
}
