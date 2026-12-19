"use client";

import { useState, useTransition } from "react";
import { useRouter } from "next/navigation";
import { Icon } from "@/components/icons";
import { saveSettingsAction, runJobAction } from "@/app/(app)/settings/general/actions";
import { withDefaults, type ReminderSettings } from "@/lib/rules/reminders";

export interface SettingsValues {
  firm: { name: string; city: string; mailbox: string; frn: string };
  fy: string;
  annualDue: string; // MM-DD
  dueDays: { new_joiner: number; engagement: number };
  reminders: ReminderSettings;
  riskLabel: string;
  retention: number;
  disclaimer: string;
}

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

export function Switch({ on, onChange, labelledBy, disabled }: { on: boolean; onChange: (v: boolean) => void; labelledBy: string; disabled?: boolean }) {
  return (
    <button type="button" role="switch" aria-checked={on} aria-labelledby={labelledBy} disabled={disabled} onClick={() => onChange(!on)}
      style={{ position: "relative", width: 44, height: 24, borderRadius: 12, border: "1px solid", background: on ? "#1E7B4A" : "#CBD5E1", borderColor: on ? "#1E7B4A" : "#CBD5E1", cursor: disabled ? "default" : "pointer", padding: 0, flex: "none" }}>
      <span style={{ position: "absolute", top: 2, left: on ? 22 : 2, width: 18, height: 18, borderRadius: "50%", background: "#fff" }} />
    </button>
  );
}

/** Settings sections 1–6 of S28, saved together with "Save changes". */
export function SettingsForm({ initial, children }: { initial: SettingsValues; children: React.ReactNode }) {
  const router = useRouter();
  const [v, setV] = useState(initial);
  const r = withDefaults(v.reminders);
  const [pending, start] = useTransition();
  const [error, setError] = useState<string | null>(null);
  const [m, d] = v.annualDue.split("-");
  const setRem = (patch: Partial<ReminderSettings>) => setV({ ...v, reminders: { ...r, ...patch } });
  const toggleBefore = (n: number, on: boolean) =>
    setRem({ days_before_due: on ? [...new Set([...r.days_before_due, n])].sort((a, b) => b - a) : r.days_before_due.filter((x) => x !== n) });

  const save = () => start(async () => {
    setError(null);
    const res = await saveSettingsAction({
      firm: v.firm, annual_due: v.annualDue, due_days: v.dueDays, reminders: r,
      risk_partner_label: v.riskLabel, retention_years: v.retention, disclaimer: v.disclaimer,
    });
    if (res.ok) router.replace(`/settings/general?msg=${encodeURIComponent(res.data)}`, { scroll: false }); else setError(res.error);
  });

  const steps: { id: string; label: string; what: string; on: boolean; set: (on: boolean) => void }[] = [
    { id: "rm0", label: "At issue", what: "Request email to everyone", on: r.at_issue, set: (on) => setRem({ at_issue: on }) },
    { id: "rm1", label: "7 days before", what: "Reminder", on: r.days_before_due.includes(7), set: (on) => toggleBefore(7, on) },
    { id: "rm2", label: "2 days before", what: "Reminder", on: r.days_before_due.includes(2), set: (on) => toggleBefore(2, on) },
    { id: "rm3", label: "On due date", what: "Reminder", on: r.on_due_date, set: (on) => setRem({ on_due_date: on }) },
    { id: "rm4", label: "Every 3 days after", what: "Reminder until submitted", on: r.every_days_after_due > 0, set: (on) => setRem({ every_days_after_due: on ? 3 : 0 }) },
    { id: "rm5", label: "+3 days", what: "Escalate to Engagement Partner", on: r.escalate_engagement_partner_after_days !== null, set: (on) => setRem({ escalate_engagement_partner_after_days: on ? 3 : null }) },
    { id: "rm6", label: "+10 days", what: `Escalate to ${v.riskLabel || "Risk Partner"}`, on: r.escalate_risk_partner_after_days !== null, set: (on) => setRem({ escalate_risk_partner_after_days: on ? 10 : null }) },
  ];

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 24 }}>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 16 }}>
        <p className="small muted">Firm-wide settings. Changes apply from the next run and are recorded in the audit log.</p>
        <div style={{ display: "flex", gap: 12, alignItems: "center" }}>
          {error && <span className="form-error">{error}</span>}
          <button className="btn btn-primary" type="button" disabled={pending} onClick={save}><Icon name="check" size={16} />{pending ? "Saving…" : "Save changes"}</button>
        </div>
      </div>

      <section id="set0" className="card" aria-labelledby="sh0">
        <h2 id="sh0">Firm details</h2>
        <p className="small muted" style={{ margin: "2px 0 18px" }}>Shown on certificates, emails and exports.</p>
        <div style={{ display: "grid", gridTemplateColumns: "repeat(2, minmax(0, 1fr))", gap: 16 }}>
          <div className="field"><label htmlFor="fn">Firm name</label><input id="fn" className="input" value={v.firm.name} onChange={(e) => setV({ ...v, firm: { ...v.firm, name: e.target.value } })} /></div>
          <div className="field"><label htmlFor="fc">City</label><input id="fc" className="input" value={v.firm.city} onChange={(e) => setV({ ...v, firm: { ...v.firm, city: e.target.value } })} /></div>
          <div className="field">
            <label htmlFor="fe">Compliance mailbox</label>
            <input id="fe" className="input" type="email" value={v.firm.mailbox} placeholder="compliance@yourfirm.com" onChange={(e) => setV({ ...v, firm: { ...v.firm, mailbox: e.target.value } })} />
            <span className="small muted">The licensed Microsoft 365 mailbox every email is sent from.</span>
          </div>
          <div className="field"><label htmlFor="frn">Firm registration number</label><input id="frn" className="input" value={v.firm.frn} placeholder="[FRN]" onChange={(e) => setV({ ...v, firm: { ...v.firm, frn: e.target.value } })} /></div>
        </div>
      </section>

      <section id="set1" className="card" aria-labelledby="sh1">
        <h2 id="sh1">Financial year &amp; due dates</h2>
        <p className="small muted" style={{ margin: "2px 0 18px" }}>The financial year runs April to March.</p>
        <div style={{ display: "grid", gridTemplateColumns: "repeat(2, minmax(0, 1fr))", gap: 16 }}>
          <div className="field"><label htmlFor="sfy">Current financial year</label><input id="sfy" className="input ro" readOnly value={v.fy} /></div>
          <div className="field">
            <label htmlFor="sad">Annual declaration due</label>
            <div style={{ display: "flex", gap: 8 }}>
              <select id="sad" className="select" value={Number(d)} onChange={(e) => setV({ ...v, annualDue: `${m}-${String(e.target.value).padStart(2, "0")}` })} aria-label="Day">
                {Array.from({ length: 31 }, (_, i) => <option key={i} value={i + 1}>{i + 1}</option>)}
              </select>
              <select className="select" value={Number(m)} onChange={(e) => setV({ ...v, annualDue: `${String(e.target.value).padStart(2, "0")}-${d}` })} aria-label="Month">
                {MONTHS.map((mm, i) => <option key={mm} value={i + 1}>{mm}</option>)}
              </select>
            </div>
          </div>
          <div className="field">
            <label htmlFor="snj">New joiner declaration due (days after joining)</label>
            <input id="snj" className="input" type="number" min={1} max={60} value={v.dueDays.new_joiner} onChange={(e) => setV({ ...v, dueDays: { ...v.dueDays, new_joiner: Number(e.target.value) } })} />
          </div>
          <div className="field">
            <label htmlFor="sed">Engagement declaration due (days after being added)</label>
            <input id="sed" className="input" type="number" min={1} max={60} value={v.dueDays.engagement} onChange={(e) => setV({ ...v, dueDays: { ...v.dueDays, engagement: Number(e.target.value) } })} />
          </div>
        </div>
      </section>

      <section id="set2" className="card" aria-labelledby="sh2">
        <h2 id="sh2">Reminder schedule</h2>
        <p className="small muted" style={{ margin: "2px 0 18px" }}>Applies to every declaration request. Nobody gets more than one reminder a day.</p>
        <div style={{ borderTop: "1px solid #EEF1F5" }}>
          {steps.map((s) => (
            <div key={s.id} className="list-row" style={{ padding: "10px 0" }}>
              <span className="grow" style={{ fontWeight: 500 }} id={s.id}>{s.label}</span>
              <span className="small muted">{s.what}</span>
              <Switch on={s.on} onChange={s.set} labelledBy={s.id} />
            </div>
          ))}
        </div>
      </section>

      <section id="set3" className="card" aria-labelledby="sh3">
        <h2 id="sh3">Risk Partner label</h2>
        <p className="small muted" style={{ margin: "2px 0 18px" }}>What the Risk Partner flag is called everywhere in the app.</p>
        <div style={{ maxWidth: 360 }}><div className="field"><label htmlFor="rpl">Label</label><input id="rpl" className="input" value={v.riskLabel} maxLength={40} onChange={(e) => setV({ ...v, riskLabel: e.target.value })} /></div></div>
      </section>

      <section id="set4" className="card" aria-labelledby="sh4">
        <h2 id="sh4">Retention</h2>
        <p className="small muted" style={{ margin: "2px 0 18px" }}>How long declarations, holdings and evidence are kept.</p>
        <div style={{ maxWidth: 360 }}><div className="field"><label htmlFor="ret">Retention period</label>
          <select id="ret" className="select" value={v.retention} onChange={(e) => setV({ ...v, retention: Number(e.target.value) })}>
            <option value={7}>7 years from the end of the FY</option><option value={8}>8 years</option><option value={10}>10 years</option>
          </select></div></div>
      </section>

      <section id="set5" className="card" aria-labelledby="sh5">
        <h2 id="sh5">Disclaimer text</h2>
        <p className="small muted" style={{ margin: "2px 0 18px" }}>Shown on the sign-in screen and in the footer of every screen.</p>
        <div className="field"><label htmlFor="dis">Disclaimer</label><textarea id="dis" className="textarea" value={v.disclaimer} onChange={(e) => setV({ ...v, disclaimer: e.target.value })} /></div>
      </section>

      {children}
    </div>
  );
}

export interface JobRow { job: string; label: string; schedule: string; lastRun: string | null; status: "ok" | "failed" | "running" | null; summary: string | null; confirm?: string }

/** Scheduled jobs with their last run and "Run now" (S28). */
export function JobsTable({ rows }: { rows: JobRow[] }) {
  const router = useRouter();
  const [pending, start] = useTransition();
  const [busy, setBusy] = useState<string | null>(null);
  const [confirming, setConfirming] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const run = (job: string) => {
    setBusy(job);
    start(async () => {
      setError(null);
      const r = await runJobAction(job);
      setBusy(null);
      setConfirming(null);
      if (r.ok) router.replace(`/settings/general?msg=${encodeURIComponent(r.data)}#set7`, { scroll: false }); else { setError(r.error); router.refresh(); }
    });
  };
  return (
    <>
      <div style={{ border: "1px solid #E2E8F0", borderRadius: 8, overflow: "hidden" }}>
        <table className="t t-jobs">
          <thead><tr>
            <th scope="col" style={{ width: "30%" }}>Job</th><th scope="col" style={{ width: "22%" }}>Schedule</th>
            <th scope="col" style={{ width: "16%" }}>Last run</th><th scope="col" style={{ width: "14%" }}>Result</th><th scope="col" style={{ width: "18%" }}></th>
          </tr></thead>
          <tbody>
            {rows.map((j) => (
              <tr key={j.job}>
                <td>{j.label}{j.summary && <div className="small muted">{j.summary}</div>}</td>
                <td>{j.schedule}</td>
                <td>{j.lastRun ?? <span className="muted">Not run yet</span>}</td>
                <td>{j.status === "ok" ? <span className="chip s-cleared"><Icon name="check-circle" size={14} />OK</span>
                  : j.status === "failed" ? <span className="chip s-conflict"><Icon name="alert" size={14} />Failed</span>
                  : j.status === "running" ? <span className="chip s-pending"><Icon name="clock" size={14} />Running</span>
                  : <span className="muted">—</span>}</td>
                <td>
                  <div className="row-actions">
                    {confirming === j.job ? (
                      <>
                        <button className="btn btn-secondary btn-sm" type="button" onClick={() => setConfirming(null)}>Cancel</button>
                        <button className="btn btn-primary btn-sm" type="button" disabled={pending} onClick={() => run(j.job)}>{busy === j.job ? "Sending…" : "Send"}</button>
                      </>
                    ) : (
                      <button className="btn btn-secondary btn-sm" type="button" disabled={pending} title={j.confirm}
                        onClick={() => (j.confirm ? setConfirming(j.job) : run(j.job))}>
                        <Icon name="refresh" size={14} />{busy === j.job ? "Running…" : "Run now"}
                      </button>
                    )}
                  </div>
                  {confirming === j.job && j.confirm && <div className="small muted" style={{ textAlign: "right", marginTop: 4 }}>{j.confirm}</div>}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {error && <span className="form-error">{error}</span>}
    </>
  );
}
