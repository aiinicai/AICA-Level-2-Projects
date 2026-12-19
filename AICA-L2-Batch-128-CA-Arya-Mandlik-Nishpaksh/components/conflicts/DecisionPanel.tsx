"use client";

import { useState, useTransition } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { Icon } from "@/components/icons";
import { Chip } from "@/components/ui/Chip";
import { Dialog } from "@/components/ui/Dialog";
import { approveAction, clarifyAction, disqualifyAction, recommendAction, replyAction, verifyDivestmentAction } from "@/app/(app)/conflicts/actions";
import { CONFLICT_CHIP, SAFEGUARD_OPTIONS, isOpen, type ConflictStatus } from "@/lib/rules/conflicts";
import { initials } from "@/lib/rules/roles";

export interface DecisionProps {
  id: string; status: ConflictStatus; subjectFirst: string; subjectName: string; clientName: string;
  can: { decide: boolean; clarify: boolean; is_subject: boolean; decide_prospect: boolean };
  prospectId: string | null; isHolding: boolean; proofPending: boolean; proofLink: string | null;
  sold: { on: string | null; qty: number | null; held: number } | null; company: string | null;
  engagements: string[]; routedTo: "engagement_partner" | "risk_partner" | "managing_partner";
  riskPartner: string | null; managingPartner: string | null; ep: string | null; subjectIsPartner: boolean;
  lastDecision: { action: string; at: string; notes: string | null; safeguards: string[] | null; by: string | null } | null;
  viewerIsManager: boolean;
}

type Res = { ok: true; data: unknown } | { ok: false; error: string };
type Choice = "clarify" | "approve" | "disqualify" | "verify";

const DATE = new Intl.DateTimeFormat("en-GB", { day: "numeric", month: "short", year: "numeric", timeZone: "Asia/Kolkata" });
const Err = ({ e }: { e: string | null }) => (e ? <div className="err" role="alert"><Icon name="alert" size={18} /><div style={{ fontWeight: 600 }}>{e}</div></div> : null);

function Radio({ on }: { on: boolean }) {
  return (
    <span style={{ width: 18, height: 18, borderRadius: "50%", marginTop: 1, flex: "none", ...(on
      ? { background: "#1F3A5F", boxShadow: "inset 0 0 0 3px #fff", border: "2px solid #1F3A5F" }
      : { background: "#fff", border: "2px solid #94A3B8" }) }} />
  );
}

function Option({ title, sub, on, disabled, onClick, children }: {
  title: string; sub: string; on: boolean; disabled?: boolean; onClick?: () => void; children?: React.ReactNode;
}) {
  return (
    <div style={{ border: on ? "2px solid #1F3A5F" : "1px solid #E2E8F0", borderRadius: 8, ...(disabled ? { opacity: 0.6 } : {}) }}>
      <button type="button" aria-expanded={on && !disabled} disabled={disabled} onClick={onClick}
        style={{ width: "100%", textAlign: "left", background: "transparent", border: 0, padding: "14px 16px", font: "inherit", display: "flex", gap: 12, alignItems: "flex-start", cursor: disabled ? "default" : "pointer" }}>
        <Radio on={on} />
        <span className="grow">
          <span style={{ display: "block", fontWeight: 600, color: "#0F1B2D" }}>{title}</span>
          <span className="small muted">{sub}</span>
        </span>
      </button>
      {on && !disabled && children && <div style={{ padding: "0 16px 16px 46px", display: "flex", flexDirection: "column", gap: 12 }}>{children}</div>}
    </div>
  );
}

export function DecisionPanel(p: DecisionProps) {
  const router = useRouter();
  const [pending, start] = useTransition();
  const [error, setError] = useState<string | null>(null);
  const run = (fn: () => Promise<Res>, msg: (d: unknown) => string) => {
    setError(null);
    start(async () => {
      const r = await fn();
      if (!r.ok) { setError(r.error); return; }
      router.replace(`/conflicts/${p.id}?msg=${encodeURIComponent(msg(r.data))}`, { scroll: false });
    });
  };

  const open = isOpen(p.status);
  const decider = p.routedTo === "managing_partner" ? p.managingPartner : p.routedTo === "risk_partner" ? p.riskPartner : p.ep;
  const deciderRole = p.routedTo === "managing_partner" ? "Managing Partner" : p.routedTo === "risk_partner" ? "Risk Partner" : "Engagement Partner";

  // ---- The person the conflict is about (R10: never their own reviewer) ----
  if (p.can.is_subject) return <SubjectPanel {...p} decider={decider} deciderRole={deciderRole} run={run} pending={pending} error={error} />;

  // ---- Prospect conflicts are decided on the prospect page (Phase 2 flow) ----
  if (p.can.decide_prospect && p.prospectId) {
    return (
      <section className="card" aria-labelledby="dp-h">
        <h2 id="dp-h" style={{ marginBottom: 14 }}>Decision</h2>
        <div className="banner info" style={{ padding: "12px 14px" }}>
          <Icon name="info" size={18} />
          <span className="small">Prospect conflicts are decided with the acceptance decision for the prospect, on the prospect page.</span>
        </div>
        <Link className="btn btn-primary" href={`/prospects/${p.prospectId}`} style={{ marginTop: 14 }}><Icon name="arrow-right" size={16} />Open {p.clientName}</Link>
      </section>
    );
  }

  const canDecide = p.can.decide;
  const canClarify = p.can.clarify && (p.status === "pending_review" || p.status === "recheck_required");
  const decidedSummary = !open && p.lastDecision && (
    <div style={{ padding: 14, borderRadius: 8, background: "#F8FAFC", border: "1px solid #E2E8F0", display: "flex", flexDirection: "column", gap: 8, marginBottom: 14 }}>
      <Chip chip={CONFLICT_CHIP[p.status]} />
      <div className="small muted">{p.lastDecision.by} · {DATE.format(new Date(p.lastDecision.at))}</div>
      {p.lastDecision.safeguards && p.lastDecision.safeguards.length > 0 && (
        <ul style={{ margin: 0, paddingLeft: 18 }}>{p.lastDecision.safeguards.map((s) => <li key={s}>{s}</li>)}</ul>
      )}
      {p.lastDecision.notes && <p className="small">{p.lastDecision.notes}</p>}
    </div>
  );

  if (!canDecide && !p.can.clarify) {
    return (
      <section className="card" aria-labelledby="dp-h">
        <h2 id="dp-h" style={{ marginBottom: 14 }}>Decision</h2>
        {decidedSummary}
        {open && (
          <div className="banner info" style={{ padding: "12px 14px" }}>
            <Icon name="info" size={18} />
            <span className="small"><b>Waiting for {decider ?? deciderRole} ({deciderRole}).</b> This view is read-only.</span>
          </div>
        )}
      </section>
    );
  }

  return <DeciderPanel {...p} canDecide={canDecide} canClarify={canClarify} decidedSummary={decidedSummary} run={run} pending={pending} error={error} />;
}

function DeciderPanel(p: DecisionProps & {
  canDecide: boolean; canClarify: boolean; decidedSummary: React.ReactNode; pending: boolean; error: string | null;
  run: (fn: () => Promise<Res>, msg: (d: unknown) => string) => void;
}) {
  const open = isOpen(p.status);
  const [choice, setChoice] = useState<Choice | null>(open && p.canDecide ? (p.proofPending ? "verify" : "approve") : null);
  const [question, setQuestion] = useState("");
  const [sg, setSg] = useState({ recusal: false, recusalArea: "", second_review: false, divest: p.isHolding, divestDays: "30", custom: false, customText: "" });
  const [just, setJust] = useState("");
  const [rec, setRec] = useState("");
  const [dq, setDq] = useState(false);
  const [reason, setReason] = useState("");

  const safeguards = [
    sg.recusal && `${SAFEGUARD_OPTIONS.recusal}${sg.recusalArea.trim() ? `: ${sg.recusalArea.trim()}` : ""}`,
    sg.second_review && SAFEGUARD_OPTIONS.second_review,
    sg.divest && `Divestment within ${sg.divestDays || "30"} days`,
    sg.custom && sg.customText.trim(),
  ].filter(Boolean) as string[];
  const canApproveNow = p.canDecide && (open);
  const canDisqualify = p.canDecide && (open || p.status === "approved_with_safeguards");
  const canVerify = p.canDecide && p.isHolding && p.proofPending;
  const managerOnly = !p.canDecide;

  return (
    <section className="card" aria-labelledby="dp-h" style={{ padding: 20 }}>
      <h2 id="dp-h" style={{ marginBottom: 14 }}>Decision</h2>
      {managerOnly && (
        <div className="banner info" style={{ padding: "12px 14px", marginBottom: 14 }}>
          <Icon name="info" size={18} />
          <span className="small"><b>Only the Engagement Partner or Risk Partner can decide.</b> You can ask for clarification or add a recommendation.</span>
        </div>
      )}
      {p.decidedSummary}
      <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
        <Option title="Request clarification" sub={p.canClarify ? `Send back to ${p.subjectFirst} with a question` : open ? "Waiting for the reply" : "The conflict is decided"}
          on={choice === "clarify"} disabled={!p.canClarify} onClick={() => setChoice("clarify")}>
          <div className="field">
            <label htmlFor="cq">Your question <span className="req">*</span></label>
            <textarea id="cq" className="textarea" value={question} onChange={(e) => setQuestion(e.target.value)}
              placeholder={`What do you need ${p.subjectFirst} to confirm?`} />
            <span className="small muted">{p.subjectFirst} is emailed and sees it on their declaration.</span>
          </div>
          <button className="btn btn-primary" type="button" disabled={p.pending || question.trim().length < 10}
            onClick={() => p.run(() => clarifyAction(p.id, question), () => `Question sent to ${p.subjectName}.`)}>
            <Icon name="send" size={16} />Send question
          </button>
        </Option>

        <Option title="Approve with safeguards" sub={managerOnly ? "Partners only" : canApproveNow ? "Allow work to continue under safeguards" : "Already decided"}
          on={choice === "approve"} disabled={!canApproveNow} onClick={() => setChoice("approve")}>
          <span className="lbl">Safeguards <span className="req">*</span></span>
          <div className="check">
            <input type="checkbox" id="sg1" checked={sg.recusal} onChange={(e) => setSg({ ...sg, recusal: e.target.checked })} />
            <label htmlFor="sg1">{SAFEGUARD_OPTIONS.recusal}</label>
          </div>
          {sg.recusal && (
            <input className="input" type="text" value={sg.recusalArea} onChange={(e) => setSg({ ...sg, recusalArea: e.target.value })}
              placeholder="For example: Revenue and receivables" aria-label="Audit area for recusal" style={{ marginLeft: 28, width: "calc(100% - 28px)" }} />
          )}
          <div className="check">
            <input type="checkbox" id="sg2" checked={sg.second_review} onChange={(e) => setSg({ ...sg, second_review: e.target.checked })} />
            <label htmlFor="sg2">{SAFEGUARD_OPTIONS.second_review}</label>
          </div>
          <div className="check" style={{ alignItems: "center" }}>
            <input type="checkbox" id="sg3" checked={sg.divest} onChange={(e) => setSg({ ...sg, divest: e.target.checked })} />
            <label htmlFor="sg3">{SAFEGUARD_OPTIONS.divest}</label>
            <input className="input" type="text" inputMode="numeric" value={sg.divestDays} onChange={(e) => setSg({ ...sg, divestDays: e.target.value.replace(/\D/g, "") })}
              aria-label="Days to divest" style={{ width: 64, height: 32 }} />
            <span>days</span>
          </div>
          <div className="check">
            <input type="checkbox" id="sg4" checked={sg.custom} onChange={(e) => setSg({ ...sg, custom: e.target.checked })} />
            <label htmlFor="sg4">{SAFEGUARD_OPTIONS.custom}</label>
          </div>
          {sg.custom && (
            <input className="input" type="text" value={sg.customText} onChange={(e) => setSg({ ...sg, customText: e.target.value })}
              placeholder="Describe the safeguard" aria-label="Custom safeguard" style={{ marginLeft: 28, width: "calc(100% - 28px)" }} />
          )}
          <div className="field">
            <label htmlFor="just">Justification <span className="req">*</span></label>
            <textarea id="just" className="textarea" value={just} onChange={(e) => setJust(e.target.value)}
              placeholder="Why do these safeguards reduce the threat to an acceptable level?" />
            <span className="small muted">Recorded in the conflict register and the engagement independence pack.</span>
          </div>
          <button className="btn btn-primary" type="button" disabled={p.pending || safeguards.length === 0 || just.trim().length < 20}
            onClick={() => p.run(() => approveAction(p.id, safeguards, just), () => `Approved with ${safeguards.length} safeguard${safeguards.length === 1 ? "" : "s"}. ${p.subjectName} has been told.`)}>
            <Icon name="shield-check" size={16} />Approve with safeguards
          </button>
        </Option>

        <Option title="Disqualify" sub={managerOnly ? "Partners only" : canDisqualify ? `Remove ${p.subjectFirst} from this client's engagements` : "Already decided"}
          on={false} disabled={!canDisqualify} onClick={() => setDq(true)} />

        <Option title="Verify divestment"
          sub={managerOnly ? "Partners only" : !p.isHolding ? "Only for holdings" : p.proofPending ? "Proof of sale uploaded" : "No proof uploaded yet"}
          on={choice === "verify"} disabled={!canVerify} onClick={() => setChoice("verify")}>
          {p.sold && (
            <p className="small">
              Sold {p.sold.qty?.toLocaleString("en-IN")} of {p.sold.held.toLocaleString("en-IN")} shares of {p.company}
              {p.sold.on ? ` on ${DATE.format(new Date(p.sold.on))}` : ""}.
            </p>
          )}
          {p.proofLink
            ? <a href={p.proofLink} target="_blank" rel="noopener" style={{ display: "inline-flex", gap: 6, alignItems: "center" }}><Icon name="file" size={16} />Open the proof of sale</a>
            : <span className="small muted">The proof file cannot be opened from here.</span>}
          <button className="btn btn-green" type="button" disabled={p.pending}
            onClick={() => p.run(() => verifyDivestmentAction(p.id), (d) => d === "resolved"
              ? "Divestment verified. The conflict is resolved and access is restored."
              : "Part sale verified. Shares are still held, so the conflict stays open.")}>
            <Icon name="check-circle" size={16} />Verify divestment
          </button>
        </Option>
      </div>

      {p.can.clarify && open && (
        <div style={{ marginTop: 20, paddingTop: 18, borderTop: "1px solid #EEF1F5", display: "flex", flexDirection: "column", gap: 10 }}>
          <div className="field">
            <label htmlFor="rec">Add a recommendation</label>
            <textarea id="rec" className="textarea" value={rec} onChange={(e) => setRec(e.target.value)}
              placeholder="What do you recommend, and why? The Engagement Partner sees this in the history." />
          </div>
          <button className={managerOnly ? "btn btn-primary" : "btn btn-secondary"} type="button" disabled={p.pending || rec.trim().length < 10}
            onClick={() => p.run(() => recommendAction(p.id, rec), () => "Recommendation added to the history.")}>
            <Icon name="message" size={16} />Add recommendation
          </button>
        </div>
      )}
      <div style={{ marginTop: 12 }}><Err e={p.error} /></div>

      {dq && (
        <Dialog title={`Disqualify ${p.subjectName} from ${p.clientName}?`} onClose={() => setDq(false)} footer={<>
          <button className="btn btn-secondary" type="button" onClick={() => setDq(false)}>Cancel</button>
          <button className="btn btn-danger-solid" type="button" disabled={p.pending || reason.trim().length < 20}
            onClick={() => p.run(() => disqualifyAction(p.id, reason), (n) => `${p.subjectName} is disqualified${(n as number) > 0 ? ` and removed from ${n} engagement team${n === 1 ? "" : "s"}` : ""}.`)}>
            <Icon name="ban" size={16} />Disqualify
          </button>
        </>}>
          <p className="small muted" style={{ marginTop: -12 }}>Only the Risk Partner can reverse this, with an override.</p>
          <ul style={{ margin: 0, paddingLeft: 18, display: "flex", flexDirection: "column", gap: 6 }}>
            <li>{p.subjectFirst} is removed from the {p.engagements.length ? p.engagements.join(", ") : `${p.clientName}`} team{p.engagements.length === 1 ? "" : "s"}.</li>
            <li>They cannot be added to any {p.clientName} engagement while the disqualification stands.</li>
            <li>The decision, your name and the reason go to the Conflict Register and the audit log.</li>
          </ul>
          <div className="field">
            <label htmlFor="dqr">Reason <span className="req">*</span></label>
            <textarea id="dqr" className="textarea" value={reason} onChange={(e) => setReason(e.target.value)} placeholder="Why are safeguards not enough?" />
          </div>
          <Err e={p.error} />
        </Dialog>
      )}
    </section>
  );
}

function SubjectPanel(p: DecisionProps & { decider: string | null; deciderRole: string; pending: boolean; error: string | null;
  run: (fn: () => Promise<Res>, msg: (d: unknown) => string) => void }) {
  const [reply, setReply] = useState("");
  const routed = p.routedTo !== "engagement_partner";
  return (
    <section className="card" aria-labelledby="dp-h">
      <h2 id="dp-h" style={{ marginBottom: 16 }}>Decision</h2>
      <div style={{ padding: 18, borderRadius: 8, background: "#EAF0F7", border: "1px solid #C9D6E6", display: "flex", flexDirection: "column", gap: 10 }}>
        <span style={{ width: 40, height: 40, borderRadius: 8, background: "#1F3A5F", color: "#fff", display: "flex", alignItems: "center", justifyContent: "center" }}>
          <Icon name="shield" size={20} />
        </span>
        <div className="bt" style={{ fontWeight: 600, fontSize: 15, color: "#1F3A5F" }}>
          {routed ? `This conflict concerns a partner. It has been routed to the ${p.deciderRole}.` : `This conflict concerns you. Your ${p.deciderRole} decides it.`}
        </div>
        <p className="small" style={{ color: "#334155" }}>You cannot decide, or recommend a decision on, a conflict about yourself.</p>
      </div>
      <div style={{ display: "flex", flexDirection: "column", gap: 12, marginTop: 18 }}>
        <div className="small muted">Decided by</div>
        <div className="cell">
          <span className="avatar soft">{initials(p.decider ?? "?")}</span>
          <div className="cell-col">
            <span style={{ fontWeight: 500 }}>{p.decider ?? p.deciderRole}</span>
            <span className="small muted">{p.deciderRole}</span>
          </div>
        </div>
        {p.routedTo === "risk_partner" && p.managingPartner && (
          <>
            <div className="small muted">If the Risk Partner is conflicted</div>
            <div style={{ fontWeight: 500 }}>{p.managingPartner} (Managing Partner)</div>
          </>
        )}
        <div className="small muted">Current status</div>
        <div><Chip chip={CONFLICT_CHIP[p.status]} /></div>
      </div>

      {p.status === "clarification_requested" && (
        <div style={{ marginTop: 20, paddingTop: 18, borderTop: "1px solid #EEF1F5", display: "flex", flexDirection: "column", gap: 10 }}>
          <div className="field">
            <label htmlFor="rep">Your reply <span className="req">*</span></label>
            <textarea id="rep" className="textarea" value={reply} onChange={(e) => setReply(e.target.value)} placeholder="Answer the reviewer's question." />
            <span className="small muted">To change your answers as well, update the declaration from My declarations instead.</span>
          </div>
          <button className="btn btn-primary" type="button" disabled={p.pending || reply.trim().length < 5}
            onClick={() => p.run(() => replyAction(p.id, reply), () => "Reply sent. The reviewer has been told.")}>
            <Icon name="send" size={16} />Send reply
          </button>
          <Err e={p.error} />
        </div>
      )}
      {p.isHolding && isOpen(p.status) && (
        <Link className="btn btn-secondary" href="/my/holdings" style={{ marginTop: 16 }}><Icon name="holdings" size={16} />Go to My holdings</Link>
      )}
      <div style={{ display: "flex", flexDirection: "column", gap: 8, marginTop: 20 }}>
        <button className="btn btn-secondary" type="button" disabled>Request clarification</button>
        <button className="btn btn-secondary" type="button" disabled>Approve with safeguards</button>
        <button className="btn btn-secondary" type="button" disabled>Disqualify</button>
      </div>
    </section>
  );
}
