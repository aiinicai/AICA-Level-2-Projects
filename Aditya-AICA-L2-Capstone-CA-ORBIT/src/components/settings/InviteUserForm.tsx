"use client";

import { useActionState, useState } from "react";
import { inviteUser, type InviteUserState } from "@/app/actions/users";

const inputClass =
  "w-full rounded-md border border-(--color-border) bg-(--color-surface) px-3 py-1.5 text-sm focus:border-navy-600 focus:outline-none";
const labelClass = "mb-1 block text-xs font-medium text-(--color-text-muted)";

export function InviteUserForm() {
  const [open, setOpen] = useState(false);
  const [state, formAction, pending] = useActionState<InviteUserState, FormData>(inviteUser, undefined);

  if (!open) {
    return (
      <button
        onClick={() => setOpen(true)}
        className="rounded-md bg-gold-500 px-4 py-2 text-sm font-semibold text-navy-950 hover:bg-gold-400"
      >
        + Invite Team Member
      </button>
    );
  }

  return (
    <div className="rounded-lg border border-(--color-border) bg-(--color-surface) p-4">
      <div className="mb-3 flex items-center justify-between">
        <h3 className="text-sm font-semibold text-(--color-text)">Invite Team Member</h3>
        <button type="button" onClick={() => setOpen(false)} className="text-xs text-(--color-text-soft) hover:text-(--color-text)">
          Close
        </button>
      </div>

      {state?.tempPassword ? (
        <div className="rounded-md bg-(--color-success-soft) p-3 text-sm">
          <p className="font-medium text-(--color-text)">{state.name} was added.</p>
          <p className="mt-1 text-(--color-text-muted)">
            Temporary password (shown once — relay it to them securely):{" "}
            <code className="rounded bg-white px-1.5 py-0.5 font-mono">{state.tempPassword}</code>
          </p>
          <p className="mt-2 text-xs text-(--color-text-soft)">
            An invite-link/email flow is planned for a later phase — for now this is shared out of band.
          </p>
        </div>
      ) : (
        <form action={formAction}>
          <div className="grid grid-cols-2 gap-3 md:grid-cols-3">
            <div>
              <label className={labelClass}>Name *</label>
              <input name="name" required className={inputClass} />
            </div>
            <div>
              <label className={labelClass}>Email *</label>
              <input type="email" name="email" required className={inputClass} />
            </div>
            <div>
              <label className={labelClass}>Role *</label>
              <select name="role" required className={inputClass} defaultValue="STAFF">
                <option value="STAFF">Staff</option>
                <option value="SENIOR">Senior</option>
                <option value="MANAGER">Manager</option>
                <option value="PARTNER">Partner</option>
              </select>
            </div>
          </div>
          {state?.error && <p className="mt-3 text-sm text-(--color-danger)">{state.error}</p>}
          <button
            type="submit"
            disabled={pending}
            className="mt-4 rounded-md bg-gold-500 px-4 py-1.5 text-sm font-semibold text-navy-950 hover:bg-gold-400 disabled:opacity-60"
          >
            {pending ? "Adding…" : "Add Team Member"}
          </button>
        </form>
      )}
    </div>
  );
}
