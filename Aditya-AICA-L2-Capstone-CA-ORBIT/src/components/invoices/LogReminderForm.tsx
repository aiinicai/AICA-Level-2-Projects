"use client";

import { useActionState, useState } from "react";
import { logReminder, type ReminderFormState } from "@/app/actions/reminders";
import { formatDDMMYYYY } from "@/lib/dateFormat";

const MODE_OPTIONS = [
  ["EMAIL", "Mail"],
  ["POST", "Post"],
  ["MSG", "Msg"],
] as const;

const inputClass =
  "rounded-md border border-(--color-border) bg-(--color-surface) px-2 py-1 text-xs focus:border-navy-600 focus:outline-none";

export function LogReminderForm({ clientId }: { clientId: string }) {
  const [open, setOpen] = useState(false);
  const logWithClient = logReminder.bind(null, clientId);
  const [state, formAction, pending] = useActionState<ReminderFormState, FormData>(logWithClient, undefined);

  if (!open) {
    return (
      <button onClick={() => setOpen(true)} className="text-xs font-medium text-navy-700 hover:underline">
        Log Reminder
      </button>
    );
  }

  return (
    <form
      action={async (fd) => {
        await formAction(fd);
        setOpen(false);
      }}
      className="flex flex-wrap items-center gap-2"
    >
      <input
        type="text"
        name="sentAt"
        defaultValue={formatDDMMYYYY(new Date())}
        placeholder="DD/MM/YYYY"
        pattern="\d{1,2}(\/|-|\.)\d{1,2}(\/|-|\.)\d{4}"
        title="Enter date as DD/MM/YYYY"
        required
        className={`${inputClass} w-28`}
      />
      <select name="mode" defaultValue="EMAIL" className={inputClass}>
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
      <button type="button" onClick={() => setOpen(false)} className="text-xs text-(--color-text-soft) hover:text-(--color-text)">
        Cancel
      </button>
      {state?.error && <p className="w-full text-xs text-(--color-danger)">{state.error}</p>}
    </form>
  );
}
