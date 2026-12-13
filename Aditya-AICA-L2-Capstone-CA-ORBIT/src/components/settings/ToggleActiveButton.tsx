"use client";

import { useTransition } from "react";
import { toggleUserActive } from "@/app/actions/users";

export function ToggleActiveButton({ userId, active, isSelf }: { userId: string; active: boolean; isSelf: boolean }) {
  const [pending, startTransition] = useTransition();

  if (isSelf) return <span className="text-xs text-(--color-text-soft)">(you)</span>;

  return (
    <button
      disabled={pending}
      onClick={() => startTransition(() => toggleUserActive(userId, !active))}
      className="text-xs font-medium text-navy-700 hover:underline disabled:opacity-50"
    >
      {active ? "Deactivate" : "Activate"}
    </button>
  );
}
