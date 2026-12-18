/**
 * columns: [{ key, label, render?, sort?, right?, className? }]
 * sort / onSort are only needed when columns can be sorted.
 */
export default function DataTable({
  columns,
  rows,
  empty = 'Nothing to show yet.',
  sort,
  dir,
  onSort,
  label,
  maxHeight = 'max-h-[56vh]',
  flush = false,
  footer = null,
}) {
  if (!rows.length) {
    return (
      <div className={flush ? 'px-5 py-8 text-center' : 'panel px-5 py-8 text-center'}>
        <p className="text-sm font-medium text-zinc-600">{empty}</p>
      </div>
    );
  }
  const cellClass = (column) => `${column.right ? 'text-right tabular-nums' : 'text-left'} ${column.className ?? ''}`;
  return (
    <div className={flush ? 'overflow-hidden bg-white' : 'panel overflow-hidden'}>
      <div className={`overflow-auto ${maxHeight}`} tabIndex={0} role="region" aria-label={label ?? 'Table'}>
        <table className="w-full border-collapse text-[13px]">
          <thead className="sticky top-0 z-10 border-b border-zinc-300 bg-zinc-100/95 text-[11px] tracking-wide text-zinc-700 uppercase shadow-[0_1px_0_0_#d4d4d8] backdrop-blur-xs">
            <tr>
              {columns.map((column) => (
                <th key={column.key} scope="col" className={`px-3 py-2 font-semibold whitespace-nowrap ${cellClass(column)}`}
                  aria-sort={sort === column.key ? (dir === 'asc' ? 'ascending' : 'descending') : undefined}>
                  {column.sort && onSort
                    ? (
                      <button className="inline-flex items-center gap-1 hover:text-zinc-950" onClick={() => onSort(column.key)}>
                        <span>{column.label}</span>
                        <span className={sort === column.key ? 'text-orange-700' : 'text-zinc-400'}>
                          {sort === column.key ? (dir === 'asc' ? '↑' : '↓') : '↕'}
                        </span>
                      </button>
                    )
                    : column.label}
                </th>
              ))}
            </tr>
          </thead>
          <tbody className="divide-y divide-zinc-200">
            {rows.map((row) => (
              <tr key={row.id} className="group transition-colors duration-150 hover:bg-orange-50/45">
                {columns.map((column) => (
                  <td key={column.key} className={`px-3 py-2 align-top ${cellClass(column)}`}>
                    {column.render ? column.render(row) : row[column.key] || '–'}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {footer && <div className="section-foot">{footer}</div>}
    </div>
  );
}

export function Pager({ data, onPage, embedded = false }) {
  const pages = Math.max(1, Math.ceil(data.total / data.page_size));
  const body = (
    <>
      <span>
        <strong className="font-semibold text-zinc-900">{data.total}</strong> in total
        {pages > 1 && <> · Page <strong className="font-semibold text-zinc-900">{data.page}</strong> of {pages}</>}
      </span>
      {pages > 1 && (
        <div className="flex gap-2">
          <button className="btn" disabled={data.page <= 1} onClick={() => onPage(data.page - 1)}>Previous</button>
          <button className="btn" disabled={data.page >= pages} onClick={() => onPage(data.page + 1)}>Next</button>
        </div>
      )}
    </>
  );
  if (embedded) return <div className="flex w-full flex-wrap items-center justify-between gap-3">{body}</div>;
  return <div className="panel mt-2.5 flex flex-wrap items-center justify-between gap-3 px-3.5 py-2 text-xs text-zinc-600">{body}</div>;
}
