"use client";

import { useActionState, useEffect, useState } from "react";
import { updateFirm, type UpdateFirmState } from "@/app/actions/firm";

const inputClass =
  "rounded-md border border-(--color-border) bg-(--color-surface) px-2 py-1 text-sm focus:border-navy-600 focus:outline-none";

export function EditFirmForm({ name }: { name: string }) {
  const [editing, setEditing] = useState(false);
  const [state, formAction, pending] = useActionState<UpdateFirmState, FormData>(updateFirm, undefined);

  useEffect(() => {
    if (state?.success) setEditing(false);
  }, [state]);

  if (!editing) {
    return (
      <div className="flex items-center gap-3">
        <p className="text-(--color-text)">{name}</p>
        <button onClick={() => setEditing(true)} className="text-xs font-medium text-navy-700 hover:underline">
          Edit
        </button>
      </div>
    );
  }

  return (
    <form action={formAction} className="flex flex-wrap items-center gap-2">
      <input name="name" defaultValue={name} required className={inputClass} />
      <button
        type="submit"
        disabled={pending}
        className="rounded bg-gold-500 px-2 py-1 text-xs font-semibold text-navy-950 hover:bg-gold-400 disabled:opacity-60"
      >
        {pending ? "Saving…" : "Save"}
      </button>
      <button type="button" onClick={() => setEditing(false)} className="text-xs text-(--color-text-soft) hover:text-(--color-text)">
        Cancel
      </button>
      {state?.error && <p className="w-full text-xs text-(--color-danger)">{state.error}</p>}
    </form>
  );
}
