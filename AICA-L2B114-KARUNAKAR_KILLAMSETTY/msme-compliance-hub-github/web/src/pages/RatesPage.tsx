import { useEffect, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Plus, Lock, Check, X, Save } from 'lucide-react';
import { z } from 'zod';
import { approveRate, listRates, listSettings, saveRate, updateSetting } from '@/api/rates';
import type { AppSetting, RateMaster } from '@/api/types';
import { Button, Card, DataTable, ErrorBox, Field, Input, Modal, PageHeader, Select, Spinner, StatusPill, Textarea, type ColumnDef, useToast } from '@/components/ui';
import { HelpLink } from '@/context/HelpContext';
import { useAuth } from '@/context/AuthContext';
import { formatDate, formatDateTime, formatNum, formatPct } from '@/lib/format';

export default function RatesPage() {
  const { can, me } = useAuth();
  const qc = useQueryClient();
  const { toast, error } = useToast();
  const [open, setOpen] = useState(false);
  const [decide, setDecide] = useState<{ rate: RateMaster; approve: boolean } | null>(null);
  const [note, setNote] = useState('');
  const q = useQuery({ queryKey: ['rates'], queryFn: listRates });
  const dec = useMutation({
    mutationFn: (d: { id: number; approve: boolean }) => approveRate(d.id, d.approve, note),
    onSuccess: (_r, d) => {
      toast(d.approve ? 'Rate approved' : 'Rate rejected');
      setDecide(null);
      setNote('');
      void qc.invalidateQueries({ queryKey: ['rates'] });
    },
    onError: error,
  });

  const columns: ColumnDef<RateMaster>[] = [
    { header: 'Effective from', accessorKey: 'effective_from', cell: ({ getValue }) => <span className="num whitespace-nowrap font-medium">{formatDate(getValue<string>())}</span> },
    { header: 'To', accessorKey: 'effective_to', cell: ({ getValue }) => <span className="num whitespace-nowrap">{formatDate(getValue<string>())}</span> },
    { header: 'Repo %', accessorKey: 'repo_rate', meta: { align: 'right' }, cell: ({ getValue }) => formatNum(getValue<number>(), 2) },
    { header: 'MSF spread', accessorKey: 'msf_spread', meta: { align: 'right' }, cell: ({ getValue }) => formatNum(getValue<number>(), 2) },
    { header: 'Bank rate %', accessorKey: 'bank_rate', meta: { align: 'right' }, cell: ({ getValue }) => formatNum(getValue<number>(), 2) },
    { header: 'Multiplier', accessorKey: 'multiplier', meta: { align: 'right' } },
    { header: 'MSME rate % p.a.', accessorKey: 'msme_rate', meta: { align: 'right' }, cell: ({ getValue }) => <b>{formatNum(getValue<number>(), 2)}</b> },
    { header: 'Reference', accessorKey: 'reference', cell: ({ getValue }) => <span className="text-xs">{getValue<string>() ?? '—'}</span> },
    { header: 'Status', accessorKey: 'status', cell: ({ getValue }) => <StatusPill value={getValue<string>()} /> },
    { header: 'Locked', accessorKey: 'locked', cell: ({ getValue }) => (getValue<boolean>() ? <span className="inline-flex items-center gap-1 text-xs"><Lock className="h-3 w-3" /> used in frozen run</span> : <span className="text-xs text-slate-400">No</span>) },
    {
      id: 'act',
      header: '',
      cell: ({ row: { original: r } }) =>
        can('rateApprove') && r.status === 'PENDING' ? (
          <div className="flex gap-1">
            <Button size="sm" variant="success" disabled={r.created_by === me?.id} title={r.created_by === me?.id ? 'Approver must differ from maker' : 'Approve'} icon={<Check className="h-3.5 w-3.5" />} onClick={() => setDecide({ rate: r, approve: true })}>Approve</Button>
            <Button size="sm" variant="danger" icon={<X className="h-3.5 w-3.5" />} onClick={() => setDecide({ rate: r, approve: false })}>Reject</Button>
          </div>
        ) : null,
    },
  ];

  return (
    <div>
      <PageHeader
        title={<span className="inline-flex items-center gap-2">Interest rate master <HelpLink helpKey="rate.multiplier" /></span>}
        sub="MSME rate = bank rate × multiplier (Sec 16: three times the RBI bank rate). Maker-checker; rows used in frozen runs are locked."
        actions={can('rateSave') && <Button variant="primary" icon={<Plus className="h-4 w-4" />} onClick={() => setOpen(true)}>New rate</Button>}
      />
      <Card bodyClass="p-0">
        <DataTable data={q.data} columns={columns} loading={q.isLoading} error={q.error} onRetry={() => q.refetch()} />
      </Card>
      {q.data && (
        <div className="mt-1 text-2xs text-slate-500">
          {q.data.map((r) => r.created_by && `#${r.id} by ${r.created_by}${r.approved_by ? `, decided by ${r.approved_by} ${formatDateTime(r.approved_at)}` : ''}`).filter(Boolean).join(' · ')}
        </div>
      )}
      <SettingsPanel />
      {open && <NewRateModal onClose={() => setOpen(false)} />}
      <Modal
        open={!!decide}
        onClose={() => setDecide(null)}
        title={decide?.approve ? `Approve rate from ${formatDate(decide.rate.effective_from)}` : 'Reject rate'}
        footer={<><Button onClick={() => setDecide(null)}>Cancel</Button><Button variant={decide?.approve ? 'success' : 'danger'} loading={dec.isPending} onClick={() => decide && dec.mutate({ id: decide.rate.id, approve: decide.approve })}>{decide?.approve ? 'Approve' : 'Reject'}</Button></>}
      >
        {decide && <p className="mb-2 text-sm">MSME rate <b>{formatPct(decide.rate.msme_rate)}</b> (bank {formatPct(decide.rate.bank_rate)} × {decide.rate.multiplier}).</p>}
        <label className="label">Note</label>
        <Textarea rows={2} value={note} onChange={(e) => setNote(e.target.value)} />
      </Modal>
    </div>
  );
}

const rateSchema = z.object({
  effective_from: z.string().regex(/^\d{4}-\d{2}-\d{2}$/, 'Required'),
  repo_rate: z.number().min(0).max(30),
  msf_spread: z.number().min(0).max(5),
  bank_rate: z.number().min(0).max(35),
  multiplier: z.number().positive().max(10),
  reference: z.string().max(500).nullable(),
});

function NewRateModal({ onClose }: { onClose: () => void }) {
  const qc = useQueryClient();
  const { toast, error } = useToast();
  const [v, setV] = useState({ effective_from: '', repo: '5.50', spread: '0.25', bank: '5.75', mult: '3', reference: '' });
  const [bankTouched, setBankTouched] = useState(false);
  const [errs, setErrs] = useState<Record<string, string>>({});
  useEffect(() => {
    if (!bankTouched) {
      const b = Number(v.repo) + Number(v.spread);
      if (Number.isFinite(b)) setV((x) => ({ ...x, bank: b.toFixed(2) }));
    }
  }, [v.repo, v.spread, bankTouched]);
  const preview = Number(v.bank) * Number(v.mult);
  const m = useMutation({
    mutationFn: saveRate,
    onSuccess: (id) => {
      toast(`Rate #${id} saved – pending approval`);
      void qc.invalidateQueries({ queryKey: ['rates'] });
      onClose();
    },
    onError: error,
  });
  const submit = () => {
    const r = rateSchema.safeParse({ effective_from: v.effective_from, repo_rate: Number(v.repo), msf_spread: Number(v.spread), bank_rate: Number(v.bank), multiplier: Number(v.mult), reference: v.reference || null });
    if (!r.success) {
      setErrs(Object.fromEntries(r.error.issues.map((i) => [String(i.path[0]), i.message])));
      return;
    }
    setErrs({});
    m.mutate({ ...r.data, bank_rate: bankTouched ? r.data.bank_rate : null });
  };
  return (
    <Modal open onClose={onClose} title="New rate (maker)" footer={<><Button onClick={onClose}>Cancel</Button><Button variant="primary" loading={m.isPending} onClick={submit}>Save for approval</Button></>}>
      <div className="grid grid-cols-2 gap-3">
        <Field label="Effective from" error={errs.effective_from} hint="MPC decision effective date"><Input type="date" value={v.effective_from} onChange={(e) => setV({ ...v, effective_from: e.target.value })} /></Field>
        <Field label="Repo rate %" error={errs.repo_rate}><Input inputMode="decimal" value={v.repo} onChange={(e) => setV({ ...v, repo: e.target.value })} /></Field>
        <Field label="MSF spread %" error={errs.msf_spread} hint="0.25 default"><Input inputMode="decimal" value={v.spread} onChange={(e) => setV({ ...v, spread: e.target.value })} /></Field>
        <Field label={<span className="inline-flex items-center gap-1">Bank rate % <HelpLink helpKey="rate.bank_rate" /></span>} error={errs.bank_rate} hint={bankTouched ? <button type="button" className="underline" onClick={() => setBankTouched(false)}>reset to repo + spread</button> : 'auto = repo + spread (editable)'}>
          <Input inputMode="decimal" value={v.bank} onChange={(e) => { setBankTouched(true); setV({ ...v, bank: e.target.value }); }} />
        </Field>
        <Field label={<span className="inline-flex items-center gap-1">Multiplier <HelpLink helpKey="rate.multiplier" /></span>} error={errs.multiplier}><Input inputMode="decimal" value={v.mult} onChange={(e) => setV({ ...v, mult: e.target.value })} /></Field>
        <div className="rounded-md bg-brand-50 p-2.5 dark:bg-brand-600/10">
          <div className="text-xs text-slate-600 dark:text-slate-300">MSME rate preview</div>
          <div className="num font-display text-2xl font-semibold">{Number.isFinite(preview) ? formatPct(preview) : '—'}</div>
          <div className="text-2xs text-slate-500">bank × multiplier, p.a.</div>
        </div>
        <Field label="Reference (RBI release / MPC statement)" className="col-span-2"><Input value={v.reference} onChange={(e) => setV({ ...v, reference: e.target.value })} /></Field>
      </div>
    </Modal>
  );
}

const KNOWN: Record<string, { type: 'enum' | 'int' | 'bool' | 'text'; options?: string[] }> = {
  part_month_basis: { type: 'enum', options: ['CALENDAR', 'DAYS_30'] },
  interest_base: { type: 'text' },
  default_credit_days: { type: 'int' },
  max_credit_days: { type: 'int' },
  alert_window_days: { type: 'int' },
  exclude_pre_registration: { type: 'bool' },
};

function SettingsPanel() {
  const { can } = useAuth();
  const q = useQuery({ queryKey: ['settings'], queryFn: listSettings });
  return (
    <Card title={<span className="inline-flex items-center gap-1">Calculation parameters <HelpLink helpKey="interest.calc" /></span>} className="mt-4" bodyClass="p-0">
      {q.isLoading && <Spinner />}
      {q.error && <ErrorBox error={q.error} />}
      <table className="tbl w-full text-sm">
        <thead><tr><th>Key</th><th>Value</th><th>Description</th>{can('settingUpdate') && <th />}</tr></thead>
        <tbody>{(q.data ?? []).map((s) => <SettingRow key={s.key} s={s} editable={can('settingUpdate')} />)}</tbody>
      </table>
    </Card>
  );
}

function SettingRow({ s, editable }: { s: AppSetting; editable: boolean }) {
  const qc = useQueryClient();
  const { toast, error } = useToast();
  const def = KNOWN[s.key] ?? { type: typeof s.value === 'number' ? 'int' : typeof s.value === 'boolean' ? 'bool' : typeof s.value === 'string' ? 'text' : 'json' };
  const initial = def.type === 'text' || def.type === 'enum' ? String(s.value ?? '') : JSON.stringify(s.value);
  const [val, setVal] = useState(initial);
  const m = useMutation({
    mutationFn: () => {
      let parsed: unknown = val;
      if (def.type === 'int') parsed = Number(val);
      else if (def.type === 'bool') parsed = val === 'true';
      else if (def.type !== 'text' && def.type !== 'enum') parsed = JSON.parse(val);
      if (def.type === 'int' && !Number.isFinite(parsed as number)) throw new Error('Enter a number');
      return updateSetting(s.key, parsed);
    },
    onSuccess: () => { toast(`Saved ${s.key}`); void qc.invalidateQueries({ queryKey: ['settings'] }); },
    onError: error,
  });
  const input =
    def.type === 'enum' ? <Select className="h-8 py-0" value={val} onChange={(e) => setVal(e.target.value)} options={def.options ?? []} disabled={!editable} />
    : def.type === 'bool' ? <Select className="h-8 py-0" value={val} onChange={(e) => setVal(e.target.value)} options={['true', 'false']} disabled={!editable} />
    : <Input className="h-8 py-0" value={val} onChange={(e) => setVal(e.target.value)} disabled={!editable} inputMode={def.type === 'int' ? 'numeric' : undefined} />;
  return (
    <tr>
      <td className="font-mono text-xs">{s.key}</td>
      <td className="w-56">{input}</td>
      <td className="text-xs text-slate-500">{s.description}</td>
      {editable && <td><Button size="sm" disabled={val === initial} loading={m.isPending} icon={<Save className="h-3.5 w-3.5" />} onClick={() => m.mutate()}>Save</Button></td>}
    </tr>
  );
}
