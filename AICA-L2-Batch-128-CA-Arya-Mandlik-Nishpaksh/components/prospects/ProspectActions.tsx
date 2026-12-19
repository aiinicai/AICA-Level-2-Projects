"use client";

import { useState, useTransition } from "react";
import { useRouter } from "next/navigation";
import { Icon } from "@/components/icons";
import { Dialog } from "@/components/ui/Dialog";
import { convertProspect, recordDecision, remindPending, submitProspectDeclaration } from "@/app/(app)/prospects/actions";

type Res = { ok: true; data: unknown } | { ok: false; error: string };

function useRun(id: string) {
  const router = useRouter();
  const [pending, start] = useTransition();
  const [error, setError] = useState<string | null>(null);
  const run = (fn: () => Promise<Res>, msg: (d: unknown) => string, to?: (d: unknown) => string) => {
    setError(null);
    start(async () => {
      const r = await fn();
      if (!r.ok) { setError(r.error); return; }
      router.replace(`${to ? to(r.data) : `/prospects/${id}`}?msg=${encodeURIComponent(msg(r.data))}`, { scroll: false });
    });
  };
  return { pending, error, run };
}

const Err = ({ e }: { e: string | null }) => (e ? <div className="err" role="alert"><Icon name="alert" size={18} /><div style={{ fontWeight: 600 }}>{e}</div></div> : null);

export function RemindButton({ id, pendingCount }: { id: string; pendingCount: number }) {
  const r = useRun(id);
  return (
    <>
      {r.error && <span className="form-error">{r.error}</span>}
      <button className="btn btn-secondary btn-sm" type="button" disabled={r.pending || pendingCount === 0}
        onClick={() => r.run(() => remindPending(id), (n) => (n as number) ? `Reminder sent to ${n} partner${n === 1 ? "" : "s"}.` : "Everyone pending was already reminded today.")}>
        <Icon name="send" size={16} />Remind pending
      </button>
    </>
  );
}

export function ConvertButton({ id, name, enabled, users, reason }: { id: string; name: string; enabled: boolean; users: number; reason: string }) {
  const r = useRun(id);
  const [open, setOpen] = useState(false);
  return (
    <>
      <button className="btn btn-primary" type="button" disabled={!enabled} title={enabled ? undefined : reason} onClick={() => setOpen(true)}>
        <Icon name="arrow-right" size={16} />Convert to client
      </button>
      {open && (
        <Dialog title={`Convert ${name} to a client?`} onClose={() => setOpen(false)} footer={<>
          <button className="btn btn-secondary" type="button" onClick={() => setOpen(false)}>Cancel</button>
          <button className="btn btn-primary" type="button" disabled={r.pending}
            onClick={() => r.run(() => convertProspect(id), (n) => `${name} is now a client. ${n} users were emailed to review their declarations.`, () => `/clients/${id}`)}>
            <Icon name="email" size={16} />Convert and email {users} users
          </button>
        </>}>
          <p>The prospect becomes an active client. Listing and PIE status start driving conflict checks straight away.</p>
          <div className="banner info" style={{ padding: "12px 14px" }}>
            <Icon name="email" size={18} />
            <span><b>All {users} users will be emailed to review their declarations</b> against the new client. Anyone with a match is flagged for review.</span>
          </div>
          <ul className="small muted" style={{ margin: 0, paddingLeft: 18, display: "flex", flexDirection: "column", gap: 4 }}>
            <li>Section 144 blocks apply to the client&apos;s group from now on.</li>
            <li>The Risk Partner&apos;s safeguards carry over to the first engagement.</li>
            <li>Emails are recorded in the email log; real sending through Microsoft 365 starts in Phase 4.</li>
          </ul>
          <Err e={r.error} />
        </Dialog>
      )}
    </>
  );
}

export function DecisionForm({ id, conflicted, pendingCount }: { id: string; conflicted: string[]; pendingCount: number }) {
  const r = useRun(id);
  const [decision, setDecision] = useState("accept_with_safeguards");
  const [notes, setNotes] = useState("");
  return (
    <form onSubmit={(e) => { e.preventDefault(); r.run(() => recordDecision(id, decision, notes), () => "Decision recorded. The partners concerned were emailed."); }}>
      <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
        {[["accept_with_safeguards", <b key="a">Accept with safeguards</b>], ["decline", <b key="d">Decline the prospect</b>],
          ["request_clarification", <span key="c"><b>Request clarification</b> from {conflicted.join(", ")}</span>]].map(([v, label]) => (
          <label key={v as string} className="check" style={{ alignItems: "center" }}>
            <input type="radio" name="pd" checked={decision === v} onChange={() => setDecision(v as string)} /><span>{label}</span>
          </label>
        ))}
      </div>
      <div className="field" style={{ marginTop: 14 }}>
        <label htmlFor="pdj">{decision === "accept_with_safeguards" ? "Safeguards and justification" : decision === "decline" ? "Reason for declining" : "What needs clarifying"} <span className="req">*</span></label>
        <textarea id="pdj" className="textarea" value={notes} onChange={(e) => setNotes(e.target.value)}
          placeholder="Which safeguards apply, and why they reduce the threat to an acceptable level." />
      </div>
      {pendingCount > 0 && <div className="small muted" style={{ margin: "10px 0 0", display: "flex", gap: 6, alignItems: "center" }}><Icon name="clock" size={14} />{pendingCount} partner declaration{pendingCount === 1 ? "" : "s"} still pending</div>}
      <div style={{ marginTop: 14, display: "flex", flexDirection: "column", gap: 10 }}>
        <Err e={r.error} />
        <div><button className="btn btn-primary" type="submit" disabled={r.pending || notes.trim().length < 20}><Icon name="check" size={16} />Record decision</button></div>
      </div>
    </form>
  );
}

export interface PQuestion { id: string; code: string; text: string; type: string; help_text: string | null; parent_code: string | null; show_if_answer: string | null; code_of_ethics_ref: string | null }

/** The partner's own prospect declaration (prospect questionnaire, version in force). */
export function DeclareForm({ id, name, questions }: { id: string; name: string; questions: PQuestion[] }) {
  const r = useRun(id);
  const [a, setA] = useState<Record<string, string | boolean>>({});
  const shown = questions.filter((q) => !q.parent_code || a[q.parent_code] === q.show_if_answer);
  const complete = shown.every((q) =>
    q.type === "yes_no_na" ? Boolean(a[q.code]) : q.type === "long_text" ? String(a[q.code] ?? "").trim().length > 0
      : q.type === "undertaking" || q.type === "affirmation" ? a[q.code] === true : true);
  return (
    <form onSubmit={(e) => {
      e.preventDefault();
      const answers = Object.fromEntries(Object.entries(a).filter(([k]) => shown.some((q) => q.code === k)));
      r.run(() => submitProspectDeclaration(id, answers), (d) => (d as { has_conflict: boolean }).has_conflict
        ? "Declaration submitted. Your Yes answer was sent to the Risk Partner for a decision." : "Declaration submitted: no conflict.");
    }} style={{ display: "flex", flexDirection: "column", gap: 18 }}>
      {shown.map((q) => (
        <div key={q.id} className="field" style={q.parent_code ? { paddingLeft: 20, borderLeft: "2px solid #E2E8F0" } : undefined}>
          {q.type === "yes_no_na" && (
            <>
              <span className="lbl" id={`q-${q.code}`}>{q.code} {q.text.replace("this prospect", name)} <span className="req">*</span></span>
              <div className="seg" role="group" aria-labelledby={`q-${q.code}`}>
                {["yes", "no", "na"].map((v) => (
                  <button key={v} type="button" aria-pressed={a[q.code] === v} onClick={() => setA({ ...a, [q.code]: v })}>{v === "na" ? "N/A" : v[0].toUpperCase() + v.slice(1)}</button>
                ))}
              </div>
              {q.code_of_ethics_ref && <p className="ref">{q.code_of_ethics_ref}</p>}
            </>
          )}
          {q.type === "long_text" && (
            <>
              <label htmlFor={`q-${q.code}`}>{q.text} <span className="req">*</span></label>
              <textarea id={`q-${q.code}`} className="textarea" value={String(a[q.code] ?? "")} onChange={(e) => setA({ ...a, [q.code]: e.target.value })} />
              {q.help_text && <span className="small muted">{q.help_text}</span>}
            </>
          )}
          {(q.type === "undertaking" || q.type === "affirmation") && (
            <label className="check">
              <input type="checkbox" checked={a[q.code] === true} onChange={(e) => setA({ ...a, [q.code]: e.target.checked })} />
              <span>{q.text} <span className="req">*</span></span>
            </label>
          )}
        </div>
      ))}
      <Err e={r.error} />
      <div><button className="btn btn-primary" type="submit" disabled={r.pending || !complete}><Icon name="check" size={16} />Submit declaration</button></div>
    </form>
  );
}
