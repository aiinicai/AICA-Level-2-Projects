"use client";

import { useActionState, useEffect } from "react";
import { updateInvoiceRaised, type UpdateInvoiceRaisedState } from "@/app/actions/invoiceStatus";

const inputClass =
  "rounded-md border border-(--color-border) bg-(--color-surface) px-2 py-1 text-xs focus:border-navy-600 focus:outline-none";

export function EditInvoiceRaisedForm({
  clientId,
  initialRaised,
  initialDate,
  onDone,
}: {
  clientId: string;
  initialRaised: boolean;
  /** DD/MM/YYYY, or "—" if no date is set yet */
  initialDate: string;
  onDone: () => void;
}) {
  const updateWithId = updateInvoiceRaised.bind(null, clientId);
  const [state, formAction, pending] = useActionState<UpdateInvoiceRaisedState, FormData>(updateWithId, undefined);

  useEffect(() => {
    if (state?.success) onDone();
    // onDone is a stable setter from the parent, safe to omit
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [state]);

  const dateDefault = initialDate !== "—" ? initialDate : "";

  return (
    <form action={formAction} className="flex flex-wrap items-center gap-2">
      <select name="invoiceRaised" defaultValue={initialRaised ? "YES" : "NO"} className={inputClass}>
        <option value="YES">Yes</option>
        <option value="NO">No</option>
      </select>
      <input
        type="text"
        name="invoiceDate"
        defaultValue={dateDefault}
        placeholder="DD/MM/YYYY"
        pattern="\d{1,2}(\/|-|\.)\d{1,2}(\/|-|\.)\d{4}"
        title="Enter date as DD/MM/YYYY (only used when Invoice Raised is Yes)"
        className={`${inputClass} w-28`}
      />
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
