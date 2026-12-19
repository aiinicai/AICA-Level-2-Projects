"use client";

import { useState, useTransition } from "react";
import { useRouter } from "next/navigation";
import { Icon } from "@/components/icons";
import { Dialog, SidePanel } from "@/components/ui/Dialog";
import { addPersonAction, deletePersonAction, personDeleteCheckAction, setRoleAction, syncNowAction, type PersonDeleteCheck } from "@/app/(app)/users/actions";

function useToast(path = "/users") {
  const router = useRouter();
  return (msg: string) => router.replace(`${path}?msg=${encodeURIComponent(msg)}`, { scroll: false });
}

/** "Sync from Microsoft 365 now" (R28, R29). */
export function SyncNowButton() {
  const [pending, start] = useTransition();
  const [error, setError] = useState<string | null>(null);
  const toast = useToast();
  const router = useRouter();
  return (
    <span style={{ display: "inline-flex", flexDirection: "column", alignItems: "flex-end", gap: 4 }}>
      <button className="btn btn-secondary" type="button" disabled={pending} onClick={() => start(async () => {
        setError(null);
        const r = await syncNowAction();
        if (r.ok) toast(r.data); else { setError(r.error); router.refresh(); }
      })}>
        <Icon name="refresh" size={16} />{pending ? "Syncing…" : "Sync from Microsoft 365 now"}
      </button>
      {error && <span className="form-error" style={{ maxWidth: 420, textAlign: "right" }}>{error}</span>}
    </span>
  );
}

const ROLES = [["admin", "Admin"], ["partner", "Partner"], ["manager", "Manager"], ["staff", "Staff"]] as const;

/** "Add user": a Microsoft 365 person not yet found by the sync. */
export function AddPersonButton({ className = "btn btn-primary", returnTo = "/users" }: { className?: string; returnTo?: string } = {}) {
  const [open, setOpen] = useState(false);
  const [pending, start] = useTransition();
  const [error, setError] = useState<string | null>(null);
  const [f, setF] = useState({ name: "", email: "", designation: "", office: "Pune", role: "staff" });
  const toast = useToast(returnTo);
  const set = (k: keyof typeof f) => (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) => setF({ ...f, [k]: e.target.value });
  const save = () => start(async () => {
    setError(null);
    const r = await addPersonAction(f);
    if (r.ok) { setOpen(false); setF({ name: "", email: "", designation: "", office: "Pune", role: "staff" }); toast(r.data); } else setError(r.error);
  });
  return (
    <>
      <button className={className} type="button" onClick={() => setOpen(true)}><Icon name="user-plus" size={16} />Add user</button>
      {open && (
        <SidePanel title="Add user" subtitle="Someone with a Microsoft 365 account who is not in Nishpaksh yet." onClose={() => setOpen(false)}
          footer={<>
            <button className="btn btn-secondary" type="button" onClick={() => setOpen(false)}>Cancel</button>
            <button className="btn btn-primary" type="button" disabled={pending || !f.name.trim() || !f.email.trim()} onClick={save}>
              {pending ? "Adding…" : "Add and send declaration"}
            </button>
          </>}>
          <div className="field"><label htmlFor="ap-n">Full name</label><input id="ap-n" className="input" value={f.name} onChange={set("name")} /></div>
          <div className="field"><label htmlFor="ap-e">Microsoft 365 email</label><input id="ap-e" className="input" type="email" value={f.email} onChange={set("email")} placeholder="name@firm.com" /></div>
          <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 16 }}>
            <div className="field"><label htmlFor="ap-d">Designation</label><input id="ap-d" className="input" value={f.designation} onChange={set("designation")} placeholder="e.g. Article" /></div>
            <div className="field"><label htmlFor="ap-o">Office</label><input id="ap-o" className="input" value={f.office} onChange={set("office")} /></div>
          </div>
          <div className="field"><label htmlFor="ap-r">Firm role</label>
            <select id="ap-r" className="select" value={f.role} onChange={set("role")}>{ROLES.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select>
          </div>
          <div className="banner info" style={{ padding: "12px 14px" }}>
            <Icon name="info" size={18} />
            <span className="small">They sign in with Microsoft 365. A new joiner declaration is emailed now, due in 7 days; until it is submitted they cannot be put on an engagement.</span>
          </div>
          {error && <span className="form-error">{error}</span>}
        </SidePanel>
      )}
    </>
  );
}

export interface EditablePerson { id: string; name: string; email: string; role: string; risk: boolean; managing: boolean; eqcr: boolean }

/** Edit role and flags (S21 edit panel). */
export function EditPersonButton({ person, riskLabel, riskHolder, managingHolder }: {
  person: EditablePerson; riskLabel: string; riskHolder: string | null; managingHolder: string | null;
}) {
  const [open, setOpen] = useState(false);
  const [pending, start] = useTransition();
  const [error, setError] = useState<string | null>(null);
  const [v, setV] = useState(person);
  const toast = useToast();
  const isPartner = v.role === "partner";
  const close = () => { setOpen(false); setV(person); setError(null); };
  const save = () => start(async () => {
    setError(null);
    const r = await setRoleAction({ id: v.id, role: v.role, risk: isPartner && v.risk, managing: isPartner && v.managing, eqcr: isPartner && v.eqcr });
    if (r.ok) { setOpen(false); toast(`${person.name}: role and flags saved.`); } else setError(r.error);
  });
  const flag = (key: "risk" | "managing" | "eqcr", label: string, hint: string, holder: string | null) => {
    const disabled = !isPartner || (!!holder && !person[key]);
    return (
      <label className="list-row" style={{ padding: "12px 14px", alignItems: "flex-start" }}>
        <input type="checkbox" disabled={disabled} checked={isPartner && v[key]} onChange={(e) => setV({ ...v, [key]: e.target.checked })}
          style={{ width: 18, height: 18, marginTop: 2, accentColor: "#1F3A5F" }} />
        <div className="grow">
          <div style={{ fontWeight: 500 }}>{label}</div>
          <div className="small muted">{holder && !person[key] ? `Held by ${holder}. Only one person can hold it; change it there first.` : hint}</div>
        </div>
      </label>
    );
  };
  return (
    <>
      <button className="ib" type="button" aria-label={`Edit role and flags for ${person.name}`} title={`Edit role and flags for ${person.name}`} onClick={() => setOpen(true)}>
        <Icon name="edit" size={16} />
      </button>
      {open && (
        <SidePanel title="Edit role and flags" subtitle={`${person.name} · ${person.email}`} onClose={close}
          footer={<>
            <button className="btn btn-secondary" type="button" onClick={close}>Cancel</button>
            <button className="btn btn-primary" type="button" disabled={pending} onClick={save}>{pending ? "Saving…" : "Save changes"}</button>
          </>}>
          <div className="field"><label htmlFor="efr">Firm role</label>
            <select id="efr" className="select" value={v.role} onChange={(e) => setV({ ...v, role: e.target.value })}>
              {ROLES.map(([val, l]) => <option key={val} value={val}>{l}</option>)}
            </select>
          </div>
          <div className="field"><span className="lbl">Flags</span>
            <div style={{ border: "1px solid #E2E8F0", borderRadius: 8 }}>
              {flag("risk", riskLabel, "Decides partners' conflicts and overrides blocks.", riskHolder)}
              {flag("managing", "Managing Partner", `Decides when the ${riskLabel} has a conflict.`, managingHolder)}
              {flag("eqcr", "EQCR-eligible", "Can be assigned as Engagement Quality Control Reviewer.", null)}
            </div>
          </div>
          <div className="banner info" style={{ padding: "12px 14px" }}>
            <Icon name="info" size={18} />
            <span className="small">Partner-only flags need a Partner role. Changes are recorded in the audit log.</span>
          </div>
          {error && <span className="form-error">{error}</span>}
        </SidePanel>
      )}
    </>
  );
}

const n = (k: number, one: string, many = `${one}s`) => `${k} ${k === 1 ? one : many}`;

/** Delete a person (Admin only). Shows what goes with them, or why they cannot be deleted. */
export function DeletePersonButton({ id, name }: { id: string; name: string }) {
  const [open, setOpen] = useState(false);
  const [check, setCheck] = useState<PersonDeleteCheck | null>(null);
  const [pending, start] = useTransition();
  const [error, setError] = useState<string | null>(null);
  const toast = useToast();
  const close = () => { setOpen(false); setCheck(null); setError(null); };
  const openDialog = () => {
    setOpen(true);
    start(async () => {
      const r = await personDeleteCheckAction(id);
      if (r.ok) setCheck(r.data); else setError(r.error);
    });
  };
  const remove = () => start(async () => {
    setError(null);
    const r = await deletePersonAction(id);
    if (r.ok) { close(); toast(r.data); } else setError(r.error);
  });
  const blocked = !check || check.blockers.length > 0;
  return (
    <>
      <button className="ib" type="button" aria-label={`Delete ${name}`} title={`Delete ${name}`} onClick={openDialog}>
        <Icon name="trash" size={16} />
      </button>
      {open && (
        <Dialog title={`Delete ${name}?`} onClose={close} footer={<>
          <button className="btn btn-secondary" type="button" onClick={close}>Cancel</button>
          <button className="btn btn-danger-solid" type="button" disabled={pending || blocked} onClick={remove}>
            <Icon name="trash" size={16} />{pending && check ? "Deleting…" : "Delete permanently"}
          </button>
        </>}>
          {!check && !error && <p className="muted">Checking what belongs to {name}…</p>}
          {check && check.blockers.length > 0 && (
            <div className="banner red" role="alert" style={{ padding: "12px 14px" }}>
              <Icon name="ban" size={18} />
              <div>
                <div style={{ fontWeight: 600 }}>{name} cannot be deleted yet</div>
                <ul className="small" style={{ margin: "6px 0 0", paddingLeft: 18, display: "flex", flexDirection: "column", gap: 4 }}>
                  {check.blockers.map((b) => <li key={b}>{b}</li>)}
                </ul>
              </div>
            </div>
          )}
          {check && check.blockers.length === 0 && (
            <>
              <p>{name} ({check.email}) and everything that belongs only to them is removed for good. This cannot be undone.</p>
              <ul className="small muted" style={{ margin: 0, paddingLeft: 18, display: "flex", flexDirection: "column", gap: 4 }}>
                <li>{n(check.declarations, "declaration")} with their answers and certificates</li>
                <li>{n(check.holdings, "holding")} and {n(check.conflicts, "conflict")} with their history</li>
                <li>Their place on {n(check.engagements, "engagement team")} and their sign-in account</li>
              </ul>
              <p className="small muted" style={{ margin: 0 }}>The audit log keeps a record of every deleted item.</p>
              {check.microsoft && (
                <div className="banner info" style={{ padding: "12px 14px" }}>
                  <Icon name="alert" size={18} />
                  <span className="small">{name} signs in with Microsoft 365. If their account is still in Microsoft 365, the next sync (every 15 minutes) or their next sign-in adds them back as a new joiner. Remove or disable them in Microsoft 365 first.</span>
                </div>
              )}
            </>
          )}
          {error && <span className="form-error">{error}</span>}
        </Dialog>
      )}
    </>
  );
}
