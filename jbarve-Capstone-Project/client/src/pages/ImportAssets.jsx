import { useState } from 'react';
import { Link } from 'react-router-dom';
import DataTable from '../components/DataTable.jsx';
import { ErrorNote, PageHeader } from '../components/Feedback.jsx';
import { CheckCircleIcon, DownloadIcon, ImportIcon } from '../components/Icons.jsx';
import { api } from '../lib/api.js';
import { plural } from '../lib/format.js';

export default function ImportAssets() {
  const [csv, setCsv] = useState('');
  const [result, setResult] = useState(null);
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);

  async function send(text, commit) {
    setBusy(true);
    setError(null);
    try {
      setResult(await api.post('/assets/import', { csv: text, commit }));
    } catch (problem) {
      setResult(null);
      setError(problem);
    }
    setBusy(false);
  }
  async function choose(event) {
    const file = event.target.files[0];
    event.target.value = ''; // lets the same file be chosen again after fixing it
    if (!file) return;
    const text = await file.text();
    setCsv(text);
    await send(text, false);
  }

  const step = result?.imported ? 3 : result && !result.failed ? 3 : 2;

  return (
    <>
      <PageHeader title="Import assets" note="Add many assets atomically from a CSV file. Nothing is saved until every row passes validation.">
        <button className="btn" onClick={() => api.download('/assets/import/template', 'asset-import-template.csv').then(() => setError(null), setError)}>
          <DownloadIcon className="size-4 text-zinc-500" />
          <span>Download template</span>
        </button>
      </PageHeader>

      <ol className="mb-4 grid gap-3 sm:grid-cols-3" aria-label="Import steps">
        {[
          ['1', 'Prepare CSV', 'Download the template and fill in type_code, make, and model.', true],
          ['2', 'Dry-Run Validation', 'Upload your file to check every row against database rules.', step >= 2],
          ['3', 'Atomic Commit', 'Confirm once 0 errors remain to import all assets together.', Boolean(result?.imported)],
        ].map(([num, title, desc, active]) => (
          <li key={num} className={`panel p-3.5 ${active ? 'border-t-2 border-t-orange-700 bg-orange-50/20' : ''}`}>
            <div className="flex items-center gap-2">
              <span className={`grid size-5 place-items-center rounded-full text-[11px] font-semibold ${active ? 'bg-zinc-900 text-white' : 'bg-zinc-200 text-zinc-700'}`}>{num}</span>
              <span className="text-[13px] font-semibold text-zinc-900">{title}</span>
            </div>
            <p className="mt-1 text-xs text-zinc-600">{desc}</p>
          </li>
        ))}
      </ol>

      <section className="panel overflow-hidden text-[13px]" aria-label="Upload CSV">
        <div className="section-head">
          <h2>Upload &amp; Validate File</h2>
          <span className="text-xs text-zinc-500">All-or-nothing transaction</span>
        </div>
        <div className="p-4">
          <ul className="mb-3.5 list-disc space-y-1 pl-5 text-xs text-zinc-600">
            <li>Asset types, locations, and vendors must already exist in the app.</li>
            <li>Required columns: <code className="rounded bg-zinc-100 px-1 py-0.5 font-mono">type_code</code> (such as <code className="font-mono">LAP</code>), <code className="font-mono">make</code>, and <code className="font-mono">model</code>.</li>
            <li>Write dates as <code className="font-mono">YYYY-MM-DD</code>. Save from Excel as “CSV UTF-8”.</li>
          </ul>
          <label className="flex max-w-lg cursor-pointer items-center gap-3 rounded-lg border-2 border-dashed border-zinc-300 bg-zinc-50/70 p-3.5 transition-colors hover:border-zinc-900 hover:bg-zinc-100/60">
            <div className="grid size-9 shrink-0 place-items-center rounded-md border border-orange-200 bg-orange-50 text-orange-800">
              <ImportIcon className="size-4" />
            </div>
            <div className="min-w-0 flex-1">
              <span className="block text-[13px] font-medium text-zinc-900">Choose CSV file to preview</span>
              <input type="file" accept=".csv,text/csv" className="mt-1 block w-full text-xs text-zinc-600 file:mr-3 file:rounded file:border file:border-zinc-300 file:bg-white file:px-2.5 file:py-1 file:text-xs file:font-medium file:text-zinc-800 hover:file:bg-zinc-50" disabled={busy} onChange={choose} />
            </div>
          </label>
        </div>
      </section>

      <ErrorNote error={error} />
      {busy && <p role="status" className="panel mt-4 p-4 text-sm text-zinc-600">Checking the file…</p>}
      {result && !busy && (
        <section className="panel mt-4 overflow-hidden" aria-label="Import preview">
          <div className="section-head" role="status">
            {result.imported && (
              <p className="flex items-center gap-2 text-sm text-emerald-900">
                <CheckCircleIcon className="size-4 text-emerald-700" />
                <span><strong>{plural(result.rows.length, 'asset')} imported successfully.</strong> <Link className="link ml-1" to="/assets">View assets →</Link></span>
              </p>
            )}
            {!result.imported && result.failed > 0 && (
              <p className="text-sm text-rose-900"><strong>{plural(result.failed, 'row')} of {result.rows.length} need fixing.</strong> Correct the file and choose it again.</p>
            )}
            {!result.imported && !result.failed && (
              <>
                <p className="flex items-center gap-2 text-sm text-zinc-900">
                  <CheckCircleIcon className="size-4 text-emerald-700" />
                  <span><strong>All {plural(result.rows.length, 'row')} passed validation.</strong> Ready to save.</span>
                </p>
                <button className="btn btn-primary" onClick={() => send(csv, true)}>Import {plural(result.rows.length, 'asset')}</button>
              </>
            )}
          </div>
          <DataTable flush label="Import result" rows={result.rows.map((row) => ({ ...row, id: row.line }))} columns={[
            { key: 'line', label: 'Row' }, { key: 'make', label: 'Make' }, { key: 'model', label: 'Model' },
            { key: 'serial_number', label: 'Serial number', render: (row) => <span className="font-mono text-xs">{row.serial_number || '–'}</span> },
            {
              key: 'errors',
              label: 'Result',
              render: (row) => (row.errors.length
                ? <span className="text-xs font-medium text-rose-800">{row.errors.join(' ')}</span>
                : result.imported
                  ? <span className="asset-tag border-emerald-200 bg-emerald-50 text-emerald-900">Saved as {row.asset_number}</span>
                  : <span className="inline-flex rounded-full border border-emerald-200 bg-emerald-50 px-2.5 py-0.5 text-xs font-medium text-emerald-800">Ready</span>),
            },
          ]} />
        </section>
      )}
    </>
  );
}
