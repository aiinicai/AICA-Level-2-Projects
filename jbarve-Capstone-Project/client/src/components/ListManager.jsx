import { useState } from 'react';
import { api, useApi } from '../lib/api.js';
import DataTable from './DataTable.jsx';
import ExportButton from './ExportButton.jsx';
import { Loaded, PageHeader } from './Feedback.jsx';
import { PlusIcon, SearchIcon } from './Icons.jsx';
import { FormDialog } from './Modal.jsx';

/** A complete screen for a simple list: search, table, add and edit. Used for people, vendors and locations. */
export default function ListManager({ title, note, path, noun, columns, exportColumns, fields, defaults, editable, searchText }) {
  const list = useApi(path);
  const [editing, setEditing] = useState(null);
  const [search, setSearch] = useState('');
  const [showInactive, setShowInactive] = useState(false);

  const shown = list.data?.filter((row) => (showInactive || row.active) && searchText(row).toLowerCase().includes(search.trim().toLowerCase()));

  async function save(values) {
    if (values.id) await api.put(`${path}/${values.id}`, values);
    else await api.post(path, values);
    list.reload();
  }

  const allColumns = [
    ...columns,
    {
      key: 'active',
      label: 'Status',
      render: (row) => (row.active
        ? <span className="inline-flex rounded-full border border-emerald-200 bg-emerald-50 px-2.5 py-0.5 text-xs font-medium text-emerald-800">Active</span>
        : <span className="inline-flex rounded-full border border-zinc-200 bg-zinc-100 px-2.5 py-0.5 text-xs font-medium text-zinc-600">Inactive</span>),
    },
    ...(editable ? [{ key: 'edit', label: '', right: true, render: (row) => <button className="link" aria-label={`Edit ${searchText(row)}`} onClick={() => setEditing(row)}>Edit</button> }] : []),
  ];

  return (
    <>
      <PageHeader title={title} note={note}>
        <ExportButton name={title.toLowerCase()} rows={shown} columns={[...exportColumns, ['Active', (row) => (row.active ? 'Yes' : 'No')]]} />
        {editable && (
          <button className="btn btn-primary" onClick={() => setEditing({ active: true, ...defaults })}>
            <PlusIcon className="size-4" />
            <span>Add {noun}</span>
          </button>
        )}
      </PageHeader>
      <Loaded source={list}>
        {(rows) => (
          <section className="panel overflow-hidden" aria-label={title}>
            <div className="section-head">
              <div className="relative w-full max-w-xs">
                <SearchIcon className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-zinc-400" />
                <input type="search" className="input pl-9" placeholder={`Search ${title.toLowerCase()}…`} aria-label={`Search ${title.toLowerCase()}`} value={search} onChange={(e) => setSearch(e.target.value)} />
              </div>
              <label className="flex items-center gap-2 text-xs font-medium text-zinc-700">
                <input type="checkbox" className="size-4 accent-zinc-900" checked={showInactive} onChange={(e) => setShowInactive(e.target.checked)} />
                Show inactive
              </label>
            </div>
            <DataTable flush label={title} columns={allColumns} rows={shown} empty={rows.length ? 'No matches.' : `No ${title.toLowerCase()} yet.`}
              footer={<span><strong className="font-semibold text-zinc-900">{shown.length}</strong> {shown.length === 1 ? 'record' : 'records'} shown</span>} />
          </section>
        )}
      </Loaded>
      {editing && (
        <FormDialog title={editing.id ? `Edit ${noun}` : `Add ${noun}`} initial={editing} onSave={save} onClose={() => setEditing(null)}
          fields={[...fields, { name: 'active', label: 'Active', type: 'checkbox', wide: true, help: 'Inactive entries stay in the history but cannot be chosen.' }]} />
      )}
    </>
  );
}
