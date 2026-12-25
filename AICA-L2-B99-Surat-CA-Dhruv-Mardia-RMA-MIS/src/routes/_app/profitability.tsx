import { useState } from "react";
import { createFileRoute, Link } from "@tanstack/react-router";
import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { useAuth } from "@/lib/auth";
import { useTeams } from "@/lib/data";
import { inr, num, todayIST } from "@/lib/format";
import { monthOptions, usePnl } from "@/lib/masters";
import { margin } from "@/lib/rules";
import { Card, CardTitle, Empty, Kpi, PageHeader } from "@/components/app/bits";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { cn } from "@/lib/utils";

export const Route = createFileRoute("/_app/profitability")({
  head: () => ({ meta: [{ title: "Profitability – RMA MIS" }, { name: "description", content: "Fee vs cost by assignment, client and team." }] }),
  component: Profitability,
});

function Pct({ fee, cost }: { fee: number; cost: number }) {
  const m = margin(fee, cost);
  return (
    <span className="inline-flex items-center gap-1.5 whitespace-nowrap">
      <span className={cn("font-bold", m.pct < 0 ? "text-red-600" : m.revise ? "text-amber-700" : "text-emerald-700")}>{num(m.pct, 0)}%</span>
      {m.revise && <span className="rounded-full bg-red-50 px-1.5 py-0.5 text-[10px] font-bold text-red-700">Revise fee</span>}
    </span>
  );
}

function Profitability() {
  const { isManager } = useAuth();
  const { data: teams = [] } = useTeams();
  const opts = monthOptions(todayIST(), 6, 1);
  const [month, setMonth] = useState(todayIST().slice(0, 7) + "-01");
  const { data: rows = [], isLoading } = usePnl(month);
  if (!isManager) return <Empty>Profitability is available to partners and team heads.</Empty>;
  const fee = rows.reduce((s, r) => s + Number(r.fee), 0);
  const cost = rows.reduce((s, r) => s + Number(r.cost), 0);
  const tot = margin(fee, cost);
  const byClient = [...rows.reduce((m, r) => {
    const k = r.client_name ?? "Internal";
    const g = m.get(k) ?? { name: k, id: r.client_id, fee: 0, cost: 0, hours: 0, n: 0 };
    g.fee += Number(r.fee); g.cost += Number(r.cost); g.hours += Number(r.approved_hours); g.n++;
    return m.set(k, g);
  }, new Map<string, { name: string; id: string | null; fee: number; cost: number; hours: number; n: number }>()).values()].sort((a, b) => b.fee - a.fee);
  const byTeam = teams.map((t) => {
    const r = rows.filter((x) => x.team_id === t.id);
    const f = r.reduce((s, x) => s + Number(x.fee), 0), c = r.reduce((s, x) => s + Number(x.cost), 0);
    return { name: t.name, Fee: Math.round(f), Cost: Math.round(c), Margin: Math.round(f - c) };
  }).filter((t) => t.Fee || t.Cost);
  const wip = rows.filter((r) => r.status !== "done" && Number(r.total_hours) > 0);

  return (
    <div>
      <PageHeader title="Profitability" subtitle="Fee vs cost of time · tasks with statutory due date in the month"
        actions={<Select value={month} onValueChange={setMonth}><SelectTrigger className="w-36"><SelectValue /></SelectTrigger>
          <SelectContent>{opts.map((o) => <SelectItem key={o.value} value={o.value}>{o.label}</SelectItem>)}</SelectContent></Select>} />
      <div className="mb-4 grid grid-cols-2 gap-3 lg:grid-cols-4">
        <Kpi label="Fees" value={inr(fee)} /><Kpi label="Cost (approved hours)" value={inr(cost)} />
        <Kpi label="Margin" value={inr(tot.margin)} tone={tot.margin >= 0 ? "good" : "bad"} /><Kpi label="Margin %" value={`${num(tot.pct, 0)}%`} tone="highlight" />
      </div>
      {isLoading ? null : rows.length === 0 ? <Empty>No assignments in this month.</Empty> : (
        <Tabs defaultValue="assign">
          <TabsList className="mb-3 flex-wrap"><TabsTrigger value="assign">Assignment P&L</TabsTrigger><TabsTrigger value="client">Clients</TabsTrigger><TabsTrigger value="team">Service lines</TabsTrigger><TabsTrigger value="wip">Unbilled WIP</TabsTrigger></TabsList>
          <TabsContent value="assign">
            <Card className="overflow-x-auto p-0">
              <table className="w-full min-w-[760px] text-sm">
                <thead className="border-b text-left text-xs text-muted-foreground"><tr><th className="p-3">Task / client</th><th className="text-right">Fee</th><th className="text-right">Approved hrs</th><th className="text-right">Cost</th><th className="text-right">Margin</th><th className="p-3 text-right">%</th></tr></thead>
                <tbody className="divide-y">
                  {[...rows].sort((a, b) => margin(Number(a.fee), Number(a.cost)).pct - margin(Number(b.fee), Number(b.cost)).pct).map((r) => (
                    <tr key={r.task_id} className="hover:bg-muted/40">
                      <td className="max-w-80 p-3"><Link to="/tasks/$taskId" params={{ taskId: r.task_id }} className="block truncate font-semibold hover:text-brand">{r.title}</Link><span className="text-xs text-muted-foreground">{r.client_name ?? "Internal"}</span></td>
                      <td className="text-right">{inr(Number(r.fee))}</td><td className="text-right">{num(Number(r.approved_hours), 1)}</td>
                      <td className="text-right">{inr(Number(r.cost))}</td><td className="text-right">{inr(Number(r.fee) - Number(r.cost))}</td>
                      <td className="p-3 text-right"><Pct fee={Number(r.fee)} cost={Number(r.cost)} /></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </Card>
          </TabsContent>
          <TabsContent value="client">
            <Card className="overflow-x-auto p-0">
              <table className="w-full min-w-[640px] text-sm">
                <thead className="border-b text-left text-xs text-muted-foreground"><tr><th className="p-3">Client</th><th className="text-right">Tasks</th><th className="text-right">Fee</th><th className="text-right">Hours</th><th className="text-right">Cost</th><th className="p-3 text-right">Margin %</th></tr></thead>
                <tbody className="divide-y">
                  {byClient.map((c) => (
                    <tr key={c.name}>
                      <td className="p-3 font-semibold">{c.id ? <Link to="/clients/$clientId" params={{ clientId: c.id }} className="hover:text-brand">{c.name}</Link> : c.name}</td>
                      <td className="text-right">{c.n}</td><td className="text-right">{inr(c.fee)}</td><td className="text-right">{num(c.hours, 1)}</td><td className="text-right">{inr(c.cost)}</td>
                      <td className="p-3 text-right"><Pct fee={c.fee} cost={c.cost} /></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </Card>
          </TabsContent>
          <TabsContent value="team">
            <Card>
              <CardTitle>Service-line margin by team</CardTitle>
              <div className="h-80">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={byTeam} margin={{ left: 10 }}>
                    <CartesianGrid strokeDasharray="3 3" vertical={false} /><XAxis dataKey="name" tick={{ fontSize: 11 }} />
                    <YAxis tick={{ fontSize: 11 }} tickFormatter={(v: number) => `₹${num(v / 1000)}k`} /><Tooltip formatter={(v: number) => inr(v)} /><Legend />
                    <Bar dataKey="Fee" fill="#1F6F6F" radius={[4, 4, 0, 0]} /><Bar dataKey="Cost" fill="#5F6B73" radius={[4, 4, 0, 0]} /><Bar dataKey="Margin" fill="#F4A62A" radius={[4, 4, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </Card>
          </TabsContent>
          <TabsContent value="wip">
            <Card className="overflow-x-auto p-0">
              {wip.length === 0 ? <div className="p-5"><Empty>No work in progress with time logged.</Empty></div> : (
                <table className="w-full min-w-[640px] text-sm">
                  <thead className="border-b text-left text-xs text-muted-foreground"><tr><th className="p-3">Task</th><th className="text-right">Hours so far</th><th className="text-right">Cost so far</th><th className="text-right">Fee</th><th className="p-3 text-right">Used</th></tr></thead>
                  <tbody className="divide-y">
                    {wip.map((r) => {
                      const used = Number(r.fee) > 0 ? (Number(r.total_cost) / Number(r.fee)) * 100 : 100;
                      return (
                        <tr key={r.task_id}>
                          <td className="max-w-80 p-3"><Link to="/tasks/$taskId" params={{ taskId: r.task_id }} className="block truncate font-semibold hover:text-brand">{r.title}</Link></td>
                          <td className="text-right">{num(Number(r.total_hours), 1)}</td><td className="text-right">{inr(Number(r.total_cost))}</td><td className="text-right">{inr(Number(r.fee))}</td>
                          <td className={cn("p-3 text-right font-bold", used > 80 ? "text-red-600" : "text-emerald-700")}>{num(used, 0)}%</td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              )}
            </Card>
          </TabsContent>
        </Tabs>
      )}
    </div>
  );
}
