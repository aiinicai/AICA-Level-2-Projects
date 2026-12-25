import { useState } from "react";
import { createFileRoute } from "@tanstack/react-router";
import { useQueries, useQueryClient } from "@tanstack/react-query";
import { Line, LineChart, PolarAngleAxis, PolarGrid, PolarRadiusAxis, Radar, RadarChart, ResponsiveContainer, Tooltip, XAxis, YAxis, CartesianGrid } from "recharts";
import { toast } from "sonner";
import { supabase } from "@/integrations/supabase/client";
import { useAuth } from "@/lib/auth";
import { useTeams } from "@/lib/data";
import { num, todayIST } from "@/lib/format";
import { monthOptions } from "@/lib/masters";
import { BAND_CLASS } from "@/lib/rules";
import { Card, CardTitle, Empty, PageHeader } from "@/components/app/bits";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { cn } from "@/lib/utils";

export const Route = createFileRoute("/_app/scorecard")({
  head: () => ({ meta: [{ title: "Scorecard – RMA MIS" }, { name: "description", content: "Monthly performance scorecard and team league table." }] }),
  component: Scorecard,
});

const ALL = "__all";
const shiftMonth = (m: string, n: number) => new Date(Date.UTC(Number(m.slice(0, 4)), Number(m.slice(5, 7)) - 1 + n, 1)).toISOString().slice(0, 10);
const label = (m: string) => new Date(m + "T00:00:00Z").toLocaleString("en-IN", { month: "short", year: "numeric", timeZone: "UTC" });

function Scorecard() {
  const { session, isManager, isPartner } = useAuth();
  const uid = session!.user.id;
  const qc = useQueryClient();
  const { data: teams = [] } = useTeams();
  const opts = monthOptions(todayIST(), 6, 0);
  const [month, setMonth] = useState(opts[0]?.value ?? todayIST().slice(0, 7) + "-01");
  const [team, setTeam] = useState(ALL);
  const [picked, setPicked] = useState<string | null>(null);
  const months = [shiftMonth(month, -2), shiftMonth(month, -1), month];
  const results = useQueries({
    queries: months.map((m) => ({
      queryKey: ["scorecard", m],
      queryFn: async () => { const { data, error } = await supabase.rpc("scorecard", { _month: m }); if (error) throw error; return data ?? []; },
    })),
  });
  const cur = results[2]?.data ?? [];
  const league = cur.filter((r) => team === ALL || r.team_id === team);
  const focusId = picked ?? (cur.some((r) => r.staff_id === uid) ? uid : league[0]?.staff_id ?? null);
  const me = cur.find((r) => r.staff_id === focusId);
  const trend = months.map((m, i) => ({ month: label(m), total: Number(results[i]?.data?.find((r) => r.staff_id === focusId)?.total ?? 0) }));
  const radar = me ? [
    { k: "On-time", v: Number(me.on_time) }, { k: "Efficiency", v: Number(me.efficiency) }, { k: "Quality", v: Number(me.quality) },
    { k: "Productive", v: Number(me.productive) }, { k: "Head rating", v: Number(me.rating) },
  ] : [];

  async function rate(staff: string, rating: number) {
    const { error } = await supabase.from("head_ratings").upsert({ staff_id: staff, month, rating, rated_by: uid }, { onConflict: "staff_id,month" });
    if (error) toast.error(error.message); else { toast.success("Rating saved"); qc.invalidateQueries({ queryKey: ["scorecard", month] }); }
  }

  return (
    <div>
      <PageHeader title="Scorecard" subtitle="On-time 30 · Efficiency 25 · Quality 20 · Productive time 10 · Head rating 15"
        actions={<Select value={month} onValueChange={(v) => { setMonth(v); }}><SelectTrigger className="w-36"><SelectValue /></SelectTrigger>
          <SelectContent>{opts.map((o) => <SelectItem key={o.value} value={o.value}>{o.label}</SelectItem>)}</SelectContent></Select>} />
      {!me ? <Empty>No scorecard for this month yet.</Empty> : (
        <div className="grid gap-4 lg:grid-cols-3">
          <Card className="flex flex-col items-center justify-center text-center">
            <p className="text-sm font-semibold text-muted-foreground">{me.staff_id === uid ? "My score" : me.full_name}</p>
            <p className="mt-2 rounded-2xl bg-saffron px-6 py-2 text-6xl font-extrabold tracking-tight text-saffron-foreground">{num(Number(me.total), 0)}</p>
            <span className={cn("mt-3 rounded-full px-3 py-1 text-xs font-bold", BAND_CLASS[me.band])}>{me.band}</span>
            <p className="mt-2 text-xs text-muted-foreground">{label(month)} · out of 100{me.rated == null && " · head rating not given yet (counted as 3/5)"}</p>
          </Card>
          <Card>
            <CardTitle>Five measures</CardTitle>
            <div className="h-60">
              <ResponsiveContainer width="100%" height="100%">
                <RadarChart data={radar} outerRadius="72%">
                  <PolarGrid /><PolarAngleAxis dataKey="k" tick={{ fontSize: 11 }} /><PolarRadiusAxis domain={[0, 100]} tick={false} axisLine={false} />
                  <Radar dataKey="v" stroke="#1F6F6F" fill="#1F6F6F" fillOpacity={0.35} /><Tooltip />
                </RadarChart>
              </ResponsiveContainer>
            </div>
          </Card>
          <Card>
            <CardTitle>3-month trend</CardTitle>
            <div className="h-60">
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={trend} margin={{ left: -20, right: 10, top: 10 }}>
                  <CartesianGrid strokeDasharray="3 3" vertical={false} /><XAxis dataKey="month" tick={{ fontSize: 11 }} /><YAxis domain={[0, 100]} tick={{ fontSize: 11 }} /><Tooltip />
                  <Line dataKey="total" stroke="#6B1E2E" strokeWidth={2.5} dot={{ r: 4, fill: "#F4A62A" }} />
                </LineChart>
              </ResponsiveContainer>
            </div>
          </Card>
        </div>
      )}
      {isManager && (
        <Card className="mt-4">
          <CardTitle right={isPartner && (
            <Select value={team} onValueChange={setTeam}><SelectTrigger className="h-8 w-44"><SelectValue /></SelectTrigger>
              <SelectContent><SelectItem value={ALL}>All teams</SelectItem>{teams.map((t) => <SelectItem key={t.id} value={t.id}>{t.name}</SelectItem>)}</SelectContent></Select>
          )}>League table · {label(month)}</CardTitle>
          <div className="overflow-x-auto">
            <table className="w-full min-w-[720px] text-sm">
              <thead className="text-left text-xs text-muted-foreground"><tr>
                <th className="py-2">#</th><th>Name</th><th className="text-right">On-time</th><th className="text-right">Effic.</th><th className="text-right">Quality</th><th className="text-right">Product.</th><th className="text-right">Total</th><th className="pl-3">Band</th><th className="pl-3">Rate this month</th>
              </tr></thead>
              <tbody className="divide-y">
                {league.map((r, i) => (
                  <tr key={r.staff_id} onClick={() => setPicked(r.staff_id)} className={cn("cursor-pointer hover:bg-muted/40", r.staff_id === focusId && "bg-accent/50")}>
                    <td className="py-2 font-bold text-muted-foreground">{i + 1}</td>
                    <td className="max-w-48 truncate font-semibold">{r.full_name}<span className="block text-[11px] font-normal text-muted-foreground">{teams.find((t) => t.id === r.team_id)?.name}</span></td>
                    <td className="text-right">{num(Number(r.on_time))}</td><td className="text-right">{num(Number(r.efficiency))}</td>
                    <td className="text-right">{num(Number(r.quality))}</td><td className="text-right">{num(Number(r.productive))}</td>
                    <td className="text-right font-extrabold">{num(Number(r.total), 1)}</td>
                    <td className="pl-3"><span className={cn("whitespace-nowrap rounded-full px-2 py-0.5 text-[11px] font-bold", BAND_CLASS[r.band])}>{r.band}</span></td>
                    <td className="pl-3" onClick={(e) => e.stopPropagation()}>
                      {r.staff_id === uid ? <span className="text-xs text-muted-foreground">—</span> : (
                        <div className="flex gap-0.5">{[1, 2, 3, 4, 5].map((n) => (
                          <button key={n} aria-label={`Rate ${r.full_name} ${n}`} onClick={() => rate(r.staff_id, n)}
                            className={cn("size-6 rounded text-[11px] font-bold", r.rated != null && n <= r.rated ? "bg-saffron text-saffron-foreground" : "bg-muted text-muted-foreground hover:bg-saffron/40")}>{n}</button>
                        ))}</div>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {league.length === 0 && <Empty>No staff in this view.</Empty>}
        </Card>
      )}
    </div>
  );
}
