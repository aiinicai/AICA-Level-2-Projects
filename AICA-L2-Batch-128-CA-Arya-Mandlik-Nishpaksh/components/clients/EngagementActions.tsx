"use client";

import Link from "next/link";
import { useEffect, useState, useTransition } from "react";
import { useRouter } from "next/navigation";
import { Icon } from "@/components/icons";
import { Dialog } from "@/components/ui/Dialog";
import {
  activateAction, addMembersAction, deleteEngagementAction, engagementDeleteCheckAction, remindAction, removeMemberAction, respondAction, rollForwardAction,
  sendRequestsAction, setEqcrAction, teamCandidates, type Candidate, type EngagementDeleteCheck,
} from "@/app/(app)/(clients-engagements)/engagements/actions";
import { defaultEngagementRole } from "@/lib/rules/engagements";
import { initials } from "@/lib/rules/roles";

export interface EngRef { id: string; code: string; clientId: string; clientName: string; label: string; nextPeriod: string }

type Res = { ok: true; data: unknown } | { ok: false; error: string };

/** Runs a server action, then shows its toast message by reloading the page with ?msg=. */
function useAction(eng: EngRef) {
  const router = useRouter();
  const [pending, start] = useTransition();
  const [error, setError] = useState<string | null>(null);
  const run = (fn: () => Promise<Res>, msg: (data: unknown) => string, after?: () => void) => {
    setError(null);
    start(async () => {
      const r = await fn();
      if (!r.ok) { setError(r.error); return; }
      after?.();
      router.replace(`/engagements/${eng.code}?msg=${encodeURIComponent(msg(r.data))}`, { scroll: false });
    });
  };
  return { pending, error, setError, run };
}

const people = (n: number) => `${n} ${n === 1 ? "person" : "people"}`;

function ErrorBox({ error }: { error: string | null }) {
  return error ? <div className="err" role="alert"><Icon name="alert" size={18} /><div style={{ fontWeight: 600 }}>{error}</div></div> : null;
}

/** Header buttons: Activate, Roll forward, Open Audit Workspace. */
export function HeaderActions({ eng, canManage, isDraft, canActivate, rejected, canDelete = false }: {
  eng: EngRef; canManage: boolean; isDraft: boolean; canActivate: boolean; rejected: boolean; canDelete?: boolean;
}) {
  const a = useAction(eng);
  const [roll, setRoll] = useState(false);
  return (
    <>
      {canDelete && <DeleteEngagementButton eng={eng} />}
      {canManage && !rejected && (
        <button className="btn btn-secondary" type="button" onClick={() => { a.setError(null); setRoll(true); }}>
          <Icon name="rotation" size={16} />Roll forward to next year
        </button>
      )}
      {canManage && isDraft && (
        <button className="btn btn-primary" type="button" disabled={a.pending || !canActivate}
          title={canActivate ? undefined : "The Engagement Partner must accept the engagement first"}
          onClick={() => a.run(() => activateAction(eng.id, eng.code), () => `${eng.code} is now active.`)}>
          <Icon name="check" size={16} />Activate engagement
        </button>
      )}
      {!isDraft && !rejected && (
        <Link className="btn btn-primary" href={`/audit-workspace/${eng.code}`}>
          <Icon name="workspace" size={16} />Open Audit Workspace
        </Link>
      )}
      {a.error && !roll && (
        <div className="err" role="alert" style={{ flexBasis: "100%" }}><Icon name="alert" size={18} /><div style={{ fontWeight: 600 }}>{a.error}</div></div>
      )}
      {roll && (
        <Dialog title={`Roll ${eng.code} forward to ${eng.nextPeriod}?`} onClose={() => setRoll(false)} footer={<>
          <button className="btn btn-secondary" type="button" onClick={() => setRoll(false)}>Cancel</button>
          <button className="btn btn-primary" type="button" disabled={a.pending}
            onClick={() => a.run(() => rollForwardAction(eng.id, eng.code), (d) => {
              const r = d as { code: string; skipped: { name: string; reason: string }[] };
              return `${r.code} created for ${eng.nextPeriod}.` + (r.skipped.length ? ` Left out: ${r.skipped.map((s) => `${s.name} (${s.reason})`).join(", ")}.` : "");
            }, () => setRoll(false))}>
            <Icon name="rotation" size={16} />Roll forward
          </button>
        </>}>
          <p>A new draft engagement is created for {eng.clientName} with the same type, Engagement Partner, team and EQCR.</p>
          <ul className="small muted" style={{ margin: 0, paddingLeft: 18, display: "flex", flexDirection: "column", gap: 4 }}>
            <li>Everyone gets a fresh engagement declaration request for {eng.nextPeriod}.</li>
            <li>People with an open conflict on the client or its group are left out and listed.</li>
            <li>Section 144 is checked again for the new year.</li>
          </ul>
          <ErrorBox error={a.error} />
        </Dialog>
      )}
    </>
  );
}

const count = (k: number, one: string, many = `${one}s`) => `${k} ${k === 1 ? one : many}`;

/** "Delete engagement" (Admin only): shows what goes with it and asks for the code to be typed. */
function DeleteEngagementButton({ eng }: { eng: EngRef }) {
  const router = useRouter();
  const [open, setOpen] = useState(false);
  const [check, setCheck] = useState<EngagementDeleteCheck | null>(null);
  const [typed, setTyped] = useState("");
  const [pending, start] = useTransition();
  const [error, setError] = useState<string | null>(null);
  const close = () => { setOpen(false); setCheck(null); setTyped(""); setError(null); };
  const openDialog = () => {
    setOpen(true);
    start(async () => {
      const r = await engagementDeleteCheckAction(eng.id);
      if (r.ok) setCheck(r.data); else setError(r.error);
    });
  };
  const matches = typed.trim().toUpperCase() === eng.code.toUpperCase();
  const remove = () => start(async () => {
    setError(null);
    const r = await deleteEngagementAction(eng.id, typed);
    if (!r.ok) { setError(r.error); return; }
    router.replace(`/engagements?msg=${encodeURIComponent(`${eng.code} was deleted.`)}`);
  });
  return (
    <>
      <button className="btn btn-danger" type="button" onClick={openDialog}><Icon name="trash" size={16} />Delete engagement</button>
      {open && (
        <Dialog title={`Delete ${eng.code}?`} onClose={close} footer={<>
          <button className="btn btn-secondary" type="button" onClick={close}>Cancel</button>
          <button className="btn btn-danger-solid" type="button" disabled={pending || !check || !matches} onClick={remove}>
            <Icon name="trash" size={16} />{pending && check ? "Deleting…" : "Delete permanently"}
          </button>
        </>}>
          {!check && !error && <p className="muted">Checking what belongs to {eng.code}…</p>}
          {check && (
            <>
              <p>{eng.code} {eng.clientName} – {eng.label} and everything that belongs only to it is removed for good. This cannot be undone.</p>
              <ul className="small muted" style={{ margin: 0, paddingLeft: 18, display: "flex", flexDirection: "column", gap: 4 }}>
                <li>The team ({count(check.members, "person", "people")}) and {count(check.requests, "declaration request")}</li>
                <li>{count(check.declarations, "engagement declaration")} made for it, with their certificates</li>
                <li>{count(check.conflicts, "conflict")} raised from those declarations, with their history{check.overrides ? `, and ${count(check.overrides, "override")}` : ""}</li>
              </ul>
              <p className="small muted" style={{ margin: 0 }}>
                Annual declarations, holdings and the client stay.
                {check.rolled_into ? ` ${check.rolled_into} (rolled forward from it) stays too.` : ""} The audit log keeps a record of every deleted item.
              </p>
              <div className="field">
                <label htmlFor="del-eng">Type <b>{eng.code}</b> to confirm</label>
                <input id="del-eng" className="input" value={typed} onChange={(e) => setTyped(e.target.value)} autoComplete="off" placeholder={eng.code} />
              </div>
            </>
          )}
          <ErrorBox error={error} />
        </Dialog>
      )}
    </>
  );
}

/** Banner for the named Engagement Partner on an engagement a Manager created (R22). */
export function PartnerResponse({ eng, createdBy }: { eng: EngRef; createdBy: string }) {
  const a = useAction(eng);
  const [reject, setReject] = useState(false);
  const [reason, setReason] = useState("");
  return (
    <div className="banner purple" role="status">
      <span className="bi"><Icon name="help" size={20} /></span>
      <div className="grow">
        <div className="bt">{createdBy} named you as Engagement Partner</div>
        <p style={{ marginTop: 4 }}>Accept the engagement to let it be activated, or reject it with a reason. {createdBy} is emailed either way.</p>
        <ErrorBox error={!reject ? a.error : null} />
      </div>
      <div className="actions">
        <button className="btn btn-danger btn-sm" type="button" onClick={() => { a.setError(null); setReject(true); }}>Reject</button>
        <button className="btn btn-primary btn-sm" type="button" disabled={a.pending}
          onClick={() => a.run(() => respondAction(eng.id, eng.code, true, null), () => `You accepted ${eng.code}.`)}>
          <Icon name="check" size={16} />Accept
        </button>
      </div>
      {reject && (
        <Dialog title={`Reject ${eng.code}?`} onClose={() => setReject(false)} footer={<>
          <button className="btn btn-secondary" type="button" onClick={() => setReject(false)}>Cancel</button>
          <button className="btn btn-danger-solid" type="button" disabled={a.pending || reason.trim().length < 10}
            onClick={() => a.run(() => respondAction(eng.id, eng.code, false, reason), () => `${eng.code} rejected.`, () => setReject(false))}>Reject engagement</button>
        </>}>
          <p>The engagement is closed and every pending declaration request on it is cancelled. {createdBy} is told why.</p>
          <div className="field">
            <label htmlFor="rj">Reason <span className="req">*</span></label>
            <textarea id="rj" className="textarea" value={reason} onChange={(e) => setReason(e.target.value)} placeholder="At least 10 characters" />
          </div>
          <ErrorBox error={a.error} />
        </Dialog>
      )}
    </div>
  );
}

/** Team card buttons: Add team members, Send requests, Remind all pending. */
export function TeamButtons({ eng, canManage, pendingCount, unrequestedCount, isRiskPartner, memberIds }: {
  eng: EngRef; canManage: boolean; pendingCount: number; unrequestedCount: number; isRiskPartner: boolean; memberIds: string[];
}) {
  const a = useAction(eng);
  const [add, setAdd] = useState(false);
  if (!canManage) return null;
  return (
    <div className="actions">
      <button className="btn btn-secondary btn-sm" type="button" onClick={() => setAdd(true)}><Icon name="user-plus" size={16} />Add team members</button>
      <button className="btn btn-secondary btn-sm" type="button" disabled={a.pending || unrequestedCount === 0}
        title={unrequestedCount === 0 ? "Everyone already has a request" : undefined}
        onClick={() => a.run(() => sendRequestsAction(eng.id, eng.code), (n) => `Declaration requests sent to ${people(n as number)}.`)}>
        <Icon name="send" size={16} />Send requests
      </button>
      <button className="btn btn-secondary btn-sm" type="button" disabled={a.pending || pendingCount === 0}
        onClick={() => a.run(() => remindAction(eng.id, eng.code, null), (n) => (n as number) === 0 ? "Everyone pending was already reminded today." : `Reminder sent to ${people(n as number)}.`)}>
        <Icon name="bell" size={16} />Remind all pending
      </button>
      {a.error && <span className="form-error" role="alert">{a.error}</span>}
      {add && <AddMembersDialog eng={eng} isRiskPartner={isRiskPartner} memberIds={memberIds} onClose={() => setAdd(false)} />}
    </div>
  );
}

function AddMembersDialog({ eng, isRiskPartner, memberIds, onClose }: { eng: EngRef; isRiskPartner: boolean; memberIds: string[]; onClose: () => void }) {
  const a = useAction(eng);
  const [cands, setCands] = useState<Candidate[] | null>(null);
  const [sel, setSel] = useState<Record<string, string>>({});
  const [q, setQ] = useState("");
  const [desig, setDesig] = useState("");
  const [override, setOverride] = useState("");
  useEffect(() => { teamCandidates(eng.clientId).then(setCands); }, [eng.clientId]);
  const pickable = (cands ?? []).filter((c) => c.firm_role !== "partner" && !memberIds.includes(c.user_id));
  const designations = [...new Set(pickable.map((c) => c.designation).filter((d): d is string => Boolean(d)))].sort();
  const list = pickable.filter((c) => (!desig || c.designation === desig)
    && (!q.trim() || `${c.full_name} ${c.designation}`.toLowerCase().includes(q.trim().toLowerCase())));
  const blockedSel = Object.keys(sel).filter((id) => cands?.find((c) => c.user_id === id)?.block_reason);
  const n = Object.keys(sel).length;
  return (
    <Dialog title={`Add team members to ${eng.code}`} width={640} onClose={onClose} footer={<>
      <button className="btn btn-secondary" type="button" onClick={onClose}>Cancel</button>
      <button className="btn btn-primary" type="button" disabled={a.pending || n === 0 || (blockedSel.length > 0 && override.trim().length < 20)}
        onClick={() => a.run(() => addMembersAction(eng.id, eng.code, Object.entries(sel).map(([user_id, role]) => ({ user_id, role })), blockedSel.length ? override : null),
          () => `${people(n)} added. Declaration requests sent.`, onClose)}>
        <Icon name="user-plus" size={16} />Add {n || ""} and send requests
      </button>
    </>}>
      <div style={{ display: "flex", gap: 8 }}>
        <input className="input" type="search" placeholder="Search by name…" value={q} onChange={(e) => setQ(e.target.value)} aria-label="Search people" style={{ flex: 1 }} />
        <select className="select" value={desig} onChange={(e) => setDesig(e.target.value)} aria-label="Designation" style={{ width: 190 }}>
          <option value="">All designations</option>
          {designations.map((d) => <option key={d} value={d}>{d}</option>)}
        </select>
      </div>
      <div className="picker"><div className="picker-list" style={{ maxHeight: 340 }}>
        {cands === null && <div className="empty">Loading people…</div>}
        {list.map((c) => {
          const blocked = Boolean(c.block_reason);
          const can = !blocked || isRiskPartner;
          return (
            <label key={c.user_id} className="list-row" style={{ padding: "10px 14px", cursor: can ? "pointer" : "not-allowed", background: blocked ? "#F8FAFC" : undefined, color: blocked ? "#5B6B7F" : undefined }}>
              <input type="checkbox" disabled={!can} checked={Boolean(sel[c.user_id])} style={{ width: 18, height: 18, accentColor: "#1F3A5F" }}
                onChange={(e) => { const s = { ...sel }; if (e.target.checked) s[c.user_id] = defaultEngagementRole(c.firm_role, c.designation); else delete s[c.user_id]; setSel(s); }} />
              <span className="avatar soft" style={blocked ? { opacity: 0.6 } : undefined}>{initials(c.full_name)}</span>
              <div className="grow">
                <div style={{ fontWeight: 500 }}>{c.full_name}</div>
                <div className="small">{c.designation}</div>
                {blocked && <div className="small" style={{ display: "flex", gap: 6, alignItems: "center", marginTop: 4, color: "#2F3B4C" }}><Icon name="lock" size={14} /><b>{c.block_reason}</b> · {isRiskPartner ? "You can override as Risk Partner." : "Only the Risk Partner can override."}</div>}
              </div>
              {blocked ? <span className="chip s-blocked"><Icon name="lock" size={14} />Blocked</span>
                : sel[c.user_id] && (
                  <select className="select" aria-label={`Role of ${c.full_name}`} style={{ height: 30, width: 120, fontSize: 12 }} value={sel[c.user_id]}
                    onClick={(e) => e.preventDefault()} onChange={(e) => setSel({ ...sel, [c.user_id]: e.target.value })}>
                    <option value="manager">Manager</option><option value="senior">Senior</option><option value="article">Article</option>
                  </select>
                )}
            </label>
          );
        })}
      </div></div>
      {blockedSel.length > 0 && (
        <div className="field">
          <label htmlFor="ovr2">Risk Partner override reason <span className="req">*</span></label>
          <textarea id="ovr2" className="textarea" value={override} onChange={(e) => setOverride(e.target.value)} placeholder="At least 20 characters; recorded in the overrides register" />
        </div>
      )}
      <ErrorBox error={a.error} />
    </Dialog>
  );
}

/** Eye button: the member's latest engagement declaration (opens in a new tab). */
export function ViewDeclaration({ id, name }: { id?: string | null; name: string }) {
  if (!id) return <button className="ib" type="button" disabled aria-label={`View declaration of ${name}`} title="No declaration submitted yet"><Icon name="eye" size={16} /></button>;
  return <Link className="ib" href={`/declarations/${id}`} target="_blank" aria-label={`View declaration of ${name}`} title={`View declaration of ${name}`}><Icon name="eye" size={16} /></Link>;
}

/** Row buttons on the team table: Remind, View declaration, Remove. */
export function MemberActions({ eng, member, canManage, isEp, isPending, declarationId }: {
  eng: EngRef; member: { user_id: string; full_name: string }; canManage: boolean; isEp: boolean; isPending: boolean; declarationId?: string | null;
}) {
  const a = useAction(eng);
  const [confirm, setConfirm] = useState(false);
  return (
    <div className="row-actions">
      {canManage && (
        <button className="btn btn-secondary btn-sm" type="button" disabled={a.pending || !isPending} aria-label={`Remind ${member.full_name}`}
          onClick={() => a.run(() => remindAction(eng.id, eng.code, member.user_id), (n) => (n as number) ? `Reminder sent to ${member.full_name}.` : `${member.full_name} was already reminded today.`)}>
          <Icon name="bell" size={14} />Remind
        </button>
      )}
      <ViewDeclaration id={declarationId} name={member.full_name} />
      {canManage && !isEp && (
        <button className="ib danger" type="button" aria-label={`Remove ${member.full_name} from team`} title={`Remove ${member.full_name} from team`}
          onClick={() => { a.setError(null); setConfirm(true); }}><Icon name="user-minus" size={16} /></button>
      )}
      {confirm && (
        <Dialog title={`Remove ${member.full_name} from ${eng.code}?`} onClose={() => setConfirm(false)} footer={<>
          <button className="btn btn-secondary" type="button" onClick={() => setConfirm(false)}>Cancel</button>
          <button className="btn btn-danger-solid" type="button" disabled={a.pending}
            onClick={() => a.run(() => removeMemberAction(eng.id, eng.code, member.user_id), () => `${member.full_name} removed from ${eng.code}.`, () => setConfirm(false))}>
            <Icon name="user-minus" size={16} />Remove from team
          </button>
        </>}>
          <p>{member.full_name} leaves the team and loses access to this engagement. Any pending declaration request on it is cancelled.</p>
          <p className="small muted">The membership and its history stay in the audit log.</p>
          <ErrorBox error={a.error} />
        </Dialog>
      )}
    </div>
  );
}

/** "Change EQCR" / "Assign EQCR" on the EQCR card. */
export function EqcrButton({ eng, hasEqcr, epId, memberIds, isRiskPartner }: {
  eng: EngRef; hasEqcr: boolean; epId: string; memberIds: string[]; isRiskPartner: boolean;
}) {
  const a = useAction(eng);
  const [open, setOpen] = useState(false);
  const [cands, setCands] = useState<Candidate[] | null>(null);
  const [pick, setPick] = useState("");
  const [override, setOverride] = useState("");
  const choices = (cands ?? []).filter((c) => c.firm_role === "partner" && c.is_eqcr_eligible && c.user_id !== epId && !memberIds.includes(c.user_id));
  const blocked = Boolean(choices.find((c) => c.user_id === pick)?.block_reason);
  return (
    <>
      <button className={`btn btn-sm ${hasEqcr ? "btn-secondary" : "btn-primary"}`} type="button"
        onClick={() => { setOpen(true); if (!cands) teamCandidates(eng.clientId).then(setCands); }}>
        {hasEqcr ? "Change EQCR" : <><Icon name="user-plus" size={16} />Assign EQCR</>}
      </button>
      {open && (
        <Dialog title={hasEqcr ? "Change EQCR" : "Assign EQCR"} onClose={() => setOpen(false)} footer={<>
          <button className="btn btn-secondary" type="button" onClick={() => setOpen(false)}>Cancel</button>
          <button className="btn btn-primary" type="button" disabled={a.pending || !pick || (blocked && override.trim().length < 20)}
            onClick={() => a.run(() => setEqcrAction(eng.id, eng.code, pick, blocked ? override : null),
              () => `${choices.find((c) => c.user_id === pick)?.full_name} is now EQCR. A declaration request was sent.`, () => setOpen(false))}>Save EQCR</button>
        </>}>
          <p className="small muted">Only EQCR-eligible partners who are not on the team are listed. {hasEqcr && "The current EQCR's pending request is cancelled."}</p>
          <div className="picker">
            {cands === null && <div className="empty">Loading partners…</div>}
            {choices.map((c) => (
              <label key={c.user_id} className="list-row" style={{ padding: "10px 14px", cursor: c.block_reason && !isRiskPartner ? "not-allowed" : "pointer" }}>
                <input type="radio" name="eq" disabled={Boolean(c.block_reason) && !isRiskPartner} checked={pick === c.user_id} onChange={() => setPick(c.user_id)}
                  style={{ width: 18, height: 18, accentColor: "#1F3A5F" }} />
                <span className="avatar soft">{initials(c.full_name)}</span>
                <div className="grow"><div style={{ fontWeight: 500 }}>{c.full_name}</div>
                  {c.block_reason ? <div className="small" style={{ color: "#2F3B4C" }}><b>{c.block_reason}</b></div> : <div className="small muted">Partner · EQCR-eligible</div>}</div>
              </label>
            ))}
            {cands !== null && choices.length === 0 && <div className="empty">No eligible partner is free.</div>}
          </div>
          {blocked && (
            <div className="field"><label htmlFor="ovr3">Risk Partner override reason <span className="req">*</span></label>
              <textarea id="ovr3" className="textarea" value={override} onChange={(e) => setOverride(e.target.value)} /></div>
          )}
          <ErrorBox error={a.error} />
        </Dialog>
      )}
    </>
  );
}
