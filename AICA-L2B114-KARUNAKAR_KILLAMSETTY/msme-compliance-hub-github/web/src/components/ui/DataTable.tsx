import {
  flexRender,
  getCoreRowModel,
  getSortedRowModel,
  useReactTable,
  type ColumnDef,
  type OnChangeFn,
  type RowSelectionState,
  type SortingState,
} from '@tanstack/react-table';
import { useState, type ReactNode } from 'react';
import { ArrowDown, ArrowUp, ChevronLeft, ChevronRight } from 'lucide-react';
import { Empty, ErrorBox, Spinner } from './Feedback';

export type { ColumnDef };

declare module '@tanstack/react-table' {
  // eslint-disable-next-line @typescript-eslint/no-unused-vars
  interface ColumnMeta<TData, TValue> {
    align?: 'right' | 'center';
    className?: string;
  }
}

export interface DataTableProps<T> {
  data: T[] | undefined;
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  columns: ColumnDef<T, any>[];
  loading?: boolean;
  error?: unknown;
  onRetry?: () => void;
  onRowClick?: (row: T) => void;
  getRowId?: (row: T, i: number) => string;
  selectable?: boolean;
  rowSelection?: RowSelectionState;
  onRowSelectionChange?: OnChangeFn<RowSelectionState>;
  /** server-side sorting */
  sorting?: SortingState;
  onSortingChange?: OnChangeFn<SortingState>;
  empty?: ReactNode;
  footer?: ReactNode;
  maxHeight?: string;
  rowClass?: (row: T) => string;
}

export function DataTable<T>({
  data,
  columns,
  loading,
  error,
  onRetry,
  onRowClick,
  getRowId,
  selectable,
  rowSelection,
  onRowSelectionChange,
  sorting,
  onSortingChange,
  empty,
  footer,
  maxHeight = 'max-h-[70vh]',
  rowClass,
}: DataTableProps<T>) {
  const [localSort, setLocalSort] = useState<SortingState>([]);
  const manual = !!onSortingChange;
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  const cols: ColumnDef<T, any>[] = selectable
    ? [
        {
          id: '_sel',
          size: 28,
          enableSorting: false,
          header: ({ table }) => (
            <input
              type="checkbox"
              aria-label="Select all"
              className="accent-brand-600"
              checked={table.getIsAllRowsSelected()}
              ref={(el) => {
                if (el) el.indeterminate = table.getIsSomeRowsSelected();
              }}
              onChange={table.getToggleAllRowsSelectedHandler()}
            />
          ),
          cell: ({ row }) => (
            <input
              type="checkbox"
              aria-label="Select row"
              className="accent-brand-600"
              checked={row.getIsSelected()}
              onClick={(e) => e.stopPropagation()}
              onChange={row.getToggleSelectedHandler()}
            />
          ),
        },
        ...columns,
      ]
    : columns;

  const table = useReactTable({
    data: data ?? [],
    columns: cols,
    getRowId,
    state: { sorting: manual ? sorting ?? [] : localSort, rowSelection: rowSelection ?? {} },
    onSortingChange: manual ? onSortingChange : setLocalSort,
    manualSorting: manual,
    enableRowSelection: !!selectable,
    onRowSelectionChange,
    getCoreRowModel: getCoreRowModel(),
    getSortedRowModel: manual ? undefined : getSortedRowModel(),
  });

  if (error) return <ErrorBox error={error} onRetry={onRetry} />;

  return (
    <div className={`overflow-auto ${maxHeight}`}>
      <table className="tbl w-full border-collapse text-sm">
        <thead>
          {table.getHeaderGroups().map((hg) => (
            <tr key={hg.id}>
              {hg.headers.map((h) => {
                const meta = h.column.columnDef.meta;
                const sortable = h.column.getCanSort();
                const dir = h.column.getIsSorted();
                return (
                  <th key={h.id} className={`${meta?.align === 'right' ? 'text-right' : ''} ${sortable ? 'cursor-pointer select-none' : ''}`} onClick={sortable ? h.column.getToggleSortingHandler() : undefined} style={h.column.id === '_sel' ? { width: 28 } : undefined}>
                    <span className={`inline-flex items-center gap-1 ${meta?.align === 'right' ? 'flex-row-reverse' : ''}`}>
                      {h.isPlaceholder ? null : flexRender(h.column.columnDef.header, h.getContext())}
                      {dir === 'asc' && <ArrowUp className="h-3 w-3" />}
                      {dir === 'desc' && <ArrowDown className="h-3 w-3" />}
                    </span>
                  </th>
                );
              })}
            </tr>
          ))}
        </thead>
        <tbody>
          {table.getRowModel().rows.map((r) => (
            <tr key={r.id} onClick={onRowClick ? () => onRowClick(r.original) : undefined} className={`${onRowClick ? 'cursor-pointer' : ''} ${r.getIsSelected() ? 'bg-brand-50 dark:bg-brand-600/10' : ''} ${rowClass?.(r.original) ?? ''}`}>
              {r.getVisibleCells().map((c) => {
                const meta = c.column.columnDef.meta;
                return (
                  <td key={c.id} className={`${meta?.align === 'right' ? 'num text-right' : ''} ${meta?.className ?? ''}`}>
                    {flexRender(c.column.columnDef.cell, c.getContext())}
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
        {footer && <tfoot className="border-t-2 border-slate-200 font-semibold dark:border-slate-700">{footer}</tfoot>}
      </table>
      {loading && <Spinner />}
      {!loading && (data?.length ?? 0) === 0 && <Empty>{empty}</Empty>}
    </div>
  );
}

export function Pager({ page, pageSize, count, onPage }: { page: number; pageSize: number; count: number | null | undefined; onPage: (p: number) => void }) {
  const total = count ?? 0;
  const pages = Math.max(1, Math.ceil(total / pageSize));
  const from = total === 0 ? 0 : page * pageSize + 1;
  const to = Math.min(total, (page + 1) * pageSize);
  return (
    <div className="flex items-center justify-between gap-2 border-t border-slate-100 px-3 py-2 text-xs text-slate-500 dark:border-slate-800">
      <span className="num">
        {from.toLocaleString('en-IN')}–{to.toLocaleString('en-IN')} of {total.toLocaleString('en-IN')}
      </span>
      <div className="flex items-center gap-1">
        <button className="rounded p-1 hover:bg-slate-100 disabled:opacity-40 dark:hover:bg-slate-800" disabled={page <= 0} onClick={() => onPage(page - 1)} aria-label="Previous page">
          <ChevronLeft className="h-4 w-4" />
        </button>
        <span className="num">
          {page + 1} / {pages}
        </span>
        <button className="rounded p-1 hover:bg-slate-100 disabled:opacity-40 dark:hover:bg-slate-800" disabled={page + 1 >= pages} onClick={() => onPage(page + 1)} aria-label="Next page">
          <ChevronRight className="h-4 w-4" />
        </button>
      </div>
    </div>
  );
}
