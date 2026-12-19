"use client";

import { createContext, useContext, useState, useTransition } from "react";
import { useRouter } from "next/navigation";
import { Icon } from "@/components/icons";
import { remindAction } from "@/app/(app)/dashboard/actions";

function useRemind() {
  const router = useRouter();
  const [pending, start] = useTransition();
  const [error, setError] = useState<string | null>(null);
  const remind = (ids: string[], after?: () => void) => start(async () => {
    setError(null);
    const r = await remindAction(ids);
    if (r.ok) { after?.(); router.replace(`/dashboard?msg=${encodeURIComponent(r.data)}`, { scroll: false }); }
    else setError(r.error);
  });
  return { pending, error, remind };
}

/** One "Send reminder" / "Remind" button. */
export function RemindButton({ requestId, label = "Remind", remindedToday = false }: { requestId: string; label?: string; remindedToday?: boolean }) {
  const { pending, error, remind } = useRemind();
  return (
    <span style={{ display: "inline-flex", flexDirection: "column", alignItems: "flex-end", gap: 2 }}>
      <button className="btn btn-secondary btn-sm" type="button" disabled={pending || remindedToday}
        title={remindedToday ? "Already reminded today. Reminders go at most once a day." : undefined}
        onClick={() => remind([requestId])}>
        {pending ? "Sending…" : remindedToday ? "Reminded today" : label}
      </button>
      {error && <span className="form-error small">{error}</span>}
    </span>
  );
}

const Sel = createContext<{ selected: Set<string>; toggle: (id: string) => void; setAll: (ids: string[]) => void } | null>(null);

/** Wraps the "Needs action" card: row check boxes and "Remind selected". */
export function SelectionProvider({ children }: { children: React.ReactNode }) {
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const toggle = (id: string) => setSelected((s) => { const n = new Set(s); if (n.has(id)) n.delete(id); else n.add(id); return n; });
  return <Sel.Provider value={{ selected, toggle, setAll: (ids) => setSelected(new Set(ids)) }}>{children}</Sel.Provider>;
}

export function RowCheck({ id, label }: { id: string; label: string }) {
  const ctx = useContext(Sel)!;
  return <input type="checkbox" aria-label={`Select ${label}`} checked={ctx.selected.has(id)} onChange={() => ctx.toggle(id)}
    style={{ width: 16, height: 16, accentColor: "#1F3A5F" }} />;
}

export function AllCheck({ ids }: { ids: string[] }) {
  const ctx = useContext(Sel)!;
  const all = ids.length > 0 && ids.every((i) => ctx.selected.has(i));
  return <input type="checkbox" aria-label="Select all" checked={all} onChange={() => ctx.setAll(all ? [] : ids)}
    style={{ width: 16, height: 16, accentColor: "#1F3A5F" }} />;
}

export function RemindSelected() {
  const ctx = useContext(Sel)!;
  const { pending, error, remind } = useRemind();
  const n = ctx.selected.size;
  return (
    <div className="actions">
      {error && <span className="form-error small">{error}</span>}
      <span className="small muted">{n} selected</span>
      <button className="btn btn-secondary btn-sm" type="button" disabled={n === 0 || pending} onClick={() => remind([...ctx.selected], () => ctx.setAll([]))}>
        <Icon name="send" size={14} />{pending ? "Sending…" : "Remind selected"}
      </button>
    </div>
  );
}
