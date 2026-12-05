// "Import feeds" table of API_CONTRACT.md
export interface FeedDef {
  code: string;
  label: string;
  required: string[];
  optional: string[];
  note?: string;
}
export const FEEDS: FeedDef[] = [
  { code: 'VENDOR_IDS', label: 'Vendor MSME IDs (SAP BUT0ID export)', required: ['udyam_number', 'business_partner', 'identification_type'], optional: ['vendor_name', 'pan', 'gstin', 'responsible_institution', 'entry_date', 'valid_from', 'valid_to'] },
  {
    code: 'UDYAM_BATCH',
    label: 'Udyam verification batch (verifier tool output)',
    required: ['udyam_number', 'enterprise_name', 'status'],
    optional: ['organisation_type', 'major_activity', 'gender', 'social_category', 'date_of_incorporation', 'date_of_commencement', 'date_of_udyam_registration', '2026_27_classification_type', '2026_27_classification_date', 'nic_codes'],
    note: "Only rows with status 'Success' are applied. Classification columns repeat per FY as <yyyy>_<yy>_classification_type / _date.",
  },
  { code: 'OPEN_ITEMS', label: 'Open vendor items', required: ['company_code', 'fiscal_year', 'doc_no', 'line_item', 'bp_number', 'invoice_date', 'gross_amount'], optional: ['plant', 'po_number', 'gl_type', 'invoice_ref', 'posting_date', 'gst_amount', 'tds_amount', 'agreed_credit_days', 'delivery_date', 'dispute_flag', 'hold_reason', 'retention_flag', 'doc_type', 'purch_org', 'purch_group', 'reversed'] },
  { code: 'ACCEPTANCE', label: 'GRN / QC acceptance', required: ['company_code', 'fiscal_year', 'doc_no', 'line_item'], optional: ['delivery_date', 'objection_date', 'defect_cleared_date', 'agreed_credit_days'] },
  { code: 'PAYMENTS', label: 'Cleared items / payments', required: ['company_code', 'fiscal_year', 'doc_no', 'line_item', 'clearing_doc', 'clearing_date', 'amount'], optional: ['mode', 'doc_type'] },
  { code: 'PURCHASES', label: 'Purchases by vendor (FY)', required: ['company_code', 'fy', 'bp_number', 'amount'], optional: [] },
  { code: 'INTEREST_PAID', label: 'Interest paid to vendors', required: ['bp_number', 'paid_on', 'amount'], optional: ['company_code', 'fiscal_year', 'doc_no', 'line_item', 'reference'] },
];
export const CHUNK_SIZE = 1000;
