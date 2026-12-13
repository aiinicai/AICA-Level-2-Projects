"use client";

import { useTransition } from "react";
import { deleteClient } from "@/app/actions/clients";

export function DeleteClientButton({ clientId, clientName }: { clientId: string; clientName: string }) {
  const [pending, startTransition] = useTransition();

  function handleClick() {
    const confirmed = window.confirm(
      `Delete "${clientName}"? This permanently removes the client along with all its compliance items, tasks and documents. This cannot be undone.`
    );
    if (!confirmed) return;
    startTransition(() => deleteClient(clientId));
  }

  return (
    <button
      onClick={handleClick}
      disabled={pending}
      className="rounded-md border border-(--color-danger) px-3 py-1.5 text-xs font-medium text-(--color-danger) hover:bg-(--color-danger-soft) disabled:opacity-50"
    >
      {pending ? "Deleting…" : "Delete Client"}
    </button>
  );
}
