"use client";

import { useMemo, useState, useTransition } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { Icon } from "@/components/icons";
import { SidePanel } from "@/components/ui/Dialog";
import { overrideAccessAction } from "@/app/(app)/overrides/actions";

export interface BlockedMember {
  user_id: string; full_name: string; designation: string | null; engagement_id: string; code: string; label: string;
  status: "blocked" | "override"; reason: string | null;
}

const REASON: Record<string, string> = {
  annual_missing: "has no annual declaration", annual_overdue: "has an overdue annual declaration",
  annual_pending: "has not submitted the annual declaration", conflict: "has an open conflict", clarification: "has a clarification open",
  disqualified: "is disqualified", recheck: "must re-confirm their clearance", pending: "has not submitted the engagement declaration",
  overdue: "has an overdue engagement declaration", not_requested: "has not been asked to declare",
};

/** "New override" (S19). Access blocks are lifted here; team-picker and Section 144 overrides are made where the block appears. */
export function NewOverrideButton({ blocked }: { blocked: BlockedMember[] }) {
  const router = useRouter();
  const [open, setOpen] = useState(false);
  const [kind, setKind] = useState<"access" | "team" | "s144">("access");
  const candidates = blocked.filter((b) => b.status === "blocked");
  const people = useMemo(() => [...new Map(candidates.map((b) => [b.user_id, b])).values()], [candidates]);
  const [person, setPerson] = useState("");
  const [eng, setEng] = useState("");
  const [reason, setReason] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [confirm, setConfirm] = useState(false);
  const [pending, start] = useTransition();
  const engs = candidates.filter((b) => b.user_id === person);
  const chosen = engs.find((b) => b.engagement_id === eng);
  const n = reason.trim().length;
  const first = people.find((p) => p.user_id === person)?.full_name.replace(/^CA\s+/, "").split(" ")[0];

  const close = () => { setOpen(false); setConfirm(false); setError(null); };
  return (
    <>
      <button className="btn btn-primary" type="button" onClick={() => setOpen(true)}><Icon name="plus" size={16} />New override</button>
      {open && (
        <SidePanel title="New override" subtitle="Logged with your name, the time and the reason." onClose={close} footer={<>
          <button className="btn btn-secondary" type="button" onClick={close}>Cancel</button>
          {kind === "access" && (
            confirm ? (
              <button className="btn btn-danger-solid" type="button" disabled={pending}
                onClick={() => start(async () => {
                  setError(null);
                  const r = await overrideAccessAction(person, eng, reason);
                  if (!r.ok) { setError(r.error); setConfirm(false); return; }
                  close();
                  router.replace(`/overrides?msg=${encodeURIComponent(`Access block lifted for ${chosen?.full_name} on ${chosen?.code}. The Engagement Partner and Admin were emailed.`)}`);
                })}>
                <Icon name="key" size={16} />Confirm override
              </button>
            ) : (
              <button className="btn btn-primary" type="button" disabled={!person || !eng || n < 20} onClick={() => setConfirm(true)}>
                <Icon name="key" size={16} />Review and confirm
              </button>
            )
          )}
        </>}>
          <div className="field">
            <span className="lbl" id="ot-l">Override type <span className="req">*</span></span>
            <div className="seg" role="group" aria-labelledby="ot-l">
              <button type="button" aria-pressed={kind === "access"} onClick={() => setKind("access")}>Access block</button>
              <button type="button" aria-pressed={kind === "team"} onClick={() => setKind("team")}>Team picker</button>
              <button type="button" aria-pressed={kind === "s144"} onClick={() => setKind("s144")}>Section 144</button>
            </div>
          </div>
          {kind === "access" && (
            <>
              <div className="field">
                <label htmlFor="op">Person</label>
                <select id="op" className="select" value={person} onChange={(e) => { setPerson(e.target.value); setEng(""); setConfirm(false); }}>
                  <option value="">{people.length ? "Select person" : "Nobody is blocked right now"}</option>
                  {people.map((p) => <option key={p.user_id} value={p.user_id}>{p.full_name}{p.designation ? ` · ${p.designation}` : ""}</option>)}
                </select>
              </div>
              <div className="field">
                <label htmlFor="oe">Engagement</label>
                <select id="oe" className="select" value={eng} disabled={!person} onChange={(e) => { setEng(e.target.value); setConfirm(false); }}>
                  <option value="">Select engagement</option>
                  {engs.map((b) => <option key={b.engagement_id} value={b.engagement_id}>{b.code} {b.label}</option>)}
                </select>
              </div>
              <div className="field">
                <label htmlFor="orsn">Reason <span className="req">*</span></label>
                <textarea id="orsn" className="textarea" value={reason} aria-describedby="orsn-c" onChange={(e) => { setReason(e.target.value); setConfirm(false); }}
                  placeholder="Why is the threat acceptable, and for how long?" />
                <div style={{ display: "flex", justifyContent: "space-between" }}>
                  <span id="orsn-c" className="small" style={{ color: n < 20 ? "#B42318" : "#116A3A" }}>At least 20 characters</span>
                  <span className="small muted">{n} / 20</span>
                </div>
              </div>
              {chosen && (
                <div className="warnline"><Icon name="alert" size={16} />
                  <span><b>Overrides weaken an independence safeguard.</b> {first} {REASON[chosen.reason ?? ""] ?? "is blocked"} on {chosen.code}. Record why the threat is acceptable; peer reviewers will read this.</span>
                </div>
              )}
              {confirm && (
                <div className="banner info" style={{ padding: "12px 14px" }}>
                  <Icon name="info" size={18} />
                  <span className="small">{chosen?.full_name} will be able to open the {chosen?.code} audit workspace while the block stands. This cannot be undone. Press <b>Confirm override</b> to record it.</span>
                </div>
              )}
            </>
          )}
          {kind === "team" && (
            <div className="banner info" style={{ padding: "12px 14px" }}>
              <Icon name="info" size={18} />
              <span className="small">Team-picker locks are lifted when adding the person, in the engagement&apos;s team picker: pick the greyed-out person and give your reason there. The override is then listed here. <Link className="btn btn-secondary btn-sm" href="/engagements" style={{ marginLeft: 6 }}>Open Engagements</Link></span>
            </div>
          )}
          {kind === "s144" && (
            <div className="banner info" style={{ padding: "12px 14px" }}>
              <Icon name="info" size={18} />
              <span className="small">Section 144 blocks are lifted in the New engagement wizard, at the step that shows the block. The override is then listed here. <Link href="/engagements/new">New engagement</Link></span>
            </div>
          )}
          {error && <div className="err" role="alert"><Icon name="alert" size={18} /><div style={{ fontWeight: 600 }}>{error}</div></div>}
        </SidePanel>
      )}
    </>
  );
}
