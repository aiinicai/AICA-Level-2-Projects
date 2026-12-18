import { useEffect, useState } from 'react';
import { SearchIcon } from '../../components/Icons.jsx';
import { useApi } from '../../lib/api.js';
import { STATUS, toOptions } from '../../lib/format.js';

export default function AssetFilters({ filters, onChange }) {
  const types = useApi('/asset-types').data ?? [];
  const locations = useApi('/locations').data ?? [];
  const people = useApi('/people').data ?? [];
  const vendors = useApi('/vendors').data ?? [];
  const [search, setSearch] = useState(filters.q ?? '');
  useEffect(() => setSearch(filters.q ?? ''), [filters.q]);

  const names = (rows, key = 'name') => rows.map((row) => ({ value: row.id, label: row[key] }));
  const selects = [
    ['type_id', 'All types', names(types)],
    ['status', 'Any status', toOptions(STATUS)],
    ['location_id', 'All locations', names(locations)],
    ['custodian_id', 'Any custodian', names(people, 'full_name')],
    ['vendor_id', 'Any vendor', names(vendors)],
    ['warranty_days', 'Any warranty', [30, 60, 90].map((days) => ({ value: days, label: `Ends in ${days} days` }))],
  ];
  const active = ['q', ...selects.map(([name]) => name)].filter((name) => filters[name]);

  return (
    <section className="panel mb-4 overflow-hidden" aria-label="Filters">
      <div className="section-head">
        <h2>Search &amp; Filters</h2>
        {active.length > 0 ? (
          <button className="link text-xs" onClick={() => onChange(Object.fromEntries(active.map((name) => [name, ''])))}>
            Clear {active.length} active {active.length === 1 ? 'filter' : 'filters'}
          </button>
        ) : (
          <span className="text-xs text-zinc-500">All assets shown</span>
        )}
      </div>

      <div className="grid gap-2.5 p-3.5">
        <form className="flex flex-wrap gap-2" role="search" onSubmit={(event) => { event.preventDefault(); onChange({ q: search.trim() }); }}>
          <div className="relative min-w-[14rem] flex-1 max-w-md">
            <SearchIcon className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-zinc-400" />
            <input type="search" className="input pl-9" aria-label="Search assets"
              placeholder="Search tag, serial, make, model, or custodian" value={search} onChange={(event) => setSearch(event.target.value)} />
          </div>
          <button className="btn">Search</button>
        </form>

        <div className="grid grid-cols-2 gap-2 sm:grid-cols-3 lg:grid-cols-6">
          {selects.map(([name, label, options]) => (
            <select key={name} className="input text-xs" aria-label={label} value={filters[name] ?? ''}
              onChange={(event) => onChange({ [name]: event.target.value })}>
              <option value="">{label}</option>
              {options.map((option) => <option key={option.value} value={option.value}>{option.label}</option>)}
            </select>
          ))}
        </div>
      </div>
    </section>
  );
}
