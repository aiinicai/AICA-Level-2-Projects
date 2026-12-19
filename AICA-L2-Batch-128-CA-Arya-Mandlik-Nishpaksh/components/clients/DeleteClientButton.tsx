"use client";

import { useState, useTransition } from "react";
import { useRouter } from "next/navigation";
import { Icon } from "@/components/icons";
import { Dialog } from "@/components/ui/Dialog";
import { clientDeleteCheckAction, deleteClientAction, type ClientDeleteCheck } from "@/app/(app)/(clients-engagements)/clients/actions";

const count = (k: number, one: string, many = `${one}s`) => `${k} ${k === 1 ? one : many}`;

/** "Delete client" (Admin only): shows what goes with it and asks for the name to be typed. */
export function DeleteClientButton({ id, name, returnTo = "/clients", label = "Delete client" }: { id: string; name: string; returnTo?: string; label?: string }) {
  const router = useRouter();
  const [open, setOpen] = useState(false);
  const [check, setCheck] = useState<ClientDeleteCheck | null>(null);
  const [typed, setTyped] = useState("");
  const [pending, start] = useTransition();
  const [error, setError] = useState<string | null>(null);
  const what = check?.prospect ? "prospect" : "client";
  const close = () => { setOpen(false); setCheck(null); setTyped(""); setError(null); };
  const openDialog = () => {
    setOpen(true);
    start(async () => {
      const r = await clientDeleteCheckAction(id);
      if (r.ok) setCheck(r.data); else setError(r.error);
    });
  };
  const norm = (s: string) => s.trim().replace(/\s+/g, " ").toLowerCase();
  const matches = norm(typed) === norm(name);
  const remove = () => start(async () => {
    setError(null);
    const r = await deleteClientAction(id, typed);
    if (!r.ok) { setError(r.error); return; }
    router.replace(`${returnTo}?msg=${encodeURIComponent(r.data)}`);
  });
  return (
    <>
      <button className="btn btn-danger" type="button" onClick={openDialog}><Icon name="trash" size={16} />{label}</button>
      {open && (
        <Dialog title={`Delete ${name}?`} onClose={close} footer={<>
          <button className="btn btn-secondary" type="button" onClick={close}>Cancel</button>
          <button className="btn btn-danger-solid" type="button" disabled={pending || !check || !matches} onClick={remove}>
            <Icon name="trash" size={16} />{pending && check ? "Deleting…" : "Delete permanently"}
          </button>
        </>}>
          {!check && !error && <p className="muted">Checking what belongs to {name}…</p>}
          {check && (
            <>
              <p>The {what} {name} and everything that belongs only to it is removed for good. This cannot be undone.</p>
              <ul className="small muted" style={{ margin: 0, paddingLeft: 18, display: "flex", flexDirection: "column", gap: 4 }}>
                <li>{count(check.engagement_count, "engagement")}{check.engagements ? ` (${check.engagements})` : ""}, with their teams and requests</li>
                <li>{count(check.declarations, "declaration")} made for this {what} or its engagements, with their certificates</li>
                <li>{count(check.conflicts, "conflict")} on this {what}, with their history</li>
              </ul>
              <p className="small muted" style={{ margin: 0 }}>
                People, their holdings and their annual declarations stay.
                {check.group_left > 0 ? ` The other ${count(check.group_left, "client")} in its group stay${check.group_left === 1 ? "s" : ""}.` : ""} The audit log keeps a record of every deleted item.
              </p>
              <div className="field">
                <label htmlFor="del-client">Type <b>{name}</b> to confirm</label>
                <input id="del-client" className="input" value={typed} onChange={(e) => setTyped(e.target.value)} autoComplete="off" placeholder={name} />
              </div>
            </>
          )}
          {error && <div className="err" role="alert"><Icon name="alert" size={18} /><div style={{ fontWeight: 600 }}>{error}</div></div>}
        </Dialog>
      )}
    </>
  );
}
