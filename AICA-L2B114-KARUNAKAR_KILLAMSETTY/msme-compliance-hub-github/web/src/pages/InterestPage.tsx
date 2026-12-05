import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useNavigate } from 'react-router-dom';
import { Plus, Trash2, Calculator } from 'lucide-react';
import { z } from 'zod';
import { calcWhatIf, createRun, listRuns } from '@/api/interest';
import type { InterestCalc, InterestRun, InterestSlice, RunType } from '@/api/types';
import { Button, Card, DataTable, ErrorBox, Field, Input, Modal, PageHeader, Select, StatusPill, Tabs, type ColumnDef, useToast } from '@/components/ui';
import { HelpLink } from '@/context/HelpContext';
import { useAuth } from '@/context/AuthContext';
import { useCompanies } from '@/lib/useRefData';
import { useUrlState } from '@/lib/useUrlState';
import { formatDate, formatDateTime, formatINR, formatNum, formatPct } from '@/lib/format';
import { addDays, todayISO } from '@/lib/dates';

export function SlicesTable({ slices }: { slices: InterestSlice[] }) {
  const total = slices.reduce((s, x) => s + Number(x.interest), 0);
  return (
    <div className="max-h-[50vh] overflow-auto">
      <table className="tbl w-full text-sm">
        <thead>
          <tr>
            <th>Block</th>
            <th>From</th>
            <th>To</th>
            <th className="text-right">Principal</th>
            <th className="text-right">Rate %</th>
            <th className="text-right">Days</th>
            <th className="text-right">Block days</th>
            <th className="text-right">Interest</th>
          </tr>
        </thead>
        <tbody>
          {slices.map((s, i) => (
            <tr key={i}>
              <td className="num">{s.block_no}</td>
              <td className="num whitespace-nowrap">{formatDate(s.seg_from)}</td>
              <td className="num whitespace-nowrap">{formatDate(s.seg_to)}</td>
              <td className="num text-right">{formatINR(s.principal, { symbol: false, decimals: true })}</td>
              <td className="num text-right">{formatNum(s.annual_rate, 2)}</td>
              <td className="num text-right">{s.days}</td>
              <td className="num text-right">{s.block_days}</td>
              <td className="num text-right">{formatINR(s.interest, { symbol: false, decimals: true })}</td>
            </tr>
          ))}
          {slices.length === 0 && (
            <tr>
              <td colSpan={8} className="text-center text-slate-500">No interest (paid on or before the appointed day).</td>
            </tr>
          )}
        </tbody>
        {slices.length > 0 && (
          <tfoot>
            <tr className="font-semibold">
              <td colSpan={7} className="px-2.5 py-1.5 text-right">Total</td>
              <td className="num px-2.5 py-1.5 text-right">{formatINR(total, { symbol: false, decimals: true })}</td>
            </tr>
          </tfoot>
        )}
      </table>
    </div>
  );
}

export default function InterestPage() {
  const [f, set] = useUrlState(['tab'] as const);
  const tab = (f.tab || 'runs') as 'runs' | 'whatif';
  return (
    <div>
      <PageHeader title={<span className="inline-flex items-center gap-2">Interest (Sec 16) <HelpLink helpKey="interest.calc" /></span>} sub="Month-end / year-end runs with maker-checker, and a what-if calculator." />
      <Tabs value={tab} onChange={(t) => set({ tab: t === 'runs' ? null : t })} tabs={[{ value: 'runs', label: 'Runs' }, { value: 'whatif', label: 'What-if calculator' }]} />
      <div className="mt-3">{tab === 'runs' ? <Runs /> : <WhatIf />}</div>
    </div>
  );
}

function Runs() {
  const { can } = useAuth();
  const nav = useNavigate();
  const [open, setOpen] = useState(false);
  const q = useQuery({ queryKey: ['runs'], queryFn: listRuns });
  const columns: ColumnDef<InterestRun>[] = [
    { header: 'Run', accessorKey: 'id', cell: ({ getValue }) => `#${getValue<number>()}` },
    { header: 'Type', accessorKey: 'run_type' },
    { header: 'Company', accessorKey: 'company_code' },
    { header: 'Period', id: 'period', cell: ({ row: { original: r } }) => <span className="num whitespace-nowrap">{formatDate(r.period_from)} → {formatDate(r.period_to)}</span> },
    { header: 'Status', accessorKey: 'status', cell: ({ getValue }) => <StatusPill value={getValue<string>()} /> },
    { header: 'Items', id: 'items', meta: { align: 'right' }, cell: ({ row: { original: r } }) => formatNum(r.totals?.items) },
    { header: 'Principal delayed', id: 'pd', meta: { align: 'right' }, cell: ({ row: { original: r } }) => formatINR(r.totals?.principal_delayed, { symbol: false }) },
    { header: 'Interest (period)', id: 'ip', meta: { align: 'right' }, cell: ({ row: { original: r } }) => formatINR(r.totals?.interest_period, { symbol: false }) },
    { header: 'Interest (cum.)', id: 'ic', meta: { align: 'right' }, cell: ({ row: { original: r } }) => formatINR(r.totals?.interest_cumulative, { symbol: false }) },
    { header: 'Created', accessorKey: 'created_at', cell: ({ getValue }) => <span className="whitespace-nowrap text-xs">{formatDateTime(getValue<string>())}</span> },
  ];
  return (
    <Card title="Interest runs" actions={can('runCreate') && <Button size="sm" variant="primary" icon={<Plus className="h-3.5 w-3.5" />} onClick={() => setOpen(true)}>New run</Button>} bodyClass="p-0">
      <DataTable data={q.data} columns={columns} loading={q.isLoading} error={q.error} onRetry={() => q.refetch()} onRowClick={(r) => nav(`/interest/runs/${r.id}`)} />
      {open && <CreateRunModal onClose={() => setOpen(false)} />}
    </Card>
  );
}

const runSchema = z
  .object({
    run_type: z.enum(['ADHOC', 'MONTH_END', 'YEAR_END']),
    company_code: z.string().min(1, 'Required'),
    period_from: z.string().regex(/^\d{4}-\d{2}-\d{2}$/, 'Required'),
    period_to: z.string().regex(/^\d{4}-\d{2}-\d{2}$/, 'Required'),
  })
  .refine((v) => v.period_to >= v.period_from, { message: 'To must be on/after From', path: ['period_to'] });

function CreateRunModal({ onClose }: { onClose: () => void }) {
  const companies = useCompanies();
  const nav = useNavigate();
  const qc = useQueryClient();
  const { toast, error } = useToast();
  const t = todayISO();
  const monthStart = t.slice(0, 8) + '01';
  const monthEnd = addDays(new Date(Date.UTC(Number(t.slice(0, 4)), Number(t.slice(5, 7)), 1)).toISOString().slice(0, 10), -1);
  const [v, setV] = useState({ run_type: 'MONTH_END' as RunType, company_code: '', period_from: monthStart, period_to: monthEnd });
  const [errs, setErrs] = useState<Record<string, string>>({});
  const m = useMutation({
    mutationFn: createRun,
    onSuccess: (id) => {
      toast(`Run #${id} created`);
      void qc.invalidateQueries({ queryKey: ['runs'] });
      onClose();
      nav(`/interest/runs/${id}`);
    },
    onError: error,
  });
  const submit = () => {
    const r = runSchema.safeParse({ ...v, company_code: v.company_code || companies.data?.[0]?.company_code || '' });
    if (!r.success) {
      setErrs(Object.fromEntries(r.error.issues.map((i) => [String(i.path[0]), i.message])));
      return;
    }
    setErrs({});
    m.mutate(r.data);
  };
  return (
    <Modal open onClose={onClose} title="New interest run" footer={<><Button onClick={onClose}>Cancel</Button><Button variant="primary" loading={m.isPending} onClick={submit}>Create & calculate</Button></>}>
      <div className="grid grid-cols-2 gap-3">
        <Field label="Run type">
          <Select value={v.run_type} onChange={(e) => setV({ ...v, run_type: e.target.value as RunType })} options={[{ value: 'ADHOC', label: 'Ad-hoc' }, { value: 'MONTH_END', label: 'Month-end' }, { value: 'YEAR_END', label: 'Year-end' }]} />
        </Field>
        <Field label="Company code" error={errs.company_code}>
          <Select value={v.company_code || companies.data?.[0]?.company_code || ''} onChange={(e) => setV({ ...v, company_code: e.target.value })} options={(companies.data ?? []).map((c) => ({ value: c.company_code, label: `${c.company_code} · ${c.name}` }))} />
        </Field>
        <Field label="Period from" error={errs.period_from}>
          <Input type="date" value={v.period_from} onChange={(e) => setV({ ...v, period_from: e.target.value })} />
        </Field>
        <Field label="Period to" error={errs.period_to}>
          <Input type="date" value={v.period_to} onChange={(e) => setV({ ...v, period_to: e.target.value })} />
        </Field>
      </div>
    </Modal>
  );
}

const whatIfSchema = z
  .object({
    principal: z.number({ invalid_type_error: 'Enter an amount' }).positive('Must be > 0'),
    appointed_day: z.string().regex(/^\d{4}-\d{2}-\d{2}$/, 'Required'),
    end_date: z.string().regex(/^\d{4}-\d{2}-\d{2}$/, 'Required'),
    payments: z.array(z.object({ date: z.string().regex(/^\d{4}-\d{2}-\d{2}$/, 'Date'), amount: z.number().positive('> 0') })),
  })
  .refine((v) => v.end_date > v.appointed_day, { message: 'End date must be after the appointed day', path: ['end_date'] });

function WhatIf() {
  const t = todayISO();
  const [principal, setPrincipal] = useState('842500');
  const [appointed, setAppointed] = useState(addDays(t, -33));
  const [end, setEnd] = useState(t);
  const [pays, setPays] = useState<{ date: string; amount: string }[]>([]);
  const [errs, setErrs] = useState<Record<string, string>>({});
  const [res, setRes] = useState<InterestCalc | null>(null);
  const m = useMutation({ mutationFn: calcWhatIf, onSuccess: setRes });

  const run = () => {
    const r = whatIfSchema.safeParse({
      principal: Number(principal.replace(/,/g, '')),
      appointed_day: appointed,
      end_date: end,
      payments: pays.filter((p) => p.date || p.amount).map((p) => ({ date: p.date, amount: Number(p.amount.replace(/,/g, '')) })),
    });
    if (!r.success) {
      setErrs(Object.fromEntries(r.error.issues.map((i) => [String(i.path[0]), i.message])));
      return;
    }
    setErrs({});
    m.mutate(r.data);
  };

  return (
    <div className="grid grid-cols-1 gap-3 lg:grid-cols-3">
      <Card title={<span className="inline-flex items-center gap-1">What-if inputs <HelpLink helpKey="interest.calc" /></span>}>
        <div className="space-y-3">
          <Field label="Principal (₹)" error={errs.principal} hint={principal && !Number.isNaN(Number(principal.replace(/,/g, ''))) ? formatINR(Number(principal.replace(/,/g, ''))) : undefined}>
            <Input inputMode="decimal" value={principal} onChange={(e) => setPrincipal(e.target.value)} />
          </Field>
          <div className="grid grid-cols-2 gap-2">
            <Field label="Appointed day" error={errs.appointed_day}><Input type="date" value={appointed} onChange={(e) => setAppointed(e.target.value)} /></Field>
            <Field label="Payment / as-on date" error={errs.end_date}><Input type="date" value={end} onChange={(e) => setEnd(e.target.value)} /></Field>
          </div>
          <div>
            <div className="label">Part payments (optional)</div>
            {pays.map((p, i) => (
              <div key={i} className="mb-1.5 flex gap-1.5">
                <Input type="date" value={p.date} onChange={(e) => setPays(pays.map((x, j) => (j === i ? { ...x, date: e.target.value } : x)))} />
                <Input inputMode="decimal" placeholder="Amount" value={p.amount} onChange={(e) => setPays(pays.map((x, j) => (j === i ? { ...x, amount: e.target.value } : x)))} />
                <Button size="md" variant="ghost" aria-label="Remove" onClick={() => setPays(pays.filter((_, j) => j !== i))} icon={<Trash2 className="h-4 w-4" />} />
              </div>
            ))}
            {errs.payments && <div className="text-2xs text-red-600">{errs.payments}</div>}
            <Button size="sm" variant="ghost" icon={<Plus className="h-3.5 w-3.5" />} onClick={() => setPays([...pays, { date: '', amount: '' }])}>Add payment</Button>
          </div>
          <Button variant="primary" className="w-full" icon={<Calculator className="h-4 w-4" />} loading={m.isPending} onClick={run}>Calculate</Button>
          <p className="text-2xs text-slate-500">Uses approved rates from the rate master and the part-month basis setting. Nothing is saved.</p>
        </div>
      </Card>
      <Card title="Result" className="lg:col-span-2" bodyClass="p-0">
        {m.error && <ErrorBox error={m.error} />}
        {!res && !m.error && <div className="p-6 text-sm text-slate-500">Enter inputs and press Calculate.</div>}
        {res && (
          <>
            <div className="grid grid-cols-3 gap-2 border-b border-slate-100 p-3 dark:border-slate-800">
              <div><div className="text-xs text-slate-500">Interest</div><div className="num font-display text-xl font-semibold">{formatINR(res.total)}</div></div>
              <div><div className="text-xs text-slate-500">Days late</div><div className="num font-display text-xl font-semibold">{res.days}</div></div>
              <div><div className="text-xs text-slate-500">Basis · rates</div><div className="text-sm font-medium">{res.basis} · {[...new Set(res.slices.map((s) => formatPct(s.annual_rate)))].join(' → ') || '—'}</div></div>
            </div>
            <SlicesTable slices={res.slices} />
          </>
        )}
      </Card>
    </div>
  );
}
