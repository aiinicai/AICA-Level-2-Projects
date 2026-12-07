import { useState } from 'react';
import { keepPreviousData, useQuery } from '@tanstack/react-query';
import { useNavigate } from 'react-router-dom';
import { Download } from 'lucide-react';
import type { SortingState } from '@tanstack/react-table';
import { listInvoices, listInvoicesAll } from '@/api/invoices';
import { INVOICE_STATUSES, type InvoiceV } from '@/api/types';
import { Button, Card, DataTable, Input, PageHeader, Pager, Pill, Select, StatusPill, statusLabel, type ColumnDef, useToast } from '@/components/ui';
import { useCompanies, usePlants } from '@/lib/useRefData';
import { useUrlState } from '@/lib/useUrlState';
import { useDebounce } from '@/lib/useDebounce';
import { formatDate, formatINR } from '@/lib/format';
import { exportToExcel } from '@/lib/excel';

const PAGE = 50;
const EXPORT_COLS = ['id', 'company_code', 'fiscal_year', 'doc_no', 'line_item', 'bp_number', 'udyam_no', 'vendor_name', 'msme_status', 'plant', 'po_number', 'gl_type', 'invoice_ref', 'invoice_date', 'acceptance_date', 'acceptance_source', 'credit_days', 'appointed_day', 'gross_amount', 'gst_amount', 'tds_amount', 'net_payable', 'paid_amount', 'outstanding', 'last_payment_date', 'status', 'days_overdue', 'dispute_flag', 'hold_reason', 'interest_to_date'];

export default function InvoicesPage() {
  const [f, set] = useUrlState(['status', 'acc', 'plant', 'company', 'vendor', 'from', 'to', 'page'] as const);
  const [sorting, setSorting] = useState<SortingState>([]);
  const page = Number(f.page || 0);
  const vendor = useDebounce(f.vendor, 300);
  const plants = usePlants();
  const companies = useCompanies();
  const nav = useNavigate();
  const { error } = useToast();
  const [exporting, setExporting] = useState(false);
  const sort = sorting[0] ? { col: sorting[0].id, asc: !sorting[0].desc } : undefined;
  const filt = { status: f.status, acceptance: f.acc, plant: f.plant, company_code: f.company, vendor, from: f.from, to: f.to };
  const q = useQuery({
    queryKey: ['invoices', filt, page, sort],
    queryFn: () => listInvoices({ ...filt, page, pageSize: PAGE, sort }),
    placeholderData: keepPreviousData,
  });

  const columns: ColumnDef<InvoiceV>[] = [
    { id: 'vendor_name', header: 'Vendor', accessorKey: 'vendor_name', cell: ({ row: { original: i } }) => <div className="min-w-[12rem]"><div className="font-medium">{i.vendor_name}</div><div className="text-2xs text-slate-500">{i.msme_class ? `${i.msme_class} · ` : ''}{i.msme_status}</div></div> },
    { id: 'doc_no', header: 'Doc / inv', accessorKey: 'doc_no', cell: ({ row: { original: i } }) => <span className="whitespace-nowrap">{i.doc_no} / {i.invoice_ref ?? '—'}</span> },
    { header: 'Plant', accessorKey: 'plant' },
    { header: 'Doc type', accessorKey: 'doc_type' },
    { header: 'Purch. org', accessorKey: 'purch_org' },
    { header: 'Purch. grp', accessorKey: 'purch_group' },
    { header: 'Inv date', accessorKey: 'invoice_date', cell: ({ getValue }) => <span className="num whitespace-nowrap">{formatDate(getValue<string>())}</span> },
    { header: 'Accepted', accessorKey: 'acceptance_date', cell: ({ row: { original: i } }) => <span className="num whitespace-nowrap">{formatDate(i.acceptance_date)}{i.acceptance_source === 'INVOICE_DATE_FALLBACK' && <span title="Invoice date fallback" className="text-amber-600"> *</span>}</span> },
    { header: 'Due', accessorKey: 'appointed_day', cell: ({ getValue }) => <span className="num whitespace-nowrap">{formatDate(getValue<string>())}</span> },
    { header: 'Outstanding ₹', accessorKey: 'outstanding', meta: { align: 'right' }, cell: ({ getValue }) => formatINR(getValue<number>(), { symbol: false }) },
    { header: 'Status', accessorKey: 'status', cell: ({ row: { original: i } }) => <div className="flex flex-wrap items-center gap-1 whitespace-nowrap"><StatusPill value={i.status} />{i.status === 'OVERDUE' && <span className="text-2xs text-red-600">{i.days_overdue} d</span>}{i.status === 'DUE_SOON' && <span className="text-2xs text-amber-600">in {i.days_to_due} d</span>}{i.dispute_flag && <Pill tone="amber">Disputed</Pill>}</div> },
    { header: 'Interest ₹', accessorKey: 'interest_to_date', meta: { align: 'right' }, cell: ({ getValue }) => formatINR(getValue<number>(), { symbol: false }) },
  ];

  return (
    <div>
      <PageHeader
        title="Invoices"
        sub="MSE payables with appointed day, status and Sec 16 interest to date."
        actions={
          <Button
            icon={<Download className="h-4 w-4" />}
            loading={exporting}
            onClick={async () => {
              setExporting(true);
              try {
                const rows = await listInvoicesAll(filt);
                exportToExcel('invoices', EXPORT_COLS.map((k) => ({ key: k, label: k })), rows as unknown as Record<string, unknown>[]);
              } catch (e) {
                error(e);
              } finally {
                setExporting(false);
              }
            }}
          >
            Export
          </Button>
        }
      />
      <Card bodyClass="p-0">
        <div className="flex flex-wrap items-end gap-2 border-b border-slate-100 p-2 dark:border-slate-800">
          <Input className="w-56" placeholder="Vendor, Udyam, doc, BP…" value={f.vendor} onChange={(e) => set({ vendor: e.target.value, page: null })} />
          <Select className="w-40" value={f.status} onChange={(e) => set({ status: e.target.value, page: null })} placeholder="All statuses" options={[...INVOICE_STATUSES.map((s) => ({ value: s, label: statusLabel(s) })), { value: 'OVERPAID', label: 'Overpaid (paid more than payable)' }]} />
          {f.acc === 'fallback' && (
            <button className="rounded-full bg-amber-50 px-2 py-1 text-xs text-amber-800 dark:bg-amber-950/40 dark:text-amber-200" onClick={() => set({ acc: null, page: null })} title="Remove filter">
              GRN date missing (invoice date used) ×
            </button>
          )}
          <Select className="w-36" value={f.company} onChange={(e) => set({ company: e.target.value, page: null })} placeholder="All companies" options={(companies.data ?? []).map((c) => c.company_code)} />
          <Select className="w-44" value={f.plant} onChange={(e) => set({ plant: e.target.value, page: null })} placeholder="All plants" options={(plants.data ?? []).map((p) => ({ value: p.plant_code, label: `${p.plant_code} · ${p.name}` }))} />
          <label className="flex items-center gap-1 text-xs text-slate-500">Inv date <Input type="date" className="w-36" value={f.from} onChange={(e) => set({ from: e.target.value, page: null })} /></label>
          <label className="flex items-center gap-1 text-xs text-slate-500">to <Input type="date" className="w-36" value={f.to} onChange={(e) => set({ to: e.target.value, page: null })} /></label>
          {(f.status || f.plant || f.vendor || f.from || f.to || f.company) && (
            <button className="text-xs underline" onClick={() => set({ status: null, plant: null, vendor: null, from: null, to: null, company: null, page: null })}>Clear</button>
          )}
        </div>
        <DataTable data={q.data?.rows} columns={columns} loading={q.isLoading} error={q.error} onRetry={() => q.refetch()} onRowClick={(i) => nav(`/invoices/${i.id}`)} sorting={sorting} onSortingChange={setSorting} />
        <Pager page={page} pageSize={PAGE} count={q.data?.count} onPage={(p) => set({ page: p ? String(p) : null })} />
      </Card>
    </div>
  );
}
