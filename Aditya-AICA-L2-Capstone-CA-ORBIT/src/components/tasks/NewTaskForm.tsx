"use client";

import { useActionState, useState } from "react";
import { createTask, type CreateTaskState } from "@/app/actions/tasks";

const inputClass =
  "w-full rounded-md border border-(--color-border) bg-(--color-surface) px-3 py-1.5 text-sm focus:border-navy-600 focus:outline-none";
const labelClass = "mb-1 block text-xs font-medium text-(--color-text-muted)";

export function NewTaskForm({
  clients,
  users,
}: {
  clients: { id: string; name: string }[];
  users: { id: string; name: string }[];
}) {
  const [open, setOpen] = useState(false);
  const [state, formAction, pending] = useActionState<CreateTaskState, FormData>(createTask, undefined);

  if (!open) {
    return (
      <button
        onClick={() => setOpen(true)}
        className="rounded-md bg-gold-500 px-4 py-2 text-sm font-semibold text-navy-950 hover:bg-gold-400"
      >
        + Add Task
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
        <h3 className="text-sm font-semibold text-(--color-text)">New Task</h3>
        <button type="button" onClick={() => setOpen(false)} className="text-xs text-(--color-text-soft) hover:text-(--color-text)">
          Cancel
        </button>
      </div>

      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        <div className="col-span-2">
          <label className={labelClass}>Title *</label>
          <input name="title" required className={inputClass} placeholder="e.g. Follow up on missing invoices" />
        </div>
        <div>
          <label className={labelClass}>Client</label>
          <select name="clientId" className={inputClass} defaultValue="">
            <option value="">None</option>
            {clients.map((c) => (
              <option key={c.id} value={c.id}>
                {c.name}
              </option>
            ))}
          </select>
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
        <div>
          <label className={labelClass}>Priority</label>
          <select name="priority" className={inputClass} defaultValue="MEDIUM">
            <option value="LOW">Low</option>
            <option value="MEDIUM">Medium</option>
            <option value="HIGH">High</option>
            <option value="CRITICAL">Critical</option>
          </select>
        </div>
        <div>
          <label className={labelClass}>Due Date</label>
          <input type="date" name="dueDate" className={inputClass} />
        </div>
      </div>

      {state?.error && <p className="mt-3 text-sm text-(--color-danger)">{state.error}</p>}

      <button
        type="submit"
        disabled={pending}
        className="mt-4 rounded-md bg-gold-500 px-4 py-1.5 text-sm font-semibold text-navy-950 hover:bg-gold-400 disabled:opacity-60"
      >
        {pending ? "Saving…" : "Save Task"}
      </button>
    </form>
  );
}
