import { useQuery } from '@tanstack/react-query';
import { Link, useNavigate } from 'react-router-dom';
import { RefreshCw, AlertTriangle, CalendarClock, ChevronRight } from 'lucide-react';
import { dashboardSummary } from '@/api/dashboard';
import { Card, ErrorBox, Input, PageHeader, Select, Spinner, StatusPill, Button } from '@/components/ui';
import { Chart } from '@/components/Chart';
import { useCompanies, usePlants } from '@/lib/useRefData';
import { useUrlState } from '@/lib/useUrlState';
import { formatCompact, formatDate, formatDateTime, formatINR, formatLakh, formatMonth, formatNum, formatPct } from '@/lib/format';
import { useAuth } from '@/context/AuthContext';
import { RefreshButton } from './ActionQueuePage';

function Kpi({ label, value, sub, to, tone }: { label: string; value: string; sub: string; to?: string; tone?: 'red' | 'amber' }) {
  const nav = useNavigate();
  return (
    <button
      onClick={to ? () => nav(to) : undefined}
      className={`rounded-lg border bg-white p-3 text-left shadow-sm transition hover:shadow dark:bg-slate-900 ${tone === 'red' ? 'border-red-200 dark:border-red-500/30' : tone === 'amber' ? 'border-amber-200 dark:border-amber-500/30' : 'border-slate-200 dark:border-slate-800'}`}
    >
      <div className="text-xs text-slate-500 dark:text-slate-400">{label}</div>
      <div className={`num mt-1 font-display text-xl font-semibold ${tone === 'red' ? 'text-red-700 dark:text-red-400' : tone === 'amber' ? 'text-amber-700 dark:text-amber-400' : ''}`}>{value}</div>
      <div className="num mt-0.5 text-2xs text-slate-500">{sub}</div>
    </button>
  );
}

export default function DashboardPage() {
  const [f, set] = useUrlState(['company', 'plant', 'as_on'] as const);
  const companies = useCompanies();
  const plants = usePlants();
  const { can } = useAuth();
  const nav = useNavigate();
  const q = useQuery({
    queryKey: ['dashboard', f],
    queryFn: () => dashboardSummary({ company_code: f.company, plant: f.plant, as_on: f.as_on }),
  });
  const d = q.data;
  const plantOpts = (plants.data ?? []).filter((p) => !f.company || p.company_code === f.company).map((p) => ({ value: p.plant_code, label: `${p.plant_code} · ${p.name}` }));
  const qs = (extra: Record<string, string>) => {
    const p = new URLSearchParams({ ...(f.company ? { company: f.company } : {}), ...(f.plant ? { plant: f.plant } : {}), ...extra });
    return p.toString();
  };

  return (
    <div>
      <PageHeader
        title="Dashboard"
        sub={d ? <>As on {formatDate(d.as_on)}{d.last_import && <> · Last import {d.last_import.feed} {formatDateTime(d.last_import.created_at)}</>}</> : ' '}
        actions={
          <>
            <Select className="w-40" value={f.company} onChange={(e) => set({ company: e.target.value, plant: null })} placeholder="All companies" options={(companies.data ?? []).map((c) => ({ value: c.company_code, label: `${c.company_code} · ${c.name}` }))} aria-label="Company code" />
            <Select className="w-40" value={f.plant} onChange={(e) => set({ plant: e.target.value })} placeholder="All plants" options={plantOpts} aria-label="Plant" />
            <Input type="date" className="w-36" value={f.as_on} onChange={(e) => set({ as_on: e.target.value })} aria-label="As on" />
            <Button size="md" variant="ghost" icon={<RefreshCw className="h-4 w-4" />} onClick={() => q.refetch()} aria-label="Reload" />
            {can('refresh') && <RefreshButton />}
          </>
        }
      />
      {q.isLoading && <Spinner />}
      {q.error && <ErrorBox error={q.error} onRetry={() => q.refetch()} />}
      {d && (
        <div className="space-y-3">
          <div className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-5">
            <Kpi label="MSE outstanding" value={formatCompact(d.mse_outstanding.amount)} sub={`${formatNum(d.mse_outstanding.count)} invoices`} to={`/invoices?${qs({})}`} />
            <Kpi label="Due in 7 days" value={formatCompact(d.due_7.amount)} sub={`${formatNum(d.due_7.count)} invoices`} tone="amber" to={`/invoices?${qs({ status: 'DUE_SOON' })}`} />
            <Kpi label="Overdue" value={formatCompact(d.overdue.amount)} sub={`${formatNum(d.overdue.count)} invoices · ${formatNum(d.overdue.vendors)} vendors`} tone="red" to={`/invoices?${qs({ status: 'OVERDUE' })}`} />
            <Kpi label="Interest accrued (FY)" value={formatCompact(d.interest_fy)} sub={`@ ${formatPct(d.rate_current)} current`} to="/interest" />
            <Kpi label="43B(h) at risk" value={formatCompact(d.risk_43bh)} sub="if unpaid by 31-Mar" to="/reports?code=43BH" />
          </div>

          <div className="grid grid-cols-1 gap-3 lg:grid-cols-3">
            <Card title="Ageing from due date (MSE)" className="lg:col-span-2">
              <Chart
                height={250}
                option={{
                  tooltip: { trigger: 'axis', valueFormatter: (v) => formatINR(v as number) },
                  xAxis: { type: 'category', data: d.ageing.map((a) => a.bucket) },
                  yAxis: { type: 'value', axisLabel: { formatter: (v: number) => formatLakh(v, 0) } },
                  series: [
                    { name: 'Undisputed', type: 'bar', stack: 'a', data: d.ageing.map((a) => a.undisputed), itemStyle: { color: '#2563eb' } },
                    { name: 'Disputed', type: 'bar', stack: 'a', data: d.ageing.map((a) => a.disputed), itemStyle: { color: '#f59e0b' } },
                  ],
                }}
              />
            </Card>
            <Card title="Overdue by plant" bodyClass="p-0">
              <table className="tbl w-full text-sm">
                <thead>
                  <tr>
                    <th>Plant</th>
                    <th className="text-right">₹ L</th>
                    <th className="text-right">Items</th>
                  </tr>
                </thead>
                <tbody>
                  {d.by_plant.map((p) => (
                    <tr key={p.plant ?? '-'} className={p.plant ? 'cursor-pointer' : ''} onClick={() => p.plant && nav(`/invoices?status=OVERDUE&plant=${encodeURIComponent(p.plant)}`)}>
                      <td>
                        {p.plant ? <><code className="mr-1 text-xs text-slate-500">{p.plant}</code>{p.name ?? <span className="text-amber-600">not in plant master</span>}</> : <span className="text-slate-500">No plant on invoice</span>}
                      </td>
                      <td className="num text-right">{formatNum(p.amount / 1e5, 1)}</td>
                      <td className="num text-right">{formatNum(p.count)}</td>
                    </tr>
                  ))}
                  {d.by_plant.length === 0 && (
                    <tr>
                      <td colSpan={3} className="text-center text-slate-500">No overdue items.</td>
                    </tr>
                  )}
                </tbody>
              </table>
            </Card>
          </div>

          <div className="grid grid-cols-1 gap-3 lg:grid-cols-3">
            <Card title="Top overdue vendors" actions={<Link className="text-xs text-brand-600 hover:underline" to="/vendors">View all →</Link>} bodyClass="p-0" className="lg:col-span-2">
              <table className="tbl w-full text-sm">
                <thead>
                  <tr>
                    <th>Vendor</th>
                    <th className="text-right">Overdue</th>
                    <th className="text-right">Items</th>
                    <th className="text-right">Max days</th>
                  </tr>
                </thead>
                <tbody>
                  {d.top_vendors.map((v) => (
                    <tr key={v.udyam_no} className="cursor-pointer" onClick={() => nav(`/vendors/${encodeURIComponent(v.udyam_no)}`)}>
                      <td>
                        <div className="font-medium">{v.name}</div>
                        <div className="text-2xs text-slate-500">{v.udyam_no}</div>
                      </td>
                      <td className="num text-right">{formatINR(v.amount)}</td>
                      <td className="num text-right">{v.count}</td>
                      <td className="num text-right text-red-600">{v.max_days}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </Card>
            <Card title="Overdue trend">
              <Chart
                height={220}
                option={{
                  tooltip: { trigger: 'axis', valueFormatter: (v) => formatINR(v as number) },
                  xAxis: { type: 'category', data: d.trend.map((t) => formatMonth(t.month)) },
                  yAxis: { type: 'value', axisLabel: { formatter: (v: number) => formatLakh(v, 0) } },
                  series: [
                    { name: 'Overdue', type: 'line', smooth: true, data: d.trend.map((t) => t.overdue_amount), itemStyle: { color: '#dc2626' } },
                    { name: 'Paid late', type: 'line', smooth: true, data: d.trend.map((t) => t.paid_late_amount), itemStyle: { color: '#7c3aed' } },
                  ],
                }}
              />
            </Card>
          </div>

          <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
            <Card title={<span className="inline-flex items-center gap-1.5"><CalendarClock className="h-4 w-4" />Compliance calendar</span>} actions={<Link className="text-xs text-brand-600 hover:underline" to="/calendar">Open →</Link>}>
              <ul className="space-y-1.5 text-sm">
                {d.calendar.map((c) => (
                  <li key={c.id} className="flex items-center gap-2">
                    <span className={`num w-14 shrink-0 text-right text-xs font-semibold ${c.status === 'DONE' ? 'text-emerald-600' : c.days_left < 0 ? 'text-red-600' : c.days_left <= 15 ? 'text-amber-600' : 'text-slate-500'}`}>
                      {c.status === 'DONE' ? 'Done' : c.days_left < 0 ? `${-c.days_left} d late` : `${c.days_left} d`}
                    </span>
                    <span className="min-w-0 flex-1 truncate">{c.title}</span>
                    <span className="text-2xs text-slate-500">{formatDate(c.due_date)}</span>
                  </li>
                ))}
              </ul>
            </Card>
            <Card title={<span className="inline-flex items-center gap-1.5"><AlertTriangle className="h-4 w-4 text-amber-500" />Data quality</span>}>
              <ul className="space-y-1 text-sm">
                {[
                  { n: d.data_quality.sap_mismatch, label: 'Vendors: SAP tag ≠ Udyam', to: '/vendors?sap_mismatch=1' },
                  { n: d.data_quality.missing_acceptance, label: 'Missing acceptance date', to: '/invoices?acc=fallback' },
                  { n: d.data_quality.reverify_due, label: 'Re-verification due', to: '/vendors?reverify=1' },
                  { n: d.data_quality.unverified, label: 'Unverified vendors (SAP tag only)', to: '/vendors?status=UNVERIFIED' },
                  { n: d.data_quality.name_mismatch ?? 0, label: 'Vendor name differs (SAP vs Udyam)', to: '/vendors?name_mismatch=1' },
                  { n: d.data_quality.pan_gstin ?? 0, label: 'PAN / GSTIN issues', to: '/vendors?pan_issue=1' },
                ].map((x) => (
                  <li key={x.label}>
                    <Link to={x.to} className="flex items-center gap-2 rounded px-1 py-1 hover:bg-slate-50 dark:hover:bg-slate-800">
                      <span className={`num w-10 text-right font-semibold ${x.n > 0 ? 'text-amber-600' : 'text-emerald-600'}`}>{formatNum(x.n)}</span>
                      <span className="flex-1">{x.label}</span>
                      <ChevronRight className="h-3.5 w-3.5 text-slate-400" />
                    </Link>
                  </li>
                ))}
              </ul>
            </Card>
            <Card title="Current MSME interest rate">
              <div className="num font-display text-3xl font-semibold">{formatPct(d.rate_current)}</div>
              <div className="text-xs text-slate-500">p.a. · 3 × RBI bank rate, compound with monthly rests (Sec 16)</div>
              <div className="mt-3 flex gap-3 text-xs">
                <Link to="/rates" className="text-brand-600 hover:underline">Rate master →</Link>
                <Link to="/interest?tab=whatif" className="text-brand-600 hover:underline">What-if calculator →</Link>
              </div>
              <div className="mt-3 border-t border-slate-100 pt-2 text-xs dark:border-slate-800">
                Open action items: <Link to="/actions?status=OPEN" className="text-brand-600 hover:underline">queue</Link> · <StatusPill value="OVERDUE" /> {formatNum(d.overdue.count)}
              </div>
            </Card>
          </div>
        </div>
      )}
    </div>
  );
}
