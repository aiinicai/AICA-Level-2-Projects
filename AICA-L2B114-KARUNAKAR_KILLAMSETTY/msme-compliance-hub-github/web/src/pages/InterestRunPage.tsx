import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useNavigate, useParams } from 'react-router-dom';
import { ArrowLeft, Download, Send, CheckCircle2, XCircle } from 'lucide-react';
import { decideRun, getRun, listRunItems, submitRun } from '@/api/interest';
import type { InterestRunItem } from '@/api/types';
import { Button, Card, DataTable, ErrorBox, KV, Modal, PageHeader, Spinner, StatusPill, Textarea, type ColumnDef, useToast } from '@/components/ui';
import { HelpLink } from '@/context/HelpContext';
import { useAuth } from '@/context/AuthContext';
import { formatDate, formatDateTime, formatINR, formatNum } from '@/lib/format';
import { exportToExcel } from '@/lib/excel';

const STEPS = ['Select period', 'Data check', 'Calculate', 'Review', 'Approve & freeze', 'Post accrual to SAP'];

export default function InterestRunPage() {
  const { id = '' } = useParams();
  const runId = Number(id);
  const nav = useNavigate();
  const { can, me } = useAuth();
  const qc = useQueryClient();
  const { toast, error } = useToast();
  const [decide, setDecide] = useState<null | boolean>(null);
  const [note, setNote] = useState('');
  const run = useQuery({ queryKey: ['run', runId], queryFn: () => getRun(runId) });
  const items = useQuery({ queryKey: ['run-items', runId], queryFn: () => listRunItems(runId) });
  const inval = () => {
    void qc.invalidateQueries({ queryKey: ['run', runId] });
    void qc.invalidateQueries({ queryKey: ['runs'] });
  };
  const submit = useMutation({ mutationFn: () => submitRun(runId), onSuccess: () => { toast('Submitted for approval'); inval(); }, onError: error });
  const dec = useMutation({
    mutationFn: (approve: boolean) => decideRun(runId, approve, note),
    onSuccess: (_d, approve) => { toast(approve ? 'Run frozen' : 'Run rejected'); setDecide(null); setNote(''); inval(); },
    onError: error,
  });

  if (run.isLoading) return <Spinner />;
  if (run.error) return <ErrorBox error={run.error} />;
  const r = run.data;
  if (!r) return <div className="p-4 text-sm">Run not found.</div>;
  const list = items.data ?? [];
  const totals = {
    items: r.totals?.items ?? list.length,
    principal: r.totals?.principal_delayed ?? list.reduce((s, i) => s + Number(i.principal), 0),
    period: r.totals?.interest_period ?? list.reduce((s, i) => s + Number(i.interest_period), 0),
    cum: r.totals?.interest_cumulative ?? list.reduce((s, i) => s + Number(i.interest_cumulative), 0),
  };
  const step = r.status === 'DRAFT' ? 3 : r.status === 'SUBMITTED' ? 4 : r.status === 'FROZEN' ? 5 : 3;
  const isMaker = r.created_by === me?.id || r.submitted_by === me?.id;

  const cols: ColumnDef<InterestRunItem>[] = [
    { header: 'Doc', accessorKey: 'doc_no', cell: ({ row: { original: i } }) => <button className="text-brand-600 hover:underline" onClick={() => nav(`/invoices/${i.invoice_id}`)}>{i.doc_no ?? i.invoice_id}</button> },
    { header: 'Vendor', accessorKey: 'vendor_name' },
    { header: 'Appointed day', accessorKey: 'appointed_day', cell: ({ getValue }) => formatDate(getValue<string>()) },
    { header: 'Paid / as on', accessorKey: 'end_date', cell: ({ getValue }) => formatDate(getValue<string>()) },
    { header: 'Principal', accessorKey: 'principal', meta: { align: 'right' }, cell: ({ getValue }) => formatINR(getValue<number>(), { symbol: false }) },
    { header: 'Slices', accessorKey: 'rates', cell: ({ getValue }) => <span className="text-xs text-slate-500">{getValue<string>()}</span> },
    { header: 'Interest (period)', accessorKey: 'interest_period', meta: { align: 'right' }, cell: ({ getValue }) => formatINR(getValue<number>(), { symbol: false }) },
    { header: 'Interest (cum.)', accessorKey: 'interest_cumulative', meta: { align: 'right' }, cell: ({ getValue }) => formatINR(getValue<number>(), { symbol: false }) },
  ];

  return (
    <div>
      <PageHeader
        title={
          <span className="flex items-center gap-2">
            <button onClick={() => nav('/interest')} className="rounded p-1 hover:bg-slate-100 dark:hover:bg-slate-800" aria-label="Back"><ArrowLeft className="h-4 w-4" /></button>
            Interest run #{r.id} · {r.run_type} <StatusPill value={r.status} /> <HelpLink helpKey="interest.run" />
          </span>
        }
        sub={`${r.company_code} · ${formatDate(r.period_from)} → ${formatDate(r.period_to)}`}
        actions={
          <>
            <Button icon={<Download className="h-4 w-4" />} onClick={() => exportToExcel(`interest_run_${r.id}`, cols.map((c) => ({ key: (c as { accessorKey?: string }).accessorKey ?? '', label: String(c.header) })).filter((c) => c.key), list as unknown as Record<string, unknown>[], { meta: { run_id: r.id, run_type: r.run_type, company_code: r.company_code, period_from: r.period_from, period_to: r.period_to, status: r.status }, summary: totals })}>
              Export working
            </Button>
            {can('runCreate') && (r.status === 'DRAFT' || r.status === 'REJECTED') && (
              <Button variant="primary" icon={<Send className="h-4 w-4" />} loading={submit.isPending} onClick={() => submit.mutate()}>Submit for freeze</Button>
            )}
            {can('runDecide') && r.status === 'SUBMITTED' && (
              <>
                <Button variant="success" icon={<CheckCircle2 className="h-4 w-4" />} disabled={isMaker} title={isMaker ? 'Maker cannot approve' : undefined} onClick={() => setDecide(true)}>Approve & freeze</Button>
                <Button variant="danger" icon={<XCircle className="h-4 w-4" />} onClick={() => setDecide(false)}>Reject</Button>
              </>
            )}
          </>
        }
      />
      <ol className="mb-3 flex flex-wrap gap-1 text-xs">
        {STEPS.map((s, i) => (
          <li key={s} className={`rounded-full px-2.5 py-1 ${i < step ? 'bg-emerald-100 text-emerald-800 dark:bg-emerald-500/15 dark:text-emerald-300' : i === step ? 'bg-brand-600 text-white' : 'bg-slate-100 text-slate-500 dark:bg-slate-800'}`}>
            {i + 1} {s}
          </li>
        ))}
      </ol>
      <div className="mb-3 grid grid-cols-2 gap-3 md:grid-cols-4">
        {[
          ['Items in scope', formatNum(totals.items)],
          ['Principal delayed', formatINR(totals.principal)],
          ['Interest this period', formatINR(totals.period)],
          ['Interest cumulative', formatINR(totals.cum)],
        ].map(([l, v]) => (
          <div key={l} className="rounded-lg border border-slate-200 bg-white p-3 dark:border-slate-800 dark:bg-slate-900">
            <div className="text-xs text-slate-500">{l}</div>
            <div className="num mt-1 font-display text-lg font-semibold">{v}</div>
          </div>
        ))}
      </div>
      <Card bodyClass="p-0">
        <DataTable data={list} columns={cols} loading={items.isLoading} error={items.error} />
      </Card>
      <Card title="Audit" className="mt-3">
        <KV
          cols={3}
          items={[
            ['Created', formatDateTime(r.created_at)],
            ['Submitted', formatDateTime(r.submitted_at)],
            ['Decided', formatDateTime(r.decided_at)],
            ['Decision note', r.decision_note ?? '—'],
          ]}
        />
        <p className="mt-2 text-2xs text-slate-500">Accrual entry: Dr Interest on MSME dues (non-deductible) · Cr Interest payable – MSME, by company code / profit centre.</p>
      </Card>
      <Modal
        open={decide !== null}
        onClose={() => setDecide(null)}
        title={decide ? 'Approve & freeze run' : 'Reject run'}
        footer={<><Button onClick={() => setDecide(null)}>Cancel</Button><Button variant={decide ? 'success' : 'danger'} loading={dec.isPending} onClick={() => dec.mutate(!!decide)}>{decide ? 'Approve & freeze' : 'Reject'}</Button></>}
      >
        <label className="label">Note {decide ? '(optional)' : '(reason)'}</label>
        <Textarea rows={3} value={note} onChange={(e) => setNote(e.target.value)} />
      </Modal>
    </div>
  );
}
