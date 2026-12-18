import { useEffect } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import DataTable, { Pager } from '../components/DataTable.jsx';
import ExportButton from '../components/ExportButton.jsx';
import { Loaded, PageHeader } from '../components/Feedback.jsx';
import { PlusIcon } from '../components/Icons.jsx';
import StatusBadge from '../components/StatusBadge.jsx';
import { useAuth } from '../context/AuthContext.jsx';
import AssetFilters from '../features/assets/AssetFilters.jsx';
import { query, useApi } from '../lib/api.js';
import { date, money } from '../lib/format.js';

const COLUMNS = [
  {
    key: 'asset_number',
    label: 'Asset',
    sort: true,
    render: (a) => (
      <Link className="asset-tag hover:border-orange-700 hover:text-orange-900" to={`/assets/${a.id}`}>
        {a.asset_number}
      </Link>
    ),
  },
  {
    key: 'make',
    label: 'Make and model',
    sort: true,
    render: (a) => (
      <>
        <div className="font-medium text-zinc-900">{a.make} {a.model}</div>
        {a.serial_number && <div className="mt-0.5 font-mono text-xs text-zinc-500">{a.serial_number}</div>}
      </>
    ),
  },
  { key: 'type_name', label: 'Type', sort: true },
  { key: 'status', label: 'Status', render: (a) => <StatusBadge status={a.status} /> },
  {
    key: 'custodian_name',
    label: 'Custodian',
    sort: true,
    render: (a) => (a.custodian_name
      ? <><div className="font-medium text-zinc-800">{a.custodian_name}</div><div className="text-xs text-zinc-500">{a.department}</div></>
      : <span className="text-zinc-400">–</span>),
  },
  { key: 'location_name', label: 'Location', sort: true },
  { key: 'warranty_end', label: 'Warranty ends', sort: true, render: (a) => <span className="whitespace-nowrap">{date(a.warranty_end)}</span> },
  { key: 'total', label: 'Value', sort: true, right: true, render: (a) => <span className="font-medium text-zinc-900">{money(a.total)}</span> },
];

export default function AssetList() {
  const { canEdit } = useAuth();
  const [params, setParams] = useSearchParams(); // filters live in the address, so a view can be bookmarked
  const filters = Object.fromEntries(params);
  const list = useApi(`/assets${query(filters)}`);

  const change = (changes, options) => setParams((old) => {
    const next = { ...Object.fromEntries(old), page: '', ...changes };
    return new URLSearchParams(query(next));
  }, options);
  const sortBy = (key) => change({ sort: key, dir: filters.sort === key && filters.dir === 'asc' ? 'desc' : 'asc' });

  // Going back from the last page after records changed could leave an empty page.
  useEffect(() => {
    if (list.data && !list.data.rows.length && list.data.page > 1) change({ page: '' }, { replace: true });
  });

  return (
    <>
      <PageHeader title="Assets" note="Search, filter, sort, and export your IT hardware inventory.">
        <ExportButton name="assets" path={`/assets/export${query(filters)}`} />
        {canEdit && (
          <Link className="btn btn-primary" to="/assets/new">
            <PlusIcon className="size-4" />
            <span>Add asset</span>
          </Link>
        )}
      </PageHeader>
      <AssetFilters filters={filters} onChange={change} />
      <Loaded source={list}>
        {(data) => (
          <section className={`transition-opacity ${list.loading ? 'opacity-60' : ''}`} aria-label="Asset records">
            <DataTable label="Assets" columns={COLUMNS} rows={data.rows} sort={filters.sort} dir={filters.dir} onSort={sortBy}
              empty="No assets match. Change or clear the filters."
              footer={<Pager embedded data={data} onPage={(page) => change({ page })} />} />
          </section>
        )}
      </Loaded>
    </>
  );
}
