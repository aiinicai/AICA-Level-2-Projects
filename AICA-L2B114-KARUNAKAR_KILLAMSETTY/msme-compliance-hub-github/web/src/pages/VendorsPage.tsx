import { useState } from 'react';
import { keepPreviousData, useQuery } from '@tanstack/react-query';
import { useNavigate } from 'react-router-dom';
import type { SortingState } from '@tanstack/react-table';
import { listVendors } from '@/api/vendors';
import { VENDOR_STATUSES, type VendorV } from '@/api/types';
import { Card, Checkbox, DataTable, Input, PageHeader, Pager, Pill, Select, StatusPill, type ColumnDef } from '@/components/ui';
import { HelpLink } from '@/context/HelpContext';
import { useUrlState } from '@/lib/useUrlState';
import { useDebounce } from '@/lib/useDebounce';
import { formatDate, formatINR } from '@/lib/format';

const PAGE = 50;

export default function VendorsPage() {
  const [f, set] = useUrlState(['q', 'status', 'sap_mismatch', 'reverify', 'name_mismatch', 'pan_issue', 'page'] as const);
  const [sorting, setSorting] = useState<SortingState>([]);
  const page = Number(f.page || 0);
  const search = useDebounce(f.q, 300);
  const nav = useNavigate();
  const sort = sorting[0] ? { col: sorting[0].id, asc: !sorting[0].desc } : undefined;
  const q = useQuery({
    queryKey: ['vendors', search, f.status, f.sap_mismatch, f.reverify, f.name_mismatch, f.pan_issue, page, sort],
    queryFn: () => listVendors({ search, status: f.status, sapMismatch: !!f.sap_mismatch, reverifyDue: !!f.reverify, nameMismatch: !!f.name_mismatch, panIssue: !!f.pan_issue, page, pageSize: PAGE, sort }),
    placeholderData: keepPreviousData,
  });

  const columns: ColumnDef<VendorV>[] = [
    {
      id: 'enterprise_name',
      header: 'Vendor',
      accessorKey: 'enterprise_name',
      cell: ({ row: { original: v } }) => (
        <div className="min-w-[14rem]">
          <div className="font-medium">{v.enterprise_name}</div>
          <div className="text-2xs text-slate-500">{v.udyam_no}</div>
        </div>
      ),
    },
    { header: 'Status', accessorKey: 'derived_status', cell: ({ row: { original: v } }) => <div className="flex items-center gap-1"><StatusPill value={v.derived_status} />{v.derived_class && <span className="text-2xs text-slate-500">{v.derived_class}</span>}</div> },
    {
      header: 'SAP name / PAN',
      accessorKey: 'sap_name',
      enableSorting: false,
      cell: ({ row: { original: v } }) => (
        <div className="max-w-[16rem] text-xs">
          <div className={`truncate ${v.name_mismatch ? 'font-semibold text-red-600' : ''}`} title={v.name_mismatch ? 'SAP name differs from the Udyam name' : undefined}>{v.sap_name ?? '—'}</div>
          <div className={`num ${v.pan_issue ? 'text-red-600' : 'text-slate-500'}`} title={v.gstin ? `GSTIN ${v.gstin}` : undefined}>{v.pan ?? ''}{v.gstin ? ` · ${v.gstin}` : ''}</div>
        </div>
      ),
    },
    { header: 'SAP BP', accessorKey: 'bp_numbers', enableSorting: false, cell: ({ getValue }) => <span className="text-xs">{(getValue<string[] | null>() ?? []).join(', ') || '—'}</span> },
    {
      header: 'SAP tag',
      accessorKey: 'sap_tag_class',
      cell: ({ row: { original: v } }) => (
        <div className="flex items-center gap-1 text-xs">
          {v.sap_tag_class ?? '—'}
          {v.sap_mismatch && <Pill tone="red" title={`SAP tag valid to ${formatDate(v.sap_tag_valid_to)}`}>Mismatch</Pill>}
        </div>
      ),
    },
    { header: 'Re-verify', accessorKey: 'reverify_due', cell: ({ getValue }) => <span className="num whitespace-nowrap text-xs">{formatDate(getValue<string>())}</span> },
    { header: 'Open ₹', accessorKey: 'open_amount', meta: { align: 'right' }, cell: ({ getValue }) => formatINR(getValue<number>(), { symbol: false }) },
    { header: 'Overdue ₹', accessorKey: 'overdue_amount', meta: { align: 'right' }, cell: ({ getValue }) => { const v = getValue<number>(); return v ? <span className="font-semibold text-red-600">{formatINR(v, { symbol: false })}</span> : '0'; } },
    { header: 'Items', accessorKey: 'overdue_count', meta: { align: 'right' } },
  ];

  return (
    <div>
      <PageHeader title={<span className="inline-flex items-center gap-2">Vendor master <HelpLink helpKey="vendor.status" /></span>} sub="Derived MSME status from Udyam data and SAP tags." />
      <Card bodyClass="p-0">
        <div className="flex flex-wrap items-center gap-2 border-b border-slate-100 p-2 dark:border-slate-800">
          <Input className="w-64" placeholder="Search name or Udyam no.…" value={f.q} onChange={(e) => set({ q: e.target.value, page: null })} />
          <Select className="w-44" value={f.status} onChange={(e) => set({ status: e.target.value, page: null })} placeholder="All statuses" options={VENDOR_STATUSES} />
          <Checkbox label="SAP tag mismatch" checked={!!f.sap_mismatch} onChange={(v) => set({ sap_mismatch: v ? '1' : null, page: null })} />
          <Checkbox label="Re-verification due" checked={!!f.reverify} onChange={(v) => set({ reverify: v ? '1' : null, page: null })} />
          <Checkbox label="Name differs (SAP vs Udyam)" checked={!!f.name_mismatch} onChange={(v) => set({ name_mismatch: v ? '1' : null, page: null })} />
          <Checkbox label="PAN / GSTIN issue" checked={!!f.pan_issue} onChange={(v) => set({ pan_issue: v ? '1' : null, page: null })} />
        </div>
        <DataTable
          data={q.data?.rows}
          columns={columns}
          loading={q.isLoading}
          error={q.error}
          onRetry={() => q.refetch()}
          onRowClick={(v) => nav(`/vendors/${encodeURIComponent(v.udyam_no)}`)}
          sorting={sorting}
          onSortingChange={setSorting}
        />
        <Pager page={page} pageSize={PAGE} count={q.data?.count} onPage={(p) => set({ page: p ? String(p) : null })} />
      </Card>
    </div>
  );
}
