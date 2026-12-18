import { Link } from 'react-router-dom';
import { dateTime, timestamp } from '../lib/format.js';

const NAMES = {
  assets: 'Asset', purchases: 'Purchase', assignments: 'Custody', location_moves: 'Location move', maintenance: 'Repair',
  attachments: 'File', asset_types: 'Asset type', locations: 'Location', vendors: 'Vendor', people: 'Person', profiles: 'User',
};
const ACTIONS = { INSERT: 'added', UPDATE: 'changed', DELETE: 'deleted' };
const ACTION_STYLES = {
  INSERT: 'border-emerald-300 bg-emerald-50 text-emerald-900',
  UPDATE: 'border-amber-300 bg-amber-50 text-amber-900',
  DELETE: 'border-rose-300 bg-rose-50 text-rose-900',
};
const HIDDEN = ['id', 'asset_id', 'created_at', 'storage_path'];

const show = (value) => {
  if (value === null || value === undefined || value === '') return 'empty';
  return typeof value === 'object' ? JSON.stringify(value) : String(value);
};

/** The name and text of each value that changed. */
function changesIn(row) {
  const before = row.old_data ?? {};
  const after = row.new_data ?? {};
  return Object.keys({ ...before, ...after })
    .filter((key) => !HIDDEN.includes(key) && show(before[key]) !== show(after[key]))
    .map((key) => [key.replaceAll('_', ' '), row.action === 'UPDATE' ? `${show(before[key])} → ${show(after[key])}` : show(after[key] ?? before[key])]);
}

export const CHANGE_COLUMNS = [
  ['Date and time', (row) => timestamp(row.at)], ['User', (row) => row.actor_name], ['Record', (row) => NAMES[row.table_name] ?? row.table_name],
  ['Action', (row) => ACTIONS[row.action]], ['Asset number', (row) => row.asset_number],
  ['Changes', (row) => changesIn(row).map(([name, text]) => `${name}: ${text}`).join('; ')],
];

/** Turns audit records into readable lines inside an internally scrollable bordered container. */
export default function ChangeList({ rows, showAsset, flush = false, footer = null }) {
  if (!rows.length) return <p className={`${flush ? '' : 'panel '}px-4 py-8 text-center text-sm text-zinc-600`}>No changes recorded.</p>;
  return (
    <div className={flush ? 'overflow-hidden bg-white' : 'panel overflow-hidden'}>
      <ul className="max-h-[56vh] divide-y divide-zinc-200 overflow-y-auto">
        {rows.map((row) => {
          const changed = changesIn(row);
          return (
            <li key={row.id} className="px-4 py-2.5 text-[13px] transition-colors hover:bg-orange-50/35">
              <div className="flex flex-wrap items-center gap-2">
                <span className={`inline-flex rounded border px-2 py-0.5 text-[10px] font-semibold uppercase ${ACTION_STYLES[row.action] ?? ''}`}>
                  {ACTIONS[row.action]}
                </span>
                <strong className="text-zinc-900">{NAMES[row.table_name] ?? row.table_name}</strong>
                {showAsset && row.asset_number && (
                  <Link className="asset-tag hover:border-orange-700 hover:text-orange-900" to={`/assets/${row.asset_id}`}>
                    {row.asset_number}
                  </Link>
                )}
                <span className="text-xs text-zinc-500">by <strong className="font-medium text-zinc-700">{row.actor_name}</strong> · {dateTime(row.at)}</span>
              </div>
              <details className="mt-1.5">
                <summary className="text-xs font-medium text-zinc-600 hover:text-zinc-900">
                  {changed.length} {changed.length === 1 ? 'field' : 'fields'} modified
                </summary>
                <dl className="mt-1.5 grid gap-1 rounded-md border border-zinc-200 bg-zinc-50 p-2 text-xs">
                  {changed.map(([name, text]) => (
                    <div key={name} className="break-words">
                      <dt className="inline font-medium text-zinc-600 capitalize">{name}: </dt>
                      <dd className="inline font-mono text-zinc-800">{text}</dd>
                    </div>
                  ))}
                </dl>
              </details>
            </li>
          );
        })}
      </ul>
      {footer && <div className="section-foot">{footer}</div>}
    </div>
  );
}
