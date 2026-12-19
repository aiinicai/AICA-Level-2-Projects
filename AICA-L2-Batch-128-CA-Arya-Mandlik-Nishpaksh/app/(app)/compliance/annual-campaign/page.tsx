import type { Metadata } from "next";
import Link from "next/link";
import { Icon } from "@/components/icons";
import { CampaignActions, RemindButton } from "@/components/campaign/CampaignActions";
import { guardPage } from "@/lib/guard";
import { createClient } from "@/lib/supabase/server";
import { daysUntil } from "@/lib/rules/declarations";
import { initials } from "@/lib/rules/roles";
import { reminderSchedule, type ReminderSettings } from "@/lib/rules/reminders";
import { getSettings } from "@/lib/session";

export const metadata: Metadata = { title: "Annual Campaign" };

interface Overview {
  fy: string; people: number; requested: number; submitted: number; launched_on: string | null; due_on: string | null;
  version: number | null; last_reminder_run: string | null;
  not_cleared: { request_id: string; user_id: string; name: string; designation: string | null; kind: string; due_on: string;
    last_reminded_on: string | null; escalation_level: number }[];
  not_requested: { user_id: string; name: string; designation: string | null }[];
}

const DAY = new Intl.DateTimeFormat("en-GB", { day: "numeric", month: "short", year: "numeric", timeZone: "Asia/Kolkata" });
const TIME = new Intl.DateTimeFormat("en-GB", { hour: "2-digit", minute: "2-digit", hour12: false, timeZone: "Asia/Kolkata" });
const isToday = (d: Date) => DAY.format(d) === DAY.format(new Date());

export default async function AnnualCampaignPage({ searchParams }: { searchParams: Promise<{ all?: string }> }) {
  await guardPage("/compliance/annual-campaign");
  const { all } = await searchParams;
  const supabase = await createClient();
  const [{ data, error }, { data: rem }, settings] = await Promise.all([
    supabase.rpc("campaign_overview"),
    supabase.from("settings").select("value").eq("key", "reminders").maybeSingle(),
    getSettings(),
  ]);
  if (error || !data) return <div className="banner red" role="alert"><div>{error?.message ?? "The campaign could not be loaded."}</div></div>;
  const o = data as Overview;
  const pct = o.people ? Math.round((o.submitted / o.people) * 100) : 0;
  const launched = !!o.launched_on;
  const overdue = o.not_cleared.filter((r) => daysUntil(r.due_on) < 0);
  const state = !launched ? { cls: "s-neutral", label: "Not launched", icon: null }
    : o.not_cleared.length === 0 && o.not_requested.length === 0 ? { cls: "s-cleared", label: "Complete", icon: "check-circle" as const }
    : overdue.length ? { cls: "s-pending", label: "Running — past due date", icon: "clock" as const }
    : { cls: "s-pending", label: "Running", icon: "clock" as const };
  const sched = reminderSchedule((rem?.value ?? {}) as ReminderSettings, o.launched_on, o.due_on, settings.riskPartnerLabel);
  const escalated = o.not_cleared.filter((r) => r.escalation_level > 0 || daysUntil(r.due_on) < 0).slice(0, 3);
  const list = all ? o.not_cleared : o.not_cleared.slice(0, 10);
  const lastRun = o.last_reminder_run ? new Date(o.last_reminder_run) : null;
  const todayIso = new Date().toISOString().slice(0, 10);
  const defaultDue = o.due_on && o.due_on >= todayIso ? o.due_on : new Date(Date.now() + 30 * 86_400_000).toISOString().slice(0, 10);

  return (
    <>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 16, flexWrap: "wrap" }}>
        <div>
          <h2>Annual Campaign</h2>
          <p className="small muted">The yearly independence declaration for everyone in the firm, with reminders and escalations run on schedule.</p>
        </div>
        <CampaignActions fy={o.fy} toAsk={o.not_requested.length} version={o.version} defaultDue={defaultDue} />
      </div>

      <div style={{ display: "grid", gridTemplateColumns: "minmax(0, 3fr) minmax(0, 2fr)", gap: 24, alignItems: "start" }}>
        <section className="card" aria-labelledby="cp-h">
          <div className="card-h">
            <div>
              <h2 id="cp-h">{o.fy} annual declaration</h2>
              <p className="small muted" style={{ marginTop: 2 }}>Questionnaire v{o.version ?? 1} · all {o.people} people</p>
            </div>
            <span className={`chip ${state.cls}`}>{state.icon && <Icon name={state.icon} size={14} />}{state.label}</span>
          </div>
          <div className="dl" style={{ gridTemplateColumns: "repeat(4, minmax(0, 1fr))", margin: "20px 0" }}>
            <div><div className="k">Launched</div><div className="v">{o.launched_on ? DAY.format(new Date(o.launched_on)) : "Not yet"}</div></div>
            <div><div className="k">Due</div><div className="v">{o.due_on ? DAY.format(new Date(o.due_on)) : "—"}</div></div>
            <div><div className="k">Submitted</div><div className="v">{o.submitted} of {o.people}</div></div>
            <div><div className="k">Last reminder run</div><div className="v">{lastRun ? (isToday(lastRun) ? `Today ${TIME.format(lastRun)}` : DAY.format(lastRun)) : "Not run yet"}</div></div>
          </div>
          <div style={{ display: "flex", justifyContent: "space-between", marginBottom: 8 }}>
            <span className="lbl">Progress</span><span className="small"><b>{pct}%</b> · {o.submitted} of {o.people}</span>
          </div>
          <div className="bar green" style={{ height: 10 }}><span style={{ width: `${pct}%` }} /></div>
          <div style={{ display: "grid", gridTemplateColumns: "repeat(2, minmax(0, 1fr))", gap: 16, marginTop: 24 }}>
            <div style={{ padding: 16, borderRadius: 8, border: "1px solid #E2E8F0" }}>
              <div className="small muted">Reminders sent</div>
              <div style={{ fontWeight: 600, marginTop: 2 }}>Every run is listed in the Email Log</div>
              <Link className="btn btn-secondary btn-sm" href="/settings/email-log">Open Email Log</Link>
            </div>
            <div style={{ padding: 16, borderRadius: 8, border: "1px solid #F6C7A6", background: "#FFF8F3" }}>
              <div className="small muted">Escalations</div>
              {escalated.length === 0 && <div style={{ marginTop: 6, fontWeight: 600 }}>None — nobody is overdue</div>}
              {escalated.map((r) => {
                const late = -daysUntil(r.due_on);
                return (
                  <div key={r.request_id} style={{ marginTop: 6 }}>
                    <div className="cell">
                      <span className="avatar soft">{initials(r.name)}</span>
                      <div className="cell-col">
                        <span style={{ fontWeight: 500 }}>{r.name}</span>
                        <span className="small muted">Overdue {late} day{late === 1 ? "" : "s"} · {r.escalation_level >= 2 ? `with the ${settings.riskPartnerLabel}` : r.escalation_level === 1 ? "with the Engagement Partner" : "reminded"}</span>
                      </div>
                    </div>
                  </div>
                );
              })}
            </div>
          </div>
        </section>

        <section className="card" aria-labelledby="rs-h">
          <div className="card-h" style={{ marginBottom: 8 }}>
            <h2 id="rs-h">Reminder schedule</h2>
            <Link className="btn btn-secondary btn-sm" href="/settings/general#set2">Edit in Settings</Link>
          </div>
          <ol style={{ listStyle: "none", margin: 0, padding: 0 }}>
            {sched.map((s, i) => (
              <li key={s.label} style={{ display: "flex", gap: 14, alignItems: "flex-start", padding: "10px 0", borderTop: i ? "1px solid #EEF1F5" : 0, opacity: s.on ? 1 : 0.5 }}>
                <span style={{ width: 28, height: 28, borderRadius: "50%", background: s.escalation ? "#FDEBDD" : "#EAF0F7", color: s.escalation ? "#A13A00" : "#1F3A5F", display: "flex", alignItems: "center", justifyContent: "center", flex: "none" }}>
                  <Icon name={s.escalation ? "alert" : s.label === "At issue" ? "send" : "clock"} size={14} />
                </span>
                <div className="grow">
                  <div style={{ fontWeight: 600 }}>{s.label}</div>
                  <div className="small muted">{s.on ? s.what : "Switched off"}</div>
                </div>
                <span className="small" style={{ fontWeight: 600, color: "#334155" }}>{s.on ? s.when : "—"}</span>
              </li>
            ))}
          </ol>
        </section>
      </div>

      <section className="card flush" aria-labelledby="np-h">
        <div className="card-h">
          <h2 id="np-h">Not yet cleared</h2>
          <span className="small muted">{o.not_cleared.length} {o.not_cleared.length === 1 ? "person" : "people"}{o.not_requested.length > 0 && ` · ${o.not_requested.length} not asked yet`}</span>
        </div>
        <table className="t t-camp">
          <thead>
            <tr>
              <th scope="col" style={{ width: "40%" }}>Person</th>
              <th scope="col" style={{ width: "22%" }}>Status</th>
              <th scope="col" style={{ width: "22%" }}>Last reminder</th>
              <th scope="col" style={{ width: "16%" }}></th>
            </tr>
          </thead>
          <tbody>
            {list.map((r) => {
              const n = daysUntil(r.due_on);
              return (
                <tr key={r.request_id}>
                  <td>
                    <div className="cell">
                      <span className="avatar soft">{initials(r.name)}</span>
                      <div className="cell-col">
                        <span style={{ fontWeight: 500 }}>{r.name}</span>
                        <span className="small muted">{[r.designation, r.kind === "new_joiner" ? "new joiner" : null].filter(Boolean).join(" · ")}</span>
                      </div>
                    </div>
                  </td>
                  <td>{n < 0
                    ? <span className="chip s-overdue"><Icon name="clock" size={14} />{-n} day{n === -1 ? "" : "s"}</span>
                    : <span className="chip s-pending"><Icon name="clock" size={14} />{n === 0 ? "Due today" : `Due in ${n} day${n === 1 ? "" : "s"}`}</span>}</td>
                  <td>{r.last_reminded_on ? DAY.format(new Date(r.last_reminded_on)) : <span className="muted">{r.kind === "new_joiner" ? "New joiner declaration" : "Request email only"}</span>}</td>
                  <td><div className="row-actions"><RemindButton requestId={r.request_id} name={r.name} remindedToday={r.last_reminded_on === todayIso} /></div></td>
                </tr>
              );
            })}
            {o.not_requested.slice(0, all ? undefined : 5).map((p) => (
              <tr key={p.user_id}>
                <td><div className="cell"><span className="avatar soft">{initials(p.name)}</span><div className="cell-col"><span style={{ fontWeight: 500 }}>{p.name}</span><span className="small muted">{p.designation}</span></div></div></td>
                <td><span className="chip s-neutral">Not asked yet</span></td>
                <td><span className="muted">Launch the campaign to ask</span></td>
                <td />
              </tr>
            ))}
            {o.not_cleared.length + o.not_requested.length === 0 && <tr><td colSpan={4} className="empty">Everyone has submitted their {o.fy} declaration.</td></tr>}
          </tbody>
        </table>
        <div className="card-f">
          <span>Showing {list.length + Math.min(o.not_requested.length, all ? Infinity : 5)} of {o.not_cleared.length + o.not_requested.length}</span>
          {!all && o.not_cleared.length + o.not_requested.length > list.length + Math.min(o.not_requested.length, 5) && <Link className="btn btn-secondary btn-sm" href="?all=1">View all</Link>}
        </div>
      </section>
    </>
  );
}
