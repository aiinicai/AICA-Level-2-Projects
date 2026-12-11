import type { OrgTheme } from "./theme"

export type Stage = "draft" | "in_process" | "approved" | "rejected"

export interface Org {
  name: string
  short_name: string
  base_currency: string
  currencies: string[]
  locale: string
  theme: OrgTheme
  tally_enabled: boolean
  ai_enabled: boolean
  has_logo: boolean
}

export interface SessionUser {
  id: number
  username: string
  full_name: string
  email: string
  roles: string[]
  branch: string | null
  manager: string | null
  is_manager: boolean
  is_director: boolean
  must_change_password: boolean
}

export interface Session {
  user: SessionUser | null
  csrf: string
  org: Org
  setup_required: boolean
}

export interface ReportSummary {
  id: number
  code: string
  title: string
  status: string
  stage: Stage
  employee: { id: number; username: string; full_name: string }
  branch: string | null
  created_at: string
  submitted_at: string | null
  ap_approved_at: string | null
  exported_at: string | null
  line_count: number
  total: number
  exceptions: number
  submission_count: number
  risk?: Risk
  self?: boolean
}

export interface Risk {
  score: number
  band: "Low" | "Medium" | "High"
  reasons: string[]
  basis: string
  features: Record<string, number>
}

export interface AttachmentInfo {
  id: number
  name: string
  size: number
  content_type: string
  purged: boolean
}

export interface FieldDef {
  key: string
  label: string
  type: "number" | "select" | "yesno" | "text" | "date"
  required?: boolean
  options?: string[]
}

export interface ExpenseType {
  id: number
  name: string
  description: string
  fields: FieldDef[]
}

export interface Line {
  id: number
  expense_type_id: number | null
  expense_type: string | null
  expense_date: string | null
  invoice_number: string
  invoice_date: string | null
  currency: string
  amount: number | null
  exchange_rate: number | null
  amount_base: number | null
  purpose: string
  extra: Record<string, string>
  policy_status: "Compliant" | "Exception" | "Incomplete"
  policy: { missing?: string[]; breaches?: { message: string; excess?: string }[] }
  excess_base: number | null
  attachment: AttachmentInfo | null
  exception_attachment: AttachmentInfo | null
  ai: {
    predicted_type_id: number | null
    confidence: number | null
    receipt_amount?: string | null
    receipt_currency?: string | null
    receipt_date?: string | null
  }
  duplicates: { blocks: string[]; warnings: string[] } | null
}

export interface ReportDetail extends ReportSummary {
  employee: { id: number; username: string; full_name: string; manager: string | null }
  narration: string
  lines: Line[]
  editable: boolean
  problems: string[]
  comments: { stage: string; decision: string; text: string; at: string; user: string | null }[]
  trail: { at: string; action: string; detail: string; user: string | null }[]
  batches: {
    id: number
    code: string
    created_at: string
    is_reexport: boolean
    reason: string
    files: { name: string; kind: string; company: string }[]
    downloaded_at: string | null
  }[]
  can: { edit: boolean; submit: boolean; manager_review: boolean; ap_review: boolean; reexport: boolean; view_files: boolean }
  default_narration: string
  risk?: Risk
  employee_risk?: Risk
}

export interface Prediction {
  type_id: number
  name: string
  confidence: number
  source: "model" | "keywords"
}

export interface ReceiptAnalysis {
  attachment: AttachmentInfo
  fields: {
    amount: string | null
    currency: string
    invoice_date: string | null
    expense_date: string | null
    invoice_number: string | null
    vendor: string | null
  }
  predictions: Prediction[]
  suggested_type_id: number | null
  type_fields: Record<string, string>
  threshold: number
  ocr: { available: boolean; error?: string | null }
  seconds: number
  text_preview: string
}
