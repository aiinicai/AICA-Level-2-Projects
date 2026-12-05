// SAMPLE DATA for VITE_USE_MOCK=true. Fictional figures for demo only - not real Star Cement data
// (vendor names/Udyam numbers are illustrative samples taken from the design wireframes).
import { addDays, todayISO, diffDays } from '@/lib/dates';
import { calcSec16 } from '@/lib/interest';
import type {
  ActionTask,
  AppSetting,
  AppUser,
  AuditLog,
  Company,
  ComplianceEvent,
  HelpArticle,
  ImportBatch,
  ImportError,
  InterestRun,
  InvoiceV,
  Notification,
  PaymentAllocation,
  Plant,
  RateMaster,
  ReasonCode,
  ReportSnapshot,
  TaskComment,
  UdyamClassification,
  Vendor,
  VendorBp,
  VendorDocument,
} from '@/api/types';

export const SAMPLE_TAG = 'SAMPLE DATA';
const T = todayISO();

let seed = 20261129;
function rnd(): number {
  seed = (seed * 1103515245 + 12345) & 0x7fffffff;
  return seed / 0x7fffffff;
}
function pick<T>(a: T[]): T {
  return a[Math.floor(rnd() * a.length)];
}

export const companies: Company[] = [
  { company_code: '1000', name: 'Star Cement Ltd (sample)', pan: 'AAAAA0000A', cin: 'L00000ML0000PLC000000' },
  { company_code: '2000', name: 'Star Cement Meghalaya Ltd (sample)', pan: 'BBBBB0000B', cin: null },
];
export const plants: Plant[] = [
  { plant_code: 'P100', company_code: '1000', name: 'Lumshnong' },
  { plant_code: 'P110', company_code: '1000', name: 'Guwahati GU' },
  { plant_code: 'P120', company_code: '1000', name: 'Siliguri' },
  { plant_code: 'P210', company_code: '2000', name: 'Sonapur' },
];

const v = (x: Partial<Vendor> & Pick<Vendor, 'udyam_no' | 'enterprise_name'>): Vendor => ({
  org_type: 'Private Limited Company',
  major_activity: 'Manufacturing',
  psl_only: false,
  nic_codes: null,
  incorporation_date: null,
  commencement_date: null,
  registration_date: '2021-03-15',
  derived_status: 'MSE',
  derived_class: 'Small',
  status_reason: null,
  status_from: '2026-04-01',
  protected_till: null,
  reverify_due: '2027-04-01',
  last_verified_on: addDays(T, -18),
  verification_source: 'UDYAM_BATCH',
  notes: null,
  updated_at: addDays(T, -18) + 'T06:00:00Z',
  ...x,
});

export const vendors: Vendor[] = [
  v({
    udyam_no: 'UDYAM-AS-03-0001587',
    enterprise_name: 'PREMIER CRYOGENICS LIMITED',
    org_type: 'Public Limited Company',
    registration_date: '2020-12-05',
    nic_codes: ['20111'],
    derived_class: 'Small',
    status_reason: 'Classified Small for FY 2026-27 (22-04-2026); Sec 15/16 apply from 01-Apr-2026. Moved down from Medium (2024-25).',
    notes: 'SAP tag MSME02 expired 31-Mar-2026 - renewal requested from MDM. (sample)',
  }),
  v({
    udyam_no: 'UDYAM-WB-09-0034537',
    enterprise_name: 'AIR VOICE COMMUNICATION',
    org_type: 'Proprietorship',
    major_activity: 'Trading',
    psl_only: true,
    derived_status: 'TRADER-PSL',
    derived_class: 'Micro',
    status_reason: 'Retail/wholesale trader registered for Priority Sector Lending only (OM 02-Jul-2021); Sec 15/16 do not apply.',
  }),
  v({
    udyam_no: 'UDYAM-AS-03-0004410',
    enterprise_name: 'ADVANCED CONTRACTORS & ENGINEERS',
    org_type: 'Partnership',
    major_activity: 'Services',
    derived_class: 'Small',
    status_reason: 'Small enterprise (services) for FY 2026-27.',
  }),
  v({
    udyam_no: 'UDYAM-ML-05-0000871',
    enterprise_name: 'KHASI HILLS LIMESTONE TRANSPORT',
    org_type: 'Proprietorship',
    major_activity: 'Services',
    derived_class: 'Micro',
    status_reason: 'Micro enterprise for FY 2026-27.',
    reverify_due: addDays(T, -5),
  }),
  v({
    udyam_no: 'UDYAM-AS-01-0012233',
    enterprise_name: 'BRAHMAPUTRA BEARINGS PVT LTD',
    derived_status: 'MED-PROTECTED',
    derived_class: 'Medium',
    status_from: '2026-04-01',
    protected_till: '2027-03-31',
    status_reason: 'Moved up Small -> Medium on 18-05-2026; keeps MSE benefits for 3 years of upward move (protected till 31-Mar-2027).',
  }),
  v({
    udyam_no: 'UDYAM-WB-10-0098765',
    enterprise_name: 'EASTERN REFRACTORIES PVT LTD',
    derived_status: 'MEDIUM',
    derived_class: 'Medium',
    status_reason: 'Medium enterprise since FY 2022-23; protection window lapsed.',
  }),
  v({
    udyam_no: 'UDYAM-AS-02-0055501',
    enterprise_name: 'NE PACKAGING INDUSTRIES',
    derived_status: 'UNVERIFIED',
    derived_class: null,
    status_reason: 'Udyam number only from SAP tag (MSME01); not yet verified on the Udyam portal.',
    last_verified_on: null,
    verification_source: 'SAP_TAG',
  }),
  v({
    udyam_no: 'UDYAM-MH-18-0123456',
    enterprise_name: 'SAHYADRI ELECTRICALS LLP',
    org_type: 'Limited Liability Partnership',
    derived_class: 'Small',
    status_reason: 'Small enterprise for FY 2026-27.',
  }),
];

export const classifications: UdyamClassification[] = [
  ['2026-27', 'Small', '2026-04-22'],
  ['2025-26', 'Small', '2025-04-01'],
  ['2024-25', 'Medium', '2024-04-27'],
  ['2023-24', 'Medium', '2023-05-09'],
  ['2022-23', 'Medium', '2022-06-26'],
].map(([fy, c, d]) => ({ udyam_no: 'UDYAM-AS-03-0001587', fy, class_type: c, class_date: d, source: 'UDYAM_BATCH' }));
for (const x of vendors.slice(1)) {
  if (!x.derived_class) continue;
  classifications.push({ udyam_no: x.udyam_no, fy: '2026-27', class_type: x.derived_class, class_date: '2026-04-15', source: 'UDYAM_BATCH' });
  classifications.push({
    udyam_no: x.udyam_no,
    fy: '2025-26',
    class_type: x.derived_status === 'MED-PROTECTED' ? 'Small' : x.derived_class,
    class_date: '2025-04-12',
    source: 'UDYAM_BATCH',
  });
}

export const vendorBps: VendorBp[] = [
  ['51000004', 0, 'MSME02', '2026-03-31'],
  ['51000112', 1, 'MSME01', '2027-03-31'],
  ['51000231', 2, 'MSME02', '2027-03-31'],
  ['51001877', 3, 'MSME01', '2027-03-31'],
  ['51001878', 3, 'MSME01', '2027-03-31'],
  ['51000310', 4, 'MSME02', '2027-03-31'],
  ['51000415', 5, 'MSME03', '2027-03-31'],
  ['51002001', 6, 'MSME01', '2027-03-31'],
  ['51000520', 7, 'MSME02', '2027-03-31'],
].map(([bp, i, t, to]) => ({
  bp_number: bp as string,
  udyam_no: vendors[i as number].udyam_no,
  vendor_name: vendors[i as number].enterprise_name,
  sap_id_type: t as string,
  sap_institution: 'Ministry of MSME',
  sap_entry_date: '2025-04-10',
  sap_valid_from: '2025-04-01',
  sap_valid_to: to as string,
  treds_enabled: bp === '51000231',
  treds_platform_ids: bp === '51000231' ? { RXIL: 'RX-SAMPLE-001' } : null,
}));

export const vendorDocs: VendorDocument[] = [
  { id: 1, udyam_no: 'UDYAM-AS-03-0001587', doc_type: 'UDYAM_CERT', file_path: 'UDYAM-AS-03-0001587/Udyam certificate.pdf', file_name: 'Udyam certificate.pdf', uploaded_by: 'mdm@sample', uploaded_at: '2026-04-22T10:00:00Z' },
  { id: 2, udyam_no: 'UDYAM-AS-03-0001587', doc_type: 'DECLARATION', file_path: 'UDYAM-AS-03-0001587/Vendor declaration.pdf', file_name: 'Vendor declaration.pdf', uploaded_by: 'mdm@sample', uploaded_at: '2026-04-25T10:00:00Z' },
];

export const rates: RateMaster[] = [
  { id: 1, effective_from: '2025-06-06', effective_to: '2026-09-30', repo_rate: 5.25, msf_spread: 0.25, bank_rate: 5.5, multiplier: 3, msme_rate: 16.5, reference: 'SAMPLE - RBI MPC statement (placeholder)', status: 'APPROVED', created_by: 'u-admin', approved_by: 'u-approver', approved_at: '2025-06-07T09:00:00Z', locked: true },
  { id: 2, effective_from: '2026-10-01', effective_to: null, repo_rate: 5.5, msf_spread: 0.25, bank_rate: 5.75, multiplier: 3, msme_rate: 17.25, reference: 'SAMPLE - MPC statement Oct-2026 (placeholder date)', status: 'APPROVED', created_by: 'u-admin', approved_by: 'u-approver', approved_at: '2026-10-02T09:00:00Z', locked: false },
];

export const settings: AppSetting[] = [
  { key: 'part_month_basis', value: 'CALENDAR', description: "Part-month basis: 'CALENDAR' (actual days / days in month) or 'DAYS_30'" },
  { key: 'interest_base', value: 'GROSS_LESS_TDS', description: 'Principal for interest: invoice incl. GST less TDS' },
  { key: 'default_credit_days', value: 15, description: 'Credit days when PO/contract has none (Sec 15)' },
  { key: 'max_credit_days', value: 45, description: 'Cap on agreed credit days (Sec 15)' },
  { key: 'alert_window_days', value: 7, description: 'DUE_SOON window in days' },
  { key: 'exclude_pre_registration', value: true, description: 'Exclude invoices dated before the Udyam registration date' },
];

// ---------------- invoices ----------------
const inScopeIdx = [0, 2, 3, 4, 6, 7];
const bpByVendor: Record<string, string> = {};
for (const b of vendorBps) bpByVendor[b.udyam_no] ??= b.bp_number;

export const invoices: InvoiceV[] = [];
export const allocations: PaymentAllocation[] = [];
let invId = 1001;

function mkInvoice(vi: number, acceptAgo: number, credit: number, gross: number, opts: Partial<InvoiceV> & { paidAfterDue?: number | null } = {}) {
  const vendor = vendors[vi];
  const plant = opts.plant ?? pick(plants.slice(0, 3)).plant_code;
  const pl = plants.find((p) => p.plant_code === plant)!;
  const acceptance = addDays(T, -acceptAgo);
  const invoiceDate = addDays(acceptance, -3);
  const appointed = addDays(acceptance, credit);
  const gst = Math.round(gross * 0.18 / 1.18);
  const tds = Math.round((gross - gst) * 0.01);
  const net = gross - tds;
  const inScope = ['MSE', 'MED-PROTECTED', 'UNVERIFIED'].includes(vendor.derived_status ?? '');
  let paid = 0;
  let lastPay: string | null = null;
  if (opts.paidAfterDue !== undefined && opts.paidAfterDue !== null) {
    lastPay = addDays(appointed, opts.paidAfterDue);
    if (lastPay <= T) paid = net;
    else lastPay = null;
  }
  const outstanding = net - paid;
  let status: string;
  if (!inScope) status = 'OUT_OF_SCOPE';
  else if (outstanding <= 0) status = lastPay! > appointed ? 'PAID_LATE' : 'PAID_ON_TIME';
  else if (appointed < T) status = 'OVERDUE';
  else if (diffDays(T, appointed) <= 7) status = 'DUE_SOON';
  else status = 'NOT_DUE';
  const id = invId++;
  const docNo = opts.doc_no ?? String(5100000000 + id * 7);
  const inv: InvoiceV = {
    id,
    company_code: pl.company_code,
    fiscal_year: 2026,
    doc_no: docNo,
    line_item: 1,
    bp_number: bpByVendor[vendor.udyam_no] ?? null,
    udyam_no: vendor.udyam_no,
    vendor_name: vendor.enterprise_name,
    msme_status: vendor.derived_status,
    msme_class: vendor.derived_class,
    plant,
    plant_name: pl.name,
    po_number: String(4500010000 + id),
    gl_type: rnd() > 0.85 ? 'CAPITAL' : 'REVENUE',
    invoice_ref: opts.invoice_ref ?? String(100 + Math.floor(rnd() * 9000)),
    invoice_date: invoiceDate,
    posting_date: addDays(invoiceDate, 2),
    delivery_date: acceptance,
    objection_date: null,
    defect_cleared_date: null,
    acceptance_date: acceptance,
    acceptance_source: 'DELIVERY',
    agreed_credit_days: credit === 15 ? null : credit,
    credit_days: credit,
    appointed_day: appointed,
    gross_amount: gross,
    gst_amount: gst,
    tds_amount: tds,
    net_payable: net,
    paid_amount: paid,
    outstanding,
    last_payment_date: lastPay,
    status,
    days_overdue: inScope && appointed < (lastPay ?? T) ? diffDays(appointed, lastPay ?? T) : 0,
    days_to_due: outstanding > 0 && appointed >= T ? diffDays(T, appointed) : null,
    dispute_flag: false,
    hold_reason: null,
    in_scope: inScope,
    interest_to_date: 0,
    open_task_id: null,
    ...opts,
  };
  if (inScope && inv.days_overdue && inv.days_overdue > 0) {
    inv.interest_to_date = calcSec16(net, appointed, lastPay ?? T, [], rates).total;
  }
  if (paid > 0 && lastPay) {
    allocations.push({ id: allocations.length + 1, invoice_id: id, clearing_doc: String(1500000000 + id), clearing_date: lastPay, amount: paid, mode: 'F110' });
  }
  invoices.push(inv);
  return inv;
}

// Named wireframe items
mkInvoice(0, 78, 45, 842500, { doc_no: '51000004', invoice_ref: '9087', plant: 'P100', hold_reason: 'QC hold' });
mkInvoice(0, 20, 45, 610000, { invoice_ref: '9112', plant: 'P100' });
mkInvoice(2, 28, 30, 315000, { doc_no: '51000231', invoice_ref: '774', plant: 'P110' });
mkInvoice(3, 30, 15, 96200, { doc_no: '51001877', invoice_ref: '115', plant: 'P100', dispute_flag: true });
mkInvoice(1, 40, 30, 58000, { plant: 'P120' });
// Random population
for (let i = 0; i < 44; i++) {
  const vi = pick([...inScopeIdx, ...inScopeIdx, 1, 5]);
  const ago = Math.floor(rnd() * 420) + 2;
  const credit = pick([15, 30, 45, 45]);
  const gross = Math.round((20000 + rnd() * 1400000) / 100) * 100;
  const r = rnd();
  const paidAfterDue = r < 0.3 ? -Math.floor(rnd() * 10) : r < 0.45 ? Math.floor(rnd() * 40) + 1 : null;
  mkInvoice(vi, ago, credit, gross, { paidAfterDue, plant: rnd() > 0.85 ? 'P210' : undefined, dispute_flag: rnd() > 0.92 });
}
// One without acceptance
{
  const inv = mkInvoice(7, 12, 45, 128400, { plant: 'P110' });
  Object.assign(inv, { acceptance_date: null, acceptance_source: null, delivery_date: null, appointed_day: null, status: 'NO_ACCEPTANCE', days_to_due: null, days_overdue: 0 });
}

// ---------------- tasks ----------------
export const reasonCodes: ReasonCode[] = [
  { code: 'GRN_PENDING', description: 'GRN / service entry pending' },
  { code: 'QC_HOLD', description: 'QC hold / written objection' },
  { code: 'DISPUTE', description: 'Commercial dispute' },
  { code: 'BUDGET', description: 'Budget / fund approval pending' },
  { code: 'BANK', description: 'Bank / payment run issue' },
  { code: 'DOCS', description: 'Vendor documents pending' },
  { code: 'OTHER', description: 'Other (see comment)' },
];

export const tasks: ActionTask[] = [];
export const comments: TaskComment[] = [];
let taskId = 501;
for (const inv of invoices) {
  if (inv.status !== 'OVERDUE' && inv.status !== 'DUE_SOON') continue;
  const od = inv.days_overdue ?? 0;
  const t: ActionTask = {
    id: taskId++,
    invoice_id: inv.id,
    udyam_no: inv.udyam_no,
    vendor_name: inv.vendor_name,
    company_code: inv.company_code,
    plant: inv.plant,
    bucket: inv.status as 'OVERDUE' | 'DUE_SOON',
    title: inv.status === 'OVERDUE' ? `Pay overdue inv ${inv.invoice_ref} (${od} d)` : `Due in ${inv.days_to_due} d: inv ${inv.invoice_ref}`,
    owner_group: `AP-${inv.plant_name?.split(' ')[0]}`,
    reason_code: inv.hold_reason ? 'QC_HOLD' : inv.dispute_flag ? 'DISPUTE' : od > 60 ? pick(['BUDGET', 'GRN_PENDING', null as unknown as string]) : null,
    status: od > 100 && rnd() > 0.5 ? 'IN_PROGRESS' : 'OPEN',
    escalation_level: od >= 45 ? (od >= 90 ? 3 : 2) : od >= 30 ? 1 : 0,
    due_by: inv.status === 'OVERDUE' ? addDays(T, 3) : inv.appointed_day,
    amount: inv.outstanding,
    days_overdue: od,
    created_at: addDays(inv.appointed_day ?? T, inv.status === 'OVERDUE' ? 1 : -7) + 'T06:00:00Z',
    updated_at: null,
    closed_at: null,
    comment_count: 0,
  };
  inv.open_task_id = t.id;
  tasks.push(t);
}
tasks.push({
  id: taskId++, invoice_id: null, udyam_no: 'UDYAM-AS-03-0001587', vendor_name: 'PREMIER CRYOGENICS LIMITED', company_code: '1000', plant: null,
  bucket: 'DATA', title: 'SAP tag MSME02 expired - renew BUT0ID validity', owner_group: 'MDM', reason_code: null, status: 'OPEN', escalation_level: 0,
  due_by: addDays(T, 7), amount: null, days_overdue: null, created_at: addDays(T, -19) + 'T06:00:00Z', updated_at: null, closed_at: null, comment_count: 1,
});
tasks.push({
  id: taskId++, invoice_id: null, udyam_no: 'UDYAM-AS-02-0055501', vendor_name: 'NE PACKAGING INDUSTRIES', company_code: '1000', plant: null,
  bucket: 'DATA', title: 'Verify Udyam number on portal (SAP tag only)', owner_group: 'MDM', reason_code: 'DOCS', status: 'OPEN', escalation_level: 0,
  due_by: addDays(T, 10), amount: null, days_overdue: null, created_at: addDays(T, -6) + 'T06:00:00Z', updated_at: null, closed_at: null, comment_count: 0,
});
comments.push({ id: 1, task_id: taskId - 2, user_id: 'u-mdm', user_name: 'MDM Desk (sample)', body: 'Asked vendor for fresh Udyam print; will update BUT0ID.', created_at: addDays(T, -10) + 'T11:20:00Z' });
const first = tasks.find((t) => t.invoice_id === 1001);
if (first) {
  first.comment_count = 1;
  comments.push({ id: 2, task_id: first.id, user_id: 'u-plant', user_name: 'Lumshnong QC (sample)', body: 'QC objection raised; vendor replacing 2 cylinders.', created_at: addDays(T, -60) + 'T09:00:00Z' });
}

// ---------------- calendar ----------------
const Y = Number(T.slice(0, 4));
const fyS = Number(T.slice(5, 7)) >= 4 ? Y : Y - 1;
export const events: ComplianceEvent[] = [
  { id: 1, code: 'MSME1_H1', title: `MSME-1 Apr-Sep ${fyS} (31-Oct)`, law: 'Companies Act Sec 405 / MSME-1', due_date: `${fyS}-10-31`, owner_role: 'AP', status: 'DONE', evidence_path: 'evidence/msme1-h1.pdf', notes: 'Filed (sample)' },
  { id: 2, code: 'AC_PACK_Q3', title: 'Audit Committee pack - Q3', law: 'Internal governance', due_date: `${fyS + 1}-01-15`, owner_role: 'AP', status: 'PLANNED', evidence_path: null, notes: null },
  { id: 3, code: 'REVERIFY', title: 'April re-verification of vendor Udyam data', law: 'MSMED Act / internal', due_date: `${fyS + 1}-04-30`, owner_role: 'MDM', status: 'PLANNED', evidence_path: null, notes: null },
  { id: 4, code: 'MSME1_H2', title: `MSME-1 Oct ${fyS}-Mar ${fyS + 1} (30-Apr)`, law: 'Companies Act Sec 405 / MSME-1', due_date: `${fyS + 1}-04-30`, owner_role: 'AP', status: 'PLANNED', evidence_path: null, notes: null },
  { id: 5, code: 'SEC22', title: 'Year-end Sec 22 note & Schedule III ageing', law: 'MSMED Act Sec 22 / Sch III', due_date: `${fyS + 1}-05-15`, owner_role: 'AP', status: 'PLANNED', evidence_path: null, notes: null },
  { id: 6, code: 'BRSR', title: 'BRSR MSME sourcing & payable days', law: 'SEBI LODR Reg 34(2)(f)', due_date: `${fyS + 1}-06-30`, owner_role: 'AP', status: 'PLANNED', evidence_path: null, notes: null },
  { id: 7, code: '3CD', title: 'Tax audit Form 3CD cl. 22 & 26', law: 'IT Act 43B(h)', due_date: `${fyS + 1}-09-30`, owner_role: 'AP', status: 'PLANNED', evidence_path: null, notes: null },
  { id: 8, code: 'AC_PACK_Q2', title: 'Audit Committee pack - Q2', law: 'Internal governance', due_date: `${fyS}-10-15`, owner_role: 'AP', status: 'DONE', evidence_path: null, notes: null },
  { id: 9, code: 'MONTH_END', title: 'Month-end interest accrual run', law: 'MSMED Sec 16', due_date: addDays(T, 2), owner_role: 'AP', status: 'IN_PROGRESS', evidence_path: null, notes: null },
];

// ---------------- runs ----------------
export const runs: InterestRun[] = [
  { id: 11, run_type: 'MONTH_END', company_code: '1000', period_from: `${fyS}-10-01`, period_to: `${fyS}-10-31`, status: 'FROZEN', totals: { items: 18, principal_delayed: 9850000, interest_period: 121400, interest_cumulative: 1655000 }, created_by: 'u-ap', created_at: `${fyS}-11-01T08:00:00Z`, submitted_by: 'u-ap', submitted_at: `${fyS}-11-02T08:00:00Z`, decided_by: 'u-approver', decided_at: `${fyS}-11-03T10:00:00Z`, decision_note: 'Agreed to GL (sample)' },
];

// ---------------- uploads ----------------
export const batches: ImportBatch[] = [
  { id: 301, feed: 'VENDOR_IDS', file_name: null, source: 'ODATA', row_count: 5281, inserted: 12, updated: 40, error_count: 0, control_total: null, status: 'OK', created_by: 'cron', created_at: T + 'T06:00:00Z' },
  { id: 302, feed: 'OPEN_ITEMS', file_name: null, source: 'ODATA', row_count: 1912, inserted: 44, updated: 1868, error_count: 0, control_total: 853000000, status: 'OK', created_by: 'cron', created_at: T + 'T06:02:00Z' },
  { id: 303, feed: 'UDYAM_BATCH', file_name: 'msme_batch_sample.xlsx', source: 'UPLOAD', row_count: 5058, inserted: 30, updated: 5014, error_count: 14, control_total: null, status: 'PARTIAL', created_by: 'mdm@sample', created_at: addDays(T, -18) + 'T14:00:00Z' },
];
export const importErrors: ImportError[] = Array.from({ length: 14 }, (_, i) => ({
  batch_id: 303,
  row_no: 120 + i * 37,
  message: i % 2 ? 'Udyam number format invalid' : "status is not 'Success' - skipped",
  payload: { udyam_number: i % 2 ? `UDYAM-XX-${i}` : `UDYAM-AS-03-00${10000 + i}`, status: i % 2 ? 'Success' : 'Failed' },
}));

// ---------------- help ----------------
const art = (id: string, section_no: number, title: string, body: string, help_keys: string[] = [], open_point = false): HelpArticle => ({
  id, section_no, title, body_md: `> **${SAMPLE_TAG}** - placeholder text for demo; the real content is imported from the compliance reference.\n\n${body}`,
  tags: [], help_keys, version: 1, reviewed_on: T, status: 'PUBLISHED', open_point,
});
export const help: HelpArticle[] = [
  art('s1', 1, 'Purpose & summary', '## Purpose\nThe Hub tracks payables to **micro and small** suppliers, computes Sec 16 interest and produces statutory disclosures.\n\n- MSMED Act 2006 Sec 15, 16, 22\n- Companies Act MSME-1\n- Income-tax 43B(h)'),
  art('s2', 2, 'Classification & Udyam', '## Udyam registration\nClassification is by investment and turnover. A vendor\'s class for a year comes from the Udyam portal.\n\n| Class | Investment | Turnover |\n|---|---|---|\n| Micro | <= 2.5 Cr | <= 10 Cr |\n| Small | <= 25 Cr | <= 100 Cr |\n| Medium | <= 125 Cr | <= 500 Cr |\n\n*(sample thresholds - verify against the reference)*', ['vendor.class']),
  art('s3', 3, 'MSMED payment obligations', '## Sec 15 - appointed day\nPay on or before the agreed date, which cannot exceed **45 days** from acceptance. With no agreement, **15 days**.\n\n## Sec 16 - interest\nCompound interest with **monthly rests** at **three times the bank rate** notified by RBI.\n\n`I = P[(1 + 3 x BR/12)^m - 1]`\n\nBank rate = repo + MSF spread.', ['rate.multiplier', 'rate.bank_rate', 'interest.calc', 'interest.run', 'action.queue.interest']),
  art('s4', 4, 'Income-tax (43B(h))', 'Amounts due to MSE vendors unpaid beyond the Sec 15 time limit are allowed only in the year of payment.', ['reports.43BH']),
  art('s5', 5, 'Companies Act disclosures', '## MSME-1\nHalf-yearly return of MSE dues outstanding > 45 days.\n\n## Sec 22 note\nFive-line disclosure in the annual accounts.', ['reports', 'reports.MSME1', 'reports.SEC22', 'reports.AGEING'], true),
  art('s6', 6, 'BRSR', 'MSME sourcing % and payable days (AP x 365 / procurement cost).', ['reports.BRSR']),
  art('s7', 7, 'TReDS & 2026 Act', 'TReDS onboarding and the factoring flow (future scope).'),
  art('s8', 8, 'Vendor classification', '## Derived status\n- **MSE** - micro/small; Sec 15/16 apply\n- **MED-PROTECTED** - medium within 3-year upward-move window\n- **TRADER-PSL** - trader registered for PSL only; excluded\n- **UNVERIFIED** - Udyam number from SAP tag only', ['vendor.status', 'vendor.sap_tag']),
  art('s9', 9, 'Annual report review', 'Checklist for the annual report MSME notes.'),
  art('s10', 10, 'Controls & calendar', '## Action queue\nItems open at T-7, T-3, T-1, overdue day 1, 30, 45+. Escalation: AP -> Plant head -> CFO.\n\nUse reason codes so MSME-1 "reason for delay" is populated.', ['action.queue', 'calendar']),
  art('s11', 11, 'FAQs', '### Does GST form part of principal?\nThe Hub uses invoice incl. GST less TDS (setting `interest_base`).'),
  art('glossary', 99, 'Glossary', '- **Appointed day** - day after which interest runs\n- **MSE** - micro or small enterprise\n- **MSF** - marginal standing facility\n- **FU** - factoring unit (TReDS)', ['glossary']),
];

// ---------------- users / notifications / audit ----------------
export const users: AppUser[] = [
  { id: 'u-admin', email: 'admin@sample.starcement.test', full_name: 'Sample Admin', role: 'ADMIN', company_codes: null, plants: null, active: true },
  { id: 'u-approver', email: 'cfo.office@sample.starcement.test', full_name: 'Sample Approver', role: 'APPROVER', company_codes: null, plants: null, active: true },
  { id: 'u-ap', email: 'ap@sample.starcement.test', full_name: 'Sample AP Lead', role: 'AP', company_codes: ['1000'], plants: null, active: true },
  { id: 'u-mdm', email: 'mdm@sample.starcement.test', full_name: 'Sample MDM', role: 'MDM', company_codes: null, plants: null, active: true },
  { id: 'u-plant', email: 'lumshnong@sample.starcement.test', full_name: 'Sample Plant User', role: 'PLANT', company_codes: ['1000'], plants: ['P100'], active: true },
  { id: 'u-new', email: 'new.joiner@sample.starcement.test', full_name: null, role: 'VIEWER', company_codes: null, plants: null, active: false },
];

export const notifications: Notification[] = [
  { id: 1, user_id: null, role: 'AP', channel: 'INAPP', subject: '6 MSE items fall due in 7 days (sample)', body: 'Open the action queue to review.', link: '/actions?bucket=DUE_SOON', created_at: T + 'T06:10:00Z', read_at: null, sent_at: null },
  { id: 2, user_id: null, role: 'AP', channel: 'INAPP', subject: 'Premier Cryogenics inv 9087 escalated (sample)', body: '33 days overdue - escalated to plant head.', link: '/actions?bucket=OVERDUE', created_at: addDays(T, -1) + 'T06:10:00Z', read_at: null, sent_at: null },
  { id: 3, user_id: 'u-admin', role: null, channel: 'INAPP', subject: 'Udyam batch import finished with 14 errors (sample)', body: null, link: '/uploads', created_at: addDays(T, -18) + 'T14:05:00Z', read_at: addDays(T, -17) + 'T09:00:00Z', sent_at: null },
];

export const audit: AuditLog[] = [
  { id: 1, table_name: 'rate_master', record_pk: '2', action: 'UPDATE', old_data: { status: 'PENDING' }, new_data: { status: 'APPROVED' }, changed_by: 'u-approver', changed_at: '2026-10-02T09:00:00Z' },
  { id: 2, table_name: 'vendor', record_pk: 'UDYAM-AS-03-0001587', action: 'UPDATE', old_data: { derived_class: 'Medium' }, new_data: { derived_class: 'Small' }, changed_by: 'batch', changed_at: '2026-04-22T14:00:00Z' },
  { id: 3, table_name: 'app_setting', record_pk: 'alert_window_days', action: 'UPDATE', old_data: { value: 5 }, new_data: { value: 7 }, changed_by: 'u-admin', changed_at: addDays(T, -40) + 'T10:00:00Z' },
  { id: 4, table_name: 'interest_run', record_pk: '11', action: 'UPDATE', old_data: { status: 'SUBMITTED' }, new_data: { status: 'FROZEN' }, changed_by: 'u-approver', changed_at: `${fyS}-11-03T10:00:00Z` },
];

export const snapshots: ReportSnapshot[] = [];
