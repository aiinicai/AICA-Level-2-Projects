// Types mirror docs/API_CONTRACT.md (v1). Keep in sync with the contract, not with the DB internals.

export type Role = 'ADMIN' | 'APPROVER' | 'AP' | 'MDM' | 'PLANT' | 'VIEWER';
export const ROLES: Role[] = ['ADMIN', 'APPROVER', 'AP', 'MDM', 'PLANT', 'VIEWER'];

export type VendorStatus = 'MSE' | 'MED-PROTECTED' | 'MEDIUM' | 'TRADER-PSL' | 'NON-MSME' | 'UNVERIFIED';
export const VENDOR_STATUSES: VendorStatus[] = ['MSE', 'MED-PROTECTED', 'MEDIUM', 'TRADER-PSL', 'NON-MSME', 'UNVERIFIED'];

export type InvoiceStatus =
  | 'NOT_DUE'
  | 'DUE_SOON'
  | 'OVERDUE'
  | 'PAID_ON_TIME'
  | 'PAID_LATE'
  | 'OUT_OF_SCOPE'
  | 'NO_ACCEPTANCE'
  | 'CANCELLED';
export const INVOICE_STATUSES: InvoiceStatus[] = [
  'NOT_DUE',
  'DUE_SOON',
  'OVERDUE',
  'PAID_ON_TIME',
  'PAID_LATE',
  'OUT_OF_SCOPE',
  'NO_ACCEPTANCE',
  'CANCELLED',
];

export type ISODate = string; // YYYY-MM-DD
export type ISODateTime = string;

export interface Me {
  id: string;
  email: string;
  full_name: string | null;
  role: Role;
  company_codes: string[] | null;
  plants: string[] | null;
  units?: string[] | null;
  purch_groups?: string[] | null;
  active: boolean;
  must_change_password?: boolean;
}

export interface Company {
  company_code: string;
  name: string;
  pan: string | null;
  cin: string | null;
}
export interface Plant {
  plant_code: string;
  company_code: string;
  name: string;
  unit?: string | null;
}

export interface AppUser {
  id: string;
  email: string;
  full_name: string | null;
  role: Role;
  company_codes: string[] | null;
  plants: string[] | null;
  units?: string[] | null;
  purch_groups?: string[] | null;
  active: boolean;
}

export interface Vendor {
  udyam_no: string;
  enterprise_name: string;
  org_type: string | null;
  major_activity: string | null;
  psl_only: boolean | null;
  nic_codes: string[] | string | null;
  incorporation_date: ISODate | null;
  commencement_date: ISODate | null;
  registration_date: ISODate | null;
  derived_status: VendorStatus | null;
  derived_class: string | null;
  status_reason: string | null;
  status_from: ISODate | null;
  protected_till: ISODate | null;
  reverify_due: ISODate | null;
  last_verified_on: ISODate | null;
  verification_source: string | null;
  notes: string | null;
  updated_at: ISODateTime | null;
}

export interface VendorV extends Vendor {
  name_mismatch?: boolean;
  pan_issue?: boolean;
  sap_name?: string | null;
  pan?: string | null;
  gstin?: string | null;
  bp_numbers: string[] | null;
  sap_tag_class: string | null;
  sap_tag_valid_to: ISODate | null;
  sap_mismatch: boolean | null;
  open_amount: number | null;
  overdue_amount: number | null;
  overdue_count: number | null;
}

export interface UdyamClassification {
  udyam_no: string;
  fy: string;
  class_type: 'Micro' | 'Small' | 'Medium' | string;
  class_date: ISODate | null;
  source: string | null;
}

export interface VendorBp {
  bp_number: string;
  udyam_no: string;
  vendor_name: string | null;
  pan?: string | null;
  gstin?: string | null;
  sap_id_type: 'MSME01' | 'MSME02' | 'MSME03' | string | null;
  sap_institution: string | null;
  sap_entry_date: ISODate | null;
  sap_valid_from: ISODate | null;
  sap_valid_to: ISODate | null;
  treds_enabled: boolean | null;
  treds_platform_ids: unknown;
}

export interface VendorDocument {
  id: number;
  udyam_no: string;
  doc_type: string | null;
  file_path: string;
  file_name: string;
  uploaded_by: string | null;
  uploaded_at: ISODateTime | null;
}

export interface VendorStatusExplain {
  udyam_no: string;
  name: string;
  status: VendorStatus | string;
  class: string | null;
  reason: string | null;
  status_from: ISODate | null;
  protected_till: ISODate | null;
  history: { fy: string; class_type: string; class_date: ISODate | null }[];
  sap_tags: { bp_number: string; sap_id_type: string | null; sap_valid_to: ISODate | null }[];
  sap_mismatch: boolean;
}

export type RateStatus = 'PENDING' | 'APPROVED' | 'REJECTED';
export interface RateMaster {
  id: number;
  effective_from: ISODate;
  effective_to: ISODate | null;
  repo_rate: number;
  msf_spread: number;
  bank_rate: number;
  multiplier: number;
  msme_rate: number;
  reference: string | null;
  status: RateStatus;
  created_by: string | null;
  approved_by: string | null;
  approved_at: ISODateTime | null;
  locked: boolean | null;
}

export interface AppSetting {
  key: string;
  value: unknown;
  description: string | null;
}

export interface InvoiceV {
  id: number;
  cancelled?: boolean;
  retention_amount?: number | null;
  doc_type?: string | null;
  purch_org?: string | null;
  purch_group?: string | null;
  company_code: string;
  fiscal_year: string | number;
  doc_no: string;
  line_item: string | number;
  bp_number: string | null;
  udyam_no: string | null;
  vendor_name: string | null;
  msme_status: VendorStatus | string | null;
  msme_class: string | null;
  plant: string | null;
  plant_name: string | null;
  po_number: string | null;
  gl_type: 'REVENUE' | 'CAPITAL' | string | null;
  invoice_ref: string | null;
  invoice_date: ISODate | null;
  posting_date: ISODate | null;
  delivery_date: ISODate | null;
  objection_date: ISODate | null;
  defect_cleared_date: ISODate | null;
  acceptance_date: ISODate | null;
  acceptance_source: 'DELIVERY' | 'DEFECT_CLEARED' | 'INVOICE_DATE_FALLBACK' | string | null;
  agreed_credit_days: number | null;
  credit_days: number | null;
  appointed_day: ISODate | null;
  gross_amount: number | null;
  gst_amount: number | null;
  tds_amount: number | null;
  net_payable: number | null;
  paid_amount: number | null;
  outstanding: number | null;
  last_payment_date: ISODate | null;
  status: InvoiceStatus | string;
  days_overdue: number | null;
  days_to_due: number | null;
  dispute_flag: boolean | null;
  hold_reason: string | null;
  in_scope: boolean | null;
  interest_to_date: number | null;
  open_task_id: number | null;
}

export interface PaymentAllocation {
  id: number;
  invoice_id: number;
  clearing_doc: string;
  clearing_date: ISODate;
  amount: number;
  mode: 'F110' | 'MANUAL' | 'TREDS' | 'DEBIT_NOTE' | string;
}

export interface InterestSlice {
  seg_from: ISODate;
  seg_to: ISODate;
  block_no: number;
  principal: number;
  annual_rate: number;
  days: number;
  block_days: number;
  interest: number;
}
export interface InterestCalc {
  total: number;
  days: number;
  basis: string;
  slices: InterestSlice[];
}
export type InvoiceInterest = InterestCalc & Partial<InvoiceV>;

export type RunType = 'ADHOC' | 'MONTH_END' | 'YEAR_END';
export type RunStatus = 'DRAFT' | 'SUBMITTED' | 'FROZEN' | 'REJECTED';
export interface InterestRun {
  id: number;
  run_type: RunType;
  company_code: string;
  period_from: ISODate;
  period_to: ISODate;
  status: RunStatus;
  totals: { items?: number; principal_delayed?: number; interest_period?: number; interest_cumulative?: number } | null;
  created_by: string | null;
  created_at: ISODateTime;
  submitted_by: string | null;
  submitted_at: ISODateTime | null;
  decided_by: string | null;
  decided_at: ISODateTime | null;
  decision_note: string | null;
}
export interface InterestRunItem {
  run_id: number;
  invoice_id: number;
  vendor_name: string | null;
  udyam_no: string | null;
  doc_no: string | null;
  appointed_day: ISODate | null;
  end_date: ISODate | null;
  principal: number;
  interest_period: number;
  interest_cumulative: number;
  rates: string | null;
}

export type TaskBucket = 'DUE_SOON' | 'OVERDUE' | 'DATA';
export type TaskStatus = 'OPEN' | 'IN_PROGRESS' | 'CLOSED';
export interface ActionTask {
  id: number;
  purch_org?: string | null;
  purch_group?: string | null;
  invoice_id: number | null;
  udyam_no: string | null;
  vendor_name: string | null;
  company_code: string | null;
  plant: string | null;
  bucket: TaskBucket;
  title: string;
  owner_group: string | null;
  reason_code: string | null;
  status: TaskStatus;
  escalation_level: number;
  due_by: ISODate | null;
  amount: number | null;
  days_overdue: number | null;
  created_at: ISODateTime;
  updated_at: ISODateTime | null;
  closed_at: ISODateTime | null;
  comment_count: number | null;
}
export interface TaskComment {
  id: number;
  task_id: number;
  user_id: string | null;
  user_name: string | null;
  body: string;
  created_at: ISODateTime;
}
export interface ReasonCode {
  code: string;
  description: string;
}

export interface InvoiceTimeline {
  invoice: Partial<InvoiceV> | null;
  events: { date: ISODate | null; event: string; detail: string | null }[];
  interest_to_date: number | null;
  tasks: Partial<ActionTask>[];
}

export type EventStatus = 'PLANNED' | 'IN_PROGRESS' | 'DONE';
export interface ComplianceEvent {
  id: number;
  code: string;
  title: string;
  law: string | null;
  due_date: ISODate;
  owner_role: string | null;
  status: EventStatus;
  evidence_path: string | null;
  notes: string | null;
}

export interface ReportColumn {
  key: string;
  label: string;
  type?: 'text' | 'number' | 'amount' | 'date' | 'percent' | 'int' | string;
}
export interface ReportResult {
  report_code: string;
  title: string;
  params: Record<string, unknown>;
  generated_at: ISODateTime;
  columns: ReportColumn[];
  rows: Record<string, unknown>[];
  summary: Record<string, unknown>;
  notes: string[];
}
export interface ReportSnapshot {
  id: number;
  report_code: string;
  company_code: string | null;
  params: Record<string, unknown> | null;
  data: ReportResult | null;
  status: 'DRAFT' | 'FROZEN';
  created_by: string | null;
  created_at: ISODateTime;
  frozen_by: string | null;
  frozen_at: ISODateTime | null;
}

export interface ImportBatch {
  id: number;
  feed: string;
  file_name: string | null;
  source: 'UPLOAD' | 'ODATA' | string;
  row_count: number | null;
  inserted: number | null;
  updated: number | null;
  error_count: number | null;
  control_total: number | null;
  status: string | null;
  created_by: string | null;
  created_at: ISODateTime;
}
export interface ImportError {
  batch_id: number;
  row_no: number;
  message: string;
  payload: unknown;
}
export interface ImportResult {
  batch_id: number;
  row_count: number;
  inserted: number;
  updated: number;
  error_count: number;
  errors: { row_no: number; message: string }[];
}

export interface HelpArticle {
  id: string;
  section_no: number | null;
  title: string;
  body_md: string;
  tags: string[] | null;
  help_keys: string[] | null;
  version: number | null;
  reviewed_on: ISODate | null;
  status: 'PUBLISHED' | 'DRAFT';
  open_point: boolean | null;
}
export interface HelpSearchHit {
  id: string;
  section_no: number | null;
  title: string;
  snippet: string;
  rank: number;
}

export interface Notification {
  id: number;
  user_id: string | null;
  role: string | null;
  channel: 'EMAIL' | 'INAPP' | 'TEAMS';
  subject: string;
  body: string | null;
  link: string | null;
  created_at: ISODateTime;
  read_at: ISODateTime | null;
  sent_at: ISODateTime | null;
}

export interface AuditLog {
  id: number;
  table_name: string;
  record_pk: string | null;
  action: string;
  old_data: unknown;
  new_data: unknown;
  changed_by: string | null;
  changed_at: ISODateTime;
}

export interface Amt {
  amount: number;
  count: number;
}
export interface DashboardSummary {
  as_on: ISODate;
  mse_outstanding: Amt;
  due_7: Amt;
  overdue: Amt & { vendors: number };
  interest_fy: number;
  risk_43bh: number;
  rate_current: number | null;
  ageing: { bucket: string; undisputed: number; disputed: number }[];
  by_plant: { plant: string; name: string; amount: number; count: number }[];
  top_vendors: { udyam_no: string; name: string; amount: number; count: number; max_days: number }[];
  trend: { month: string; overdue_amount: number; paid_late_amount: number }[];
  data_quality: { sap_mismatch: number; missing_acceptance: number; reverify_due: number; unverified: number; name_mismatch?: number; pan_gstin?: number };
  calendar: { id: number; title: string; due_date: ISODate; status: string; days_left: number }[];
  last_import: { feed: string; created_at: ISODateTime } | null;
}

export interface RefreshResult {
  vendors: number;
  invoices: number;
  tasks_opened: number;
  tasks_closed: number;
  notifications: number;
}

export interface ChatCitation {
  type: 'help' | 'invoice' | 'vendor';
  id: string | number;
  label: string;
}
export interface ChatResponse {
  session_id: string;
  answer: string;
  citations: ChatCitation[];
  tools_used: (string | { name: string })[];
}

export interface Paged<T> {
  rows: T[];
  count: number | null;
}
