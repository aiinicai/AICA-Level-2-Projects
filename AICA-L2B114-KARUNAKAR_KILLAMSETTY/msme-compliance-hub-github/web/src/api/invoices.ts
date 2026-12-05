import { backend } from './client';
import type { Filter } from './backend';
import type { InvoiceInterest, InvoiceV, Paged, PaymentAllocation } from './types';

export interface InvoiceFilters {
  status?: string;
  /** 'fallback' = acceptance taken from invoice date or unknown (GRN date missing) */
  acceptance?: string;
  plant?: string;
  company_code?: string;
  vendor?: string;
  udyam_no?: string;
  from?: string;
  to?: string;
  page: number;
  pageSize: number;
  sort?: { col: string; asc: boolean };
}
function invoiceFilters(f: Omit<InvoiceFilters, 'page' | 'pageSize'>): Filter[] {
  const filters: Filter[] = [];
  if (f.status === 'OVERPAID') filters.push({ col: 'outstanding', op: 'lt', value: -1 });
  else if (f.status) filters.push({ col: 'status', op: 'eq', value: f.status });
  if (f.acceptance === 'fallback') {
    filters.push({ col: 'in_scope', op: 'eq', value: true });
    filters.push({ col: 'outstanding', op: 'gt', value: 0.5 });
    filters.push({ col: 'acceptance_source', op: 'in', value: ['INVOICE_DATE_FALLBACK'] });
  }
  if (f.plant) filters.push({ col: 'plant', op: 'eq', value: f.plant });
  if (f.company_code) filters.push({ col: 'company_code', op: 'eq', value: f.company_code });
  if (f.udyam_no) filters.push({ col: 'udyam_no', op: 'eq', value: f.udyam_no });
  if (f.from) filters.push({ col: 'invoice_date', op: 'gte', value: f.from });
  if (f.to) filters.push({ col: 'invoice_date', op: 'lte', value: f.to });
  return filters;
}
export async function listInvoices(f: InvoiceFilters): Promise<Paged<InvoiceV>> {
  return backend.list<InvoiceV>('invoice_v', {
    filters: invoiceFilters(f),
    search: f.vendor ? { cols: ['vendor_name', 'udyam_no', 'doc_no', 'invoice_ref', 'bp_number', 'purch_group'], text: f.vendor } : undefined,
    order: [f.sort ?? { col: 'days_overdue', asc: false }, { col: 'id' }],
    range: [f.page * f.pageSize, f.page * f.pageSize + f.pageSize - 1],
    count: true,
  });
}
/** All rows for export (capped). */
export async function listInvoicesAll(f: Omit<InvoiceFilters, 'page' | 'pageSize'>, cap = 10000) {
  return (
    await backend.list<InvoiceV>('invoice_v', {
      filters: invoiceFilters(f),
      search: f.vendor ? { cols: ['vendor_name', 'udyam_no', 'doc_no', 'invoice_ref', 'bp_number', 'purch_group'], text: f.vendor } : undefined,
      order: [{ col: 'id' }],
      range: [0, cap - 1],
    })
  ).rows;
}
export async function getInvoice(id: number) {
  const { rows } = await backend.list<InvoiceV>('invoice_v', { filters: [{ col: 'id', op: 'eq', value: id }] });
  return rows[0] ?? null;
}
export async function listAllocations(id: number) {
  return (await backend.list<PaymentAllocation>('payment_allocation', { filters: [{ col: 'invoice_id', op: 'eq', value: id }], order: [{ col: 'clearing_date' }] })).rows;
}
export const invoiceInterest = (id: number, asOn?: string) =>
  backend.rpc<InvoiceInterest>('invoice_interest', { p_invoice_id: id, ...(asOn ? { p_as_on: asOn } : {}) });
