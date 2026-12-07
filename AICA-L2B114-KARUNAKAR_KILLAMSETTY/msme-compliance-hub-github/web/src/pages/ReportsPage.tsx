import { useEffect, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Download, Play, Snowflake, Eye } from 'lucide-react';
import { freezeReport, listSnapshots, runReport } from '@/api/reports';
import type { ReportResult, ReportSnapshot } from '@/api/types';
import { Button, Card, ErrorBox, Field, Input, Modal, PageHeader, Select, Spinner, StatusPill, useToast } from '@/components/ui';
import { HelpLink } from '@/context/HelpContext';
import { useAuth } from '@/context/AuthContext';
import { useCompanies } from '@/lib/useRefData';
import { useUrlState } from '@/lib/useUrlState';
import { REPORTS, defaultParams, fyOptions, halfOptions, type ReportDef } from '@/lib/reports';
import { formatDate, formatDateTime, formatINR, formatNum, formatPct, humanize } from '@/lib/format';
import { exportToExcel } from '@/lib/excel';

function fmtCell(v: unknown, type?: string): string {
  if (v === null || v === undefined || v === '') return '—';
  switch (type) {
    case 'amount': return formatINR(v as number, { symbol: false, decimals: true });
    case 'number': return formatNum(v as number, Number.isInteger(Number(v)) ? 0 : 2);
    case 'int': return formatNum(v as number);
    case 'percent': return formatPct(v as number);
    case 'date': return formatDate(String(v));
    default: return typeof v === 'object' ? JSON.stringify(v) : String(v);
  }
}
const isNumType = (t?: string) => ['amount', 'number', 'int', 'percent'].includes(t ?? '');

export function ReportView({ r }: { r: ReportResult }) {
  const summary = Object.entries(r.summary ?? {});
  return (
    <div>
      {summary.length > 0 && (
        <div className="grid grid-cols-2 gap-2 border-b border-slate-100 p-3 sm:grid-cols-4 dark:border-slate-800">
          {summary.map(([k, v]) => (
            <div key={k}>
              <div className="text-2xs uppercase tracking-wide text-slate-500">{humanize(k)}</div>
              <div className="num font-semibold">{typeof v === 'number' ? (Math.abs(v) >= 1000 ? formatINR(v) : formatNum(v, Number.isInteger(v) ? 0 : 2)) : String(v ?? '—')}</div>
            </div>
          ))}
        </div>
      )}
      <div className="max-h-[60vh] overflow-auto">
        <table className="tbl w-full text-sm">
          <thead>
            <tr>{r.columns.map((c) => <th key={c.key} className={isNumType(c.type) ? 'text-right' : ''}>{c.label}</th>)}</tr>
          </thead>
          <tbody>
            {r.rows.map((row, i) => (
              <tr key={i}>
                {r.columns.map((c) => (
                  <td key={c.key} className={isNumType(c.type) ? 'num text-right' : ''}>{fmtCell(row[c.key], c.type)}</td>
                ))}
              </tr>
            ))}
            {r.rows.length === 0 && <tr><td colSpan={r.columns.length || 1} className="text-center text-slate-500">No rows.</td></tr>}
          </tbody>
        </table>
      </div>
      {r.notes?.length > 0 && (
        <ul className="list-disc space-y-0.5 border-t border-slate-100 p-3 pl-7 text-xs text-slate-600 dark:border-slate-800 dark:text-slate-400">
          {r.notes.map((n, i) => <li key={i}>{n}</li>)}
        </ul>
      )}
    </div>
  );
}

function exportReport(r: ReportResult) {
  exportToExcel(`${r.report_code}_${new Date().toISOString().slice(0, 10)}`, r.columns, r.rows, {
    meta: { report: r.title, report_code: r.report_code, generated_at: r.generated_at, ...Object.fromEntries(Object.entries(r.params ?? {}).map(([k, v]) => [`param_${k}`, v])) },
    summary: r.summary,
    notes: r.notes,
  });
}

export default function ReportsPage() {
  const [f, set] = useUrlState(['code'] as const);
  const def = REPORTS.find((r) => r.code === f.code) ?? REPORTS[0];
  const companies = useCompanies();
  const { can } = useAuth();
  const qc = useQueryClient();
  const { toast, error } = useToast();
  const [params, setParams] = useState<Record<string, string>>({});
  const [result, setResult] = useState<ReportResult | null>(null);
  const [view, setView] = useState<ReportSnapshot | null>(null);
  const defaultCompany = companies.data?.[0]?.company_code ?? '';

  useEffect(() => {
    setParams(defaultParams(def, defaultCompany));
    setResult(null);
  }, [def, defaultCompany]);

  const cleanParams = () => {
    const out: Record<string, unknown> = {};
    for (const p of def.params) {
      const v = params[p.key];
      if (v === '' || v === undefined) continue;
      out[p.key] = p.type === 'number' ? Number(v) : v;
    }
    return out;
  };
  const missing = def.params.filter((p) => !p.optional && !params[p.key]);

  const run = useMutation({ mutationFn: () => runReport(def.code, cleanParams()), onSuccess: setResult, onError: error });
  const freeze = useMutation({
    mutationFn: () => freezeReport(def.code, cleanParams()),
    onSuccess: (id) => {
      toast(`Snapshot #${id} saved`);
      void qc.invalidateQueries({ queryKey: ['snapshots'] });
    },
    onError: error,
  });
  const snaps = useQuery({ queryKey: ['snapshots', def.code], queryFn: () => listSnapshots(def.code) });

  return (
    <div>
      <PageHeader title={<span className="inline-flex items-center gap-2">Reports & disclosures <HelpLink helpKey="reports" /></span>} sub="Run, export to Excel and freeze statutory reports. Frozen snapshots keep the data used." />
      <div className="grid grid-cols-1 gap-3 lg:grid-cols-4">
        <Card title="Reports" bodyClass="p-1">
          <ul>
            {REPORTS.map((r) => (
              <li key={r.code}>
                <button onClick={() => set({ code: r.code })} className={`w-full rounded-md px-2.5 py-1.5 text-left text-sm ${r.code === def.code ? 'bg-brand-50 font-semibold text-brand-700 dark:bg-brand-600/15 dark:text-brand-100' : 'hover:bg-slate-50 dark:hover:bg-slate-800'}`}>
                  {r.title}
                  <div className="text-2xs font-normal text-slate-500">{r.law}</div>
                </button>
              </li>
            ))}
          </ul>
        </Card>
        <div className="space-y-3 lg:col-span-3">
          <Card title={<span className="inline-flex items-center gap-1">{def.title} <HelpLink helpKey={def.helpKey} /></span>}>
            <ParamForm def={def} params={params} setParams={setParams} companies={(companies.data ?? []).map((c) => ({ value: c.company_code, label: `${c.company_code} · ${c.name}` }))} />
            <div className="mt-3 flex flex-wrap gap-2">
              <Button variant="primary" icon={<Play className="h-4 w-4" />} loading={run.isPending} disabled={missing.length > 0} onClick={() => run.mutate()}>Run</Button>
              <Button icon={<Download className="h-4 w-4" />} disabled={!result} onClick={() => result && exportReport(result)}>Export Excel</Button>
              {(can('reportFreeze') || can('reportDraft')) && (
                <Button icon={<Snowflake className="h-4 w-4" />} loading={freeze.isPending} disabled={missing.length > 0} onClick={() => freeze.mutate()} title={can('reportFreeze') ? 'Freeze snapshot' : 'ADMIN creates a DRAFT snapshot; APPROVER freezes'}>
                  {can('reportFreeze') ? 'Freeze' : 'Save draft snapshot'}
                </Button>
              )}
            </div>
          </Card>
          {run.isPending && <Spinner label="Running report…" />}
          {!!run.error && <ErrorBox error={run.error} />}
          {result && (
            <Card title={result.title} actions={<span className="text-2xs text-slate-500">Generated {formatDateTime(result.generated_at)}</span>} bodyClass="p-0">
              <ReportView r={result} />
            </Card>
          )}
          <Card title="Snapshots" bodyClass="p-0">
            {snaps.isLoading && <Spinner />}
            {snaps.error && <ErrorBox error={snaps.error} />}
            <table className="tbl w-full text-sm">
              <thead><tr><th>#</th><th>Params</th><th>Status</th><th>Created</th><th>Frozen</th><th /></tr></thead>
              <tbody>
                {(snaps.data ?? []).map((s) => (
                  <tr key={s.id}>
                    <td className="num">{s.id}</td>
                    <td className="text-xs">{Object.entries(s.params ?? {}).map(([k, v]) => `${k}=${String(v)}`).join(', ')}</td>
                    <td><StatusPill value={s.status} /></td>
                    <td className="whitespace-nowrap text-xs">{formatDateTime(s.created_at)}</td>
                    <td className="whitespace-nowrap text-xs">{formatDateTime(s.frozen_at)}</td>
                    <td><Button size="sm" variant="ghost" icon={<Eye className="h-3.5 w-3.5" />} disabled={!s.data} onClick={() => setView(s)}>View</Button></td>
                  </tr>
                ))}
                {snaps.data?.length === 0 && <tr><td colSpan={6} className="text-center text-slate-500">No snapshots for this report.</td></tr>}
              </tbody>
            </table>
          </Card>
        </div>
      </div>
      <Modal open={!!view} onClose={() => setView(null)} width="max-w-5xl" title={view ? `Snapshot #${view.id} · ${view.report_code} · ${view.status}` : ''} footer={view?.data ? <Button icon={<Download className="h-4 w-4" />} onClick={() => view.data && exportReport(view.data)}>Export Excel</Button> : undefined}>
        {view?.data && Array.isArray(view.data.columns) ? <ReportView r={view.data} /> : <pre className="max-h-[60vh] overflow-auto text-xs">{JSON.stringify(view?.data, null, 2)}</pre>}
      </Modal>
    </div>
  );
}

function ParamForm({ def, params, setParams, companies }: { def: ReportDef; params: Record<string, string>; setParams: (p: Record<string, string>) => void; companies: { value: string; label: string }[] }) {
  return (
    <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
      {def.params.map((p) => {
        const v = params[p.key] ?? '';
        const on = (val: string) => setParams({ ...params, [p.key]: val });
        let input;
        if (p.type === 'company') input = <Select value={v} onChange={(e) => on(e.target.value)} options={companies} />;
        else if (p.type === 'half') input = <Select value={v} onChange={(e) => on(e.target.value)} options={halfOptions().map((h) => ({ value: h, label: `${h} (${h.endsWith('H1') ? 'Apr–Sep' : 'Oct–Mar'})` }))} />;
        else if (p.type === 'fy') input = <Select value={v} onChange={(e) => on(e.target.value)} options={fyOptions()} />;
        else if (p.type === 'date') input = <Input type="date" value={v} onChange={(e) => on(e.target.value)} />;
        else input = <Input inputMode="decimal" value={v} onChange={(e) => on(e.target.value)} placeholder={p.optional ? 'optional' : ''} />;
        return <Field key={p.key} label={`${p.label}${p.optional ? '' : ' *'}`} hint={p.help}>{input}</Field>;
      })}
    </div>
  );
}
