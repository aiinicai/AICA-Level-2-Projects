import { useState } from 'react';
import { toCsv } from '../../../server/src/lib/toCsv.js';
import { api, saveFile } from '../lib/api.js';
import { today } from '../lib/format.js';
import { ErrorNote } from './Feedback.jsx';
import { DownloadIcon } from './Icons.jsx';

/**
 * Downloads what the screen is showing, including any further pages.
 * Give it one of these:
 *   columns and rows   when the screen already has every row
 *   columns and path   when the rows must be loaded; the reply holds them in "rows"
 *   path               when the server makes the CSV itself
 * columns = [[heading, (row) => value], ...]
 */
export default function ExportButton({ name, columns, rows, path }) {
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);

  async function run() {
    const fileName = `${name}-${today()}.csv`;
    setBusy(true);
    setError(null);
    try {
      if (columns) saveFile(new Blob([toCsv(columns, rows ?? (await api.get(path)).rows)], { type: 'text/csv' }), fileName);
      else await api.download(path, fileName);
    } catch (problem) {
      setError(problem);
    }
    setBusy(false);
  }

  return (
    <>
      <ErrorNote error={error} />
      <button className="btn" disabled={busy || !(rows || path)} onClick={run}>
        <DownloadIcon className="size-4 text-zinc-500" />
        <span>{busy ? 'Exporting…' : 'Export CSV'}</span>
      </button>
    </>
  );
}
