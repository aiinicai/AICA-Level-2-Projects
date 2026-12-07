import { useCallback, useState } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { FileSpreadsheet, Download, UploadCloud, CheckCircle2, AlertTriangle, Eye, RotateCcw } from 'lucide-react';
import { importFeed, listBatches, listImportErrors, retryImportErrors } from '@/api/imports';
import type { ImportBatch, ImportResult } from '@/api/types';
import { Button, Card, DataTable, ErrorBox, Modal, PageHeader, Pill, Select, Spinner, StatusPill, type ColumnDef, useToast, errorMessage } from '@/components/ui';
import { useAuth } from '@/context/AuthContext';
import { FEEDS, CHUNK_SIZE } from '@/lib/feeds';
import { MDM_FEEDS } from '@/lib/roles';
import { parseFile, downloadTemplate, type ParsedSheet } from '@/lib/excel';
import { formatDateTime, formatINR, formatNum } from '@/lib/format';

export default function UploadsPage() {
  const { can, role } = useAuth();
  const allowedFeeds = FEEDS.filter((f) => role !== 'MDM' || MDM_FEEDS.includes(f.code));
  const [feedCode, setFeedCode] = useState(allowedFeeds[0]?.code ?? FEEDS[0].code);
  const feed = FEEDS.find((f) => f.code === feedCode)!;
  const [file, setFile] = useState<File | null>(null);
  const [parsed, setParsed] = useState<ParsedSheet | null>(null);
  const [parseErr, setParseErr] = useState<string | null>(null);
  const [drag, setDrag] = useState(false);
  const [progress, setProgress] = useState<{ done: number; total: number } | null>(null);
  const [result, setResult] = useState<(ImportResult & { batch_ids: number[]; failed_chunks: string[]; file_name: string; feed: string; posted_at: string }) | null>(null);
  const [errBatch, setErrBatch] = useState<ImportBatch | null>(null);
  const qc = useQueryClient();
  const { toast } = useToast();
  const history = useQuery({ queryKey: ['batches'], queryFn: listBatches });
  const [retryAll, setRetryAll] = useState(false);
  async function doRetryAll() {
    setRetryAll(true);
    let fixed = 0;
    let still = 0;
    try {
      // oldest first, so invoices are in place before the payments that refer to them
      const failed = [...(history.data ?? [])].filter((b) => (b.error_count ?? 0) > 0).sort((a, b) => a.id - b.id);
      for (const b of failed) {
        const r = await retryImportErrors(b.id);
        fixed += r.fixed;
        still += r.still_failing;
      }
      toast(still ? `${fixed} row(s) fixed, ${still} still failing` : `All ${fixed} failed row(s) fixed`, still ? 'error' : 'success');
    } catch (e) {
      toast(errorMessage(e), 'error');
    } finally {
      setRetryAll(false);
      void qc.invalidateQueries({ queryKey: ['batches'] });
    }
  }

  const onFile = useCallback(async (f: File) => {
    setFile(f);
    setParsed(null);
    setResult(null);
    setParseErr(null);
    if (!/\.(xlsx|xls|csv)$/i.test(f.name)) {
      setParseErr('Please choose an .xlsx, .xls or .csv file.');
      return;
    }
    try {
      setParsed(await parseFile(f));
    } catch (e) {
      setParseErr(errorMessage(e));
    }
  }, []);

  const missing = parsed ? feed.required.filter((c) => !parsed.keys.includes(c)) : [];
  const known = new Set([...feed.required, ...feed.optional]);
  const unknown = parsed ? parsed.keys.filter((k) => k && !known.has(k) && !(feed.code === 'UDYAM_BATCH' && /^\d{4}_\d{2}_classification_(type|date)$/.test(k))) : [];

  async function upload() {
    if (!parsed || !file) return;
    const total = Math.ceil(parsed.rows.length / CHUNK_SIZE);
    const agg = { batch_id: 0, row_count: 0, inserted: 0, updated: 0, error_count: 0, errors: [] as { row_no: number; message: string }[], batch_ids: [] as number[], failed_chunks: [] as string[], file_name: file.name, feed: feed.code, posted_at: new Date().toLocaleString('en-IN') };
    setProgress({ done: 0, total });
    for (let i = 0; i < total; i++) {
      const chunk = parsed.rows.slice(i * CHUNK_SIZE, (i + 1) * CHUNK_SIZE);
      const offset = i * CHUNK_SIZE;
      try {
        const r = await importFeed(feed.code, chunk, total > 1 ? `${file.name} [part ${i + 1}/${total}]` : file.name);
        agg.batch_id = r.batch_id;
        agg.batch_ids.push(r.batch_id);
        agg.row_count += r.row_count;
        agg.inserted += r.inserted;
        agg.updated += r.updated;
        agg.error_count += r.error_count;
        // server row_no is relative to the chunk -> make it relative to the file (data row 1 = sheet row 2)
        agg.errors.push(...(r.errors ?? []).map((e) => ({ row_no: e.row_no + offset, message: e.message })));
      } catch (e) {
        agg.failed_chunks.push(`Rows ${offset + 1}–${offset + chunk.length}: ${errorMessage(e)}`);
      }
      setProgress({ done: i + 1, total });
    }
    setResult(agg);
    setProgress(null);
    if (agg.failed_chunks.length === 0) {
      // posted: clear the file so it cannot be posted twice by mistake (re-posting is harmless but confusing)
      setParsed(null);
      setFile(null);
    }
    void qc.invalidateQueries({ queryKey: ['batches'] });
    toast(agg.failed_chunks.length ? 'Upload finished with failed parts' : 'Upload finished', agg.failed_chunks.length ? 'error' : 'success');
  }

  const cols: ColumnDef<ImportBatch>[] = [
    { header: '#', accessorKey: 'id' },
    { header: 'Feed', accessorKey: 'feed' },
    { header: 'File / source', id: 'src', cell: ({ row: { original: b } }) => <span className="text-xs">{b.file_name ?? '—'} <Pill tone={b.source === 'ODATA' ? 'blue' : 'grey'}>{b.source}</Pill></span> },
    { header: 'When', accessorKey: 'created_at', cell: ({ getValue }) => <span className="whitespace-nowrap text-xs">{formatDateTime(getValue<string>())}</span> },
    { header: 'Rows', accessorKey: 'row_count', meta: { align: 'right' }, cell: ({ getValue }) => formatNum(getValue<number>()) },
    { header: 'Ins / upd', id: 'iu', meta: { align: 'right' }, cell: ({ row: { original: b } }) => `${formatNum(b.inserted)} / ${formatNum(b.updated)}` },
    { header: 'Errors', accessorKey: 'error_count', meta: { align: 'right' }, cell: ({ row: { original: b } }) => (b.error_count ? <button className="font-semibold text-red-600 underline" onClick={() => setErrBatch(b)}>{formatNum(b.error_count)}</button> : '0') },
    { header: 'Control total', accessorKey: 'control_total', meta: { align: 'right' }, cell: ({ getValue }) => formatINR(getValue<number>(), { symbol: false }) },
    { header: 'Status', accessorKey: 'status', cell: ({ getValue }) => <StatusPill value={getValue<string>()} /> },
    { header: 'By', accessorKey: 'created_by', cell: ({ getValue }) => <span className="text-xs">{getValue<string>()}</span> },
  ];

  return (
    <div>
      <PageHeader title="Data uploads & SAP sync" sub="Excel/CSV fallback for the SAP OData feeds and the Udyam verification batch." />
      {can('import') ? (
        <div className="grid grid-cols-1 gap-3 lg:grid-cols-3">
          <Card title="1 · Pick feed">
            <Select value={feedCode} onChange={(e) => { setFeedCode(e.target.value); setResult(null); }} options={allowedFeeds.map((f) => ({ value: f.code, label: `${f.code} – ${f.label}` }))} />
            <div className="mt-3 text-xs">
              <div className="mb-1 font-semibold">Required columns</div>
              <div className="flex flex-wrap gap-1">{feed.required.map((c) => <code key={c} className="rounded bg-slate-100 px-1 dark:bg-slate-800">{c}</code>)}</div>
              {feed.optional.length > 0 && (
                <>
                  <div className="mb-1 mt-2 font-semibold">Optional</div>
                  <div className="flex flex-wrap gap-1 text-slate-500">{feed.optional.map((c) => <code key={c} className="rounded bg-slate-50 px-1 dark:bg-slate-800/60">{c}</code>)}</div>
                </>
              )}
              {feed.note && <p className="mt-2 text-slate-500">{feed.note}</p>}
              <p className="mt-2 text-slate-500">Headers are normalised (lower-case, non-alphanumerics → “_”), so “Business Partner” matches business_partner.</p>
            </div>
            <Button className="mt-3" size="sm" icon={<Download className="h-3.5 w-3.5" />} onClick={() => downloadTemplate(feed.code, [...feed.required, ...feed.optional])}>Download blank template</Button>
          </Card>
          <Card title="2 · Upload file" className="lg:col-span-2">
            <label
              onDragOver={(e) => { e.preventDefault(); setDrag(true); }}
              onDragLeave={() => setDrag(false)}
              onDrop={(e) => { e.preventDefault(); setDrag(false); const f = e.dataTransfer.files?.[0]; if (f) void onFile(f); }}
              className={`flex cursor-pointer flex-col items-center justify-center gap-1 rounded-lg border-2 border-dashed p-6 text-sm ${drag ? 'border-brand-500 bg-brand-50 dark:bg-brand-600/10' : 'border-slate-300 dark:border-slate-700'}`}
            >
              <UploadCloud className="h-6 w-6 text-slate-400" />
              <span>Drag & drop .xlsx / .csv here, or <span className="text-brand-600 underline">browse</span></span>
              <span className="text-2xs text-slate-500">First sheet, first row = headers. Sent in chunks of {formatNum(CHUNK_SIZE)} rows.</span>
              <input type="file" accept=".xlsx,.xls,.csv" className="hidden" onChange={(e) => { const f = e.target.files?.[0]; if (f) void onFile(f); e.target.value = ''; }} />
            </label>
            {parseErr && <ErrorBox error={parseErr} />}
            {parsed && file && (
              <div className="mt-3 space-y-2">
                <div className="flex flex-wrap items-center gap-2 text-sm">
                  <FileSpreadsheet className="h-4 w-4 text-emerald-600" />
                  <b>{file.name}</b> · sheet “{parsed.sheetName}” · <span className="num">{formatNum(parsed.rows.length)}</span> rows · {parsed.keys.filter(Boolean).length} columns
                </div>
                {missing.length > 0 ? (
                  <div className="flex items-start gap-2 rounded-md border border-red-200 bg-red-50 p-2 text-xs text-red-800 dark:border-red-500/40 dark:bg-red-950/40 dark:text-red-200">
                    <AlertTriangle className="h-4 w-4 shrink-0" /> Missing required column(s): {missing.join(', ')}
                  </div>
                ) : (
                  <div className="flex items-center gap-2 text-xs text-emerald-700 dark:text-emerald-400"><CheckCircle2 className="h-4 w-4" /> All required columns present.</div>
                )}
                {unknown.length > 0 && <div className="text-xs text-amber-700 dark:text-amber-400">Columns not in contract (sent as-is, may be ignored): {unknown.join(', ')}</div>}
                <div className="max-h-80 overflow-auto rounded border border-slate-200 dark:border-slate-700">
                  <table className="tbl w-full text-xs">
                    <thead><tr><th>#</th>{parsed.keys.map((k, i) => <th key={i} className={feed.required.includes(k) ? 'text-brand-700 dark:text-brand-100' : ''} title={parsed.headers[i]}>{k || '(blank)'}</th>)}</tr></thead>
                    <tbody>
                      {parsed.rows.slice(0, 20).map((r, i) => (
                        <tr key={i}><td className="num text-slate-400">{i + 1}</td>{parsed.keys.map((k, j) => <td key={j} className="whitespace-nowrap">{r[k] == null ? '' : String(r[k])}</td>)}</tr>
                      ))}
                    </tbody>
                  </table>
                </div>
                <div className="flex items-center gap-2">
                  <Button variant="primary" icon={<UploadCloud className="h-4 w-4" />} disabled={missing.length > 0 || parsed.rows.length === 0 || !!progress} loading={!!progress} onClick={() => void upload()}>
                    Post {formatNum(parsed.rows.length)} rows to {feed.code}
                  </Button>
                  {progress && <span className="num text-xs text-slate-500">Chunk {progress.done}/{progress.total}…</span>}
                </div>
              </div>
            )}
            {result && (
              <div className="mt-3 rounded-md border border-slate-200 p-3 text-sm dark:border-slate-700">
                <div className="mb-2 flex flex-wrap items-center gap-2">
                  <span className="font-semibold">Result</span>
                  {result.failed_chunks.length === 0 ? (
                    <span className="inline-flex items-center gap-1 rounded-full bg-emerald-50 px-2 py-0.5 text-xs font-semibold text-emerald-700 dark:bg-emerald-950/40 dark:text-emerald-300">
                      <CheckCircle2 className="h-3.5 w-3.5" /> Posted
                    </span>
                  ) : (
                    <span className="inline-flex items-center gap-1 rounded-full bg-red-50 px-2 py-0.5 text-xs font-semibold text-red-700 dark:bg-red-950/40 dark:text-red-300">
                      <AlertTriangle className="h-3.5 w-3.5" /> Partly posted - post the file again to retry the failed parts
                    </span>
                  )}
                  <span className="text-xs text-slate-500">{result.file_name} to {result.feed} at {result.posted_at}. Interest and tasks update in the background within 5 minutes.</span>
                </div>
                <div className="grid grid-cols-2 gap-2 sm:grid-cols-5">
                  {[
                    ['Batch no.', result.batch_ids.length ? `#${result.batch_ids.join(', #')}` : '—'],
                    ['Rows', formatNum(result.row_count)],
                    ['Inserted', formatNum(result.inserted)],
                    ['Updated', formatNum(result.updated)],
                    ['Errors', formatNum(result.error_count)],
                  ].map(([l, v]) => <div key={l}><div className="text-2xs text-slate-500">{l}</div><div className="num font-semibold">{v}</div></div>)}
                </div>
                {result.failed_chunks.length > 0 && <ul className="mt-2 list-disc pl-5 text-xs text-red-600">{result.failed_chunks.map((c) => <li key={c}>{c}</li>)}</ul>}
                {result.errors.length > 0 && (
                  <div className="mt-2 max-h-56 overflow-auto">
                    <table className="tbl w-full text-xs">
                      <thead><tr><th>Data row</th><th>Message</th></tr></thead>
                      <tbody>{result.errors.map((e, i) => <tr key={i}><td className="num">{e.row_no}</td><td>{e.message}</td></tr>)}</tbody>
                    </table>
                    {result.error_count > result.errors.length && <div className="mt-1 text-2xs text-slate-500">Showing first {result.errors.length} of {result.error_count}; see the batch history for all.</div>}
                  </div>
                )}
              </div>
            )}
          </Card>
        </div>
      ) : (
        <div className="mb-3 text-sm text-slate-500">Your role can view import history only.</div>
      )}
      <Card
        title="Import history"
        className="mt-3"
        bodyClass="p-0"
        actions={
          can('import') && (history.data ?? []).some((b) => (b.error_count ?? 0) > 0) ? (
            <Button size="sm" icon={<RotateCcw className="h-3.5 w-3.5" />} loading={retryAll} onClick={() => void doRetryAll()} title="Re-process the failed rows of every batch">
              Retry all failed rows
            </Button>
          ) : undefined
        }
      >
        <DataTable data={history.data} columns={cols} loading={history.isLoading} error={history.error} onRetry={() => history.refetch()} />
      </Card>
      {errBatch && <ErrorsModal batch={errBatch} onClose={() => setErrBatch(null)} />}
    </div>
  );
}

function ErrorsModal({ batch, onClose }: { batch: ImportBatch; onClose: () => void }) {
  const q = useQuery({ queryKey: ['import-errors', batch.id], queryFn: () => listImportErrors(batch.id) });
  const [show, setShow] = useState<number | null>(null);
  const [busy, setBusy] = useState(false);
  const qc = useQueryClient();
  const { toast } = useToast();
  const retry = async () => {
    setBusy(true);
    try {
      const r = await retryImportErrors(batch.id);
      toast(r.still_failing ? `${r.fixed} fixed, ${r.still_failing} still failing` : `All ${r.fixed} row(s) fixed`, r.still_failing ? 'error' : 'success');
      void qc.invalidateQueries({ queryKey: ['import-errors', batch.id] });
      void qc.invalidateQueries({ queryKey: ['batches'] });
    } catch (e) {
      toast(errorMessage(e), 'error');
    } finally {
      setBusy(false);
    }
  };
  return (
    <Modal
      open
      onClose={onClose}
      width="max-w-3xl"
      title={`Errors · batch #${batch.id} · ${batch.feed}`}
      footer={<Button variant="primary" icon={<RotateCcw className="h-4 w-4" />} loading={busy} disabled={!q.data?.length} onClick={() => void retry()}>Retry these rows</Button>}
    >
      <p className="mb-2 text-xs text-slate-500">"Invoice … not loaded yet" means the invoice was not in the Hub when this row arrived (e.g. PAYMENTS posted before OPEN_ITEMS). Load the missing data, then retry.</p>
      {q.isLoading && <Spinner />}
      {q.error && <ErrorBox error={q.error} />}
      <div className="max-h-[60vh] overflow-auto">
        <table className="tbl w-full text-xs">
          <thead><tr><th>Row</th><th>Message</th><th>Payload</th></tr></thead>
          <tbody>
            {(q.data ?? []).map((e, i) => (
              <tr key={i}>
                <td className="num">{e.row_no}</td>
                <td>{e.message}</td>
                <td>
                  {show === i ? <pre className="max-w-md whitespace-pre-wrap break-all">{JSON.stringify(e.payload, null, 1)}</pre> : <button className="inline-flex items-center gap-1 text-brand-600" onClick={() => setShow(i)}><Eye className="h-3 w-3" />show</button>}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Modal>
  );
}
