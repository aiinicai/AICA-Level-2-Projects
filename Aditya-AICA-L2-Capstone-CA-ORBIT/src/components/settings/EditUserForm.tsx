"use client";

import { useActionState, useEffect } from "react";
import { updateTeamMember, type EditUserState } from "@/app/actions/users";

const inputClass =
  "rounded-md border border-(--color-border) bg-(--color-surface) px-2 py-1 text-xs focus:border-navy-600 focus:outline-none";

export function EditUserForm({
  user,
  onDone,
}: {
  user: { id: string; name: string; email: string; role: string };
  onDone: () => void;
}) {
  const updateWithId = updateTeamMember.bind(null, user.id);
  const [state, formAction, pending] = useActionState<EditUserState, FormData>(updateWithId, undefined);

  useEffect(() => {
    if (state?.success) onDone();
    // onDone is a stable setter from the parent, safe to omit
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [state]);

  return (
    <form action={formAction} className="flex flex-wrap items-center gap-2">
      <input name="name" defaultValue={user.name} required className={inputClass} />
      <input type="email" name="email" defaultValue={user.email} required className={inputClass} />
      <select name="role" defaultValue={user.role} className={inputClass}>
        <option value="STAFF">Staff</option>
        <option value="SENIOR">Senior</option>
        <option value="MANAGER">Manager</option>
        <option value="PARTNER">Partner</option>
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
