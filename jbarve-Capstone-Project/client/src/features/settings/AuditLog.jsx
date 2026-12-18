import { useState } from 'react';
import ChangeList, { CHANGE_COLUMNS } from '../../components/ChangeList.jsx';
import { Pager } from '../../components/DataTable.jsx';
import ExportButton from '../../components/ExportButton.jsx';
import { Loaded, PageHeader } from '../../components/Feedback.jsx';
import { query, useApi } from '../../lib/api.js';

const TABLES = {
  assets: 'Assets', purchases: 'Purchases', assignments: 'Custody', location_moves: 'Location moves', maintenance: 'Repairs', attachments: 'Files',
  asset_types: 'Asset types', locations: 'Locations', vendors: 'Vendors', people: 'People', profiles: 'Users',
};

export default function AuditLog() {
  const [filter, setFilter] = useState({ table: '', page: 1 });
  const log = useApi(`/audit-log${query(filter)}`);
  return (
    <>
      <PageHeader title="Audit log" note="Every change in the app, newest first. It cannot be edited.">
        <ExportButton name="audit-log" columns={CHANGE_COLUMNS} path={`/audit-log${query({ table: filter.table, all: 1 })}`} />
      </PageHeader>
      <section className="panel overflow-hidden" aria-label="Audit history">
        <div className="section-head">
          <h2>Change Trail</h2>
          <select className="input max-w-xs" aria-label="Show changes to" value={filter.table} onChange={(event) => setFilter({ table: event.target.value, page: 1 })}>
            <option value="">All record types</option>
            {Object.entries(TABLES).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
          </select>
        </div>
        <Loaded source={log}>
          {(data) => (
            <ChangeList flush rows={data.rows} showAsset
              footer={<Pager embedded data={data} onPage={(page) => setFilter((old) => ({ ...old, page }))} />} />
          )}
        </Loaded>
      </section>
    </>
  );
}
