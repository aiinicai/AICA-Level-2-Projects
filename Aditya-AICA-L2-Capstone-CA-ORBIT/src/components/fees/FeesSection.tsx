"use client";

import { useActionState, useEffect, useState } from "react";
import { createFee, updateFee, type FeeFormState } from "@/app/actions/fees";

const inputClass =
  "w-full rounded-md border border-(--color-border) bg-(--color-surface) px-3 py-1.5 text-sm focus:border-navy-600 focus:outline-none";
const labelClass = "mb-1 block text-xs font-medium text-(--color-text-muted)";

function formatInr(amount: number) {
  return `₹${amount.toLocaleString("en-IN")}`;
}

type FeeValues = {
  id: string;
  description: string;
  amount: number;
  received: boolean;
  receivedAt: Date | null;
  createdAt: Date;
};

function AddFeeForm({ clientId, autoOpen }: { clientId: string; autoOpen?: boolean }) {
  const [open, setOpen] = useState(!!autoOpen);
  const createWithClient = createFee.bind(null, clientId);
  const [state, formAction, pending] = useActionState<FeeFormState, FormData>(createWithClient, undefined);

  if (!open) {
    return (
      <button
        onClick={() => setOpen(true)}
        className="rounded-md bg-gold-500 px-3 py-1.5 text-xs font-semibold text-navy-950 hover:bg-gold-400"
      >
        + Add Fee
      </button>
    );
  }

  return (
    <form
      action={async (fd) => {
        await formAction(fd);
        setOpen(false);
      }}
      className="flex flex-wrap items-end gap-3 rounded-md border border-(--color-border) bg-(--color-surface-alt) p-3"
    >
      <div className="flex-1 min-w-[180px]">
        <label className={labelClass}>Description *</label>
        <input name="description" required className={inputClass} placeholder="e.g. GST filing fee — Aug 2026" />
      </div>
      <div className="w-32">
        <label className={labelClass}>Amount (₹) *</label>
        <input type="number" name="amount" min="1" step="1" required className={inputClass} />
      </div>
      <button
        type="submit"
        disabled={pending}
        className="rounded-md bg-gold-500 px-4 py-1.5 text-sm font-semibold text-navy-950 hover:bg-gold-400 disabled:opacity-60"
      >
        {pending ? "Saving…" : "Save"}
      </button>
      <button type="button" onClick={() => setOpen(false)} className="text-xs text-(--color-text-soft) hover:text-(--color-text)">
        Cancel
      </button>
      {state?.error && <p className="w-full text-sm text-(--color-danger)">{state.error}</p>}
    </form>
  );
}

function FeeRow({ fee }: { fee: FeeValues }) {
  const [editing, setEditing] = useState(false);
  const updateWithId = updateFee.bind(null, fee.id);
  const [state, formAction, pending] = useActionState<FeeFormState, FormData>(updateWithId, undefined);

  useEffect(() => {
    if (state?.success) setEditing(false);
  }, [state]);

  if (!editing) {
    return (
      <li className="flex items-center justify-between px-4 py-2.5">
        <div>
          <p className="text-sm text-(--color-text)">{fee.description}</p>
          <p className="text-xs text-(--color-text-soft)">{fee.createdAt.toLocaleDateString("en-IN")}</p>
        </div>
        <div className="flex items-center gap-3">
          <span className={fee.received ? "text-sm text-(--color-success)" : "text-sm font-medium text-(--color-danger)"}>
            {formatInr(fee.amount)} {fee.received ? "· Received" : "· Outstanding"}
          </span>
          <button onClick={() => setEditing(true)} className="text-xs font-medium text-navy-700 hover:underline">
            Edit
          </button>
        </div>
      </li>
    );
  }

  return (
    <li className="px-4 py-3">
      <form action={formAction} className="space-y-2">
        <div className="flex flex-wrap items-end gap-3">
          <div className="flex-1 min-w-[180px]">
            <label className={labelClass}>Description</label>
            <input name="description" defaultValue={fee.description} required className={inputClass} />
          </div>
          <div className="w-32">
            <label className={labelClass}>Amount (₹)</label>
            <input type="number" name="amount" min="1" step="1" defaultValue={fee.amount} required className={inputClass} />
          </div>
        </div>
        <label className="flex items-center gap-2 text-sm text-(--color-text)">
          <input type="checkbox" name="received" defaultChecked={fee.received} className="rounded border-(--color-border)" />
          Previous fees received (ticking this reduces the outstanding total by this amount)
        </label>
        {state?.error && <p className="text-sm text-(--color-danger)">{state.error}</p>}
        <div className="flex gap-2">
          <button
            type="submit"
            disabled={pending}
            className="rounded-md bg-gold-500 px-3 py-1 text-xs font-semibold text-navy-950 hover:bg-gold-400 disabled:opacity-60"
          >
            {pending ? "Saving…" : "Save"}
          </button>
          <button type="button" onClick={() => setEditing(false)} className="text-xs text-(--color-text-soft) hover:text-(--color-text)">
            Cancel
          </button>
        </div>
      </form>
    </li>
  );
}

export function FeesSection({
  clientId,
  fees,
  autoOpenAdd,
}: {
  clientId: string;
  fees: FeeValues[];
  autoOpenAdd?: boolean;
}) {
  const outstanding = fees.filter((f) => !f.received).reduce((sum, f) => sum + f.amount, 0);
  const totalBilled = fees.reduce((sum, f) => sum + f.amount, 0);

  useEffect(() => {
    if (autoOpenAdd) {
      document.getElementById("fees-section")?.scrollIntoView({ behavior: "smooth", block: "start" });
    }
    // Only ever needs to fire once, right after this page loaded with ?addFee=1.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  return (
    <section id="fees-section">
      <div className="mb-2 flex items-center justify-between">
        <h2 className="text-sm font-semibold uppercase tracking-wide text-(--color-text-soft)">Fees</h2>
        <AddFeeForm clientId={clientId} autoOpen={autoOpenAdd} />
      </div>

      <div className="mb-2 flex gap-6 text-sm">
        <p>
          <span className="text-(--color-text-soft)">Total Billed:</span>{" "}
          <span className="font-medium text-(--color-text)">{formatInr(totalBilled)}</span>
        </p>
        <p>
          <span className="text-(--color-text-soft)">Outstanding:</span>{" "}
          <span className={outstanding > 0 ? "font-semibold text-(--color-danger)" : "font-medium text-(--color-success)"}>
            {formatInr(outstanding)}
          </span>
        </p>
      </div>

      <div className="overflow-hidden rounded-lg border border-(--color-border) bg-(--color-surface)">
        <ul className="divide-y divide-(--color-border)">
          {fees.map((fee) => (
            <FeeRow key={fee.id} fee={fee} />
          ))}
          {fees.length === 0 && <li className="px-4 py-6 text-center text-sm text-(--color-text-soft)">No fee entries yet.</li>}
        </ul>
      </div>
    </section>
  );
}
