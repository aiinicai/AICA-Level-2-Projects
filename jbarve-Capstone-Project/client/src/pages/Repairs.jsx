import { useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import DataTable, { Pager } from '../components/DataTable.jsx';
import ExportButton from '../components/ExportButton.jsx';
import { Loaded, PageHeader } from '../components/Feedback.jsx';
import { useAuth } from '../context/AuthContext.jsx';
import { RepairDialog } from '../features/assets/ActionDialog.jsx';
import { query, useApi } from '../lib/api.js';
import { date, money, REPAIR_TYPES } from '../lib/format.js';

const EXPORT_COLUMNS = [
  ['Asset number', (m) => m.asset_number], ['Make', (m) => m.make], ['Model', (m) => m.model], ['Kind', (m) => REPAIR_TYPES[m.type]],
  ['Issue', (m) => m.issue], ['Vendor', (m) => m.vendor_name], ['Status', (m) => (m.closed_on ? 'Closed' : 'Open')],
  ['Opened', (m) => m.opened_on], ['Closed', (m) => m.closed_on], ['Parts used', (m) => m.parts], ['Cost', (m) => m.cost],
  ['Result', (m) => m.resolution],
];

export default function Repairs() {
  const { canEdit } = useAuth();
  const [params, setParams] = useSearchParams();
  const [editing, setEditing] = useState(null);
  const filters = Object.fromEntries(params);
  const list = useApi(`/maintenance${query(filters)}`);
  const vendors = useApi('/vendors').data ?? [];
  const change = (changes) => setParams((old) => new URLSearchParams(query({ ...Object.fromEntries(old), page: '', ...changes })));

  const columns = [
    {
      key: 'asset_number',
      label: 'Asset',
      render: (m) => (
        <>
          <Link className="asset-tag hover:border-orange-700 hover:text-orange-900" to={`/assets/${m.asset_id}?tab=repairs`}>{m.asset_number}</Link>
          <div className="mt-1 text-xs text-zinc-600">{m.make} {m.model}</div>
        </>
      ),
    },
    {
      key: 'issue',
      label: 'Issue',
      render: (m) => <><div className="font-medium text-zinc-900">{m.issue}</div><div className="text-xs text-zinc-500">{REPAIR_TYPES[m.type]}</div></>,
    },
    { key: 'vendor_name', label: 'Vendor' },
    { key: 'opened_on', label: 'Opened', render: (m) => date(m.opened_on) },
    {
      key: 'closed_on',
      label: 'Status',
      render: (m) => (m.closed_on
        ? <span className="text-zinc-700">Closed {date(m.closed_on)}</span>
        : <span className="inline-flex rounded-full border border-amber-300 bg-amber-50 px-2.5 py-0.5 text-xs font-medium text-amber-900">Open</span>),
    },
    { key: 'cost', label: 'Cost', right: true, render: (m) => <span className="font-medium text-zinc-900">{money(m.cost)}</span> },
    ...(canEdit ? [{ key: 'edit', label: '', right: true, render: (m) => <button className="link" aria-label={`Update repair of ${m.asset_number}`} onClick={() => setEditing(m)}>Update</button> }] : []),
  ];

  return (
    <>
      <PageHeader title="Repairs" note="Track maintenance tickets and costs. To log a new repair, open the asset and choose Log repair.">
        <ExportButton name="repairs" columns={EXPORT_COLUMNS} path={`/maintenance${query({ ...filters, page: '', all: 1 })}`} />
      </PageHeader>

      <section className="panel mb-4 overflow-hidden" aria-label="Filter repairs">
        <div className="section-head">
          <h2>Filter Repairs</h2>
          <span className="text-xs text-zinc-500">Filter by status, vendor, or date</span>
        </div>
        <div className="grid gap-2.5 p-3.5 sm:grid-cols-4">
          <label className="text-xs font-medium text-zinc-600">Status
            <select className="input mt-1 font-normal" value={filters.state ?? ''} onChange={(e) => change({ state: e.target.value })}>
              <option value="">Open and closed</option><option value="open">Open</option><option value="closed">Closed</option>
            </select>
          </label>
          <label className="text-xs font-medium text-zinc-600">Vendor
            <select className="input mt-1 font-normal" value={filters.vendor_id ?? ''} onChange={(e) => change({ vendor_id: e.target.value })}>
              <option value="">All vendors</option>{vendors.map((v) => <option key={v.id} value={v.id}>{v.name}</option>)}
            </select>
          </label>
          <label className="text-xs font-medium text-zinc-600">Opened from<input type="date" className="input mt-1 font-normal" value={filters.from ?? ''} onChange={(e) => change({ from: e.target.value })} /></label>
          <label className="text-xs font-medium text-zinc-600">Opened to<input type="date" className="input mt-1 font-normal" value={filters.to ?? ''} onChange={(e) => change({ to: e.target.value })} /></label>
        </div>
      </section>

      <Loaded source={list}>
        {(data) => (
          <DataTable label="Repairs" columns={columns} rows={data.rows} empty="No repairs match."
            footer={(
              <div className="flex w-full flex-col gap-2">
                <div className="flex flex-wrap items-center justify-between gap-2 border-b border-zinc-200 pb-2 text-[13px]">
                  <span className="font-medium text-zinc-700">Filtered repair spend</span>
                  <strong className="font-bold text-zinc-950 tabular-nums">{money(data.cost)}</strong>
                </div>
                <Pager embedded data={data} onPage={(page) => change({ page })} />
              </div>
            )} />
        )}
      </Loaded>
      {editing && <RepairDialog repair={editing} onSaved={list.reload} onClose={() => setEditing(null)} />}
    </>
  );
}
