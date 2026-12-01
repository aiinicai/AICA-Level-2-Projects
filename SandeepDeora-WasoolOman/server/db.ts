import fs from 'fs';
import path from 'path';
import crypto from 'crypto';
import { DatabaseSync } from 'node:sqlite';
import { addDaysIso, getMuscatDateParts, getMuscatToday } from './services/money.ts';

const DATA_DIR = path.resolve(process.cwd(), 'data');
export const UPLOADS_DIR = path.join(DATA_DIR, 'uploads');
const DB_PATH = path.join(DATA_DIR, 'wasool.db');

fs.mkdirSync(DATA_DIR, { recursive: true });
fs.mkdirSync(UPLOADS_DIR, { recursive: true });

export const db = new DatabaseSync(DB_PATH);
db.exec('PRAGMA journal_mode = WAL;');
db.exec('PRAGMA foreign_keys = ON;');

export function hashPassword(password: string): string {
  const salt = crypto.randomBytes(16).toString('hex');
  const derived = crypto.scryptSync(password, salt, 64).toString('hex');
  return `${salt}:${derived}`;
}

export function verifyPassword(password: string, stored: string): boolean {
  const [salt, keyHex] = stored.split(':');
  if (!salt || !keyHex) return false;
  const derived = crypto.scryptSync(password, salt, 64);
  const keyBuf = Buffer.from(keyHex, 'hex');
  if (derived.length !== keyBuf.length) return false;
  return crypto.timingSafeEqual(derived, keyBuf);
}

export function makeId(prefix: string): string {
  return `${prefix}_${crypto.randomBytes(6).toString('hex')}`;
}

export interface PlanConfig {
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

export const SUBSCRIPTION_PLANS: Record<string, PlanConfig> = {
  starter: {
    id: 'starter',
    name: 'Starter',
    name_ar: 'الأساسية',
    monthly_baisa: 19000,
    annual_baisa: 190000,
    max_users: 2,
    max_customers: 50,
    max_invoices_month: 150,
    max_ai_calls_month: 100,
    max_whatsapp_month: 250,
  },
  growth: {
    id: 'growth',
    name: 'Growth',
    name_ar: 'النمو',
    monthly_baisa: 49000,
    annual_baisa: 490000,
    max_users: 8,
    max_customers: 300,
    max_invoices_month: 1000,
    max_ai_calls_month: 600,
    max_whatsapp_month: 1500,
  },
  business: {
    id: 'business',
    name: 'Business',
    name_ar: 'الأعمال',
    monthly_baisa: 99000,
    annual_baisa: 990000,
    max_users: 25,
    max_customers: 2000,
    max_invoices_month: 10000,
    max_ai_calls_month: 3000,
    max_whatsapp_month: 8000,
  },
};

export function initSchema(): void {
  db.exec(`
    CREATE TABLE IF NOT EXISTS businesses (
      id TEXT PRIMARY KEY,
      app_name TEXT NOT NULL DEFAULT 'Wasool Oman',
      app_name_ar TEXT NOT NULL DEFAULT 'وصول عُمان',
      legal_name TEXT NOT NULL,
      legal_name_ar TEXT NOT NULL DEFAULT '',
      logo_text TEXT NOT NULL DEFAULT 'WO',
      logo_color TEXT NOT NULL DEFAULT '#0D9488',
      logo_data_url TEXT NOT NULL DEFAULT '',
      address TEXT NOT NULL DEFAULT '',
      cr_number TEXT NOT NULL DEFAULT '',
      vat_number TEXT NOT NULL DEFAULT '',
      bank_name TEXT NOT NULL DEFAULT '',
      bank_account_name TEXT NOT NULL DEFAULT '',
      bank_iban TEXT NOT NULL DEFAULT '',
      bank_swift TEXT NOT NULL DEFAULT '',
      payment_link_base TEXT NOT NULL DEFAULT '',
      default_currency TEXT NOT NULL DEFAULT 'OMR',
      timezone TEXT NOT NULL DEFAULT 'Asia/Muscat',
      business_hours_start TEXT NOT NULL DEFAULT '08:00',
      business_hours_end TEXT NOT NULL DEFAULT '17:00',
      weekend_days_json TEXT NOT NULL DEFAULT '[5,6]',
      quiet_hours_start TEXT NOT NULL DEFAULT '20:00',
      quiet_hours_end TEXT NOT NULL DEFAULT '08:00',
      holidays_json TEXT NOT NULL DEFAULT '[]',
      retention_days INTEGER NOT NULL DEFAULT 1095,
      onboarding_step INTEGER NOT NULL DEFAULT 1,
      onboarding_completed INTEGER NOT NULL DEFAULT 0,
      created_at TEXT NOT NULL
    );

    CREATE TABLE IF NOT EXISTS users (
      id TEXT PRIMARY KEY,
      email TEXT NOT NULL UNIQUE,
      name TEXT NOT NULL,
      name_ar TEXT NOT NULL DEFAULT '',
      phone TEXT NOT NULL DEFAULT '',
      password_hash TEXT NOT NULL,
      active_business_id TEXT,
      mfa_enabled INTEGER NOT NULL DEFAULT 0,
      created_at TEXT NOT NULL
    );

    CREATE TABLE IF NOT EXISTS branches (
      id TEXT PRIMARY KEY,
      business_id TEXT NOT NULL REFERENCES businesses(id) ON DELETE CASCADE,
      name TEXT NOT NULL,
      name_ar TEXT NOT NULL DEFAULT '',
      city TEXT NOT NULL DEFAULT '',
      created_at TEXT NOT NULL
    );

    CREATE TABLE IF NOT EXISTS memberships (
      id TEXT PRIMARY KEY,
      business_id TEXT NOT NULL REFERENCES businesses(id) ON DELETE CASCADE,
      user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
      role TEXT NOT NULL CHECK(role IN ('owner','admin','accountant','collector','viewer')),
      branch_id TEXT,
      status TEXT NOT NULL DEFAULT 'active' CHECK(status IN ('active','disabled')),
      created_at TEXT NOT NULL,
      UNIQUE(business_id, user_id)
    );

    CREATE TABLE IF NOT EXISTS invitations (
      id TEXT PRIMARY KEY,
      business_id TEXT NOT NULL REFERENCES businesses(id) ON DELETE CASCADE,
      email TEXT NOT NULL,
      name TEXT NOT NULL,
      role TEXT NOT NULL CHECK(role IN ('admin','accountant','collector','viewer')),
      branch_id TEXT,
      token TEXT NOT NULL UNIQUE,
      expires_at TEXT NOT NULL,
      accepted_at TEXT,
      invited_by_user_id TEXT NOT NULL,
      created_at TEXT NOT NULL
    );

    CREATE TABLE IF NOT EXISTS password_resets (
      id TEXT PRIMARY KEY,
      user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
      token TEXT NOT NULL UNIQUE,
      expires_at TEXT NOT NULL,
      used_at TEXT,
      created_at TEXT NOT NULL
    );

    CREATE TABLE IF NOT EXISTS subscriptions (
      id TEXT PRIMARY KEY,
      business_id TEXT NOT NULL UNIQUE REFERENCES businesses(id) ON DELETE CASCADE,
      plan_id TEXT NOT NULL CHECK(plan_id IN ('starter','growth','business')),
      billing_cycle TEXT NOT NULL CHECK(billing_cycle IN ('monthly','annual')),
      status TEXT NOT NULL CHECK(status IN ('trialing','active','past_due','canceled')),
      trial_ends_at TEXT NOT NULL,
      current_period_start TEXT NOT NULL,
      current_period_end TEXT NOT NULL,
      cancel_at_period_end INTEGER NOT NULL DEFAULT 0,
      payment_provider_status TEXT NOT NULL DEFAULT 'demo_mode',
      ai_calls_used_month INTEGER NOT NULL DEFAULT 0,
      whatsapp_sent_month INTEGER NOT NULL DEFAULT 0,
      usage_month_key TEXT NOT NULL,
      created_at TEXT NOT NULL
    );

    CREATE TABLE IF NOT EXISTS billing_invoices (
      id TEXT PRIMARY KEY,
      business_id TEXT NOT NULL REFERENCES businesses(id) ON DELETE CASCADE,
      invoice_ref TEXT NOT NULL,
      plan_id TEXT NOT NULL,
      billing_cycle TEXT NOT NULL,
      charge_type TEXT NOT NULL DEFAULT 'subscription',
      amount_baisa INTEGER NOT NULL,
      status TEXT NOT NULL,
      description TEXT NOT NULL,
      issued_at TEXT NOT NULL,
      paid_at TEXT
    );

    CREATE TABLE IF NOT EXISTS customers (
      id TEXT PRIMARY KEY,
      business_id TEXT NOT NULL REFERENCES businesses(id) ON DELETE CASCADE,
      branch_id TEXT,
      assigned_collector_id TEXT,
      name TEXT NOT NULL,
      name_ar TEXT NOT NULL DEFAULT '',
      contact_person TEXT NOT NULL DEFAULT '',
      phone TEXT NOT NULL,
      whatsapp_number TEXT NOT NULL DEFAULT '',
      email TEXT NOT NULL DEFAULT '',
      preferred_lang TEXT NOT NULL DEFAULT 'en' CHECK(preferred_lang IN ('en','ar')),
      payment_terms_days INTEGER NOT NULL DEFAULT 30,
      credit_limit_baisa INTEGER,
      whatsapp_consent_status TEXT NOT NULL DEFAULT 'pending' CHECK(whatsapp_consent_status IN ('granted','pending','withdrawn')),
      whatsapp_consent_source TEXT NOT NULL DEFAULT '',
      whatsapp_consent_at TEXT,
      contact_preferences_json TEXT NOT NULL DEFAULT '{"allow_whatsapp":true,"allow_calls":true,"allow_email":true}',
      notes TEXT NOT NULL DEFAULT '',
      is_active INTEGER NOT NULL DEFAULT 1,
      created_at TEXT NOT NULL
    );

    CREATE TABLE IF NOT EXISTS consent_logs (
      id TEXT PRIMARY KEY,
      business_id TEXT NOT NULL REFERENCES businesses(id) ON DELETE CASCADE,
      customer_id TEXT NOT NULL REFERENCES customers(id) ON DELETE CASCADE,
      previous_status TEXT NOT NULL,
      new_status TEXT NOT NULL,
      source TEXT NOT NULL,
      reason TEXT NOT NULL DEFAULT '',
      actor_type TEXT NOT NULL DEFAULT 'staff',
      actor_id TEXT,
      created_at TEXT NOT NULL
    );

    CREATE TABLE IF NOT EXISTS invoices (
      id TEXT PRIMARY KEY,
      business_id TEXT NOT NULL REFERENCES businesses(id) ON DELETE CASCADE,
      customer_id TEXT NOT NULL REFERENCES customers(id) ON DELETE CASCADE,
      branch_id TEXT,
      invoice_number TEXT NOT NULL,
      customer_po_ref TEXT NOT NULL DEFAULT '',
      supplier_ref TEXT NOT NULL DEFAULT '',
      issue_date TEXT NOT NULL,
      due_date TEXT NOT NULL,
      currency TEXT NOT NULL DEFAULT 'OMR',
      original_baisa INTEGER NOT NULL,
      credited_baisa INTEGER NOT NULL DEFAULT 0,
      paid_baisa INTEGER NOT NULL DEFAULT 0,
      written_off_baisa INTEGER NOT NULL DEFAULT 0,
      has_open_dispute INTEGER NOT NULL DEFAULT 0,
      has_pending_payment INTEGER NOT NULL DEFAULT 0,
      reminders_paused INTEGER NOT NULL DEFAULT 0,
      pause_reason TEXT NOT NULL DEFAULT '',
      notes TEXT NOT NULL DEFAULT '',
      created_by_user_id TEXT,
      created_at TEXT NOT NULL,
      UNIQUE(business_id, invoice_number)
    );

    CREATE TABLE IF NOT EXISTS credit_notes (
      id TEXT PRIMARY KEY,
      business_id TEXT NOT NULL REFERENCES businesses(id) ON DELETE CASCADE,
      invoice_id TEXT NOT NULL REFERENCES invoices(id) ON DELETE CASCADE,
      customer_id TEXT NOT NULL REFERENCES customers(id) ON DELETE CASCADE,
      credit_number TEXT NOT NULL,
      amount_baisa INTEGER NOT NULL,
      reason TEXT NOT NULL,
      status TEXT NOT NULL DEFAULT 'approved' CHECK(status IN ('pending','approved','rejected')),
      approved_by_user_id TEXT,
      created_by_user_id TEXT,
      created_at TEXT NOT NULL
    );

    CREATE TABLE IF NOT EXISTS write_off_requests (
      id TEXT PRIMARY KEY,
      business_id TEXT NOT NULL REFERENCES businesses(id) ON DELETE CASCADE,
      invoice_id TEXT NOT NULL REFERENCES invoices(id) ON DELETE CASCADE,
      customer_id TEXT NOT NULL REFERENCES customers(id) ON DELETE CASCADE,
      amount_baisa INTEGER NOT NULL,
      request_type TEXT NOT NULL CHECK(request_type IN ('write_off','discount','payment_plan')),
      reason TEXT NOT NULL,
      status TEXT NOT NULL DEFAULT 'pending' CHECK(status IN ('pending','approved','rejected')),
      requested_by_user_id TEXT NOT NULL,
      reviewed_by_user_id TEXT,
      reviewed_at TEXT,
      created_at TEXT NOT NULL
    );

    CREATE TABLE IF NOT EXISTS payments (
      id TEXT PRIMARY KEY,
      business_id TEXT NOT NULL REFERENCES businesses(id) ON DELETE CASCADE,
      customer_id TEXT NOT NULL REFERENCES customers(id) ON DELETE CASCADE,
      payment_ref TEXT NOT NULL,
      amount_baisa INTEGER NOT NULL,
      unallocated_baisa INTEGER NOT NULL DEFAULT 0,
      method TEXT NOT NULL CHECK(method IN ('bank_transfer','cash','cheque','payment_link','card_gateway')),
      payment_date TEXT NOT NULL,
      status TEXT NOT NULL CHECK(status IN ('confirmed','verification_pending','rejected','reversed','refunded')),
      source TEXT NOT NULL DEFAULT 'manual' CHECK(source IN ('manual','customer_portal','bank_import','gateway_webhook')),
      external_tx_id TEXT,
      bank_reference TEXT NOT NULL DEFAULT '',
      receipt_attachment_id TEXT,
      notes TEXT NOT NULL DEFAULT '',
      recorded_by_user_id TEXT,
      verified_by_user_id TEXT,
      verified_at TEXT,
      created_at TEXT NOT NULL
    );

    CREATE TABLE IF NOT EXISTS payment_allocations (
      id TEXT PRIMARY KEY,
      business_id TEXT NOT NULL REFERENCES businesses(id) ON DELETE CASCADE,
      payment_id TEXT NOT NULL REFERENCES payments(id) ON DELETE CASCADE,
      invoice_id TEXT NOT NULL REFERENCES invoices(id) ON DELETE CASCADE,
      amount_baisa INTEGER NOT NULL,
      created_at TEXT NOT NULL
    );

    CREATE TABLE IF NOT EXISTS follow_ups (
      id TEXT PRIMARY KEY,
      business_id TEXT NOT NULL REFERENCES businesses(id) ON DELETE CASCADE,
      customer_id TEXT NOT NULL REFERENCES customers(id) ON DELETE CASCADE,
      invoice_id TEXT,
      user_id TEXT,
      channel TEXT NOT NULL CHECK(channel IN ('call','whatsapp','email','meeting','note','portal')),
      outcome TEXT NOT NULL,
      summary TEXT NOT NULL,
      next_action TEXT NOT NULL DEFAULT '',
      next_follow_up_date TEXT,
      assigned_to_user_id TEXT,
      completed_at TEXT,
      attachment_id TEXT,
      created_at TEXT NOT NULL
    );

    CREATE TABLE IF NOT EXISTS promises (
      id TEXT PRIMARY KEY,
      business_id TEXT NOT NULL REFERENCES businesses(id) ON DELETE CASCADE,
      customer_id TEXT NOT NULL REFERENCES customers(id) ON DELETE CASCADE,
      invoice_id TEXT,
      promised_amount_baisa INTEGER NOT NULL,
      promised_date TEXT NOT NULL,
      status TEXT NOT NULL DEFAULT 'active' CHECK(status IN ('active','kept','broken','canceled')),
      source TEXT NOT NULL DEFAULT 'staff' CHECK(source IN ('staff','ai_confirmed','customer_portal')),
      note TEXT NOT NULL DEFAULT '',
      created_by_user_id TEXT,
      resolved_at TEXT,
      created_at TEXT NOT NULL
    );

    CREATE TABLE IF NOT EXISTS disputes (
      id TEXT PRIMARY KEY,
      business_id TEXT NOT NULL REFERENCES businesses(id) ON DELETE CASCADE,
      customer_id TEXT NOT NULL REFERENCES customers(id) ON DELETE CASCADE,
      invoice_id TEXT NOT NULL REFERENCES invoices(id) ON DELETE CASCADE,
      reason TEXT NOT NULL,
      description TEXT NOT NULL DEFAULT '',
      owner_user_id TEXT,
      status TEXT NOT NULL DEFAULT 'open' CHECK(status IN ('open','under_review','resolved_upheld','resolved_rejected')),
      resolution_notes TEXT NOT NULL DEFAULT '',
      attachment_id TEXT,
      created_by_user_id TEXT,
      resolved_at TEXT,
      created_at TEXT NOT NULL
    );

    CREATE TABLE IF NOT EXISTS whatsapp_config (
      business_id TEXT PRIMARY KEY REFERENCES businesses(id) ON DELETE CASCADE,
      provider_mode TEXT NOT NULL DEFAULT 'simulation' CHECK(provider_mode IN ('simulation','meta_cloud','bsp_api')),
      phone_number_id TEXT NOT NULL DEFAULT '',
      waba_id TEXT NOT NULL DEFAULT '',
      display_number TEXT NOT NULL DEFAULT '+968 2400 0000',
      webhook_verified INTEGER NOT NULL DEFAULT 0,
      daily_customer_cap INTEGER NOT NULL DEFAULT 1,
      updated_at TEXT NOT NULL
    );

    CREATE TABLE IF NOT EXISTS whatsapp_templates (
      id TEXT PRIMARY KEY,
      business_id TEXT NOT NULL REFERENCES businesses(id) ON DELETE CASCADE,
      code TEXT NOT NULL,
      name TEXT NOT NULL,
      name_ar TEXT NOT NULL DEFAULT '',
      language TEXT NOT NULL CHECK(language IN ('en','ar')),
      category TEXT NOT NULL DEFAULT 'UTILITY',
      approval_status TEXT NOT NULL DEFAULT 'approved' CHECK(approval_status IN ('approved','pending_review','rejected')),
      body_text TEXT NOT NULL,
      created_at TEXT NOT NULL,
      UNIQUE(business_id, code, language)
    );

    CREATE TABLE IF NOT EXISTS reminder_policies (
      business_id TEXT PRIMARY KEY REFERENCES businesses(id) ON DELETE CASCADE,
      enabled INTEGER NOT NULL DEFAULT 1,
      schedule_offsets_json TEXT NOT NULL DEFAULT '[-3,0,3,7,14,30]',
      auto_resume_on_broken_promise INTEGER NOT NULL DEFAULT 1,
      max_reminders_per_week INTEGER NOT NULL DEFAULT 2,
      updated_at TEXT NOT NULL
    );

    CREATE TABLE IF NOT EXISTS whatsapp_messages (
      id TEXT PRIMARY KEY,
      business_id TEXT NOT NULL REFERENCES businesses(id) ON DELETE CASCADE,
      customer_id TEXT NOT NULL REFERENCES customers(id) ON DELETE CASCADE,
      invoice_id TEXT,
      template_code TEXT NOT NULL DEFAULT '',
      direction TEXT NOT NULL CHECK(direction IN ('outbound','inbound')),
      language TEXT NOT NULL DEFAULT 'en',
      body_text TEXT NOT NULL,
      status TEXT NOT NULL CHECK(status IN ('simulated_sent','queued','sent','delivered','read','failed','replied','received')),
      provider_mode TEXT NOT NULL DEFAULT 'simulation',
      failure_reason TEXT NOT NULL DEFAULT '',
      idempotency_key TEXT,
      reply_classification_json TEXT NOT NULL DEFAULT '',
      triggered_by TEXT NOT NULL DEFAULT 'manual',
      sent_at TEXT NOT NULL,
      created_at TEXT NOT NULL,
      UNIQUE(business_id, idempotency_key)
    );

    CREATE TABLE IF NOT EXISTS attachments (
      id TEXT PRIMARY KEY,
      business_id TEXT NOT NULL REFERENCES businesses(id) ON DELETE CASCADE,
      entity_type TEXT NOT NULL,
      entity_id TEXT NOT NULL,
      file_name TEXT NOT NULL,
      mime_type TEXT NOT NULL,
      size_bytes INTEGER NOT NULL,
      storage_path TEXT NOT NULL,
      uploaded_by TEXT NOT NULL,
      created_at TEXT NOT NULL
    );

    CREATE TABLE IF NOT EXISTS portal_tokens (
      id TEXT PRIMARY KEY,
      business_id TEXT NOT NULL REFERENCES businesses(id) ON DELETE CASCADE,
      customer_id TEXT NOT NULL REFERENCES customers(id) ON DELETE CASCADE,
      token TEXT NOT NULL UNIQUE,
      expires_at TEXT NOT NULL,
      revoked_at TEXT,
      last_accessed_at TEXT,
      created_by_user_id TEXT,
      created_at TEXT NOT NULL
    );

    CREATE TABLE IF NOT EXISTS audit_logs (
      id TEXT PRIMARY KEY,
      business_id TEXT NOT NULL REFERENCES businesses(id) ON DELETE CASCADE,
      actor_user_id TEXT,
      actor_name TEXT NOT NULL,
      action TEXT NOT NULL,
      entity_type TEXT NOT NULL,
      entity_id TEXT NOT NULL,
      details_json TEXT NOT NULL DEFAULT '{}',
      created_at TEXT NOT NULL
    );

    CREATE INDEX IF NOT EXISTS idx_invoices_biz ON invoices(business_id);
    CREATE INDEX IF NOT EXISTS idx_customers_biz ON customers(business_id);
    CREATE INDEX IF NOT EXISTS idx_payments_biz ON payments(business_id);
    CREATE INDEX IF NOT EXISTS idx_followups_biz ON follow_ups(business_id);
    CREATE INDEX IF NOT EXISTS idx_promises_biz ON promises(business_id);
    CREATE INDEX IF NOT EXISTS idx_disputes_biz ON disputes(business_id);
    CREATE INDEX IF NOT EXISTS idx_wa_biz ON whatsapp_messages(business_id);
    CREATE INDEX IF NOT EXISTS idx_audit_biz ON audit_logs(business_id);
  `);
}

export function recomputeInvoiceTotals(invoiceId: string, businessId: string): void {
  const paidRow = db
    .prepare(
      `SELECT COALESCE(SUM(pa.amount_baisa), 0) AS total
       FROM payment_allocations pa
       JOIN payments p ON p.id = pa.payment_id
       WHERE pa.invoice_id = ? AND pa.business_id = ? AND p.status = 'confirmed'`
    )
    .get(invoiceId, businessId) as { total: number };

  const pendingRow = db
    .prepare(
      `SELECT COUNT(*) AS cnt
       FROM payment_allocations pa
       JOIN payments p ON p.id = pa.payment_id
       WHERE pa.invoice_id = ? AND pa.business_id = ? AND p.status = 'verification_pending'`
    )
    .get(invoiceId, businessId) as { cnt: number };

  const pendingCustomerRow = db
    .prepare(
      `SELECT COUNT(*) AS cnt
       FROM payments p
       JOIN invoices i ON i.customer_id = p.customer_id
       WHERE i.id = ? AND p.business_id = ? AND p.status = 'verification_pending' AND p.notes LIKE '%' || i.invoice_number || '%'`
    )
    .get(invoiceId, businessId) as { cnt: number };

  const creditRow = db
    .prepare(
      `SELECT COALESCE(SUM(amount_baisa), 0) AS total
       FROM credit_notes
       WHERE invoice_id = ? AND business_id = ? AND status = 'approved'`
    )
    .get(invoiceId, businessId) as { total: number };

  const writeOffRow = db
    .prepare(
      `SELECT COALESCE(SUM(amount_baisa), 0) AS total
       FROM write_off_requests
       WHERE invoice_id = ? AND business_id = ? AND status = 'approved' AND request_type IN ('write_off','discount')`
    )
    .get(invoiceId, businessId) as { total: number };

  const disputeRow = db
    .prepare(
      `SELECT COUNT(*) AS cnt
       FROM disputes
       WHERE invoice_id = ? AND business_id = ? AND status IN ('open','under_review')`
    )
    .get(invoiceId, businessId) as { cnt: number };

  db.prepare(
    `UPDATE invoices
     SET paid_baisa = ?,
         credited_baisa = ?,
         written_off_baisa = ?,
         has_open_dispute = ?,
         has_pending_payment = ?
     WHERE id = ? AND business_id = ?`
  ).run(
    paidRow.total,
    creditRow.total,
    writeOffRow.total,
    disputeRow.cnt > 0 ? 1 : 0,
    pendingRow.cnt > 0 || pendingCustomerRow.cnt > 0 ? 1 : 0,
    invoiceId,
    businessId
  );
}

export function logAudit(params: {
  businessId: string;
  actorUserId?: string | null;
  actorName: string;
  action: string;
  entityType: string;
  entityId: string;
  details?: Record<string, unknown>;
}): void {
  db.prepare(
    `INSERT INTO audit_logs (id, business_id, actor_user_id, actor_name, action, entity_type, entity_id, details_json, created_at)
     VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)`
  ).run(
    makeId('aud'),
    params.businessId,
    params.actorUserId ?? null,
    params.actorName,
    params.action,
    params.entityType,
    params.entityId,
    JSON.stringify(params.details ?? {}),
    new Date().toISOString()
  );
}

export function seedDefaultTemplates(businessId: string): void {
  const now = new Date().toISOString();
  const templates = [
    {
      code: 'pre_due_3d',
      name: 'Friendly Pre-Due Reminder (3 days before)',
      name_ar: 'تذكير ودي قبل الاستحقاق (٣ أيام)',
      language: 'en',
      body: 'Dear {{customer_name}}, a gentle reminder from {{business_name}} that invoice {{invoice_number}} for {{outstanding_omr}} is due on {{due_date}}. You can view details or upload transfer receipt here: {{payment_link}}',
    },
    {
      code: 'pre_due_3d',
      name: 'Friendly Pre-Due Reminder (3 days before)',
      name_ar: 'تذكير ودي قبل الاستحقاق (٣ أيام)',
      language: 'ar',
      body: 'الأخوة {{customer_name}}، تذكير ودي من {{business_name}} بأن الفاتورة رقم {{invoice_number}} بمبلغ {{outstanding_omr}} تستحق بتاريخ {{due_date}}. يمكنكم عرض الفاتورة أو إرسال إيصال التحويل عبر الرابط: {{payment_link}}',
    },
    {
      code: 'due_today',
      name: 'Due Date Notice',
      name_ar: 'إشعار تاريخ الاستحقاق',
      language: 'en',
      body: 'Hello {{customer_name}}, invoice {{invoice_number}} from {{business_name}} ({{outstanding_omr}}) is due today ({{due_date}}). Please share your payment reference or use: {{payment_link}}',
    },
    {
      code: 'due_today',
      name: 'Due Date Notice',
      name_ar: 'إشعار تاريخ الاستحقاق',
      language: 'ar',
      body: 'مرحباً {{customer_name}}، تستحق اليوم ({{due_date}}) الفاتورة رقم {{invoice_number}} من {{business_name}} بمبلغ {{outstanding_omr}}. نرجو مشاركة مرجع التحويل أو استخدام الرابط: {{payment_link}}',
    },
    {
      code: 'overdue_7d',
      name: 'Overdue Polite Follow-up',
      name_ar: 'متابعة فاتورة متأخرة',
      language: 'en',
      body: 'Dear {{customer_name}}, our records show invoice {{invoice_number}} ({{outstanding_omr}}, due {{due_date}}) remains unpaid. If already settled, please upload the transfer receipt at {{payment_link}} so we can update your statement.',
    },
    {
      code: 'overdue_7d',
      name: 'Overdue Polite Follow-up',
      name_ar: 'متابعة فاتورة متأخرة',
      language: 'ar',
      body: 'الأخوة {{customer_name}}، تشير سجلات {{business_name}} إلى أن الفاتورة رقم {{invoice_number}} بمبلغ {{outstanding_omr}} والمستحقة بتاريخ {{due_date}} لا تزال غير مسددة. في حال تم التحويل، يرجى رفع الإيصال عبر: {{payment_link}}',
    },
    {
      code: 'overdue_firm',
      name: 'Firm Overdue Notice (14–30+ days)',
      name_ar: 'إشعار متابعة حازم للفواتير المتأخرة',
      language: 'en',
      body: 'Dear {{customer_name}}, invoice {{invoice_number}} for {{outstanding_omr}} (due {{due_date}}) is now significantly overdue. Please arrange settlement or confirm a payment date with {{business_name}} via {{payment_link}}.',
    },
    {
      code: 'overdue_firm',
      name: 'Firm Overdue Notice (14–30+ days)',
      name_ar: 'إشعار متابعة حازم للفواتير المتأخرة',
      language: 'ar',
      body: 'الأخوة {{customer_name}}، نود إشعاركم بأن الفاتورة رقم {{invoice_number}} بمبلغ {{outstanding_omr}} والمستحقة منذ {{due_date}} متأخرة السداد. نرجو التكرم بالسداد أو تأكيد موعد السداد عبر الرابط: {{payment_link}}',
    },
  ];

  const stmt = db.prepare(
    `INSERT OR IGNORE INTO whatsapp_templates (id, business_id, code, name, name_ar, language, category, approval_status, body_text, created_at)
     VALUES (?, ?, ?, ?, ?, ?, 'UTILITY', 'approved', ?, ?)`
  );
  for (const t of templates) {
    stmt.run(makeId('tpl'), businessId, t.code, t.name, t.name_ar, t.language, t.body, now);
  }
}

export function seedDemoDataIfEmpty(): void {
  const existing = db.prepare('SELECT COUNT(*) AS cnt FROM businesses').get() as { cnt: number };
  if (existing.cnt > 0) return;

  const today = getMuscatToday();
  const { monthKey } = getMuscatDateParts();
  const now = new Date().toISOString();
  const demoPass = hashPassword('WasoolDemo2026!');

  // Business 1: Al Maha Trading & Building Materials LLC (Muscat + Sohar)
  const biz1 = 'biz_almaha';
  db.prepare(
    `INSERT INTO businesses (
      id, app_name, app_name_ar, legal_name, legal_name_ar, logo_text, logo_color,
      address, cr_number, vat_number, bank_name, bank_account_name, bank_iban, bank_swift,
      payment_link_base, default_currency, timezone, business_hours_start, business_hours_end,
      weekend_days_json, quiet_hours_start, quiet_hours_end, holidays_json,
      onboarding_step, onboarding_completed, created_at
    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'OMR', 'Asia/Muscat', '08:00', '17:00', '[5,6]', '20:00', '08:00', ?, 6, 1, ?)`
  ).run(
    biz1,
    'Wasool Oman',
    'وصول عُمان',
    'Al Maha Trading & Building Materials LLC',
    'شركة المها للتجارة ومواد البناء ش.م.م',
    'AM',
    '#0D9488',
    'Way 4218, Al Ghubrah South, Muscat, Sultanate of Oman',
    '1284910 (Demo)',
    'OM1100293841 (Demo)',
    'Bank Muscat',
    'Al Maha Trading & Building Materials LLC',
    'OM480270001234567890123',
    'BMUSOMRXXXX',
    'https://pay.demo.om/almaha',
    JSON.stringify([addDaysIso(today, 25)]),
    now
  );

  // Business 2: Dhofar Cooling & MEP Services LLC (Salalah) — Strict Multi-Tenant Isolation Proof
  const biz2 = 'biz_dhofar';
  db.prepare(
    `INSERT INTO businesses (
      id, app_name, app_name_ar, legal_name, legal_name_ar, logo_text, logo_color,
      address, cr_number, vat_number, bank_name, bank_account_name, bank_iban, bank_swift,
      payment_link_base, default_currency, timezone, business_hours_start, business_hours_end,
      weekend_days_json, quiet_hours_start, quiet_hours_end, holidays_json,
      onboarding_step, onboarding_completed, created_at
    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'OMR', 'Asia/Muscat', '08:00', '17:00', '[5,6]', '20:00', '08:00', '[]', 6, 1, ?)`
  ).run(
    biz2,
    'Dhofar MEP Receivables',
    'تحصيلات ظفار الكهروميكانيكية',
    'Dhofar Cooling & MEP Services LLC',
    'ظفار للتبريد والخدمات الكهروميكانيكية ش.م.م',
    'DC',
    '#0F2744',
    'Al Saadah Industrial Area, Salalah, Dhofar, Oman',
    '1490221 (Demo)',
    'OM1100881122 (Demo)',
    'National Bank of Oman (NBO)',
    'Dhofar Cooling & MEP Services LLC',
    'OM110290009876543210111',
    'NBOMOMRXXXX',
    'https://pay.demo.om/dhofar',
    now
  );

  // Branches
  const brMuscat = 'br_muscat';
  const brSohar = 'br_sohar';
  const brSalalah = 'br_salalah';
  db.prepare(`INSERT INTO branches (id, business_id, name, name_ar, city, created_at) VALUES (?, ?, ?, ?, ?, ?)`)
    .run(brMuscat, biz1, 'Muscat HQ', 'الفرع الرئيسي - مسقط', 'Muscat', now);
  db.prepare(`INSERT INTO branches (id, business_id, name, name_ar, city, created_at) VALUES (?, ?, ?, ?, ?, ?)`)
    .run(brSohar, biz1, 'Sohar Industrial', 'فرع صحار الصناعي', 'Sohar', now);
  db.prepare(`INSERT INTO branches (id, business_id, name, name_ar, city, created_at) VALUES (?, ?, ?, ?, ?, ?)`)
    .run(brSalalah, biz2, 'Salalah Main', 'فرع صلالة الرئيسي', 'Salalah', now);

  // Users (covering all 5 roles in biz1 + owner in biz2)
  const users = [
    { id: 'usr_owner', email: 'owner@almaha.om', name: 'Tariq Al Balushi', name_ar: 'طارق البلوشي', phone: '+968 9123 4501', biz: biz1 },
    { id: 'usr_admin', email: 'admin@almaha.om', name: 'Amina Al Lawati', name_ar: 'أمينة اللواتية', phone: '+968 9123 4502', biz: biz1 },
    { id: 'usr_accountant', email: 'accounts@almaha.om', name: 'Salim Al Harthi', name_ar: 'سالم الحارثي', phone: '+968 9123 4503', biz: biz1 },
    { id: 'usr_collector', email: 'collector@almaha.om', name: 'Khalid Al Hinai', name_ar: 'خالد الهنائي', phone: '+968 9123 4504', biz: biz1 },
    { id: 'usr_viewer', email: 'viewer@almaha.om', name: 'Noor Al Zadjali', name_ar: 'نور الزدجالية', phone: '+968 9123 4505', biz: biz1 },
    { id: 'usr_dhofar', email: 'owner@dhofarmep.om', name: 'Faisal Al Shanfari', name_ar: 'فيصل الشنفري', phone: '+968 9944 1122', biz: biz2 },
  ];
  for (const u of users) {
    db.prepare(
      `INSERT INTO users (id, email, name, name_ar, phone, password_hash, active_business_id, mfa_enabled, created_at)
       VALUES (?, ?, ?, ?, ?, ?, ?, 0, ?)`
    ).run(u.id, u.email, u.name, u.name_ar, u.phone, demoPass, u.biz, now);
  }

  // Memberships
  const memberships = [
    { id: 'mem_1', biz: biz1, user: 'usr_owner', role: 'owner', branch: null },
    { id: 'mem_2', biz: biz1, user: 'usr_admin', role: 'admin', branch: brMuscat },
    { id: 'mem_3', biz: biz1, user: 'usr_accountant', role: 'accountant', branch: brMuscat },
    { id: 'mem_4', biz: biz1, user: 'usr_collector', role: 'collector', branch: brSohar },
    { id: 'mem_5', biz: biz1, user: 'usr_viewer', role: 'viewer', branch: null },
    { id: 'mem_6', biz: biz2, user: 'usr_dhofar', role: 'owner', branch: brSalalah },
  ];
  for (const m of memberships) {
    db.prepare(
      `INSERT INTO memberships (id, business_id, user_id, role, branch_id, status, created_at)
       VALUES (?, ?, ?, ?, ?, 'active', ?)`
    ).run(m.id, m.biz, m.user, m.role, m.branch, now);
  }

  // Subscriptions
  db.prepare(
    `INSERT INTO subscriptions (
      id, business_id, plan_id, billing_cycle, status, trial_ends_at,
      current_period_start, current_period_end, cancel_at_period_end,
      payment_provider_status, ai_calls_used_month, whatsapp_sent_month, usage_month_key, created_at
    ) VALUES (?, ?, 'growth', 'monthly', 'active', ?, ?, ?, 0, 'demo_mode', 14, 28, ?, ?)`
  ).run('sub_1', biz1, addDaysIso(today, 14), addDaysIso(today, -15), addDaysIso(today, 15), monthKey, now);

  db.prepare(
    `INSERT INTO subscriptions (
      id, business_id, plan_id, billing_cycle, status, trial_ends_at,
      current_period_start, current_period_end, cancel_at_period_end,
      payment_provider_status, ai_calls_used_month, whatsapp_sent_month, usage_month_key, created_at
    ) VALUES (?, ?, 'starter', 'monthly', 'trialing', ?, ?, ?, 0, 'demo_mode', 3, 5, ?, ?)`
  ).run('sub_2', biz2, addDaysIso(today, 10), addDaysIso(today, -4), addDaysIso(today, 26), monthKey, now);

  // Billing history
  db.prepare(
    `INSERT INTO billing_invoices (id, business_id, invoice_ref, plan_id, billing_cycle, charge_type, amount_baisa, status, description, issued_at, paid_at)
     VALUES (?, ?, 'SUB-2026-001', 'growth', 'monthly', 'subscription', 49000, 'demo_paid', 'Growth Plan — Monthly SaaS Subscription (Demo Billing)', ?, ?)`
  ).run('bi_1', biz1, addDaysIso(today, -15), addDaysIso(today, -15));

  // WhatsApp config & templates & policies
  db.prepare(
    `INSERT INTO whatsapp_config (business_id, provider_mode, phone_number_id, waba_id, display_number, webhook_verified, daily_customer_cap, updated_at)
     VALUES (?, 'simulation', '', '', '+968 2450 8800', 0, 1, ?)`
  ).run(biz1, now);
  db.prepare(
    `INSERT INTO whatsapp_config (business_id, provider_mode, phone_number_id, waba_id, display_number, webhook_verified, daily_customer_cap, updated_at)
     VALUES (?, 'simulation', '', '', '+968 2320 4400', 0, 1, ?)`
  ).run(biz2, now);

  seedDefaultTemplates(biz1);
  seedDefaultTemplates(biz2);

  db.prepare(
    `INSERT INTO reminder_policies (business_id, enabled, schedule_offsets_json, auto_resume_on_broken_promise, max_reminders_per_week, updated_at)
     VALUES (?, 1, '[-3,0,3,7,14,30]', 1, 2, ?)`
  ).run(biz1, now);
  db.prepare(
    `INSERT INTO reminder_policies (business_id, enabled, schedule_offsets_json, auto_resume_on_broken_promise, max_reminders_per_week, updated_at)
     VALUES (?, 1, '[-3,0,7,14]', 1, 2, ?)`
  ).run(biz2, now);

  // Customers for Business 1 (covering every required scenario!)
  const biz1Customers = [
    {
      id: 'cust_badr',
      branch: brMuscat,
      collector: 'usr_collector',
      name: 'Badr Contracting & Civil Works',
      name_ar: 'بدر للمقاولات والأعمال المدنية',
      contact: 'Majid Al Maamari',
      phone: '+968 9234 7810',
      wa: '+968 9234 7810',
      email: 'accounts@badrworks.om',
      lang: 'ar',
      terms: 30,
      limit: 8000000, // OMR 8,000.000
      consent: 'granted',
      consentSource: 'Signed Credit Application Form',
      notes: 'Long-standing Muscat civil contractor; prefers Arabic WhatsApp statements.',
    },
    {
      id: 'cust_oman_fresh',
      branch: brMuscat,
      collector: 'usr_admin',
      name: 'Oman Fresh Logistics & Cold Storage',
      name_ar: 'اللوجستية العمانية الطازجة للتبريد',
      contact: 'Hamad Al Riyami',
      phone: '+968 9511 3340',
      wa: '+968 9511 3340',
      email: 'finance@omanfresh.om',
      lang: 'en',
      terms: 30,
      limit: 5000000,
      consent: 'granted',
      consentSource: 'Customer Portal Opt-in',
      notes: 'Warehouse maintenance supplies account. Often settles in two tranches.',
    },
    {
      id: 'cust_suhail',
      branch: brSohar,
      collector: 'usr_collector',
      name: 'Suhail Al Batinah Hardware LLC',
      name_ar: 'سهيل الباطنة للأدوات الصحية ومواد البناء',
      contact: 'Yousuf Al Farsi',
      phone: '+968 9677 1205',
      wa: '+968 9677 1205',
      email: 'yousuf@suhailhardware.om',
      lang: 'ar',
      terms: 45,
      limit: 6000000,
      consent: 'granted',
      consentSource: 'Invoice Terms Acceptance',
      notes: 'Sohar branch wholesale account. Currently disputing damaged tile batch on INV-2026-104.',
    },
    {
      id: 'cust_nizwa',
      branch: brMuscat,
      collector: 'usr_collector',
      name: 'Al Jabal Hospitality Supplies',
      name_ar: 'الجبل لتجهيزات الضيافة',
      contact: 'Layla Al Kindi',
      phone: '+968 9388 6420',
      wa: '+968 9388 6420',
      email: 'ap@aljabal.om',
      lang: 'en',
      terms: 30,
      limit: 4000000,
      consent: 'granted',
      consentSource: 'WhatsApp Reply YES',
      notes: 'Active promise to pay scheduled for today.',
    },
    {
      id: 'cust_seeb',
      branch: brSohar,
      collector: 'usr_collector',
      name: 'Seeb Electromechanical Projects',
      name_ar: 'مشاريع السيب الكهروميكانيكية',
      contact: 'Nasser Al Ghafri',
      phone: '+968 9912 4408',
      wa: '+968 9912 4408',
      email: 'nasser@seebmep.om',
      lang: 'en',
      terms: 30,
      limit: 5000000,
      consent: 'granted',
      consentSource: 'Signed Credit Application Form',
      notes: 'Missed prior payment promise; requires manager escalation follow-up.',
    },
    {
      id: 'cust_musandam',
      branch: brMuscat,
      collector: 'usr_admin',
      name: 'Musandam Marine & Coastal Traders',
      name_ar: 'مسندم للتجارة البحرية والساحلية',
      contact: 'Rashid Al Shehhi',
      phone: '+968 9400 8192',
      wa: '+968 9400 8192',
      email: 'billing@musandammarine.om',
      lang: 'ar',
      terms: 15,
      limit: 3000000,
      consent: 'withdrawn',
      consentSource: 'Customer Portal Preference Update',
      notes: 'Opted out of WhatsApp reminders. Contact by phone call or email only.',
    },
  ];

  for (const c of biz1Customers) {
    db.prepare(
      `INSERT INTO customers (
        id, business_id, branch_id, assigned_collector_id, name, name_ar, contact_person,
        phone, whatsapp_number, email, preferred_lang, payment_terms_days, credit_limit_baisa,
        whatsapp_consent_status, whatsapp_consent_source, whatsapp_consent_at,
        contact_preferences_json, notes, is_active, created_at
      ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?)`
    ).run(
      c.id,
      biz1,
      c.branch,
      c.collector,
      c.name,
      c.name_ar,
      c.contact,
      c.phone,
      c.wa,
      c.email,
      c.lang,
      c.terms,
      c.limit,
      c.consent,
      c.consentSource,
      addDaysIso(today, -45),
      JSON.stringify({
        allow_whatsapp: c.consent === 'granted',
        allow_calls: true,
        allow_email: true,
      }),
      c.notes,
      now
    );
  }

  db.prepare(
    `INSERT INTO consent_logs (id, business_id, customer_id, previous_status, new_status, source, reason, actor_type, actor_id, created_at)
     VALUES (?, ?, 'cust_musandam', 'granted', 'withdrawn', 'Customer Portal', 'Customer requested phone/email contact only', 'customer', 'cust_musandam', ?)`
  ).run('con_1', biz1, addDaysIso(today, -6));

  // Invoices for Business 1 (covering all ageing buckets & states)
  const biz1Invoices = [
    // 1. Overdue 42 days (31-60 bucket) - Badr Contracting
    {
      id: 'inv_101',
      customer: 'cust_badr',
      branch: brMuscat,
      num: 'INV-2026-101',
      po: 'PO-BCW-884',
      sup: 'SO-4410',
      issue: addDaysIso(today, -72),
      due: addDaysIso(today, -42),
      orig: 2450500, // OMR 2,450.500
      paused: 0,
      pauseReason: '',
      notes: 'Reinforcement steel & Portland cement delivery - Qurum site',
    },
    // 2. Partial payment - Oman Fresh (Original 1,800.000, paid 750.000, due in -12 days -> 1-30 overdue)
    {
      id: 'inv_102',
      customer: 'cust_oman_fresh',
      branch: brMuscat,
      num: 'INV-2026-102',
      po: 'PO-OFL-219',
      sup: 'SO-4489',
      issue: addDaysIso(today, -42),
      due: addDaysIso(today, -12),
      orig: 1800000, // OMR 1,800.000
      paused: 0,
      pauseReason: '',
      notes: 'Insulated panel doors & sealant kits',
    },
    // 3. Disputed invoice - Suhail Al Batinah (Original 3,120.750, due -21 days)
    {
      id: 'inv_103',
      customer: 'cust_suhail',
      branch: brSohar,
      num: 'INV-2026-103',
      po: 'PO-SBH-091',
      sup: 'SO-4512',
      issue: addDaysIso(today, -66),
      due: addDaysIso(today, -21),
      orig: 3120750,
      paused: 1,
      pauseReason: 'Paused automatically: Open dispute DSP-2026-01',
      notes: 'Porcelain floor tiles — 14 cartons reported cracked on arrival',
    },
    // 4. Promise to Pay DUE TODAY - Al Jabal Hospitality (Original 980.250, due -8 days)
    {
      id: 'inv_104',
      customer: 'cust_nizwa',
      branch: brMuscat,
      num: 'INV-2026-104',
      po: 'PO-JHS-550',
      sup: 'SO-4560',
      issue: addDaysIso(today, -38),
      due: addDaysIso(today, -8),
      orig: 980250,
      paused: 0,
      pauseReason: '',
      notes: 'Kitchen stainless fittings & water filters',
    },
    // 5. Broken Promise + 74 days overdue (61-90 bucket) - Seeb MEP
    {
      id: 'inv_105',
      customer: 'cust_seeb',
      branch: brSohar,
      num: 'INV-2026-105',
      po: 'PO-SME-712',
      sup: 'SO-4320',
      issue: addDaysIso(today, -104),
      due: addDaysIso(today, -74),
      orig: 1640000,
      paused: 0,
      pauseReason: '',
      notes: 'Copper piping & switchgear enclosures — Sohar Phase 2',
    },
    // 6. Opted-out customer, 98 days overdue (90+ bucket) - Musandam Marine
    {
      id: 'inv_106',
      customer: 'cust_musandam',
      branch: brMuscat,
      num: 'INV-2026-106',
      po: 'PO-MMT-118',
      sup: 'SO-4198',
      issue: addDaysIso(today, -113),
      due: addDaysIso(today, -98),
      orig: 1150000,
      paused: 0,
      pauseReason: '',
      notes: 'Marine grade epoxy coatings (Customer opted out of WhatsApp)',
    },
    // 7. Due in 3 days (Next 7 days metric) - Oman Fresh
    {
      id: 'inv_107',
      customer: 'cust_oman_fresh',
      branch: brMuscat,
      num: 'INV-2026-107',
      po: 'PO-OFL-265',
      sup: 'SO-4690',
      issue: addDaysIso(today, -27),
      due: addDaysIso(today, 3),
      orig: 645500,
      paused: 0,
      pauseReason: '',
      notes: 'Cold-room shelving brackets',
    },
    // 8. Paid invoice this month (Collected this month metric) - Badr Contracting
    {
      id: 'inv_108',
      customer: 'cust_badr',
      branch: brMuscat,
      num: 'INV-2026-108',
      po: 'PO-BCW-901',
      sup: 'SO-4615',
      issue: addDaysIso(today, -32),
      due: addDaysIso(today, -2),
      orig: 1420000,
      paused: 0,
      pauseReason: '',
      notes: 'Waterproofing membrane rolls (Settled via Bank Muscat transfer)',
    },
    // 9. Due Today + Credit Note applied - Suhail Al Batinah
    {
      id: 'inv_109',
      customer: 'cust_suhail',
      branch: brSohar,
      num: 'INV-2026-109',
      po: 'PO-SBH-115',
      sup: 'SO-4702',
      issue: addDaysIso(today, -30),
      due: today,
      orig: 850000,
      paused: 0,
      pauseReason: '',
      notes: 'PVC conduit & junction boxes (Credit note issued for returned 5 boxes)',
    },
  ];

  for (const inv of biz1Invoices) {
    db.prepare(
      `INSERT INTO invoices (
        id, business_id, customer_id, branch_id, invoice_number, customer_po_ref, supplier_ref,
        issue_date, due_date, currency, original_baisa, reminders_paused, pause_reason, notes, created_by_user_id, created_at
      ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'OMR', ?, ?, ?, ?, 'usr_accountant', ?)`
    ).run(
      inv.id,
      biz1,
      inv.customer,
      inv.branch,
      inv.num,
      inv.po,
      inv.sup,
      inv.issue,
      inv.due,
      inv.orig,
      inv.paused,
      inv.pauseReason,
      inv.notes,
      now
    );
  }

  // Credit Note on INV-2026-109 (OMR 125.000)
  db.prepare(
    `INSERT INTO credit_notes (id, business_id, invoice_id, customer_id, credit_number, amount_baisa, reason, status, approved_by_user_id, created_by_user_id, created_at)
     VALUES ('cn_1', ?, 'inv_109', 'cust_suhail', 'CN-2026-011', 125000, 'Returned 5 unopened PVC conduit boxes', 'approved', 'usr_owner', 'usr_accountant', ?)`
  ).run(biz1, now);

  // Pending Write-off/Discount Request for supervisor approval on INV-2026-106
  db.prepare(
    `INSERT INTO write_off_requests (id, business_id, invoice_id, customer_id, amount_baisa, request_type, reason, status, requested_by_user_id, created_at)
     VALUES ('wo_1', ?, 'inv_106', 'cust_musandam', 50000, 'discount', 'Proposed OMR 50.000 settlement rebate if balance settled this week (requires Owner approval)', 'pending', 'usr_collector', ?)`
  ).run(biz1, now);

  // Payments & Allocations
  // 1. Confirmed full payment on INV-2026-108 (this month)
  db.prepare(
    `INSERT INTO payments (id, business_id, customer_id, payment_ref, amount_baisa, unallocated_baisa, method, payment_date, status, source, bank_reference, notes, recorded_by_user_id, verified_by_user_id, verified_at, created_at)
     VALUES ('pay_1', ?, 'cust_badr', 'PAY-2026-041', 1420000, 0, 'bank_transfer', ?, 'confirmed', 'manual', 'BM-TRF-992014', 'Bank Muscat wire settlement for INV-2026-108', 'usr_accountant', 'usr_accountant', ?, ?)`
  ).run(biz1, addDaysIso(today, -3), now, now);
  db.prepare(
    `INSERT INTO payment_allocations (id, business_id, payment_id, invoice_id, amount_baisa, created_at)
     VALUES ('pa_1', ?, 'pay_1', 'inv_108', 1420000, ?)`
  ).run(biz1, now);

  // 2. Confirmed partial payment on INV-2026-102 (OMR 750.000 of 1,800.000)
  db.prepare(
    `INSERT INTO payments (id, business_id, customer_id, payment_ref, amount_baisa, unallocated_baisa, method, payment_date, status, source, bank_reference, notes, recorded_by_user_id, verified_by_user_id, verified_at, created_at)
     VALUES ('pay_2', ?, 'cust_oman_fresh', 'PAY-2026-042', 750000, 0, 'bank_transfer', ?, 'confirmed', 'manual', 'BM-TRF-992388', 'First partial tranche for INV-2026-102', 'usr_accountant', 'usr_accountant', ?, ?)`
  ).run(biz1, addDaysIso(today, -5), now, now);
  db.prepare(
    `INSERT INTO payment_allocations (id, business_id, payment_id, invoice_id, amount_baisa, created_at)
     VALUES ('pa_2', ?, 'pay_2', 'inv_102', 750000, ?)`
  ).run(biz1, now);

  // 3. Customer-reported payment pending verification on INV-2026-101 (OMR 1,000.000 reported via portal)
  db.prepare(
    `INSERT INTO payments (id, business_id, customer_id, payment_ref, amount_baisa, unallocated_baisa, method, payment_date, status, source, bank_reference, notes, recorded_by_user_id, created_at)
     VALUES ('pay_3', ?, 'cust_badr', 'PORTAL-2026-009', 1000000, 1000000, 'bank_transfer', ?, 'verification_pending', 'customer_portal', 'BM-MOBILE-77412', 'Customer reported transfer for INV-2026-101 via self-service portal — awaiting bank statement check', NULL, ?)`
  ).run(biz1, addDaysIso(today, -1), now);
  db.prepare(
    `INSERT INTO payment_allocations (id, business_id, payment_id, invoice_id, amount_baisa, created_at)
     VALUES ('pa_3', ?, 'pay_3', 'inv_101', 1000000, ?)`
  ).run(biz1, now);

  // Dispute on INV-2026-103
  db.prepare(
    `INSERT INTO disputes (id, business_id, customer_id, invoice_id, reason, description, owner_user_id, status, resolution_notes, created_by_user_id, created_at)
     VALUES ('dsp_1', ?, 'cust_suhail', 'inv_103', 'Damaged goods on delivery', 'Customer reported 14 porcelain tile cartons arrived cracked at Sohar warehouse. Photo inspection requested from logistics.', 'usr_admin', 'under_review', '', 'usr_collector', ?)`
  ).run(biz1, now);

  // Promises to Pay
  // 1. Active promise DUE TODAY (Al Jabal INV-2026-104)
  db.prepare(
    `INSERT INTO promises (id, business_id, customer_id, invoice_id, promised_amount_baisa, promised_date, status, source, note, created_by_user_id, created_at)
     VALUES ('prm_1', ?, 'cust_nizwa', 'inv_104', 980250, ?, 'active', 'staff', 'Layla confirmed finance batch transfer scheduled for today afternoon.', 'usr_collector', ?)`
  ).run(biz1, today, now);

  // 2. Broken promise (Seeb MEP INV-2026-105, promised 5 days ago)
  db.prepare(
    `INSERT INTO promises (id, business_id, customer_id, invoice_id, promised_amount_baisa, promised_date, status, source, note, created_by_user_id, created_at)
     VALUES ('prm_2', ?, 'cust_seeb', 'inv_105', 1640000, ?, 'broken', 'staff', 'Nasser promised full wire transfer 5 days ago; no funds received in Bank Muscat.', 'usr_collector', ?)`
  ).run(biz1, addDaysIso(today, -5), now);

  // 3. Kept promise (Badr INV-2026-108)
  db.prepare(
    `INSERT INTO promises (id, business_id, customer_id, invoice_id, promised_amount_baisa, promised_date, status, source, note, created_by_user_id, resolved_at, created_at)
     VALUES ('prm_3', ?, 'cust_badr', 'inv_108', 1420000, ?, 'kept', 'staff', 'Settled as promised on time.', 'usr_admin', ?, ?)`
  ).run(biz1, addDaysIso(today, -3), now, now);

  // Follow-ups (today, overdue, completed)
  db.prepare(
    `INSERT INTO follow_ups (id, business_id, customer_id, invoice_id, user_id, channel, outcome, summary, next_action, next_follow_up_date, assigned_to_user_id, completed_at, created_at)
     VALUES
     ('fu_1', ?, 'cust_nizwa', 'inv_104', 'usr_collector', 'call', 'promised_payment', 'Spoke with Layla Al Kindi. Confirmed OMR 980.250 transfer queued today.', 'Verify bank receipt at 15:00 Muscat time', ?, 'usr_collector', NULL, ?),
     ('fu_2', ?, 'cust_seeb', 'inv_105', 'usr_collector', 'call', 'no_answer', 'Attempted two calls regarding broken promise on INV-2026-105.', 'Escalate to branch manager & send firm reminder', ?, 'usr_collector', NULL, ?),
     ('fu_3', ?, 'cust_musandam', 'inv_106', 'usr_admin', 'email', 'customer_requested_invoice', 'Emailed PDF statement (customer opted out of WhatsApp).', 'Call Rashid on +968 9400 8192', ?, 'usr_admin', NULL, ?),
     ('fu_4', ?, 'cust_oman_fresh', 'inv_102', 'usr_admin', 'whatsapp', 'partial_payment_received', 'First tranche of OMR 750.000 confirmed; remaining OMR 1,050.000 scheduled next week.', 'Check remaining balance', ?, 'usr_admin', ?, ?)`
  ).run(
    biz1, today, now,
    biz1, addDaysIso(today, -2), now,
    biz1, today, now,
    biz1, addDaysIso(today, 4), now, now
  );

  // WhatsApp Messages (Simulated)
  db.prepare(
    `INSERT INTO whatsapp_messages (id, business_id, customer_id, invoice_id, template_code, direction, language, body_text, status, provider_mode, idempotency_key, triggered_by, sent_at, created_at)
     VALUES
     ('wa_1', ?, 'cust_badr', 'inv_101', 'overdue_7d', 'outbound', 'ar', 'الأخوة بدر للمقاولات والأعمال المدنية، تشير سجلات شركة المها للتجارة ومواد البناء ش.م.م إلى أن الفاتورة رقم INV-2026-101 بمبلغ 2,450.500 ر.ع. لا تزال غير مسددة.', 'simulated_sent', 'simulation', 'seed_wa_1', 'scheduler', ?, ?),
     ('wa_2', ?, 'cust_badr', 'inv_101', '', 'inbound', 'ar', 'تم تحويل مبلغ 1,000 ر.ع. اليوم عبر بنك مسقط وسنحول الباقي الأسبوع القادم.', 'received', 'simulation', 'seed_wa_2', 'webhook_sim', ?, ?),
     ('wa_3', ?, 'cust_nizwa', 'inv_104', 'due_today', 'outbound', 'en', 'Hello Al Jabal Hospitality Supplies, invoice INV-2026-104 from Al Maha Trading (OMR 980.250) is due.', 'simulated_sent', 'simulation', 'seed_wa_3', 'manual', ?, ?)`
  ).run(
    biz1, addDaysIso(today, -2) + 'T09:15:00Z', now,
    biz1, addDaysIso(today, -1) + 'T11:20:00Z', now,
    biz1, addDaysIso(today, -8) + 'T08:30:00Z', now
  );

  // Active Demo Portal Token for Badr Contracting
  db.prepare(
    `INSERT INTO portal_tokens (id, business_id, customer_id, token, expires_at, created_by_user_id, created_at)
     VALUES ('pt_1', ?, 'cust_badr', 'demo-badr-portal-om2026', ?, 'usr_owner', ?)`
  ).run(biz1, addDaysIso(today, 30) + 'T23:59:59Z', now);

  // Business 2 (Dhofar Cooling & MEP) Isolated Seed Records
  db.prepare(
    `INSERT INTO customers (
      id, business_id, branch_id, assigned_collector_id, name, name_ar, contact_person,
      phone, whatsapp_number, email, preferred_lang, payment_terms_days, credit_limit_baisa,
      whatsapp_consent_status, whatsapp_consent_source, whatsapp_consent_at,
      contact_preferences_json, notes, is_active, created_at
    ) VALUES ('cust_dhofar_hotel', ?, ?, 'usr_dhofar', 'Salalah Beach Resort Co.', 'شركة منتجع شاطئ صلالة', 'Said Al Kathiri', '+968 9922 7711', '+968 9922 7711', 'finance@salalahbeach.om', 'en', 30, 10000000, 'granted', 'Contract Addendum', ?, '{"allow_whatsapp":true,"allow_calls":true,"allow_email":true}', 'HVAC annual maintenance client (Business 2 isolated tenant)', 1, ?)`
  ).run(biz2, brSalalah, addDaysIso(today, -20), now);

  db.prepare(
    `INSERT INTO invoices (
      id, business_id, customer_id, branch_id, invoice_number, customer_po_ref, supplier_ref,
      issue_date, due_date, currency, original_baisa, reminders_paused, pause_reason, notes, created_by_user_id, created_at
    ) VALUES ('inv_dh_201', ?, 'cust_dhofar_hotel', ?, 'DMEP-2026-201', 'PO-SBR-404', 'MEP-88', ?, ?, 'OMR', 4250000, 0, '', 'Chiller compressor overhaul - Salalah', 'usr_dhofar', ?)`
  ).run(biz2, brSalalah, addDaysIso(today, -40), addDaysIso(today, -10), now);

  // Recompute all invoice derived totals cleanly
  for (const inv of biz1Invoices) {
    recomputeInvoiceTotals(inv.id, biz1);
  }
  recomputeInvoiceTotals('inv_dh_201', biz2);

  logAudit({
    businessId: biz1,
    actorUserId: 'usr_owner',
    actorName: 'System Seed',
    action: 'tenant_initialized',
    entityType: 'business',
    entityId: biz1,
    details: { note: 'Seeded realistic Oman demonstration receivables dataset' },
  });
}

function ensureAdminAccount(): void {
  const biz = db.prepare(`SELECT id FROM businesses ORDER BY created_at ASC LIMIT 1`).get() as
    | { id: string }
    | undefined;
  if (!biz) return;

  const branch = db
    .prepare(`SELECT id FROM branches WHERE business_id = ? ORDER BY created_at ASC LIMIT 1`)
    .get(biz.id) as { id: string } | undefined;

  const now = new Date().toISOString();

  const bootstrapAccounts = [
    {
      id: 'Sandeep25',
      email: 'sandeep25@wasool.om',
      name: 'Sandeep25',
      nameAr: 'سانديب ٢٥',
      password: process.env.SANDEEP_BOOTSTRAP_PASSWORD || '',
      role: 'owner',
      phone: '+968 9100 0025',
    },
    {
      id: 'admin',
      email: 'admin@wasool.om',
      name: 'System Administrator',
      nameAr: 'مدير النظام',
      password: process.env.ADMIN_BOOTSTRAP_PASSWORD || '',
      role: 'admin',
      phone: '+968 9100 0001',
    },
  ];

  for (const acct of bootstrapAccounts) {
    if (!acct.password) continue;
    const existingUser = db
      .prepare(`SELECT id, password_hash FROM users WHERE lower(id) = lower(?) OR lower(email) = lower(?)`)
      .get(acct.id, acct.email) as { id: string; password_hash: string } | undefined;

    const userId = existingUser ? existingUser.id : acct.id;

    if (!existingUser) {
      db.prepare(
        `INSERT INTO users (id, email, name, name_ar, phone, password_hash, active_business_id, created_at)
         VALUES (?, ?, ?, ?, ?, ?, ?, ?)`
      ).run(
        acct.id,
        acct.email,
        acct.name,
        acct.nameAr,
        acct.phone,
        hashPassword(acct.password),
        biz.id,
        now
      );
    } else if (!verifyPassword(acct.password, existingUser.password_hash)) {
      db.prepare(`UPDATE users SET password_hash = ?, active_business_id = COALESCE(active_business_id, ?) WHERE id = ?`)
        .run(hashPassword(acct.password), biz.id, userId);
    }

    const existingMem = db
      .prepare(`SELECT id, role, status FROM memberships WHERE user_id = ? AND business_id = ?`)
      .get(userId, biz.id) as { id: string; role: string; status: string } | undefined;

    if (!existingMem) {
      db.prepare(
        `INSERT INTO memberships (id, business_id, user_id, role, branch_id, status, created_at)
         VALUES (?, ?, ?, ?, ?, 'active', ?)`
      ).run(`mem_${acct.id.toLowerCase()}_${biz.id}`, biz.id, userId, acct.role, branch ? branch.id : null, now);
    } else if (existingMem.role !== acct.role || existingMem.status !== 'active') {
      db.prepare(`UPDATE memberships SET role = ?, status = 'active' WHERE id = ?`)
        .run(acct.role, existingMem.id);
    }
  }
}

initSchema();
seedDemoDataIfEmpty();
ensureAdminAccount();
