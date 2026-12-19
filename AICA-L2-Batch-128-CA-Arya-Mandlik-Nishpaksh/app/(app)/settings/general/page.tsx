import type { Metadata } from "next";
import { Icon } from "@/components/icons";
import { JobsTable, SettingsForm, type JobRow, type SettingsValues } from "@/components/settings/SettingsForm";
import { guardPage } from "@/lib/guard";
import { createClient } from "@/lib/supabase/server";
import { financialYearLabel } from "@/lib/rules/financial-year";
import { loadNseList } from "./actions";

export const metadata: Metadata = { title: "Settings" };

const DATE = new Intl.DateTimeFormat("en-IN", { day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit", timeZone: "Asia/Kolkata" });
const SECTIONS = ["Firm details", "Financial year & due dates", "Reminder schedule", "Risk Partner label", "Retention", "Disclaimer text", "ISIN master", "Scheduled jobs"];

const JOBS: { job: string; label: string; schedule: string; cron?: string; confirm?: string }[] = [
  { job: "reminders", label: "Reminders and escalations", schedule: "Daily 09:00", cron: "nishpaksh-reminders" },
  { job: "entra_sync", label: "New-joiner and leaver sync (Microsoft 365)", schedule: "Every 15 min", cron: "nishpaksh-entra-sync" },
  { job: "quarterly_prompt", label: "Quarterly “anything changed?” prompt", schedule: "First week of Jul, Oct, Jan", cron: "nishpaksh-reminders",
    confirm: "Emails everyone in the firm now (once per quarter)." },
  { job: "holdings_match", label: "Holdings match against clients", schedule: "On change and nightly 02:00", cron: "nishpaksh-holdings-match" },
  { job: "audit_check", label: "Audit log integrity check", schedule: "Nightly 03:00", cron: "nishpaksh-audit-check" },
  { job: "email_outbox", label: "Email sending (Microsoft 365)", schedule: "Within a minute", cron: "nishpaksh-email-outbox" },
];

function summary(job: string, r: Record<string, unknown> | null): string | null {
  if (!r) return null;
  if (typeof r.error === "string") return r.error;
  switch (job) {
    case "reminders": return `${r.reminders ?? 0} reminders · ${Number(r.escalated_to_engagement_partner ?? 0) + Number(r.escalated_to_risk_partner ?? 0)} escalations`;
    case "entra_sync": return `${r.found ?? 0} accounts · ${(r.new_joiners as unknown[] | undefined)?.length ?? 0} joined · ${(r.leavers as unknown[] | undefined)?.length ?? 0} left`;
    case "quarterly_prompt": return r.sent ? `Sent for ${r.quarter}` : String(r.reason ?? "");
    case "holdings_match": return `${r.people_checked ?? 0} people · ${r.new_conflicts ?? 0} new conflicts`;
    case "audit_check": return r.ok ? `${r.entries} entries · locked` : "Locks missing";
    case "email_outbox": return `${r.sent ?? 0} sent · ${r.skipped ?? 0} demo · ${r.failed ?? 0} failed`;
  }
  return null;
}

export default async function SettingsPage({ searchParams }: { searchParams: Promise<{ isin?: string; added?: string; total?: string }> }) {
  await guardPage("/settings/general");
  const q = await searchParams;
  const supabase = await createClient();
  const [{ count: nse }, { count: demo }, { data: last }, { data: rows }, { data: jobs }] = await Promise.all([
    supabase.from("isin_master").select("isin", { count: "exact", head: true }).eq("source", "nse"),
    supabase.from("isin_master").select("isin", { count: "exact", head: true }).eq("source", "demo"),
    supabase.from("isin_master").select("loaded_on").eq("source", "nse").order("loaded_on", { ascending: false }).limit(1),
    supabase.from("settings").select("key, value"),
    supabase.rpc("jobs_overview"),
  ]);
  const lastLoaded = last?.[0]?.loaded_on ? DATE.format(new Date(last[0].loaded_on)) : null;
  const s = Object.fromEntries((rows ?? []).map((r) => [r.key, r.value])) as Record<string, any>; // eslint-disable-line @typescript-eslint/no-explicit-any
  const initial: SettingsValues = {
    firm: { name: s.firm?.name ?? "", city: s.firm?.city ?? "", mailbox: s.firm?.mailbox ?? "", frn: s.firm?.frn ?? "" },
    fy: financialYearLabel(new Date()),
    annualDue: s.financial_year?.annual_due ?? "04-30",
    dueDays: { new_joiner: Number(s.due_days?.new_joiner ?? 7), engagement: Number(s.due_days?.engagement ?? 3) },
    reminders: s.reminders ?? {},
    riskLabel: typeof s.risk_partner_label === "string" ? s.risk_partner_label : "Risk Partner",
    retention: Number(s.retention_years ?? 7),
    disclaimer: typeof s.disclaimer === "string" ? s.disclaimer : "",
  };
  const ov = (jobs ?? { scheduler: [], last: {} }) as { scheduler: { name: string; active: boolean }[]; last: Record<string, { started_at: string; status: "ok" | "failed" | "running"; result: Record<string, unknown> | null }> };
  const scheduled = new Set(ov.scheduler.filter((x) => x.active).map((x) => x.name));
  const jobRows: JobRow[] = JOBS.map((j) => {
    const l = ov.last[j.job];
    return {
      job: j.job, label: j.label, confirm: j.confirm,
      schedule: j.cron && scheduled.has(j.cron) ? j.schedule : `${j.schedule} (not scheduled)`,
      lastRun: l ? DATE.format(new Date(l.started_at)) : null, status: l?.status ?? null, summary: l ? summary(j.job, l.result) : null,
    };
  });

  return (
    <div style={{ display: "grid", gridTemplateColumns: "240px minmax(0, 1fr)", gap: 24, alignItems: "start" }}>
      <nav className="card" aria-label="Settings sections" style={{ padding: 12, display: "flex", flexDirection: "column", gap: 2, position: "sticky", top: 16 }}>
        {SECTIONS.map((t, i) => (
          <a key={t} href={`#set${i}`} className="cell" style={{ padding: "9px 12px", borderRadius: 6, textDecoration: "none", color: "#0F1B2D" }}>{t}</a>
        ))}
      </nav>
      <SettingsForm initial={initial}>
        {q.isin === "ok" && (
          <div className="banner green" role="status">
            <span className="bi"><Icon name="check" size={18} /></span>
            <div><div className="bt">NSE list loaded</div><p>{q.added} new companies added. The ISIN master now holds {q.total} NSE companies.</p></div>
          </div>
        )}
        {(q.isin === "failed" || q.isin === "forbidden") && (
          <div className="banner red" role="alert">
            <div><div className="bt">The NSE list was not loaded</div>
              <p>{q.isin === "forbidden" ? "Only an Admin can load the ISIN master." : "The database refused the load. Try again, and check the audit log if it keeps failing."}</p></div>
          </div>
        )}
        <section id="set6" className="card" aria-labelledby="sh6">
          <h2 id="sh6">ISIN master</h2>
          <p className="small muted" style={{ margin: "2px 0 18px" }}>Company list used to pick holdings and match them against clients. Source: NSE &ldquo;Securities available for equity segment&rdquo; (EQUITY_L.csv), bundled with the app.</p>
          <div style={{ display: "flex", gap: 24, alignItems: "center", flexWrap: "wrap" }}>
            <div className="dl" style={{ gridTemplateColumns: "repeat(4, auto)", gap: "4px 32px" }}>
              <div><div className="k">Source</div><div className="v">NSE equity list (CSV)</div></div>
              <div><div className="k">Last loaded</div><div className="v">{lastLoaded ?? "Not loaded yet"}</div></div>
              <div><div className="k">NSE companies</div><div className="v">{(nse ?? 0).toLocaleString("en-IN")}</div></div>
              <div><div className="k">Illustrative (fictional clients)</div><div className="v">{demo ?? 0}</div></div>
            </div>
            <div className="grow" />
            <form action={loadNseList} className="signout-form">
              <button className="btn btn-secondary" type="submit"><Icon name="upload" size={16} />Load NSE list</button>
            </form>
          </div>
        </section>
        <section id="set7" className="card" aria-labelledby="sh7">
          <h2 id="sh7">Scheduled jobs</h2>
          <p className="small muted" style={{ margin: "2px 0 18px" }}>
            Background jobs and their last runs. Supabase runs them on schedule; &ldquo;Run now&rdquo; runs one at once.
            {scheduled.size === 0 && " The schedule is not set up on this database, so jobs run only with Run now."}
          </p>
          <JobsTable rows={jobRows} />
        </section>
      </SettingsForm>
    </div>
  );
}
