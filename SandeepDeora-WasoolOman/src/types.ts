export type Lang = 'en' | 'ar';
export type UserRole = 'owner' | 'admin' | 'accountant' | 'collector' | 'viewer';

export type NavSection =
  | 'dashboard'
  | 'customers'
  | 'invoices'
  | 'followups'
  | 'whatsapp'
  | 'payments'
  | 'disputes'
  | 'reports'
  | 'ai'
  | 'settings';

export interface AuthUser {
  id: string;
  email: string;
  name: string;
  name_ar: string;
  phone: string;
  role: UserRole;
  branch_id: string | null;
}

export interface Business {
  id: string;
  app_name: string;
  app_name_ar: string;
  legal_name: string;
  legal_name_ar: string;
  logo_text: string;
  logo_color: string;
  address: string;
  cr_number: string;
  vat_number: string;
  bank_name: string;
  bank_account_name: string;
  bank_iban: string;
  bank_swift: string;
  payment_link_base: string;
  default_currency: string;
  timezone: string;
  business_hours_start: string;
  business_hours_end: string;
  weekend_days: number[];
  quiet_hours_start: string;
  quiet_hours_end: string;
  holidays: string[];
  retention_days: number;
  onboarding_step: number;
  onboarding_completed: number;
}

export interface Branch {
  id: string;
  business_id: string;
  name: string;
  name_ar: string;
  city: string;
}

export interface PlanInfo {
  id: 'starter' | 'growth' | 'business';
  name: string;
  name_ar: string;
  monthly_baisa: number;
  annual_baisa: number;
  max_users: number;
  max_customers: number;
  max_invoices_month: number;
  max_ai_calls_month: number;
  max_whatsapp_month: number;
}

export interface Subscription {
  id: string;
  plan_id: string;
  billing_cycle: 'monthly' | 'annual';
  status: 'trialing' | 'active' | 'past_due' | 'canceled';
  trial_ends_at: string;
  current_period_start: string;
  current_period_end: string;
  cancel_at_period_end: number;
  payment_provider_status: string;
  ai_calls_used_month: number;
  whatsapp_sent_month: number;
  plan: PlanInfo;
}

export interface AuthSession {
  token: string;
  user: AuthUser;
  business: Business;
  subscription: Subscription;
  branches: Branch[];
  available_businesses: Array<{
    business_id: string;
    legal_name: string;
    app_name: string;
    role: UserRole;
  }>;
}

export interface Customer {
  id: string;
  branch_id: string | null;
  branch_name?: string;
  assigned_collector_id: string | null;
  collector_name?: string;
  name: string;
  name_ar: string;
  contact_person: string;
  phone: string;
  whatsapp_number: string;
  email: string;
  preferred_lang: 'en' | 'ar';
  payment_terms_days: number;
  credit_limit_baisa: number | null;
  whatsapp_consent_status: 'granted' | 'pending' | 'withdrawn';
  whatsapp_consent_source: string;
  whatsapp_consent_at: string;
  contact_preferences: {
    allow_whatsapp?: boolean;
    allow_calls?: boolean;
    allow_email?: boolean;
  };
  notes: string;
  outstanding_baisa?: number;
  overdue_baisa?: number;
  open_invoices_count?: number;
}

export interface Invoice {
  id: string;
  customer_id: string;
  customer_name?: string;
  customer_name_ar?: string;
  preferred_lang?: 'en' | 'ar';
  whatsapp_consent_status?: string;
  branch_id: string | null;
  branch_name?: string;
  invoice_number: string;
  customer_po_ref: string;
  supplier_ref: string;
  issue_date: string;
  due_date: string;
  currency: string;
  original_baisa: number;
  credited_baisa: number;
  paid_baisa: number;
  written_off_baisa: number;
  outstanding_baisa: number;
  days_overdue: number;
  ageing_bucket: 'current' | '1_30' | '31_60' | '61_90' | '90_plus';
  derived_status:
    | 'paid'
    | 'written_off'
    | 'disputed'
    | 'verification_pending'
    | 'overdue'
    | 'partially_paid'
    | 'unpaid';
  has_open_dispute: number;
  has_pending_payment: number;
  reminders_paused: number;
  pause_reason: string;
  notes: string;
}

export interface Payment {
  id: string;
  customer_id: string;
  customer_name?: string;
  payment_ref: string;
  amount_baisa: number;
  unallocated_baisa: number;
  method: string;
  payment_date: string;
  status: 'confirmed' | 'verification_pending' | 'rejected' | 'reversed' | 'refunded';
  source: string;
  bank_reference: string;
  receipt_attachment_id: string | null;
  notes: string;
  recorded_by_name?: string;
  verified_by_name?: string;
  created_at: string;
  allocations?: Array<{ id: string; invoice_id: string; invoice_number: string; amount_baisa: number }>;
}

export interface FollowUp {
  id: string;
  customer_id: string;
  customer_name?: string;
  customer_name_ar?: string;
  invoice_id: string | null;
  invoice_number?: string;
  channel: string;
  outcome: string;
  summary: string;
  next_action: string;
  next_follow_up_date: string | null;
  assigned_to_user_id: string | null;
  assigned_name?: string;
  user_name?: string;
  completed_at: string | null;
  created_at: string;
}

export interface PromiseItem {
  id: string;
  customer_id: string;
  customer_name?: string;
  invoice_id: string | null;
  invoice_number?: string;
  promised_amount_baisa: number;
  promised_date: string;
  status: 'active' | 'kept' | 'broken' | 'canceled';
  source: string;
  note: string;
}

export interface Dispute {
  id: string;
  customer_id: string;
  customer_name?: string;
  invoice_id: string;
  invoice_number?: string;
  original_baisa?: number;
  reason: string;
  description: string;
  owner_user_id: string | null;
  owner_name?: string;
  status: 'open' | 'under_review' | 'resolved_upheld' | 'resolved_rejected';
  resolution_notes: string;
  created_at: string;
  resolved_at: string | null;
}
