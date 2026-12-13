"use client";

import { useActionState, useEffect } from "react";
import { updateReminder, type UpdateReminderState } from "@/app/actions/reminders";

const MODE_OPTIONS = [
  ["EMAIL", "Mail"],
  ["POST", "Post"],
  ["MSG", "Msg"],
] as const;

const inputClass =
  "rounded-md border border-(--color-border) bg-(--color-surface) px-2 py-1 text-xs focus:border-navy-600 focus:outline-none";

export function EditReminderForm({
  reminderId,
  initialDate,
  initialMode,
  onDone,
}: {
  reminderId: string;
  /** DD/MM/YYYY */
  initialDate: string;
  initialMode: string;
  onDone: () => void;
}) {
  const updateWithId = updateReminder.bind(null, reminderId);
  const [state, formAction, pending] = useActionState<UpdateReminderState, FormData>(updateWithId, undefined);

  useEffect(() => {
    if (state?.success) onDone();
    // onDone is a stable setter from the parent, safe to omit
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [state]);

  return (
    <form action={formAction} className="flex flex-wrap items-center gap-2">
      <input
        type="text"
        name="sentAt"
        defaultValue={initialDate}
        placeholder="DD/MM/YYYY"
        pattern="\d{1,2}(\/|-|\.)\d{1,2}(\/|-|\.)\d{4}"
        title="Enter date as DD/MM/YYYY"
        required
        className={`${inputClass} w-28`}
      />
      <select name="mode" defaultValue={initialMode} className={inputClass}>
        {MODE_OPTIONS.map(([value, label]) => (
          <option key={value} value={value}>
            {label}
          </option>
        ))}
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
