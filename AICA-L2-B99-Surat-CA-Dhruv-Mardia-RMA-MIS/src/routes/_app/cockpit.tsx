import { useMemo } from "react";
import { createFileRoute, Link } from "@tanstack/react-router";
import { useQuery } from "@tanstack/react-query";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Loader2 } from "lucide-react";
import { supabase } from "@/integrations/supabase/client";
import { useAuth } from "@/lib/auth";
import { useTasks, useTeams } from "@/lib/data";
import { addDays, fmtDate, fmtShort, inr, isoDateIST, istToInstant, todayIST, weekdayName } from "@/lib/format";
import { onTimePct, plannedLoad, workingDaysBetween, type CTask } from "@/lib/cockpit";
import { STATUS_CLASS, STATUS_LABEL, type TaskStatus } from "@/lib/tasks";
import { Card, CardTitle, Kpi, PageHeader } from "@/components/app/bits";
import { cn } from "@/lib/utils";

export const Route = createFileRoute("/_app/cockpit")({
  head: () => ({ meta: [{ title: "Cockpit – RMA MIS" }] }),
  component: Cockpit,
});

function Cockpit() {
  const { isPartner, profile } = useAuth();
  const today = todayIST();
  const month = today.slice(0, 7);
  const { data: tasksRaw = [], isLoading } = useTasks();
  const { data: teams = [] } = useTeams();
  const { data: extra } = useQuery({
    queryKey: ["cockpit-extra", today],
    queryFn: async () => {
      const [te, pr, hol] = await Promise.all([
        supabase.from("time_entries").select("task_id, staff_id, minutes, started_at").not("ended_at", "is", null).gte("started_at", istToInstant(addDays(today, -150), "00:00")).limit(10000),
        supabase.from("profiles").select("id, full_name, team_id, cost_rate_per_hour"),
        supabase.from("holidays").select("date"),
      ]);
      return { entries: te.data ?? [], people: pr.data ?? [], holidays: new Set((hol.data ?? []).map((h) => h.date)) };
    },
  });

  const m = useMemo(() => {
    if (!extra) return null;
    const scopeTeam = isPartner ? null : profile?.team_id;
    const tasks: CTask[] = tasksRaw.filter((t) => !scopeTeam || t.team_id === scopeTeam).map((t) => ({ ...t, standard_hours: Number(t.standard_hours), fee: Number(t.fee), completed_at: t.completed_at ? isoDateIST(t.completed_at) : null }));
    const people = extra.people.filter((p) => !scopeTeam || p.team_id === scopeTeam);
    const staff = people.filter((p) => p.id !== profile?.id || !isPartner);
    const rate = new Map(extra.people.map((p) => [p.id, Number(p.cost_rate_per_hour)]));
    const loggedByTask = new Map<string, number>();
    const costByTask = new Map<string, number>();
    let monthMin = 0;
    for (const e of extra.entries) {
      const mins = Number(e.minutes ?? 0);
      if (e.task_id) {
        loggedByTask.set(e.task_id, (loggedByTask.get(e.task_id) ?? 0) + mins);
        costByTask.set(e.task_id, (costByTask.get(e.task_id) ?? 0) + (mins / 60) * (rate.get(e.staff_id) ?? 0));
      }
      if (isoDateIST(e.started_at).startsWith(month) && people.some((p) => p.id === e.staff_id)) monthMin += mins;
    }
    const open = tasks.filter((t) => t.status !== "done");
    const dueWeek = open.filter((t) => t.internal_deadline && t.internal_deadline >= today && t.internal_deadline <= addDays(today, 6)).length;
    const overdue = open.filter((t) => t.internal_deadline && t.internal_deadline < today);
    const elapsed = workingDaysBetween(`${month}-01`, addDays(today, -1), extra.holidays).length || 1;
    const nonPartnerStaff = staff.filter((p) => Number(p.cost_rate_per_hour) < 2000).length || 1;
    const util = Math.round((monthMin / (nonPartnerStaff * elapsed * 480)) * 100);
    const doneMonth = tasks.filter((t) => t.status === "done" && t.completed_at?.startsWith(month));
    const fee = doneMonth.reduce((s, t) => s + t.fee, 0);
    const cost = doneMonth.reduce((s, t) => s + (costByTask.get(t.id) ?? 0), 0);

    const radarDays = Array.from({ length: 15 }, (_, i) => addDays(today, i));
    const radar = radarDays.map((d) => ({ d, items: tasks.filter((t) => t.internal_deadline === d) })).filter((x) => x.items.length);

    const teamName = (id: string | null) => teams.find((t) => t.id === id)?.name ?? "—";
    const byTeam = new Map<string, number>();
    overdue.forEach((t) => byTeam.set(teamName(t.team_id), (byTeam.get(teamName(t.team_id)) ?? 0) + 1));
    const overdueChart = [...byTeam.entries()].map(([team, count]) => ({ team, count })).sort((a, b) => b.count - a.count);

    const next7 = workingDaysBetween(today, addDays(today, 9), extra.holidays).slice(0, 7);
    const load = plannedLoad(tasks, loggedByTask, today, next7, extra.holidays);
    const heatRows = staff.filter((p) => tasks.some((t) => t.assignee_id === p.id)).map((p) => ({ p, cells: next7.map((d) => Math.round(((load.get(`${p.id}|${d}`) ?? 0) / 8) * 100)) }))
      .sort((a, b) => b.cells.reduce((s, x) => s + x, 0) - a.cells.reduce((s, x) => s + x, 0));

    const margins = tasks.filter((t) => t.status === "done" && t.fee > 0 && costByTask.has(t.id) && t.completed_at && t.completed_at >= addDays(today, -90))
      .map((t) => ({ t, margin: t.fee - (costByTask.get(t.id) ?? 0) })).sort((a, b) => b.margin - a.margin);
    return { dueWeek, overdue: overdue.length, onTime: onTimePct(tasks, month), util, fee, cost, radar, overdueChart, next7, heatRows, top: margins.slice(0, 5), bottom: margins.slice(-5).reverse() };
  }, [extra, tasksRaw, teams, isPartner, profile, today, month]);

  if (isLoading || !m) return <Loader2 className="size-6 animate-spin text-brand" />;
  const marginPct = m.fee ? Math.round(((m.fee - m.cost) / m.fee) * 100) : 0;
  const teamLabel = isPartner ? "Whole firm" : teams.find((t) => t.id === profile?.team_id)?.name ?? "My team";

  return (
    <div>
      <PageHeader title="Cockpit" subtitle={`${teamLabel} · ${fmtDate(today)}`} />
      <div className="mb-6 grid grid-cols-2 gap-3 lg:grid-cols-5">
        <Kpi label="Due in next 7 days" value={m.dueWeek} tone="highlight" />
        <Kpi label="Overdue" value={m.overdue} tone={m.overdue ? "bad" : "good"} />
        <Kpi label="On-time % (this month)" value={m.onTime === null ? "—" : `${m.onTime}%`} tone={m.onTime !== null && m.onTime >= 85 ? "good" : "default"} />
        <Kpi label="Utilisation (this month)" value={`${m.util}%`} hint="Logged ÷ 8h × working days" />
        <Kpi label="Month fee vs cost" value={`${marginPct}%`} hint={`${inr(m.fee)} fee · ${inr(m.cost)} cost`} tone={marginPct >= 40 ? "good" : marginPct < 0 ? "bad" : "default"} />
      </div>

      <Card className="mb-4">
        <CardTitle right={<Link to="/tasks" className="text-xs font-semibold text-brand hover:underline">All tasks</Link>}>Due-date radar · next 15 days</CardTitle>
        {m.radar.length === 0 ? <p className="text-sm text-muted-foreground">Nothing due in the next 15 days.</p> : (
          <div className="space-y-3">
            {m.radar.map(({ d, items }) => {
              const counts = new Map<TaskStatus, number>();
              items.forEach((t) => counts.set(t.status as TaskStatus, (counts.get(t.status as TaskStatus) ?? 0) + 1));
              return (
                <div key={d} className="grid grid-cols-[88px_minmax(0,1fr)] gap-3 border-b pb-3 last:border-0 last:pb-0 sm:grid-cols-[120px_minmax(0,1fr)]">
                  <div><p className={cn("text-sm font-bold", d === today && "text-primary")}>{fmtShort(d)}</p><p className="text-xs text-muted-foreground">{d === today ? "Today" : weekdayName(d)} · {items.length}</p></div>
                  <div className="min-w-0">
                    <div className="mb-1.5 flex flex-wrap gap-1.5">{[...counts.entries()].map(([s, c]) => <span key={s} className={cn("rounded-full px-2 py-0.5 text-[11px] font-semibold", STATUS_CLASS[s])}>{STATUS_LABEL[s]} {c}</span>)}</div>
                    <p className="truncate text-xs text-muted-foreground">{items.slice(0, 4).map((t) => t.title).join(" · ")}{items.length > 4 ? ` +${items.length - 4}` : ""}</p>
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </Card>

      <div className="mb-4 grid gap-4 lg:grid-cols-2">
        <Card>
          <CardTitle>Overdue by team</CardTitle>
          {m.overdueChart.length === 0 ? <p className="text-sm text-muted-foreground">No overdue tasks.</p> : (
            <div className="h-56">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={m.overdueChart} layout="vertical" margin={{ left: 10, right: 16 }}>
                  <CartesianGrid horizontal={false} stroke="#E6E4DD" />
                  <XAxis type="number" allowDecimals={false} tick={{ fontSize: 11, fill: "#5F6B73" }} />
                  <YAxis type="category" dataKey="team" width={110} tick={{ fontSize: 11, fill: "#5F6B73" }} />
                  <Tooltip cursor={{ fill: "#F4A62A22" }} />
                  <Bar dataKey="count" name="Overdue" fill="#6B1E2E" radius={[0, 6, 6, 0]} barSize={18} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </Card>
        <Card>
          <CardTitle>Margin · done in last 90 days</CardTitle>
          <div className="grid gap-4 sm:grid-cols-2">
            {[["Top 5", m.top], ["Bottom 5", m.bottom]].map(([label, list]) => (
              <div key={label as string}>
                <p className="mb-2 text-xs font-semibold text-slate-ink">{label as string}</p>
                <div className="space-y-2">
                  {(list as typeof m.top).map(({ t, margin }) => (
                    <Link key={t.id} to="/tasks/$taskId" params={{ taskId: t.id }} className="block rounded-lg border px-3 py-2 hover:bg-muted/50">
                      <p className="truncate text-xs font-semibold">{t.title}</p>
                      <p className={cn("text-xs font-bold", margin < 0 ? "text-red-600" : "text-emerald-700")}>{inr(margin)} <span className="font-normal text-muted-foreground">of {inr(t.fee)}</span></p>
                    </Link>
                  ))}
                </div>
              </div>
            ))}
          </div>
        </Card>
      </div>

      <Card className="overflow-x-auto">
        <CardTitle>Team load · next 7 working days (% of 8h)</CardTitle>
        <table className="w-full min-w-[640px] text-xs">
          <thead><tr><th className="py-1.5 pr-3 text-left font-semibold text-slate-ink">Staff</th>{m.next7.map((d) => <th key={d} className="px-1 py-1.5 font-semibold text-slate-ink">{weekdayName(d)}<br /><span className="font-normal">{fmtShort(d)}</span></th>)}</tr></thead>
          <tbody>
            {m.heatRows.map(({ p, cells }) => (
              <tr key={p.id}>
                <td className="max-w-40 truncate py-1 pr-3 font-medium">{p.full_name}</td>
                {cells.map((v, i) => (
                  <td key={i} className="p-0.5">
                    <div className={cn("rounded-md py-1.5 text-center font-semibold",
                      v === 0 ? "bg-muted text-muted-foreground" : v < 60 ? "bg-teal-50 text-teal-800" : v <= 100 ? "bg-teal-200 text-teal-900" : v <= 130 ? "bg-amber-200 text-amber-900" : "bg-red-200 text-red-900")}>{v}%</div>
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </Card>
    </div>
  );
}
