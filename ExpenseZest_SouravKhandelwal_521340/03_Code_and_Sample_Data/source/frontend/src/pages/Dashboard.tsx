import { useQuery } from "@tanstack/react-query"
import { AlertTriangle, BarChart3, FileDown, FileSpreadsheet, Layers, Presentation, Receipt, RotateCcw, Wallet } from "lucide-react"
import { useMemo, useState } from "react"
import { Area, AreaChart, Bar, BarChart, CartesianGrid, Cell, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts"

import { CountUp, PageHeader, StatCard } from "@/components/status"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Skeleton } from "@/components/ui/skeleton"
import { api } from "@/lib/api"
import { compact, money } from "@/lib/format"
import { cn } from "@/lib/utils"

type Point = { label: string; value: number }
type Dash = {
  kpi: { total: number; reports: number; lines: number; exceptions: number; excess: number }
  series: Record<"month" | "type" | "employee" | "branch" | "year", Point[]>
  pipeline: Record<string, number>
  options: { employees: { id: number; name: string }[]; branches: { id: number; name: string }[]; types: { id: number; name: string }[]; statuses: string[] }
}

const COLORS = ["var(--org-primary)", "var(--org-accent)", "var(--org-soft)", "var(--org-success)", "var(--org-neutral)", "var(--org-warning)", "var(--org-danger)"]
const DEFAULT_STATUSES = ["Pending Manager", "Pending AP", "Approved", "Exported"]

function ChartCard({ title, children, className }: { title: string; children: React.ReactNode; className?: string }) {
  return (
    <div className={cn("rounded-2xl border bg-card p-5 shadow-sm", className)}>
      <h3 className="mb-4 text-sm font-semibold">{title}</h3>
      <div className="h-72">{children}</div>
    </div>
  )
}

const tooltipStyle = { contentStyle: { background: "var(--popover)", border: "1px solid var(--border)", borderRadius: 12, fontSize: 12 }, labelStyle: { color: "var(--foreground)" } }

export function DashboardPage() {
  const [f, setF] = useState({ from: "", to: "", employee: "", branch: "", type: "", status: DEFAULT_STATUSES })
  const qs = useMemo(() => {
    const p = new URLSearchParams()
    if (f.from) p.set("from", f.from)
    if (f.to) p.set("to", f.to)
    if (f.employee) p.set("employee", f.employee)
    if (f.branch) p.set("branch", f.branch)
    if (f.type) p.set("type", f.type)
    f.status.forEach(s => p.append("status", s))
    return p.toString()
  }, [f])
  const q = useQuery({ queryKey: ["dashboard", qs], queryFn: () => api.get<Dash>(`/api/dashboard?${qs}`), placeholderData: p => p })
  const d = q.data
  const sel = "h-9 rounded-md border bg-transparent px-2 text-sm"

  return (
    <>
      <PageHeader icon={<BarChart3 />} title="Spend dashboard" subtitle="By expense date. Drafts and declined claims are excluded unless selected."
        actions={["xlsx", "pptx", "pdf"].map(fmt => (
          <Button key={fmt} variant="outline" size="sm" asChild>
            <a href={`/api/dashboard/export.${fmt}?${qs}`}>{fmt === "xlsx" ? <FileSpreadsheet /> : fmt === "pptx" ? <Presentation /> : <FileDown />}{fmt.toUpperCase()}</a>
          </Button>
        ))} />
      <div className="mb-6 flex flex-wrap items-end gap-3 rounded-2xl border bg-card p-4">
        <label className="text-xs text-muted-foreground">From<Input type="date" value={f.from} onChange={e => setF({ ...f, from: e.target.value })} className="mt-1 w-40" /></label>
        <label className="text-xs text-muted-foreground">To<Input type="date" value={f.to} onChange={e => setF({ ...f, to: e.target.value })} className="mt-1 w-40" /></label>
        {d && (
          <>
            <label className="text-xs text-muted-foreground">Employee<select className={cn(sel, "mt-1 block w-44")} value={f.employee} onChange={e => setF({ ...f, employee: e.target.value })}><option value="">All</option>{d.options.employees.map(o => <option key={o.id} value={o.id}>{o.name}</option>)}</select></label>
            <label className="text-xs text-muted-foreground">Branch<select className={cn(sel, "mt-1 block w-36")} value={f.branch} onChange={e => setF({ ...f, branch: e.target.value })}><option value="">All</option>{d.options.branches.map(o => <option key={o.id} value={o.id}>{o.name}</option>)}</select></label>
            <label className="text-xs text-muted-foreground">Type<select className={cn(sel, "mt-1 block w-44")} value={f.type} onChange={e => setF({ ...f, type: e.target.value })}><option value="">All</option>{d.options.types.map(o => <option key={o.id} value={o.id}>{o.name}</option>)}</select></label>
          </>
        )}
        <Button variant="ghost" size="sm" onClick={() => setF({ from: "", to: "", employee: "", branch: "", type: "", status: DEFAULT_STATUSES })}><RotateCcw /> Reset</Button>
        {d && (
          <div className="flex w-full flex-wrap gap-1.5">
            {d.options.statuses.map(s => {
              const on = f.status.includes(s)
              return <button key={s} onClick={() => setF({ ...f, status: on ? f.status.filter(x => x !== s) : [...f.status, s] })} className={cn("rounded-full border px-2.5 py-1 text-xs transition", on ? "border-primary bg-primary text-primary-foreground" : "text-muted-foreground hover:border-primary/50")}>{s}</button>
            })}
          </div>
        )}
      </div>
      {!d ? <Skeleton className="h-96 rounded-2xl" /> : (
        <>
          <div className="mb-6 grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
            <StatCard label="Total spend" value={<CountUp value={d.kpi.total} format={v => compact(v)} />} icon={Wallet} hint={money(d.kpi.total)} />
            <StatCard label="Claims" value={<CountUp value={d.kpi.reports} />} icon={Layers} tone="success" hint={`${d.kpi.lines} lines`} />
            <StatCard label="Exception lines" value={<CountUp value={d.kpi.exceptions} />} icon={AlertTriangle} tone="warning" />
            <StatCard label="Excess over policy" value={<CountUp value={d.kpi.excess} format={v => compact(v)} />} icon={Receipt} tone="danger" hint={money(d.kpi.excess)} />
          </div>
          <div className="grid gap-4 lg:grid-cols-3">
            <ChartCard title="Spend by month" className="lg:col-span-2">
              <ResponsiveContainer>
                <AreaChart data={d.series.month}>
                  <defs><linearGradient id="gm" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stopColor="var(--org-accent)" stopOpacity={0.45} /><stop offset="100%" stopColor="var(--org-accent)" stopOpacity={0} /></linearGradient></defs>
                  <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" vertical={false} />
                  <XAxis dataKey="label" tick={{ fontSize: 11, fill: "var(--muted-foreground)" }} axisLine={false} tickLine={false} />
                  <YAxis tickFormatter={v => compact(v)} tick={{ fontSize: 11, fill: "var(--muted-foreground)" }} axisLine={false} tickLine={false} width={70} />
                  <Tooltip formatter={v => money(Number(v))} {...tooltipStyle} />
                  <Area type="monotone" dataKey="value" stroke="var(--org-primary)" strokeWidth={2.5} fill="url(#gm)" animationDuration={900} />
                </AreaChart>
              </ResponsiveContainer>
            </ChartCard>
            <ChartCard title="By expense type">
              <ResponsiveContainer>
                <PieChart>
                  <Pie data={d.series.type} dataKey="value" nameKey="label" innerRadius="55%" outerRadius="85%" paddingAngle={2} animationDuration={900}>
                    {d.series.type.map((_, i) => <Cell key={i} fill={COLORS[i % COLORS.length]} stroke="var(--card)" />)}
                  </Pie>
                  <Tooltip formatter={v => money(Number(v))} {...tooltipStyle} />
                </PieChart>
              </ResponsiveContainer>
            </ChartCard>
            <ChartCard title="By employee" className="lg:col-span-2">
              <ResponsiveContainer>
                <BarChart data={d.series.employee} layout="vertical" margin={{ left: 10 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" horizontal={false} />
                  <XAxis type="number" tickFormatter={v => compact(v)} tick={{ fontSize: 11, fill: "var(--muted-foreground)" }} axisLine={false} tickLine={false} />
                  <YAxis type="category" dataKey="label" width={120} tick={{ fontSize: 11, fill: "var(--muted-foreground)" }} axisLine={false} tickLine={false} />
                  <Tooltip formatter={v => money(Number(v))} {...tooltipStyle} cursor={{ fill: "var(--muted)" }} />
                  <Bar dataKey="value" fill="var(--org-accent)" radius={[0, 6, 6, 0]} animationDuration={900} />
                </BarChart>
              </ResponsiveContainer>
            </ChartCard>
            <ChartCard title="By branch">
              <ResponsiveContainer>
                <BarChart data={d.series.branch}>
                  <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" vertical={false} />
                  <XAxis dataKey="label" tick={{ fontSize: 11, fill: "var(--muted-foreground)" }} axisLine={false} tickLine={false} />
                  <YAxis tickFormatter={v => compact(v)} tick={{ fontSize: 11, fill: "var(--muted-foreground)" }} axisLine={false} tickLine={false} width={60} />
                  <Tooltip formatter={v => money(Number(v))} {...tooltipStyle} cursor={{ fill: "var(--muted)" }} />
                  <Bar dataKey="value" radius={[6, 6, 0, 0]} animationDuration={900}>{d.series.branch.map((_, i) => <Cell key={i} fill={COLORS[i % COLORS.length]} />)}</Bar>
                </BarChart>
              </ResponsiveContainer>
            </ChartCard>
          </div>
          <div className="mt-4 rounded-2xl border bg-card p-5">
            <h3 className="mb-3 text-sm font-semibold">Claims pipeline (all dates)</h3>
            <div className="flex flex-wrap gap-3">
              {Object.entries(d.pipeline).map(([s, n]) => (
                <div key={s} className="min-w-36 flex-1 rounded-xl bg-muted/50 p-3"><div className="text-xs text-muted-foreground">{s}</div><div className="text-xl font-bold"><CountUp value={n} /></div></div>
              ))}
            </div>
          </div>
        </>
      )}
    </>
  )
}
