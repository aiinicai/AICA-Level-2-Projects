import { useState } from 'react';
import ChangeList from '../../components/ChangeList.jsx';
import DataTable from '../../components/DataTable.jsx';
import { ErrorNote, Loaded } from '../../components/Feedback.jsx';
import { ConditionBadge } from '../../components/StatusBadge.jsx';
import { api, useApi } from '../../lib/api.js';
import { CONDITIONS, date, dateTime, money, REPAIR_TYPES } from '../../lib/format.js';

/* Each tab receives: asset, editable, openAction(name), editRepair(repair), reload() */

export function OverviewTab({ asset }) {
  const custom = asset.type_fields.filter((field) => asset.custom_values[field.key] !== undefined)
    .map((field) => [field.label, field.type === 'date' ? date(asset.custom_values[field.key]) : asset.custom_values[field.key]]);
  return (
    <Details rows={[
      ['Type', asset.type_name],
      ['Make', asset.make],
      ['Model', asset.model],
      ['Serial number', asset.serial_number && <span className="font-mono text-xs">{asset.serial_number}</span>],
      ['Condition', CONDITIONS[asset.condition]],
      ['Location', asset.location_name],
      ['Custodian', asset.custodian_name && `${asset.custodian_name} (${asset.custodian_code})`],
      ['Department', asset.department],
      ...custom,
      ['Purchase plus repair cost', money((asset.total ?? 0) + asset.repair_cost)],
      ['Added on', dateTime(asset.created_at)],
      ['Notes', asset.notes],
    ]} />
  );
}

export function PurchaseTab({ asset, editable, openAction }) {
  return (
    <div>
      {asset.total === null
        ? <p className="px-4 py-8 text-center text-sm text-zinc-600">No purchase details yet.</p>
        : <Details rows={[
          ['Vendor', asset.vendor_name], ['Purchase date', date(asset.purchase_date)], ['PO number', asset.po_number],
          ['Invoice number', asset.invoice_number], ['Cost before tax', money(asset.cost)], ['Tax', money(asset.tax)],
          ['Total', money(asset.total)], ['Warranty', asset.warranty_end ? `${date(asset.warranty_start)} to ${date(asset.warranty_end)}` : null],
        ]} />}
      {editable && (
        <div className="section-foot">
          <button className="btn" onClick={() => openAction('purchase')}>{asset.total === null ? 'Add' : 'Edit'} purchase details</button>
        </div>
      )}
    </div>
  );
}

export const CustodyTab = ({ asset }) => (
  <DataTable flush label="Custody history" rows={asset.assignments} empty="This asset has not been issued yet." columns={[
    { key: 'full_name', label: 'Custodian', render: (a) => <><div className="font-medium text-zinc-900">{a.full_name} <span className="font-mono text-xs text-zinc-500">({a.employee_code})</span></div><div className="text-xs text-zinc-500">{a.department}</div></> },
    { key: 'issued_on', label: 'Issued', render: (a) => <><div className="mb-1">{date(a.issued_on)}</div><ConditionBadge condition={a.issue_condition} /></> },
    {
      key: 'returned_on',
      label: 'Returned',
      render: (a) => (a.returned_on
        ? <><div className="mb-1">{date(a.returned_on)}</div><ConditionBadge condition={a.return_condition} /></>
        : <span className="inline-flex rounded-full border border-emerald-200 bg-emerald-50 px-2.5 py-0.5 text-xs font-medium text-emerald-900">Current custodian</span>),
    },
    { key: 'notes', label: 'Notes' },
  ]} />
);

export const LocationTab = ({ asset }) => (
  <DataTable flush label="Location history" rows={asset.moves} empty="No location recorded yet." columns={[
    { key: 'moved_on', label: 'Date', render: (m) => date(m.moved_on) }, { key: 'from_name', label: 'From' },
    { key: 'to_name', label: 'To' }, { key: 'reason', label: 'Reason' },
  ]} />
);

export const RepairsTab = ({ asset, editable, editRepair }) => (
  <DataTable flush label="Repairs" rows={asset.maintenance} empty="No repairs logged." columns={[
    { key: 'issue', label: 'Issue', render: (m) => <><div className="font-medium text-zinc-900">{m.issue}</div><div className="text-xs text-zinc-500">{REPAIR_TYPES[m.type]}{m.vendor_name && `, ${m.vendor_name}`}</div></> },
    { key: 'opened_on', label: 'Opened', render: (m) => date(m.opened_on) },
    {
      key: 'closed_on',
      label: 'Status',
      render: (m) => (m.closed_on
        ? <span className="text-zinc-700">Closed {date(m.closed_on)}</span>
        : <span className="inline-flex rounded-full border border-amber-300 bg-amber-50 px-2.5 py-0.5 text-xs font-medium text-amber-900">Open</span>),
    },
    { key: 'resolution', label: 'Result', render: (m) => [m.parts && `Parts: ${m.parts}`, m.resolution].filter(Boolean).join('. ') || '–' },
    { key: 'cost', label: 'Cost', right: true, render: (m) => money(m.cost) },
    ...(editable ? [{ key: 'edit', label: '', right: true, render: (m) => <button className="link" onClick={() => editRepair(m)}>Update</button> }] : []),
  ]} />
);

const CATEGORIES = { invoice: 'Invoice', warranty: 'Warranty', photo: 'Photo', other: 'Other' };

export function FilesTab({ asset, editable, reload }) {
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);

  async function upload(event) {
    event.preventDefault();
    const form = event.currentTarget;
    setBusy(true);
    setError(null);
    try {
      await api.post(`/assets/${asset.id}/attachments`, new FormData(form));
      form.reset();
      reload();
    } catch (problem) {
      setError(problem);
    }
    setBusy(false);
  }
  async function open(file) {
    // The tab is opened first, because browsers block tabs opened after waiting.
    const tab = window.open('', '_blank');
    try {
      const { url } = await api.get(`/attachments/${file.id}/url`);
      if (tab) { tab.opener = null; tab.location = url; } else window.location.assign(url);
    } catch (problem) {
      tab?.close();
      setError(problem);
    }
  }

  return (
    <div>
      {error && <div className="px-4 pt-3"><ErrorNote error={error} /></div>}
      <DataTable flush label="Files" rows={asset.attachments} empty="No files yet." columns={[
        { key: 'file_name', label: 'File', render: (f) => <button className="link text-left break-all" onClick={() => open(f)}>{f.file_name}</button> },
        {
          key: 'category',
          label: 'Kind',
          render: (f) => (
            <span className="inline-flex rounded border border-zinc-300 bg-zinc-50 px-2 py-0.5 text-xs font-medium text-zinc-700">
              {CATEGORIES[f.category]}
            </span>
          ),
        },
        { key: 'size_bytes', label: 'Size', render: (f) => `${Math.max(1, Math.round(f.size_bytes / 1024))} KB` },
        { key: 'created_at', label: 'Added', render: (f) => <>{dateTime(f.created_at)}<div className="text-xs text-zinc-500">{f.uploaded_by}</div></> },
      ]} />
      {editable && (
        <form onSubmit={upload} className="flex flex-wrap items-end gap-3 border-t border-zinc-300 bg-zinc-50/80 p-4">
          <label className="text-xs font-semibold text-zinc-700">File<input className="input mt-1 font-normal" type="file" name="file" required accept=".pdf,.jpg,.jpeg,.png" /></label>
          <label className="text-xs font-semibold text-zinc-700">Kind
            <select className="input mt-1 font-normal" name="category">{Object.entries(CATEGORIES).map(([value, label]) => <option key={value} value={value}>{label}</option>)}</select>
          </label>
          <button className="btn btn-primary" disabled={busy}>{busy ? 'Uploading…' : 'Upload'}</button>
          <p className="w-full text-[11px] text-zinc-500">PDF, JPG or PNG, up to 10 MB. Stored privately in Supabase Storage with 60-second signed access links.</p>
        </form>
      )}
    </div>
  );
}

export function HistoryTab({ asset }) {
  const history = useApi(`/assets/${asset.id}/history`);
  return <Loaded source={history}>{(rows) => <ChangeList flush rows={rows} />}</Loaded>;
}

function Details({ rows }) {
  return (
    <dl className="grid divide-y divide-zinc-200/80 sm:grid-cols-2 sm:divide-x">
      {rows.map(([label, value]) => (
        <div key={label} className="min-w-0 px-4 py-3">
          <dt className="text-[11px] font-semibold tracking-wide text-zinc-500 uppercase">{label}</dt>
          <dd className="mt-1 text-[13px] font-medium break-words whitespace-pre-line text-zinc-900">
            {value === '' || value === null || value === undefined ? <span className="font-normal text-zinc-400">–</span> : value}
          </dd>
        </div>
      ))}
    </dl>
  );
}
