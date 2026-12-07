import { backend } from './client';
import type { Filter } from './backend';
import type { InvoiceV, Paged, UdyamClassification, VendorBp, VendorDocument, VendorStatusExplain, VendorV } from './types';
import { todayISO } from '@/lib/dates';

export interface VendorFilters {
  search?: string;
  status?: string;
  sapMismatch?: boolean;
  reverifyDue?: boolean;
  nameMismatch?: boolean;
  panIssue?: boolean;
  page: number;
  pageSize: number;
  sort?: { col: string; asc: boolean };
}
export async function listVendors(f: VendorFilters): Promise<Paged<VendorV>> {
  const filters: Filter[] = [];
  if (f.status) filters.push({ col: 'derived_status', op: 'eq', value: f.status });
  if (f.sapMismatch) filters.push({ col: 'sap_mismatch', op: 'eq', value: true });
  if (f.reverifyDue) filters.push({ col: 'reverify_due', op: 'lte', value: todayISO() });
  if (f.nameMismatch) filters.push({ col: 'name_mismatch', op: 'eq', value: true });
  if (f.panIssue) filters.push({ col: 'pan_issue', op: 'eq', value: true });
  return backend.list<VendorV>('vendor_v', {
    filters,
    search: f.search ? { cols: ['enterprise_name', 'udyam_no', 'sap_name', 'pan', 'gstin'], text: f.search } : undefined,
    order: [f.sort ?? { col: 'overdue_amount', asc: false }, { col: 'enterprise_name' }],
    range: [f.page * f.pageSize, f.page * f.pageSize + f.pageSize - 1],
    count: true,
  });
}
export async function getVendor(udyam: string) {
  const { rows } = await backend.list<VendorV>('vendor_v', { filters: [{ col: 'udyam_no', op: 'eq', value: udyam }] });
  return rows[0] ?? null;
}
export async function listClassifications(udyam: string) {
  return (await backend.list<UdyamClassification>('udyam_classification', { filters: [{ col: 'udyam_no', op: 'eq', value: udyam }], order: [{ col: 'fy', asc: false }] })).rows;
}
export async function listVendorBps(udyam: string) {
  return (await backend.list<VendorBp>('vendor_bp', { filters: [{ col: 'udyam_no', op: 'eq', value: udyam }], order: [{ col: 'bp_number' }] })).rows;
}
export async function listVendorDocs(udyam: string) {
  return (await backend.list<VendorDocument>('vendor_document', { filters: [{ col: 'udyam_no', op: 'eq', value: udyam }], order: [{ col: 'uploaded_at', asc: false }] })).rows;
}
export async function listVendorInvoices(udyam: string) {
  return (await backend.list<InvoiceV>('invoice_v', { filters: [{ col: 'udyam_no', op: 'eq', value: udyam }], order: [{ col: 'appointed_day', asc: false }], range: [0, 499] })).rows;
}
export const vendorStatusExplain = (udyam: string) => backend.rpc<VendorStatusExplain>('vendor_status_explain', { p_udyam_no: udyam });
export interface VendorPatch {
  notes?: string | null;
  reverify_due?: string | null;
  psl_only?: boolean | null;
  last_verified_on?: string | null;
}
export const updateVendor = (udyam: string, patch: VendorPatch) => backend.rpc<void>('vendor_update', { p_udyam_no: udyam, p_patch: patch });

export const VENDOR_DOC_BUCKET = 'vendor-docs';
export async function uploadVendorDoc(udyam: string, file: File, docType: string) {
  const path = `${udyam}/${file.name}`;
  const stored = await backend.upload(VENDOR_DOC_BUCKET, path, file);
  return backend.insert<VendorDocument>('vendor_document', { udyam_no: udyam, doc_type: docType, file_path: stored || path, file_name: file.name });
}
export const vendorDocUrl = (path: string) => backend.signedUrl(VENDOR_DOC_BUCKET, path);
export const searchVendors = (text: string, status?: string, limit = 20) =>
  backend.rpc<VendorV[]>('search_vendors', { p_text: text, p_status: status ?? null, p_limit: limit });
