"use client";

import { useActionState, useState } from "react";
import { updateClient, type UpdateClientState } from "@/app/actions/clients";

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

type ClientValues = {
  id: string;
  name: string;
  entityType: string;
  pan: string | null;
  gstin: string | null;
  tan: string | null;
  cin: string | null;
  industry: string | null;
  mobile: string | null;
  email: string | null;
  relationshipManagerId: string | null;
};

export function EditClientForm({
  client,
  relationshipManagers,
}: {
  client: ClientValues;
  relationshipManagers: { id: string; name: string }[];
}) {
  const [open, setOpen] = useState(false);
  const updateWithId = updateClient.bind(null, client.id);
  const [state, formAction, pending] = useActionState<UpdateClientState, FormData>(updateWithId, undefined);

  if (!open) {
    return (
      <button
        onClick={() => setOpen(true)}
        className="rounded-md border border-(--color-border) px-3 py-1.5 text-xs font-medium text-(--color-text-muted) hover:bg-(--color-surface-alt)"
      >
        Edit Client
      </button>
    );
  }

  return (
    <form action={formAction} className="rounded-lg border border-(--color-border) bg-(--color-surface) p-4">
      <div className="mb-3 flex items-center justify-between">
        <h3 className="text-sm font-semibold text-(--color-text)">Edit Client</h3>
        <button type="button" onClick={() => setOpen(false)} className="text-xs text-(--color-text-soft) hover:text-(--color-text)">
          {state?.success ? "Close" : "Cancel"}
        </button>
      </div>

      <div className="grid grid-cols-2 gap-3 md:grid-cols-3">
        <div className="col-span-2">
          <label className={labelClass}>Client Name *</label>
          <input name="name" required defaultValue={client.name} className={inputClass} />
        </div>
        <div>
          <label className={labelClass}>Entity Type *</label>
          <select name="entityType" required className={inputClass} defaultValue={client.entityType}>
            {ENTITY_OPTIONS.map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </select>
        </div>
        <div>
          <label className={labelClass}>PAN</label>
          <input name="pan" defaultValue={client.pan ?? ""} className={inputClass} />
        </div>
        <div>
          <label className={labelClass}>GSTIN</label>
          <input name="gstin" defaultValue={client.gstin ?? ""} className={inputClass} />
        </div>
        <div>
          <label className={labelClass}>TAN</label>
          <input name="tan" defaultValue={client.tan ?? ""} className={inputClass} />
        </div>
        <div>
          <label className={labelClass}>CIN</label>
          <input name="cin" defaultValue={client.cin ?? ""} className={inputClass} />
        </div>
        <div>
          <label className={labelClass}>Industry</label>
          <input name="industry" defaultValue={client.industry ?? ""} className={inputClass} />
        </div>
        <div>
          <label className={labelClass}>Mobile</label>
          <input type="tel" name="mobile" defaultValue={client.mobile ?? ""} className={inputClass} />
        </div>
        <div>
          <label className={labelClass}>Email</label>
          <input type="email" name="email" defaultValue={client.email ?? ""} className={inputClass} />
        </div>
        <div>
          <label className={labelClass}>Relationship Manager</label>
          <select name="relationshipManagerId" className={inputClass} defaultValue={client.relationshipManagerId ?? ""}>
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
      {state?.success && <p className="mt-3 text-sm text-(--color-success)">Saved.</p>}

      <button
        type="submit"
        disabled={pending}
        className="mt-4 rounded-md bg-gold-500 px-4 py-1.5 text-sm font-semibold text-navy-950 hover:bg-gold-400 disabled:opacity-60"
      >
        {pending ? "Saving…" : "Save Changes"}
      </button>
    </form>
  );
}
