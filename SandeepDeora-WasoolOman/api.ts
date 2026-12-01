import fs from 'fs';
import path from 'path';
import crypto from 'crypto';
import { Router } from 'express';
import {
  db,
  logAudit,
  makeId,
  recomputeInvoiceTotals,
  SUBSCRIPTION_PLANS,
  UPLOADS_DIR,
} from './db.ts';
import {
  checkPlanLimit,
  refreshUsageMonthIfNeeded,
  requireAuth,
  requireRole,
} from './auth.ts';
import {
  addDaysIso,
  computeInvoiceState,
  daysBetween,
  formatOmanPhone,
  formatOMR,
  getMuscatDateParts,
  getMuscatToday,
  isValidPhone,
  toBaisa,
} from './services/money.ts';
import {
  dispatchWhatsAppReminder,
  ensurePortalLinkForCustomer,
  evaluateWhatsAppEligibility,
  getPaymentAdapterInfo,
} from './services/adapters.ts';
import {
  aiAskAssistant,
  aiClassifyReply,
  aiDraftReminder,
  aiSummarizeCustomer,
} from './services/ai.ts';
import { runBackgroundCollectionJobs } from './services/scheduler.ts';
import { authRouter } from './routes/authRoutes.ts';
import { portalRouter } from './routes/portalRoutes.ts';

export const apiRouter = Router();

apiRouter.get('/health', (_req, res) => {
  res.json({ ok: true, timezone: 'Asia/Muscat', date: getMuscatToday() });
});

apiRouter.use('/auth', authRouter);
apiRouter.use('/portal', portalRouter);

// All routes below require authenticated tenant membership
apiRouter.use(requireAuth);

// Global search across current business only
apiRouter.get('/search', (req, res) => {
  const bizId = req.auth!.businessId;
  const q = `%${String(req.query.q || '').trim()}%`;
  if (q === '%%') {
    res.json({ customers: [], invoices: [], payments: [] });
    return;
  }

  const customers = db
    .prepare(
      `SELECT id, name, name_ar, phone, email FROM customers
       WHERE business_id = ? AND (name LIKE ? OR name_ar LIKE ? OR phone LIKE ? OR email LIKE ?)
       LIMIT 8`
    )
    .all(bizId, q, q, q, q);

  const invoices = db
    .prepare(
      `SELECT i.id, i.invoice_number, i.due_date, i.original_baisa, i.paid_baisa, i.credited_baisa, i.written_off_baisa,
              i.has_open_dispute, i.has_pending_payment, c.name AS customer_name
       FROM invoices i JOIN customers c ON c.id = i.customer_id
       WHERE i.business_id = ? AND (i.invoice_number LIKE ? OR c.name LIKE ? OR i.customer_po_ref LIKE ?)
       LIMIT 8`
    )
    .all(bizId, q, q, q)
    .map((inv: any) => ({ ...inv, ...computeInvoiceState(inv) }));

  const payments = db
    .prepare(
      `SELECT p.id, p.payment_ref, p.amount_baisa, p.status, p.payment_date, c.name AS customer_name
       FROM payments p JOIN customers c ON c.id = p.customer_id
       WHERE p.business_id = ? AND (p.payment_ref LIKE ? OR p.bank_reference LIKE ? OR c.name LIKE ?)
       LIMIT 6`
    )
    .all(bizId, q, q, q);

  res.json({ customers, invoices, payments });
});

// ======================== DASHBOARD ========================
apiRouter.get('/dashboard', (req, res) => {
  const bizId = req.auth!.businessId;
  const today = getMuscatToday();
  const { monthKey } = getMuscatDateParts();
  const branchId = String(req.query.branchId || '').trim();
  const collectorId = String(req.query.collectorId || '').trim();
  const customerId = String(req.query.customerId || '').trim();
  const fromDate = String(req.query.fromDate || '').trim();
  const toDate = String(req.query.toDate || '').trim();

  const customers = db
    .prepare(`SELECT * FROM customers WHERE business_id = ?`)
    .all(bizId) as any[];
  const custMap = new Map(customers.map((c) => [c.id, c]));

  let invoices = db
    .prepare(`SELECT * FROM invoices WHERE business_id = ?`)
    .all(bizId) as any[];

  if (branchId) invoices = invoices.filter((i) => i.branch_id === branchId);
  if (customerId) invoices = invoices.filter((i) => i.customer_id === customerId);
  if (collectorId) {
    invoices = invoices.filter((i) => custMap.get(i.customer_id)?.assigned_collector_id === collectorId);
  }
  if (fromDate) invoices = invoices.filter((i) => i.issue_date >= fromDate);
  if (toDate) invoices = invoices.filter((i) => i.issue_date <= toDate);

  let totalOutstanding = 0;
  let overdueAmount = 0;
  let dueTodayAmount = 0;
  let dueNext7Amount = 0;
  let disputedAmount = 0;
  let disputedCount = 0;
  const ageing = { current: 0, '1_30': 0, '31_60': 0, '61_90': 0, '90_plus': 0 };

  const enrichedInvoices = invoices.map((inv) => {
    const state = computeInvoiceState(inv, today);
    const cust = custMap.get(inv.customer_id);
    if (state.outstanding_baisa > 0) {
      totalOutstanding += state.outstanding_baisa;
      ageing[state.ageing_bucket] += state.outstanding_baisa;
      if (state.days_overdue > 0) overdueAmount += state.outstanding_baisa;
      const daysUntilDue = daysBetween(today, inv.due_date);
      if (daysUntilDue === 0) dueTodayAmount += state.outstanding_baisa;
      else if (daysUntilDue > 0 && daysUntilDue <= 7) dueNext7Amount += state.outstanding_baisa;
      if (state.derived_status === 'disputed') {
        disputedAmount += state.outstanding_baisa;
        disputedCount++;
      }
    }
    return {
      ...inv,
      ...state,
      customer_name: cust?.name || '',
      customer_name_ar: cust?.name_ar || '',
      assigned_collector_id: cust?.assigned_collector_id || null,
    };
  });

  // Collected this month (confirmed payments in monthKey)
  let payments = db
    .prepare(`SELECT * FROM payments WHERE business_id = ? AND status = 'confirmed'`)
    .all(bizId) as any[];
  if (customerId) payments = payments.filter((p) => p.customer_id === customerId);
  if (collectorId) {
    payments = payments.filter((p) => custMap.get(p.customer_id)?.assigned_collector_id === collectorId);
  }
  if (branchId) {
    payments = payments.filter((p) => custMap.get(p.customer_id)?.branch_id === branchId);
  }

  const collectedThisMonth = payments
    .filter((p) => String(p.payment_date).startsWith(monthKey))
    .reduce((acc, p) => acc + p.amount_baisa, 0);

  const pendingVerifications = db
    .prepare(
      `SELECT p.*, c.name AS customer_name FROM payments p
       JOIN customers c ON c.id = p.customer_id
       WHERE p.business_id = ? AND p.status = 'verification_pending'
       ORDER BY p.created_at DESC`
    )
    .all(bizId);

  const promisesDueToday = db
    .prepare(
      `SELECT pr.*, c.name AS customer_name, i.invoice_number
       FROM promises pr
       JOIN customers c ON c.id = pr.customer_id
       LEFT JOIN invoices i ON i.id = pr.invoice_id
       WHERE pr.business_id = ? AND pr.status = 'active' AND pr.promised_date = ?`
    )
    .all(bizId, today);

  const brokenPromises = db
    .prepare(
      `SELECT pr.*, c.name AS customer_name, i.invoice_number
       FROM promises pr
       JOIN customers c ON c.id = pr.customer_id
       LEFT JOIN invoices i ON i.id = pr.invoice_id
       WHERE pr.business_id = ? AND pr.status = 'broken'
       ORDER BY pr.promised_date DESC`
    )
    .all(bizId);

  const followUpsDue = db
    .prepare(
      `SELECT f.*, c.name AS customer_name, i.invoice_number, u.name AS assigned_name
       FROM follow_ups f
       JOIN customers c ON c.id = f.customer_id
       LEFT JOIN invoices i ON i.id = f.invoice_id
       LEFT JOIN users u ON u.id = f.assigned_to_user_id
       WHERE f.business_id = ? AND f.completed_at IS NULL AND f.next_follow_up_date IS NOT NULL AND f.next_follow_up_date <= ?
       ORDER BY f.next_follow_up_date ASC`
    )
    .all(bizId, today);

  // Rule-based priority customers requiring attention
  const attentionMap = new Map<
    string,
    {
      customer_id: string;
      customer_name: string;
      customer_name_ar: string;
      outstanding_baisa: number;
      max_days_overdue: number;
      broken_promises: number;
      reasons: string[];
      priority_score: number;
    }
  >();

  for (const inv of enrichedInvoices) {
    if (inv.outstanding_baisa <= 0) continue;
    let entry = attentionMap.get(inv.customer_id);
    if (!entry) {
      const cust = custMap.get(inv.customer_id);
      entry = {
        customer_id: inv.customer_id,
        customer_name: cust?.name || '',
        customer_name_ar: cust?.name_ar || '',
        outstanding_baisa: 0,
        max_days_overdue: 0,
        broken_promises: 0,
        reasons: [],
        priority_score: 0,
      };
      attentionMap.set(inv.customer_id, entry);
    }
    entry.outstanding_baisa += inv.outstanding_baisa;
    if (inv.days_overdue > entry.max_days_overdue) entry.max_days_overdue = inv.days_overdue;
    if (inv.derived_status === 'disputed' && !entry.reasons.includes('Open dispute')) {
      entry.reasons.push('Open dispute');
    }
    if (inv.days_overdue > 0 && !entry.reasons.includes('Overdue balance')) {
      entry.reasons.push('Overdue balance');
    }
  }
  for (const bp of brokenPromises as any[]) {
    const entry = attentionMap.get(bp.customer_id);
    if (entry) {
      entry.broken_promises++;
      if (!entry.reasons.includes('Broken promise')) entry.reasons.push('Broken promise');
    }
  }
  const attentionList = Array.from(attentionMap.values())
    .map((e) => ({
      ...e,
      // Transparent rule-based priority formula (not an opaque prediction)
      priority_score:
        Math.round(e.outstanding_baisa / 1000) + e.max_days_overdue * 15 + e.broken_promises * 500,
    }))
    .filter((e) => e.max_days_overdue > 0 || e.broken_promises > 0 || e.reasons.length > 0)
    .sort((a, b) => b.priority_score - a.priority_score)
    .slice(0, 6);

  // Performance by collector
  const team = db
    .prepare(
      `SELECT u.id, u.name, u.name_ar, m.role
       FROM memberships m JOIN users u ON u.id = m.user_id
       WHERE m.business_id = ? AND m.status = 'active'`
    )
    .all(bizId) as any[];

  const collectorPerformance = team
    .filter((t) => ['collector', 'admin', 'owner'].includes(t.role))
    .map((member) => {
      const assignedCustIds = new Set(
        customers.filter((c) => c.assigned_collector_id === member.id).map((c) => c.id)
      );
      const assignedOutstanding = enrichedInvoices
        .filter((i) => assignedCustIds.has(i.customer_id))
        .reduce((s, i) => s + i.outstanding_baisa, 0);
      const assignedCollected = payments
        .filter(
          (p) => assignedCustIds.has(p.customer_id) && String(p.payment_date).startsWith(monthKey)
        )
        .reduce((s, p) => s + p.amount_baisa, 0);
      const completedTasks = (
        db
          .prepare(
            `SELECT COUNT(*) AS cnt FROM follow_ups WHERE business_id = ? AND user_id = ?`
          )
          .get(bizId, member.id) as { cnt: number }
      ).cnt;
      return {
        user_id: member.id,
        name: member.name,
        role: member.role,
        assigned_customers: assignedCustIds.size,
        outstanding_baisa: assignedOutstanding,
        collected_month_baisa: assignedCollected,
        follow_ups_logged: completedTasks,
      };
    });

  // Collection trends (last 4 weeks)
  const weeklyTrend = [3, 2, 1, 0].map((weeksAgo) => {
    const endIso = addDaysIso(today, -weeksAgo * 7);
    const startIso = addDaysIso(endIso, -6);
    const total = payments
      .filter((p) => p.payment_date >= startIso && p.payment_date <= endIso)
      .reduce((s, p) => s + p.amount_baisa, 0);
    return {
      label: `${startIso.slice(5)} – ${endIso.slice(5)}`,
      collected_baisa: total,
    };
  });

  res.json({
    today,
    metrics: {
      total_outstanding_baisa: totalOutstanding,
      overdue_baisa: overdueAmount,
      collected_month_baisa: collectedThisMonth,
      due_today_baisa: dueTodayAmount,
      due_next_7_days_baisa: dueNext7Amount,
      disputed_baisa: disputedAmount,
      disputed_count: disputedCount,
      pending_verifications_count: pendingVerifications.length,
      promises_due_today_count: promisesDueToday.length,
      broken_promises_count: brokenPromises.length,
      follow_ups_due_count: followUpsDue.length,
    },
    ageing,
    promises_due_today: promisesDueToday,
    broken_promises: brokenPromises,
    follow_ups_due: followUpsDue,
    pending_verifications: pendingVerifications,
    attention_customers: attentionList,
    collector_performance: collectorPerformance,
    weekly_trend: weeklyTrend,
    metric_definitions: {
      total_outstanding: 'Sum of (Original - Approved Credits - Confirmed Payments - Approved Write-offs) across all open invoices.',
      overdue: 'Outstanding balance on invoices whose due date is strictly before today (Asia/Muscat).',
      collected_month: 'Sum of confirmed payments dated in the current calendar month (excludes unverified portal reports).',
      due_today_next_7: 'Outstanding balance due today or within the next 7 calendar days.',
    },
  });
});

// ======================== CUSTOMERS ========================
apiRouter.get('/customers', (req, res) => {
  const bizId = req.auth!.businessId;
  const today = getMuscatToday();
  const customers = db
    .prepare(
      `SELECT c.*, b.name AS branch_name, u.name AS collector_name
       FROM customers c
       LEFT JOIN branches b ON b.id = c.branch_id
       LEFT JOIN users u ON u.id = c.assigned_collector_id
       WHERE c.business_id = ?
       ORDER BY c.name ASC`
    )
    .all(bizId) as any[];

  const invoices = db.prepare(`SELECT * FROM invoices WHERE business_id = ?`).all(bizId) as any[];
  const invByCust = new Map<string, any[]>();
  for (const inv of invoices) {
    const arr = invByCust.get(inv.customer_id) || [];
    arr.push(computeInvoiceState(inv, today));
    invByCust.set(inv.customer_id, arr);
  }

  res.json(
    customers.map((c) => {
      const list = invByCust.get(c.id) || [];
      const outstanding_baisa = list.reduce((s, i) => s + i.outstanding_baisa, 0);
      const overdue_baisa = list
        .filter((i) => i.days_overdue > 0)
        .reduce((s, i) => s + i.outstanding_baisa, 0);
      return {
        ...c,
        contact_preferences: JSON.parse(c.contact_preferences_json || '{}'),
        outstanding_baisa,
        overdue_baisa,
        open_invoices_count: list.filter((i) => i.outstanding_baisa > 0).length,
      };
    })
  );
});

apiRouter.post('/customers', requireRole(['owner', 'admin', 'accountant', 'collector']), (req, res) => {
  const bizId = req.auth!.businessId;
  const limit = checkPlanLimit(bizId, 'customers', 1);
  if (!limit.ok) {
    res.status(402).json({ error: limit.error });
    return;
  }

  const {
    name,
    name_ar = '',
    contact_person = '',
    phone,
    whatsapp_number,
    email = '',
    preferred_lang = 'en',
    payment_terms_days = 30,
    credit_limit_omr,
    branch_id = null,
    assigned_collector_id = null,
    whatsapp_consent_status = 'pending',
    whatsapp_consent_source = 'Manual Staff Entry',
    notes = '',
  } = req.body || {};

  if (!name || !phone || !isValidPhone(phone)) {
    res.status(400).json({ error: 'Customer name and valid +968 or international phone are required' });
    return;
  }

  const id = makeId('cust');
  const now = new Date().toISOString();
  const formattedPhone = formatOmanPhone(phone);
  const formattedWa = formatOmanPhone(whatsapp_number || phone);
  const creditBaisa =
    credit_limit_omr !== undefined && credit_limit_omr !== '' && credit_limit_omr !== null
      ? toBaisa(credit_limit_omr)
      : null;

  db.prepare(
    `INSERT INTO customers (
      id, business_id, branch_id, assigned_collector_id, name, name_ar, contact_person,
      phone, whatsapp_number, email, preferred_lang, payment_terms_days, credit_limit_baisa,
      whatsapp_consent_status, whatsapp_consent_source, whatsapp_consent_at,
      contact_preferences_json, notes, is_active, created_at
    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?)`
  ).run(
    id,
    bizId,
    branch_id,
    assigned_collector_id,
    String(name).trim(),
    String(name_ar).trim(),
    String(contact_person).trim(),
    formattedPhone,
    formattedWa,
    String(email).trim(),
    preferred_lang === 'ar' ? 'ar' : 'en',
    Number(payment_terms_days) || 30,
    creditBaisa,
    ['granted', 'pending', 'withdrawn'].includes(whatsapp_consent_status)
      ? whatsapp_consent_status
      : 'pending',
    whatsapp_consent_source,
    now,
    JSON.stringify({
      allow_whatsapp: whatsapp_consent_status !== 'withdrawn',
      allow_calls: true,
      allow_email: true,
    }),
    String(notes).trim(),
    now
  );

  db.prepare(
    `INSERT INTO consent_logs (id, business_id, customer_id, previous_status, new_status, source, reason, actor_type, actor_id, created_at)
     VALUES (?, ?, ?, 'none', ?, ?, 'Initial customer setup', 'staff', ?, ?)`
  ).run(makeId('con'), bizId, id, whatsapp_consent_status, whatsapp_consent_source, req.auth!.userId, now);

  logAudit({
    businessId: bizId,
    actorUserId: req.auth!.userId,
    actorName: req.auth!.name,
    action: 'customer_created',
    entityType: 'customer',
    entityId: id,
    details: { name },
  });

  res.status(201).json({ id });
});

apiRouter.get('/customers/:id', (req, res) => {
  const bizId = req.auth!.businessId;
  const cust = db
    .prepare(
      `SELECT c.*, b.name AS branch_name, u.name AS collector_name
       FROM customers c
       LEFT JOIN branches b ON b.id = c.branch_id
       LEFT JOIN users u ON u.id = c.assigned_collector_id
       WHERE c.id = ? AND c.business_id = ?`
    )
    .get(req.params.id, bizId) as any;

  if (!cust) {
    res.status(404).json({ error: 'Customer not found' });
    return;
  }

  const today = getMuscatToday();
  const invoices = (
    db
      .prepare(`SELECT * FROM invoices WHERE customer_id = ? AND business_id = ? ORDER BY due_date DESC`)
      .all(cust.id, bizId) as any[]
  ).map((inv) => ({ ...inv, ...computeInvoiceState(inv, today) }));

  const payments = db
    .prepare(`SELECT * FROM payments WHERE customer_id = ? AND business_id = ? ORDER BY created_at DESC`)
    .all(cust.id, bizId);

  const follow_ups = db
    .prepare(
      `SELECT f.*, u.name AS user_name, au.name AS assigned_name, i.invoice_number
       FROM follow_ups f
       LEFT JOIN users u ON u.id = f.user_id
       LEFT JOIN users au ON au.id = f.assigned_to_user_id
       LEFT JOIN invoices i ON i.id = f.invoice_id
       WHERE f.customer_id = ? AND f.business_id = ?
       ORDER BY f.created_at DESC`
    )
    .all(cust.id, bizId);

  const promises = db
    .prepare(
      `SELECT pr.*, i.invoice_number FROM promises pr
       LEFT JOIN invoices i ON i.id = pr.invoice_id
       WHERE pr.customer_id = ? AND pr.business_id = ? ORDER BY pr.created_at DESC`
    )
    .all(cust.id, bizId);

  const disputes = db
    .prepare(
      `SELECT d.*, i.invoice_number FROM disputes d
       JOIN invoices i ON i.id = d.invoice_id
       WHERE d.customer_id = ? AND d.business_id = ? ORDER BY d.created_at DESC`
    )
    .all(cust.id, bizId);

  const whatsapp_messages = db
    .prepare(
      `SELECT * FROM whatsapp_messages WHERE customer_id = ? AND business_id = ? ORDER BY sent_at DESC`
    )
    .all(cust.id, bizId);

  const consent_logs = db
    .prepare(
      `SELECT * FROM consent_logs WHERE customer_id = ? AND business_id = ? ORDER BY created_at DESC`
    )
    .all(cust.id, bizId);

  const portal_tokens = db
    .prepare(
      `SELECT id, token, expires_at, revoked_at, last_accessed_at, created_at
       FROM portal_tokens WHERE customer_id = ? AND business_id = ? ORDER BY created_at DESC LIMIT 5`
    )
    .all(cust.id, bizId);

  const attachments = db
    .prepare(
      `SELECT id, entity_type, entity_id, file_name, mime_type, size_bytes, uploaded_by, created_at
       FROM attachments WHERE business_id = ? AND ((entity_type = 'customer' AND entity_id = ?) OR entity_id IN (SELECT id FROM invoices WHERE customer_id = ? AND business_id = ?))`
    )
    .all(bizId, cust.id, cust.id, bizId);

  res.json({
    customer: {
      ...cust,
      contact_preferences: JSON.parse(cust.contact_preferences_json || '{}'),
    },
    invoices,
    payments,
    follow_ups,
    promises,
    disputes,
    whatsapp_messages,
    consent_logs,
    portal_tokens,
    attachments,
  });
});

apiRouter.patch('/customers/:id/consent', requireRole(['owner', 'admin', 'accountant', 'collector']), (req, res) => {
  const bizId = req.auth!.businessId;
  const { status, source = 'Staff Update', reason = '' } = req.body || {};
  if (!['granted', 'pending', 'withdrawn'].includes(status)) {
    res.status(400).json({ error: 'Invalid consent status' });
    return;
  }

  const cust = db
    .prepare(`SELECT * FROM customers WHERE id = ? AND business_id = ?`)
    .get(req.params.id, bizId) as any;
  if (!cust) {
    res.status(404).json({ error: 'Customer not found' });
    return;
  }

  const now = new Date().toISOString();
  const prefs = JSON.parse(cust.contact_preferences_json || '{}');
  prefs.allow_whatsapp = status === 'granted';

  db.prepare(
    `UPDATE customers
     SET whatsapp_consent_status = ?, whatsapp_consent_source = ?, whatsapp_consent_at = ?, contact_preferences_json = ?
     WHERE id = ? AND business_id = ?`
  ).run(status, source, now, JSON.stringify(prefs), cust.id, bizId);

  db.prepare(
    `INSERT INTO consent_logs (id, business_id, customer_id, previous_status, new_status, source, reason, actor_type, actor_id, created_at)
     VALUES (?, ?, ?, ?, ?, ?, ?, 'staff', ?, ?)`
  ).run(makeId('con'), bizId, cust.id, cust.whatsapp_consent_status, status, source, reason, req.auth!.userId, now);

  logAudit({
    businessId: bizId,
    actorUserId: req.auth!.userId,
    actorName: req.auth!.name,
    action: 'customer_consent_updated',
    entityType: 'customer',
    entityId: cust.id,
    details: { from: cust.whatsapp_consent_status, to: status, source },
  });

  res.json({ ok: true, whatsapp_consent_status: status });
});

apiRouter.post('/customers/:id/portal-link', requireRole(['owner', 'admin', 'accountant', 'collector']), (req, res) => {
  const bizId = req.auth!.businessId;
  const cust = db
    .prepare(`SELECT id FROM customers WHERE id = ? AND business_id = ?`)
    .get(req.params.id, bizId);
  if (!cust) {
    res.status(404).json({ error: 'Customer not found' });
    return;
  }
  const token = ensurePortalLinkForCustomer(bizId, req.params.id, req.auth!.userId);
  res.json({ token, path: `/portal/${token}` });
});

apiRouter.post('/portal-tokens/:id/revoke', requireRole(['owner', 'admin', 'accountant']), (req, res) => {
  const bizId = req.auth!.businessId;
  db.prepare(`UPDATE portal_tokens SET revoked_at = ? WHERE id = ? AND business_id = ?`).run(
    new Date().toISOString(),
    req.params.id,
    bizId
  );
  res.json({ ok: true });
});

// ======================== INVOICES & CSV IMPORT ========================
apiRouter.get('/invoices', (req, res) => {
  const bizId = req.auth!.businessId;
  const today = getMuscatToday();
  const statusFilter = String(req.query.status || '').trim();
  const ageingFilter = String(req.query.ageing || '').trim();
  const customerId = String(req.query.customerId || '').trim();

  let rows = db
    .prepare(
      `SELECT i.*, c.name AS customer_name, c.name_ar AS customer_name_ar, c.preferred_lang,
              c.whatsapp_consent_status, b.name AS branch_name
       FROM invoices i
       JOIN customers c ON c.id = i.customer_id
       LEFT JOIN branches b ON b.id = i.branch_id
       WHERE i.business_id = ?
       ORDER BY i.due_date ASC`
    )
    .all(bizId) as any[];

  let enriched = rows.map((inv) => ({ ...inv, ...computeInvoiceState(inv, today) }));

  if (customerId) enriched = enriched.filter((i) => i.customer_id === customerId);
  if (statusFilter) enriched = enriched.filter((i) => i.derived_status === statusFilter);
  if (ageingFilter) enriched = enriched.filter((i) => i.ageing_bucket === ageingFilter);

  res.json(enriched);
});

apiRouter.post('/invoices', requireRole(['owner', 'admin', 'accountant', 'collector']), (req, res) => {
  const bizId = req.auth!.businessId;
  const limit = checkPlanLimit(bizId, 'invoices', 1);
  if (!limit.ok) {
    res.status(402).json({ error: limit.error });
    return;
  }

  const {
    customer_id,
    invoice_number,
    customer_po_ref = '',
    supplier_ref = '',
    issue_date,
    due_date,
    original_omr,
    branch_id = null,
    notes = '',
  } = req.body || {};

  if (!customer_id || !invoice_number || !issue_date || !due_date || !original_omr || Number(original_omr) <= 0) {
    res.status(400).json({ error: 'Customer, invoice number, dates, and positive OMR amount are required' });
    return;
  }

  const cust = db
    .prepare(`SELECT id, branch_id FROM customers WHERE id = ? AND business_id = ?`)
    .get(customer_id, bizId) as any;
  if (!cust) {
    res.status(404).json({ error: 'Customer not found in this business' });
    return;
  }

  const dup = db
    .prepare(`SELECT id FROM invoices WHERE business_id = ? AND invoice_number = ?`)
    .get(bizId, String(invoice_number).trim());
  if (dup) {
    res.status(409).json({ error: `Duplicate invoice number: ${invoice_number}` });
    return;
  }

  const id = makeId('inv');
  const origBaisa = toBaisa(original_omr);
  db.prepare(
    `INSERT INTO invoices (
      id, business_id, customer_id, branch_id, invoice_number, customer_po_ref, supplier_ref,
      issue_date, due_date, currency, original_baisa, notes, created_by_user_id, created_at
    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'OMR', ?, ?, ?, ?)`
  ).run(
    id,
    bizId,
    customer_id,
    branch_id || cust.branch_id || null,
    String(invoice_number).trim(),
    String(customer_po_ref).trim(),
    String(supplier_ref).trim(),
    issue_date,
    due_date,
    origBaisa,
    String(notes).trim(),
    req.auth!.userId,
    new Date().toISOString()
  );

  logAudit({
    businessId: bizId,
    actorUserId: req.auth!.userId,
    actorName: req.auth!.name,
    action: 'invoice_created',
    entityType: 'invoice',
    entityId: id,
    details: { invoice_number, original_baisa: origBaisa },
  });

  res.status(201).json({ id });
});

apiRouter.post('/invoices/import-preview', requireRole(['owner', 'admin', 'accountant']), (req, res) => {
  const bizId = req.auth!.businessId;
  const { rows } = req.body || {};
  if (!Array.isArray(rows)) {
    res.status(400).json({ error: 'rows array is required' });
    return;
  }

  const existingNums = new Set(
    (db.prepare(`SELECT invoice_number FROM invoices WHERE business_id = ?`).all(bizId) as any[]).map(
      (r) => r.invoice_number.toLowerCase()
    )
  );
  const customers = db.prepare(`SELECT id, name, phone FROM customers WHERE business_id = ?`).all(bizId) as any[];
  const custByName = new Map(customers.map((c) => [c.name.toLowerCase().trim(), c]));

  const seenInBatch = new Set<string>();
  const preview = rows.map((r: any, idx: number) => {
    const errors: string[] = [];
    const invNum = String(r.invoice_number || '').trim();
    const custName = String(r.customer_name || '').trim();
    const issueDate = String(r.issue_date || '').trim();
    const dueDate = String(r.due_date || '').trim();
    const amount = Number(r.amount_omr);

    if (!invNum) errors.push('Missing invoice_number');
    if (!custName) errors.push('Missing customer_name');
    if (!/^\d{4}-\d{2}-\d{2}$/.test(issueDate)) errors.push('issue_date must be YYYY-MM-DD');
    if (!/^\d{4}-\d{2}-\d{2}$/.test(dueDate)) errors.push('due_date must be YYYY-MM-DD');
    if (!Number.isFinite(amount) || amount <= 0) errors.push('amount_omr must be > 0');

    if (invNum && (existingNums.has(invNum.toLowerCase()) || seenInBatch.has(invNum.toLowerCase()))) {
      errors.push('Duplicate invoice_number');
    }
    if (invNum) seenInBatch.add(invNum.toLowerCase());

    const matchedCust = custByName.get(custName.toLowerCase());
    if (!matchedCust && !r.customer_phone) {
      errors.push('New customer requires customer_phone (+968...)');
    }

    return {
      row_index: idx + 1,
      valid: errors.length === 0,
      errors,
      will_create_customer: Boolean(!matchedCust && custName),
      normalized: {
        invoice_number: invNum,
        customer_name: custName,
        customer_phone: formatOmanPhone(String(r.customer_phone || '')),
        issue_date: issueDate,
        due_date: dueDate,
        amount_omr: Number.isFinite(amount) ? amount.toFixed(3) : '0.000',
        customer_po_ref: String(r.customer_po_ref || '').trim(),
      },
    };
  });

  res.json({
    total: preview.length,
    valid_count: preview.filter((p) => p.valid).length,
    invalid_count: preview.filter((p) => !p.valid).length,
    rows: preview,
  });
});

apiRouter.post('/invoices/import-commit', requireRole(['owner', 'admin', 'accountant']), (req, res) => {
  const bizId = req.auth!.businessId;
  const { rows } = req.body || {};
  if (!Array.isArray(rows) || rows.length === 0) {
    res.status(400).json({ error: 'Valid rows required' });
    return;
  }

  const limit = checkPlanLimit(bizId, 'invoices', rows.length);
  if (!limit.ok) {
    res.status(402).json({ error: limit.error });
    return;
  }

  const now = new Date().toISOString();
  const customers = db.prepare(`SELECT id, name FROM customers WHERE business_id = ?`).all(bizId) as any[];
  const custMap = new Map(customers.map((c) => [c.name.toLowerCase().trim(), c.id]));

  let imported = 0;
  let createdCustomers = 0;

  for (const r of rows) {
    const invNum = String(r.invoice_number || '').trim();
    const custName = String(r.customer_name || '').trim();
    if (!invNum || !custName || !r.issue_date || !r.due_date || Number(r.amount_omr) <= 0) continue;

    const dup = db
      .prepare(`SELECT id FROM invoices WHERE business_id = ? AND invoice_number = ?`)
      .get(bizId, invNum);
    if (dup) continue;

    let custId = custMap.get(custName.toLowerCase());
    if (!custId) {
      const custLimit = checkPlanLimit(bizId, 'customers', 1);
      if (!custLimit.ok) continue;
      custId = makeId('cust');
      db.prepare(
        `INSERT INTO customers (id, business_id, name, phone, whatsapp_number, preferred_lang, whatsapp_consent_status, whatsapp_consent_source, whatsapp_consent_at, created_at)
         VALUES (?, ?, ?, ?, ?, 'en', 'pending', 'CSV Import', ?, ?)`
      ).run(
        custId,
        bizId,
        custName,
        formatOmanPhone(r.customer_phone || '+968 9000 0000'),
        formatOmanPhone(r.customer_phone || '+968 9000 0000'),
        now,
        now
      );
      custMap.set(custName.toLowerCase(), custId);
      createdCustomers++;
    }

    db.prepare(
      `INSERT INTO invoices (
        id, business_id, customer_id, invoice_number, customer_po_ref, issue_date, due_date, currency, original_baisa, created_by_user_id, created_at
      ) VALUES (?, ?, ?, ?, ?, ?, ?, 'OMR', ?, ?, ?)`
    ).run(
      makeId('inv'),
      bizId,
      custId,
      invNum,
      String(r.customer_po_ref || '').trim(),
      r.issue_date,
      r.due_date,
      toBaisa(r.amount_omr),
      req.auth!.userId,
      now
    );
    imported++;
  }

  logAudit({
    businessId: bizId,
    actorUserId: req.auth!.userId,
    actorName: req.auth!.name,
    action: 'invoices_csv_imported',
    entityType: 'invoice',
    entityId: bizId,
    details: { imported, createdCustomers },
  });

  res.json({ ok: true, imported, created_customers: createdCustomers });
});

apiRouter.post('/invoices/:id/pause', requireRole(['owner', 'admin', 'accountant', 'collector']), (req, res) => {
  const bizId = req.auth!.businessId;
  const { paused, reason = '' } = req.body || {};
  db.prepare(
    `UPDATE invoices SET reminders_paused = ?, pause_reason = ? WHERE id = ? AND business_id = ?`
  ).run(paused ? 1 : 0, paused ? String(reason || 'Manually paused by staff') : '', req.params.id, bizId);
  res.json({ ok: true });
});

apiRouter.post('/invoices/:id/credit-note', requireRole(['owner', 'admin', 'accountant']), (req, res) => {
  const bizId = req.auth!.businessId;
  const { amount_omr, reason } = req.body || {};
  if (!amount_omr || Number(amount_omr) <= 0 || !reason) {
    res.status(400).json({ error: 'Positive OMR amount and reason are required' });
    return;
  }

  const inv = db.prepare(`SELECT * FROM invoices WHERE id = ? AND business_id = ?`).get(req.params.id, bizId) as any;
  if (!inv) {
    res.status(404).json({ error: 'Invoice not found' });
    return;
  }

  const state = computeInvoiceState(inv);
  const amountBaisa = toBaisa(amount_omr);
  if (amountBaisa > state.outstanding_baisa) {
    res.status(400).json({ error: 'Credit note exceeds current outstanding balance' });
    return;
  }

  const cnNum = `CN-${Date.now().toString().slice(-6)}`;
  db.prepare(
    `INSERT INTO credit_notes (id, business_id, invoice_id, customer_id, credit_number, amount_baisa, reason, status, approved_by_user_id, created_by_user_id, created_at)
     VALUES (?, ?, ?, ?, ?, ?, ?, 'approved', ?, ?, ?)`
  ).run(
    makeId('cn'),
    bizId,
    inv.id,
    inv.customer_id,
    cnNum,
    amountBaisa,
    String(reason).trim(),
    req.auth!.userId,
    req.auth!.userId,
    new Date().toISOString()
  );

  recomputeInvoiceTotals(inv.id, bizId);
  logAudit({
    businessId: bizId,
    actorUserId: req.auth!.userId,
    actorName: req.auth!.name,
    action: 'credit_note_issued',
    entityType: 'invoice',
    entityId: inv.id,
    details: { credit_number: cnNum, amount_baisa: amountBaisa, reason },
  });

  res.status(201).json({ ok: true, credit_number: cnNum });
});

// Write-off / discount requests require supervisor (owner/admin) approval
apiRouter.get('/approvals', (req, res) => {
  const bizId = req.auth!.businessId;
  const list = db
    .prepare(
      `SELECT w.*, i.invoice_number, c.name AS customer_name, u.name AS requested_by_name, ru.name AS reviewed_by_name
       FROM write_off_requests w
       JOIN invoices i ON i.id = w.invoice_id
       JOIN customers c ON c.id = w.customer_id
       LEFT JOIN users u ON u.id = w.requested_by_user_id
       LEFT JOIN users ru ON ru.id = w.reviewed_by_user_id
       WHERE w.business_id = ?
       ORDER BY w.created_at DESC`
    )
    .all(bizId);
  res.json(list);
});

apiRouter.post('/invoices/:id/write-off-request', requireRole(['owner', 'admin', 'accountant', 'collector']), (req, res) => {
  const bizId = req.auth!.businessId;
  const { amount_omr, request_type = 'write_off', reason } = req.body || {};
  if (!amount_omr || Number(amount_omr) <= 0 || !reason) {
    res.status(400).json({ error: 'Amount and reason are required' });
    return;
  }

  const inv = db.prepare(`SELECT * FROM invoices WHERE id = ? AND business_id = ?`).get(req.params.id, bizId) as any;
  if (!inv) {
    res.status(404).json({ error: 'Invoice not found' });
    return;
  }

  const id = makeId('wo');
  db.prepare(
    `INSERT INTO write_off_requests (id, business_id, invoice_id, customer_id, amount_baisa, request_type, reason, status, requested_by_user_id, created_at)
     VALUES (?, ?, ?, ?, ?, ?, ?, 'pending', ?, ?)`
  ).run(
    id,
    bizId,
    inv.id,
    inv.customer_id,
    toBaisa(amount_omr),
    ['write_off', 'discount', 'payment_plan'].includes(request_type) ? request_type : 'write_off',
    String(reason).trim(),
    req.auth!.userId,
    new Date().toISOString()
  );

  res.status(201).json({ id, status: 'pending' });
});

apiRouter.post('/approvals/:id/review', requireRole(['owner', 'admin']), (req, res) => {
  const bizId = req.auth!.businessId;
  const { decision } = req.body || {};
  if (!['approved', 'rejected'].includes(decision)) {
    res.status(400).json({ error: 'decision must be approved or rejected' });
    return;
  }

  const item = db
    .prepare(`SELECT * FROM write_off_requests WHERE id = ? AND business_id = ?`)
    .get(req.params.id, bizId) as any;
  if (!item || item.status !== 'pending') {
    res.status(404).json({ error: 'Pending request not found' });
    return;
  }

  db.prepare(
    `UPDATE write_off_requests SET status = ?, reviewed_by_user_id = ?, reviewed_at = ? WHERE id = ?`
  ).run(decision, req.auth!.userId, new Date().toISOString(), item.id);

  recomputeInvoiceTotals(item.invoice_id, bizId);
  logAudit({
    businessId: bizId,
    actorUserId: req.auth!.userId,
    actorName: req.auth!.name,
    action: `write_off_${decision}`,
    entityType: 'write_off_request',
    entityId: item.id,
    details: { invoice_id: item.invoice_id, amount_baisa: item.amount_baisa },
  });

  res.json({ ok: true });
});

// ======================== PAYMENTS & RECONCILIATION ========================
apiRouter.get('/payments', (req, res) => {
  const bizId = req.auth!.businessId;
  const payments = db
    .prepare(
      `SELECT p.*, c.name AS customer_name, u.name AS recorded_by_name, vu.name AS verified_by_name
       FROM payments p
       JOIN customers c ON c.id = p.customer_id
       LEFT JOIN users u ON u.id = p.recorded_by_user_id
       LEFT JOIN users vu ON vu.id = p.verified_by_user_id
       WHERE p.business_id = ?
       ORDER BY p.created_at DESC`
    )
    .all(bizId) as any[];

  const allocs = db
    .prepare(
      `SELECT pa.*, i.invoice_number FROM payment_allocations pa
       JOIN invoices i ON i.id = pa.invoice_id
       WHERE pa.business_id = ?`
    )
    .all(bizId) as any[];

  const allocMap = new Map<string, any[]>();
  for (const a of allocs) {
    const arr = allocMap.get(a.payment_id) || [];
    arr.push(a);
    allocMap.set(a.payment_id, arr);
  }

  res.json({
    payments: payments.map((p) => ({ ...p, allocations: allocMap.get(p.id) || [] })),
    payment_adapter: getPaymentAdapterInfo(bizId),
  });
});

apiRouter.post('/payments', requireRole(['owner', 'admin', 'accountant']), (req, res) => {
  const bizId = req.auth!.businessId;
  const {
    customer_id,
    amount_omr,
    method = 'bank_transfer',
    payment_date,
    bank_reference = '',
    notes = '',
    allocations = [],
    external_tx_id = null,
  } = req.body || {};

  if (!customer_id || !amount_omr || Number(amount_omr) <= 0) {
    res.status(400).json({ error: 'Customer and positive OMR amount are required' });
    return;
  }

  // Duplicate external_tx_id / bank_reference check
  if (external_tx_id) {
    const dup = db
      .prepare(`SELECT id FROM payments WHERE business_id = ? AND external_tx_id = ?`)
      .get(bizId, external_tx_id);
    if (dup) {
      res.status(409).json({ error: 'Duplicate payment transaction detected' });
      return;
    }
  }

  const totalBaisa = toBaisa(amount_omr);
  let allocatedSum = 0;
  const validAllocations: Array<{ invoice_id: string; amount_baisa: number }> = [];
  for (const al of allocations) {
    const amt = toBaisa(al.amount_omr);
    if (amt <= 0) continue;
    const inv = db
      .prepare(`SELECT * FROM invoices WHERE id = ? AND business_id = ? AND customer_id = ?`)
      .get(al.invoice_id, bizId, customer_id) as any;
    if (!inv) {
      res.status(400).json({ error: 'Invalid invoice in allocation' });
      return;
    }
    allocatedSum += amt;
    validAllocations.push({ invoice_id: inv.id, amount_baisa: amt });
  }

  if (allocatedSum > totalBaisa) {
    res.status(400).json({ error: 'Allocated amount exceeds total payment received' });
    return;
  }

  const payId = makeId('pay');
  const payRef = `PAY-${Date.now().toString().slice(-6)}`;
  const now = new Date().toISOString();

  db.prepare(
    `INSERT INTO payments (
      id, business_id, customer_id, payment_ref, amount_baisa, unallocated_baisa,
      method, payment_date, status, source, external_tx_id, bank_reference, notes,
      recorded_by_user_id, verified_by_user_id, verified_at, created_at
    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'confirmed', 'manual', ?, ?, ?, ?, ?, ?, ?)`
  ).run(
    payId,
    bizId,
    customer_id,
    payRef,
    totalBaisa,
    totalBaisa - allocatedSum,
    method,
    payment_date || getMuscatToday(),
    external_tx_id,
    String(bank_reference).trim(),
    String(notes).trim(),
    req.auth!.userId,
    req.auth!.userId,
    now,
    now
  );

  for (const al of validAllocations) {
    db.prepare(
      `INSERT INTO payment_allocations (id, business_id, payment_id, invoice_id, amount_baisa, created_at)
       VALUES (?, ?, ?, ?, ?, ?)`
    ).run(makeId('pa'), bizId, payId, al.invoice_id, al.amount_baisa, now);
    recomputeInvoiceTotals(al.invoice_id, bizId);

    // Mark active promises on fully paid invoice as kept
    const invUpdated = db.prepare(`SELECT * FROM invoices WHERE id = ?`).get(al.invoice_id) as any;
    if (computeInvoiceState(invUpdated).outstanding_baisa === 0) {
      db.prepare(
        `UPDATE promises SET status = 'kept', resolved_at = ? WHERE business_id = ? AND invoice_id = ? AND status = 'active'`
      ).run(now, bizId, al.invoice_id);
    }
  }

  logAudit({
    businessId: bizId,
    actorUserId: req.auth!.userId,
    actorName: req.auth!.name,
    action: 'payment_recorded',
    entityType: 'payment',
    entityId: payId,
    details: { payment_ref: payRef, amount_baisa: totalBaisa },
  });

  res.status(201).json({ id: payId, payment_ref: payRef });
});

apiRouter.post('/payments/:id/verify', requireRole(['owner', 'admin', 'accountant']), (req, res) => {
  const bizId = req.auth!.businessId;
  const { decision } = req.body || {};
  if (!['confirmed', 'rejected'].includes(decision)) {
    res.status(400).json({ error: 'decision must be confirmed or rejected' });
    return;
  }

  const pay = db
    .prepare(`SELECT * FROM payments WHERE id = ? AND business_id = ?`)
    .get(req.params.id, bizId) as any;
  if (!pay) {
    res.status(404).json({ error: 'Payment not found' });
    return;
  }

  const now = new Date().toISOString();
  db.prepare(
    `UPDATE payments SET status = ?, verified_by_user_id = ?, verified_at = ? WHERE id = ? AND business_id = ?`
  ).run(decision, req.auth!.userId, now, pay.id, bizId);

  const allocs = db
    .prepare(`SELECT invoice_id FROM payment_allocations WHERE payment_id = ? AND business_id = ?`)
    .all(pay.id, bizId) as Array<{ invoice_id: string }>;

  if (decision === 'confirmed' && allocs.length > 0) {
    db.prepare(`UPDATE payments SET unallocated_baisa = 0 WHERE id = ?`).run(pay.id);
  }
  for (const a of allocs) {
    recomputeInvoiceTotals(a.invoice_id, bizId);
  }

  logAudit({
    businessId: bizId,
    actorUserId: req.auth!.userId,
    actorName: req.auth!.name,
    action: `payment_${decision}`,
    entityType: 'payment',
    entityId: pay.id,
  });

  res.json({ ok: true });
});

apiRouter.post('/payments/:id/reverse', requireRole(['owner', 'admin', 'accountant']), (req, res) => {
  const bizId = req.auth!.businessId;
  const { action = 'reversed', reason = '' } = req.body || {};
  if (!['reversed', 'refunded'].includes(action)) {
    res.status(400).json({ error: 'action must be reversed or refunded' });
    return;
  }
  const pay = db.prepare(`SELECT * FROM payments WHERE id = ? AND business_id = ?`).get(req.params.id, bizId) as any;
  if (!pay) {
    res.status(404).json({ error: 'Payment not found' });
    return;
  }

  db.prepare(`UPDATE payments SET status = ?, notes = ? WHERE id = ? AND business_id = ?`).run(
    action,
    `${pay.notes ? pay.notes + ' | ' : ''}[${action.toUpperCase()}: ${reason}]`,
    pay.id,
    bizId
  );

  const allocs = db
    .prepare(`SELECT invoice_id FROM payment_allocations WHERE payment_id = ? AND business_id = ?`)
    .all(pay.id, bizId) as Array<{ invoice_id: string }>;
  for (const a of allocs) {
    recomputeInvoiceTotals(a.invoice_id, bizId);
  }

  logAudit({
    businessId: bizId,
    actorUserId: req.auth!.userId,
    actorName: req.auth!.name,
    action: `payment_${action}`,
    entityType: 'payment',
    entityId: pay.id,
    details: { reason },
  });

  res.json({ ok: true });
});

apiRouter.post('/payments/bank-match', requireRole(['owner', 'admin', 'accountant']), (req, res) => {
  const bizId = req.auth!.businessId;
  const { lines } = req.body || {};
  if (!Array.isArray(lines)) {
    res.status(400).json({ error: 'lines array required' });
    return;
  }

  const today = getMuscatToday();
  const openInvoices = (
    db
      .prepare(
        `SELECT i.*, c.name AS customer_name FROM invoices i JOIN customers c ON c.id = i.customer_id WHERE i.business_id = ?`
      )
      .all(bizId) as any[]
  )
    .map((inv) => ({ ...inv, ...computeInvoiceState(inv, today) }))
    .filter((i) => i.outstanding_baisa > 0);

  const existingRefs = new Set(
    (db.prepare(`SELECT bank_reference FROM payments WHERE business_id = ? AND bank_reference != ''`).all(bizId) as any[]).map(
      (r) => r.bank_reference.toLowerCase()
    )
  );

  const matches = lines.map((line: any, idx: number) => {
    const amtBaisa = toBaisa(line.amount_omr || 0);
    const ref = String(line.reference || '').trim();
    const desc = String(line.description || '').toLowerCase();
    const isDuplicate = ref ? existingRefs.has(ref.toLowerCase()) : false;

    const candidate = openInvoices.find(
      (inv) =>
        desc.includes(inv.invoice_number.toLowerCase()) ||
        (amtBaisa > 0 && inv.outstanding_baisa === amtBaisa) ||
        desc.includes(inv.customer_name.toLowerCase().split(' ')[0])
    );

    return {
      line_index: idx + 1,
      date: line.date || today,
      reference: ref,
      description: line.description || '',
      amount_baisa: amtBaisa,
      is_duplicate: isDuplicate,
      suggested_invoice: candidate
        ? {
            id: candidate.id,
            invoice_number: candidate.invoice_number,
            customer_id: candidate.customer_id,
            customer_name: candidate.customer_name,
            outstanding_baisa: candidate.outstanding_baisa,
          }
        : null,
    };
  });

  res.json({ matches });
});

// ======================== FOLLOW-UPS & PROMISES ========================
apiRouter.get('/follow-ups', (req, res) => {
  const bizId = req.auth!.businessId;
  const today = getMuscatToday();
  const followUps = db
    .prepare(
      `SELECT f.*, c.name AS customer_name, c.name_ar AS customer_name_ar, i.invoice_number,
              u.name AS user_name, au.name AS assigned_name
       FROM follow_ups f
       JOIN customers c ON c.id = f.customer_id
       LEFT JOIN invoices i ON i.id = f.invoice_id
       LEFT JOIN users u ON u.id = f.user_id
       LEFT JOIN users au ON au.id = f.assigned_to_user_id
       WHERE f.business_id = ?
       ORDER BY f.created_at DESC`
    )
    .all(bizId);

  const promises = db
    .prepare(
      `SELECT p.*, c.name AS customer_name, i.invoice_number
       FROM promises p
       JOIN customers c ON c.id = p.customer_id
       LEFT JOIN invoices i ON i.id = p.invoice_id
       WHERE p.business_id = ?
       ORDER BY p.promised_date ASC`
    )
    .all(bizId);

  res.json({ today, follow_ups: followUps, promises });
});

apiRouter.post('/follow-ups', requireRole(['owner', 'admin', 'accountant', 'collector']), (req, res) => {
  const bizId = req.auth!.businessId;
  const {
    customer_id,
    invoice_id = null,
    channel = 'call',
    outcome,
    summary,
    next_action = '',
    next_follow_up_date = null,
    assigned_to_user_id = null,
    promised_amount_omr = null,
    promised_date = null,
  } = req.body || {};

  if (!customer_id || !outcome || !summary) {
    res.status(400).json({ error: 'Customer, outcome, and summary are required' });
    return;
  }

  const now = new Date().toISOString();
  const fuId = makeId('fu');
  db.prepare(
    `INSERT INTO follow_ups (
      id, business_id, customer_id, invoice_id, user_id, channel, outcome, summary,
      next_action, next_follow_up_date, assigned_to_user_id, created_at
    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)`
  ).run(
    fuId,
    bizId,
    customer_id,
    invoice_id || null,
    req.auth!.userId,
    channel,
    outcome,
    String(summary).trim(),
    String(next_action).trim(),
    next_follow_up_date || null,
    assigned_to_user_id || req.auth!.userId,
    now
  );

  if (outcome === 'promised_payment' && promised_amount_omr && promised_date) {
    db.prepare(
      `INSERT INTO promises (
        id, business_id, customer_id, invoice_id, promised_amount_baisa, promised_date, status, source, note, created_by_user_id, created_at
      ) VALUES (?, ?, ?, ?, ?, ?, 'active', 'staff', ?, ?, ?)`
    ).run(
      makeId('prm'),
      bizId,
      customer_id,
      invoice_id || null,
      toBaisa(promised_amount_omr),
      promised_date,
      String(summary).trim(),
      req.auth!.userId,
      now
    );
  }

  res.status(201).json({ id: fuId });
});

apiRouter.patch('/follow-ups/:id', requireRole(['owner', 'admin', 'accountant', 'collector']), (req, res) => {
  const bizId = req.auth!.businessId;
  const { complete, assigned_to_user_id } = req.body || {};
  if (complete !== undefined) {
    db.prepare(`UPDATE follow_ups SET completed_at = ? WHERE id = ? AND business_id = ?`).run(
      complete ? new Date().toISOString() : null,
      req.params.id,
      bizId
    );
  }
  if (assigned_to_user_id !== undefined) {
    db.prepare(`UPDATE follow_ups SET assigned_to_user_id = ? WHERE id = ? AND business_id = ?`).run(
      assigned_to_user_id,
      req.params.id,
      bizId
    );
  }
  res.json({ ok: true });
});

apiRouter.patch('/promises/:id', requireRole(['owner', 'admin', 'accountant', 'collector']), (req, res) => {
  const bizId = req.auth!.businessId;
  const { status } = req.body || {};
  if (!['kept', 'broken', 'canceled'].includes(status)) {
    res.status(400).json({ error: 'Invalid promise status' });
    return;
  }

  const prm = db.prepare(`SELECT * FROM promises WHERE id = ? AND business_id = ?`).get(req.params.id, bizId) as any;
  if (!prm) {
    res.status(404).json({ error: 'Promise not found' });
    return;
  }

  db.prepare(`UPDATE promises SET status = ?, resolved_at = ? WHERE id = ? AND business_id = ?`).run(
    status,
    new Date().toISOString(),
    prm.id,
    bizId
  );

  if (status === 'broken' && prm.invoice_id) {
    const policy = db.prepare(`SELECT auto_resume_on_broken_promise FROM reminder_policies WHERE business_id = ?`).get(bizId) as any;
    if (policy?.auto_resume_on_broken_promise) {
      db.prepare(
        `UPDATE invoices SET reminders_paused = 0, pause_reason = '' WHERE id = ? AND business_id = ? AND has_open_dispute = 0`
      ).run(prm.invoice_id, bizId);
    }
  }

  res.json({ ok: true });
});

// ======================== DISPUTES ========================
apiRouter.get('/disputes', (req, res) => {
  const bizId = req.auth!.businessId;
  const disputes = db
    .prepare(
      `SELECT d.*, i.invoice_number, i.original_baisa, c.name AS customer_name, u.name AS owner_name
       FROM disputes d
       JOIN invoices i ON i.id = d.invoice_id
       JOIN customers c ON c.id = d.customer_id
       LEFT JOIN users u ON u.id = d.owner_user_id
       WHERE d.business_id = ?
       ORDER BY d.created_at DESC`
    )
    .all(bizId);
  res.json(disputes);
});

apiRouter.post('/disputes', requireRole(['owner', 'admin', 'accountant', 'collector']), (req, res) => {
  const bizId = req.auth!.businessId;
  const { invoice_id, reason, description = '', owner_user_id = null } = req.body || {};
  if (!invoice_id || !reason) {
    res.status(400).json({ error: 'Invoice and dispute reason are required' });
    return;
  }

  const inv = db.prepare(`SELECT * FROM invoices WHERE id = ? AND business_id = ?`).get(invoice_id, bizId) as any;
  if (!inv) {
    res.status(404).json({ error: 'Invoice not found' });
    return;
  }

  const id = makeId('dsp');
  const now = new Date().toISOString();
  db.prepare(
    `INSERT INTO disputes (id, business_id, customer_id, invoice_id, reason, description, owner_user_id, status, created_by_user_id, created_at)
     VALUES (?, ?, ?, ?, ?, ?, ?, 'open', ?, ?)`
  ).run(
    id,
    bizId,
    inv.customer_id,
    inv.id,
    String(reason).trim(),
    String(description).trim(),
    owner_user_id || req.auth!.userId,
    req.auth!.userId,
    now
  );

  // Auto-pause automated reminders while dispute is reviewed
  db.prepare(`UPDATE invoices SET reminders_paused = 1, pause_reason = ? WHERE id = ? AND business_id = ?`).run(
    `Paused automatically: Open dispute (${String(reason).trim()})`,
    inv.id,
    bizId
  );
  recomputeInvoiceTotals(inv.id, bizId);

  res.status(201).json({ id });
});

apiRouter.patch('/disputes/:id', requireRole(['owner', 'admin', 'accountant']), (req, res) => {
  const bizId = req.auth!.businessId;
  const { status, resolution_notes = '', resume_reminders = true } = req.body || {};
  if (!['open', 'under_review', 'resolved_upheld', 'resolved_rejected'].includes(status)) {
    res.status(400).json({ error: 'Invalid dispute status' });
    return;
  }

  const dsp = db.prepare(`SELECT * FROM disputes WHERE id = ? AND business_id = ?`).get(req.params.id, bizId) as any;
  if (!dsp) {
    res.status(404).json({ error: 'Dispute not found' });
    return;
  }

  const resolvedAt = status.startsWith('resolved') ? new Date().toISOString() : null;
  db.prepare(
    `UPDATE disputes SET status = ?, resolution_notes = ?, resolved_at = ? WHERE id = ? AND business_id = ?`
  ).run(status, String(resolution_notes).trim(), resolvedAt, dsp.id, bizId);

  if (status.startsWith('resolved') && resume_reminders) {
    db.prepare(`UPDATE invoices SET reminders_paused = 0, pause_reason = '' WHERE id = ? AND business_id = ?`).run(
      dsp.invoice_id,
      bizId
    );
  }
  recomputeInvoiceTotals(dsp.invoice_id, bizId);

  res.json({ ok: true });
});

// ======================== WHATSAPP ========================
apiRouter.get('/whatsapp/overview', (req, res) => {
  const bizId = req.auth!.businessId;
  const config = db.prepare(`SELECT * FROM whatsapp_config WHERE business_id = ?`).get(bizId) as any;
  const policy = db.prepare(`SELECT * FROM reminder_policies WHERE business_id = ?`).get(bizId) as any;
  const templates = db
    .prepare(`SELECT * FROM whatsapp_templates WHERE business_id = ? ORDER BY code, language`)
    .all(bizId);
  const messages = db
    .prepare(
      `SELECT m.*, c.name AS customer_name, i.invoice_number
       FROM whatsapp_messages m
       JOIN customers c ON c.id = m.customer_id
       LEFT JOIN invoices i ON i.id = m.invoice_id
       WHERE m.business_id = ?
       ORDER BY m.sent_at DESC LIMIT 100`
    )
    .all(bizId)
    .map((m: any) => ({
      ...m,
      reply_classification: m.reply_classification_json
        ? JSON.parse(m.reply_classification_json)
        : null,
    }));

  res.json({
    config: {
      ...config,
      has_server_token: Boolean(process.env.WHATSAPP_ACCESS_TOKEN),
    },
    policy: {
      ...policy,
      schedule_offsets: JSON.parse(policy?.schedule_offsets_json || '[-3,0,3,7,14,30]'),
    },
    templates,
    messages,
  });
});

apiRouter.put('/whatsapp/config', requireRole(['owner', 'admin']), (req, res) => {
  const bizId = req.auth!.businessId;
  const { provider_mode, phone_number_id, waba_id, display_number, daily_customer_cap } = req.body || {};
  db.prepare(
    `UPDATE whatsapp_config
     SET provider_mode = ?, phone_number_id = ?, waba_id = ?, display_number = ?, daily_customer_cap = ?, updated_at = ?
     WHERE business_id = ?`
  ).run(
    ['simulation', 'meta_cloud', 'bsp_api'].includes(provider_mode) ? provider_mode : 'simulation',
    String(phone_number_id || '').trim(),
    String(waba_id || '').trim(),
    String(display_number || '+968 2400 0000').trim(),
    Math.max(1, Number(daily_customer_cap) || 1),
    new Date().toISOString(),
    bizId
  );
  res.json({ ok: true });
});

apiRouter.put('/whatsapp/policy', requireRole(['owner', 'admin']), (req, res) => {
  const bizId = req.auth!.businessId;
  const { enabled, schedule_offsets, auto_resume_on_broken_promise, max_reminders_per_week } = req.body || {};
  db.prepare(
    `UPDATE reminder_policies
     SET enabled = ?, schedule_offsets_json = ?, auto_resume_on_broken_promise = ?, max_reminders_per_week = ?, updated_at = ?
     WHERE business_id = ?`
  ).run(
    enabled ? 1 : 0,
    JSON.stringify(Array.isArray(schedule_offsets) ? schedule_offsets : [-3, 0, 3, 7, 14, 30]),
    auto_resume_on_broken_promise ? 1 : 0,
    Math.max(1, Number(max_reminders_per_week) || 2),
    new Date().toISOString(),
    bizId
  );
  res.json({ ok: true });
});

apiRouter.post('/whatsapp/preview', (req, res) => {
  const bizId = req.auth!.businessId;
  const { invoice_ids = [], template_code, language, override_quiet_hours = true } = req.body || {};
  const results = (invoice_ids as string[]).map((invoiceId) => {
    const inv = db
      .prepare(`SELECT i.id, i.invoice_number, c.name AS customer_name FROM invoices i JOIN customers c ON c.id = i.customer_id WHERE i.id = ? AND i.business_id = ?`)
      .get(invoiceId, bizId) as any;
    const check = evaluateWhatsAppEligibility({
      businessId: bizId,
      invoiceId,
      templateCode: template_code,
      customLanguage: language,
      ignoreQuietHoursForManual: override_quiet_hours,
    });
    return {
      invoice_id: invoiceId,
      invoice_number: inv?.invoice_number || invoiceId,
      customer_name: inv?.customer_name || '',
      ...check,
    };
  });
  res.json({ results });
});

apiRouter.post('/whatsapp/send', requireRole(['owner', 'admin', 'accountant', 'collector']), async (req, res) => {
  const bizId = req.auth!.businessId;
  const { invoice_ids = [], template_code, language, override_quiet_hours = true } = req.body || {};
  const results = [];
  for (const invoiceId of invoice_ids as string[]) {
    const r = await dispatchWhatsAppReminder({
      businessId: bizId,
      invoiceId,
      templateCode: template_code,
      customLanguage: language,
      triggeredBy: (invoice_ids as string[]).length > 1 ? 'bulk' : 'manual',
      idempotencyKey: `man_${invoiceId}_${getMuscatToday()}_${template_code || 'auto'}`,
      actorUserId: req.auth!.userId,
      actorName: req.auth!.name,
      overrideQuietHours: override_quiet_hours,
    });
    results.push({ invoice_id: invoiceId, ...r });
  }
  res.json({ results });
});

apiRouter.post('/whatsapp/simulate-reply', requireRole(['owner', 'admin', 'accountant', 'collector']), async (req, res) => {
  const bizId = req.auth!.businessId;
  const { customer_id, invoice_id = null, message_text, run_ai = true } = req.body || {};
  if (!customer_id || !message_text) {
    res.status(400).json({ error: 'customer_id and message_text are required' });
    return;
  }

  const cust = db.prepare(`SELECT * FROM customers WHERE id = ? AND business_id = ?`).get(customer_id, bizId) as any;
  if (!cust) {
    res.status(404).json({ error: 'Customer not found' });
    return;
  }

  let classification = null;
  if (run_ai) {
    try {
      classification = await aiClassifyReply({ businessId: bizId, replyText: String(message_text), customerId: customer_id });
    } catch {
      classification = null;
    }
  }

  const now = new Date().toISOString();
  const msgId = makeId('wa');
  db.prepare(
    `INSERT INTO whatsapp_messages (
      id, business_id, customer_id, invoice_id, direction, language, body_text,
      status, provider_mode, idempotency_key, reply_classification_json, triggered_by, sent_at, created_at
    ) VALUES (?, ?, ?, ?, 'inbound', ?, ?, 'received', 'simulation', ?, ?, 'webhook_sim', ?, ?)`
  ).run(
    msgId,
    bizId,
    customer_id,
    invoice_id || null,
    cust.preferred_lang || 'en',
    String(message_text).trim(),
    `in_${msgId}`,
    classification ? JSON.stringify(classification) : '',
    now,
    now
  );

  db.prepare(
    `INSERT INTO follow_ups (id, business_id, customer_id, invoice_id, channel, outcome, summary, created_at)
     VALUES (?, ?, ?, ?, 'whatsapp', 'reminder_sent', ?, ?)`
  ).run(
    makeId('fu'),
    bizId,
    customer_id,
    invoice_id || null,
    `[Inbound WhatsApp Simulation] "${String(message_text).trim()}"`,
    now
  );

  res.status(201).json({ id: msgId, classification });
});

apiRouter.post('/whatsapp/run-scheduler', requireRole(['owner', 'admin']), async (req, res) => {
  const summary = await runBackgroundCollectionJobs(req.auth!.businessId);
  res.json(summary);
});

// ======================== AI ASSISTANT ========================
apiRouter.post('/ai/draft-reminder', requireRole(['owner', 'admin', 'accountant', 'collector']), async (req, res) => {
  try {
    const { invoice_id, language = 'en', tone = 'standard' } = req.body || {};
    const result = await aiDraftReminder({
      businessId: req.auth!.businessId,
      invoiceId: invoice_id,
      language: language === 'ar' ? 'ar' : 'en',
      tone: ['friendly', 'standard', 'firm'].includes(tone) ? tone : 'standard',
    });
    res.json(result);
  } catch (err: any) {
    res.status(400).json({ error: err?.message || 'Failed to draft reminder' });
  }
});

apiRouter.post('/ai/customer-brief', async (req, res) => {
  try {
    const { customer_id, language = 'en' } = req.body || {};
    const result = await aiSummarizeCustomer({
      businessId: req.auth!.businessId,
      customerId: customer_id,
      language: language === 'ar' ? 'ar' : 'en',
    });
    res.json(result);
  } catch (err: any) {
    res.status(400).json({ error: err?.message || 'Failed to generate customer brief' });
  }
});

apiRouter.post('/ai/classify-reply', requireRole(['owner', 'admin', 'accountant', 'collector']), async (req, res) => {
  try {
    const { reply_text, customer_id } = req.body || {};
    if (!reply_text) {
      res.status(400).json({ error: 'reply_text is required' });
      return;
    }
    const result = await aiClassifyReply({
      businessId: req.auth!.businessId,
      replyText: String(reply_text),
      customerId: customer_id,
    });
    res.json(result);
  } catch (err: any) {
    res.status(400).json({ error: err?.message || 'Failed to classify reply' });
  }
});

apiRouter.post('/ai/ask', async (req, res) => {
  try {
    const { question, language = 'en' } = req.body || {};
    if (!question) {
      res.status(400).json({ error: 'question is required' });
      return;
    }
    const result = await aiAskAssistant({
      businessId: req.auth!.businessId,
      question: String(question),
      language: language === 'ar' ? 'ar' : 'en',
    });
    res.json(result);
  } catch (err: any) {
    res.status(400).json({ error: err?.message || 'AI request failed' });
  }
});

// ======================== REPORTS ========================
apiRouter.get('/reports', (req, res) => {
  const bizId = req.auth!.businessId;
  const today = getMuscatToday();
  const fromDate = String(req.query.fromDate || '').trim();
  const toDate = String(req.query.toDate || '').trim();

  const customers = db.prepare(`SELECT * FROM customers WHERE business_id = ?`).all(bizId) as any[];
  const custMap = new Map(customers.map((c) => [c.id, c]));

  let invoices = (db.prepare(`SELECT * FROM invoices WHERE business_id = ?`).all(bizId) as any[]).map(
    (inv) => ({ ...inv, ...computeInvoiceState(inv, today), customer_name: custMap.get(inv.customer_id)?.name || '' })
  );
  if (fromDate) invoices = invoices.filter((i) => i.issue_date >= fromDate);
  if (toDate) invoices = invoices.filter((i) => i.issue_date <= toDate);

  const ageingByCustomer = customers.map((c) => {
    const list = invoices.filter((i) => i.customer_id === c.id && i.outstanding_baisa > 0);
    const sum = (b: string) => list.filter((i) => i.ageing_bucket === b).reduce((s, i) => s + i.outstanding_baisa, 0);
    const total = list.reduce((s, i) => s + i.outstanding_baisa, 0);
    return {
      customer_id: c.id,
      customer_name: c.name,
      current: sum('current'),
      b_1_30: sum('1_30'),
      b_31_60: sum('31_60'),
      b_61_90: sum('61_90'),
      b_90_plus: sum('90_plus'),
      total,
    };
  });

  const promises = db.prepare(`SELECT status, promised_amount_baisa FROM promises WHERE business_id = ?`).all(bizId) as any[];
  const promiseStats = {
    active: promises.filter((p) => p.status === 'active').length,
    kept: promises.filter((p) => p.status === 'kept').length,
    broken: promises.filter((p) => p.status === 'broken').length,
    active_amount_baisa: promises.filter((p) => p.status === 'active').reduce((s, p) => s + p.promised_amount_baisa, 0),
  };

  const disputes = db.prepare(`SELECT status, created_at, resolved_at FROM disputes WHERE business_id = ?`).all(bizId) as any[];
  const disputeStats = {
    total: disputes.length,
    open: disputes.filter((d) => ['open', 'under_review'].includes(d.status)).length,
    resolved: disputes.filter((d) => d.status.startsWith('resolved')).length,
  };

  const waMsgs = db.prepare(`SELECT direction, status, provider_mode FROM whatsapp_messages WHERE business_id = ?`).all(bizId) as any[];
  const waStats = {
    outbound_total: waMsgs.filter((m) => m.direction === 'outbound').length,
    simulated_count: waMsgs.filter((m) => m.status === 'simulated_sent').length,
    delivered_or_sent: waMsgs.filter((m) => ['sent', 'delivered', 'read'].includes(m.status)).length,
    failed: waMsgs.filter((m) => m.status === 'failed').length,
    inbound_replies: waMsgs.filter((m) => m.direction === 'inbound').length,
    estimated_messaging_cost_baisa: waMsgs.filter((m) => m.direction === 'outbound').length * 18, // ~0.018 OMR estimate per utility msg
  };

  // Forecast scenarios clearly separated from confirmed collections
  const next14 = addDaysIso(today, 14);
  const dueSoonBaisa = invoices
    .filter((i) => i.outstanding_baisa > 0 && i.due_date >= today && i.due_date <= next14 && i.derived_status !== 'disputed')
    .reduce((s, i) => s + i.outstanding_baisa, 0);

  const sub = refreshUsageMonthIfNeeded(bizId);
  const plan = SUBSCRIPTION_PLANS[sub.plan_id] || SUBSCRIPTION_PLANS.starter;

  res.json({
    ageing_by_customer: ageingByCustomer,
    promise_stats: promiseStats,
    dispute_stats: disputeStats,
    whatsapp_stats: waStats,
    subscription_usage: {
      plan_name: plan.name,
      subscription_charge_baisa: plan.monthly_baisa,
      estimated_messaging_charge_baisa: waStats.estimated_messaging_cost_baisa,
      ai_calls_used: sub.ai_calls_used_month,
      ai_calls_limit: plan.max_ai_calls_month,
      whatsapp_used: sub.whatsapp_sent_month,
      whatsapp_limit: plan.max_whatsapp_month,
    },
    forecast_scenarios: {
      is_estimate: true,
      confirmed_promises_14d_baisa: promiseStats.active_amount_baisa,
      upcoming_due_invoices_14d_baisa: dueSoonBaisa,
      conservative_scenario_baisa: Math.round(promiseStats.active_amount_baisa * 0.7 + dueSoonBaisa * 0.5),
      optimistic_scenario_baisa: promiseStats.active_amount_baisa + dueSoonBaisa,
      disclaimer:
        'Forecast scenarios are estimates based on active promises and upcoming due dates, separate from confirmed bank receipts.',
    },
  });
});

// ======================== SETTINGS, TEAM, BILLING, ATTACHMENTS ========================
apiRouter.get('/settings', (req, res) => {
  const bizId = req.auth!.businessId;
  const business = db.prepare(`SELECT * FROM businesses WHERE id = ?`).get(bizId) as any;
  const branches = db.prepare(`SELECT * FROM branches WHERE business_id = ?`).all(bizId);
  const members = db
    .prepare(
      `SELECT m.id, m.role, m.branch_id, m.status, u.id AS user_id, u.email, u.name, u.name_ar, u.phone, b.name AS branch_name
       FROM memberships m
       JOIN users u ON u.id = m.user_id
       LEFT JOIN branches b ON b.id = m.branch_id
       WHERE m.business_id = ?`
    )
    .all(bizId);
  const invitations = db
    .prepare(`SELECT id, email, name, role, token, expires_at, accepted_at, created_at FROM invitations WHERE business_id = ? ORDER BY created_at DESC`)
    .all(bizId);
  const sub = refreshUsageMonthIfNeeded(bizId);
  const fullSub = db.prepare(`SELECT * FROM subscriptions WHERE business_id = ?`).get(bizId) as any;
  const billingInvoices = db
    .prepare(`SELECT * FROM billing_invoices WHERE business_id = ? ORDER BY issued_at DESC`)
    .all(bizId);
  const auditLogs = db
    .prepare(`SELECT * FROM audit_logs WHERE business_id = ? ORDER BY created_at DESC LIMIT 60`)
    .all(bizId);

  const custCount = (db.prepare(`SELECT COUNT(*) AS cnt FROM customers WHERE business_id = ? AND is_active = 1`).get(bizId) as any).cnt;
  const invMonthCount = (
    db
      .prepare(`SELECT COUNT(*) AS cnt FROM invoices WHERE business_id = ? AND substr(created_at, 1, 7) = ?`)
      .get(bizId, sub.usage_month_key) as any
  ).cnt;

  res.json({
    business: {
      ...business,
      weekend_days: JSON.parse(business.weekend_days_json || '[5,6]'),
      holidays: JSON.parse(business.holidays_json || '[]'),
    },
    branches,
    members,
    invitations,
    subscription: {
      ...fullSub,
      ...sub,
      plan: SUBSCRIPTION_PLANS[fullSub.plan_id] || SUBSCRIPTION_PLANS.starter,
      plans: Object.values(SUBSCRIPTION_PLANS),
      usage: {
        users: members.length,
        customers: custCount,
        invoices_month: invMonthCount,
        ai_calls_month: sub.ai_calls_used_month,
        whatsapp_month: sub.whatsapp_sent_month,
      },
      payment_adapter: getPaymentAdapterInfo(bizId),
    },
    billing_invoices: billingInvoices,
    audit_logs: auditLogs,
  });
});

apiRouter.put('/settings/business', requireRole(['owner', 'admin']), (req, res) => {
  const bizId = req.auth!.businessId;
  const b = req.body || {};
  db.prepare(
    `UPDATE businesses
     SET app_name = ?, app_name_ar = ?, legal_name = ?, legal_name_ar = ?,
         logo_text = ?, logo_color = ?, address = ?, cr_number = ?, vat_number = ?,
         bank_name = ?, bank_account_name = ?, bank_iban = ?, bank_swift = ?, payment_link_base = ?,
         business_hours_start = ?, business_hours_end = ?, weekend_days_json = ?,
         quiet_hours_start = ?, quiet_hours_end = ?, holidays_json = ?, retention_days = ?,
         onboarding_step = COALESCE(?, onboarding_step), onboarding_completed = COALESCE(?, onboarding_completed)
     WHERE id = ?`
  ).run(
    String(b.app_name || 'Wasool Oman').trim(),
    String(b.app_name_ar || 'وصول عُمان').trim(),
    String(b.legal_name || '').trim(),
    String(b.legal_name_ar || '').trim(),
    String(b.logo_text || 'WO').slice(0, 3).toUpperCase(),
    String(b.logo_color || '#0D9488'),
    String(b.address || '').trim(),
    String(b.cr_number || '').trim(),
    String(b.vat_number || '').trim(),
    String(b.bank_name || '').trim(),
    String(b.bank_account_name || '').trim(),
    String(b.bank_iban || '').trim(),
    String(b.bank_swift || '').trim(),
    String(b.payment_link_base || '').trim(),
    b.business_hours_start || '08:00',
    b.business_hours_end || '17:00',
    JSON.stringify(Array.isArray(b.weekend_days) ? b.weekend_days : [5, 6]),
    b.quiet_hours_start || '20:00',
    b.quiet_hours_end || '08:00',
    JSON.stringify(Array.isArray(b.holidays) ? b.holidays : []),
    Number(b.retention_days) || 1095,
    b.onboarding_step ?? null,
    b.onboarding_completed !== undefined ? (b.onboarding_completed ? 1 : 0) : null,
    bizId
  );

  logAudit({
    businessId: bizId,
    actorUserId: req.auth!.userId,
    actorName: req.auth!.name,
    action: 'business_settings_updated',
    entityType: 'business',
    entityId: bizId,
  });

  res.json({ ok: true });
});

apiRouter.post('/settings/branches', requireRole(['owner', 'admin']), (req, res) => {
  const bizId = req.auth!.businessId;
  const { name, name_ar = '', city = '' } = req.body || {};
  if (!name) {
    res.status(400).json({ error: 'Branch name is required' });
    return;
  }
  const id = makeId('br');
  db.prepare(`INSERT INTO branches (id, business_id, name, name_ar, city, created_at) VALUES (?, ?, ?, ?, ?, ?)`).run(
    id,
    bizId,
    String(name).trim(),
    String(name_ar).trim(),
    String(city).trim(),
    new Date().toISOString()
  );
  res.status(201).json({ id });
});

apiRouter.post('/settings/invitations', requireRole(['owner', 'admin']), (req, res) => {
  const bizId = req.auth!.businessId;
  const limit = checkPlanLimit(bizId, 'users', 1);
  if (!limit.ok) {
    res.status(402).json({ error: limit.error });
    return;
  }

  const { email, name, role = 'collector', branch_id = null } = req.body || {};
  if (!email || !name || !['admin', 'accountant', 'collector', 'viewer'].includes(role)) {
    res.status(400).json({ error: 'Valid email, name, and role are required' });
    return;
  }

  const token = `inv_${crypto.randomBytes(10).toString('hex')}`;
  const id = makeId('invt');
  db.prepare(
    `INSERT INTO invitations (id, business_id, email, name, role, branch_id, token, expires_at, invited_by_user_id, created_at)
     VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)`
  ).run(
    id,
    bizId,
    String(email).trim().toLowerCase(),
    String(name).trim(),
    role,
    branch_id || null,
    token,
    addDaysIso(getMuscatToday(), 7) + 'T23:59:59Z',
    req.auth!.userId,
    new Date().toISOString()
  );

  logAudit({
    businessId: bizId,
    actorUserId: req.auth!.userId,
    actorName: req.auth!.name,
    action: 'team_invitation_created',
    entityType: 'invitation',
    entityId: id,
    details: { email, role },
  });

  res.status(201).json({ id, token });
});

apiRouter.patch('/settings/members/:id', requireRole(['owner', 'admin']), (req, res) => {
  const bizId = req.auth!.businessId;
  const { role, status, branch_id } = req.body || {};
  const mem = db.prepare(`SELECT * FROM memberships WHERE id = ? AND business_id = ?`).get(req.params.id, bizId) as any;
  if (!mem) {
    res.status(404).json({ error: 'Member not found' });
    return;
  }
  if (mem.role === 'owner' && role && role !== 'owner') {
    res.status(400).json({ error: 'Cannot downgrade primary owner role' });
    return;
  }

  db.prepare(`UPDATE memberships SET role = COALESCE(?, role), status = COALESCE(?, status), branch_id = COALESCE(?, branch_id) WHERE id = ? AND business_id = ?`).run(
    role || null,
    status || null,
    branch_id !== undefined ? branch_id : null,
    mem.id,
    bizId
  );
  res.json({ ok: true });
});

apiRouter.post('/settings/subscription', requireRole(['owner']), (req, res) => {
  const bizId = req.auth!.businessId;
  const { plan_id, billing_cycle = 'monthly', action = 'change_plan' } = req.body || {};
  const today = getMuscatToday();
  const now = new Date().toISOString();

  if (action === 'cancel') {
    db.prepare(`UPDATE subscriptions SET cancel_at_period_end = 1 WHERE business_id = ?`).run(bizId);
    res.json({ ok: true });
    return;
  }
  if (action === 'reactivate') {
    db.prepare(`UPDATE subscriptions SET cancel_at_period_end = 0, status = 'active' WHERE business_id = ?`).run(bizId);
    res.json({ ok: true });
    return;
  }

  const plan = SUBSCRIPTION_PLANS[plan_id];
  if (!plan) {
    res.status(400).json({ error: 'Invalid subscription plan' });
    return;
  }

  const cycle = billing_cycle === 'annual' ? 'annual' : 'monthly';
  const amountBaisa = cycle === 'annual' ? plan.annual_baisa : plan.monthly_baisa;
  const nextEnd = addDaysIso(today, cycle === 'annual' ? 365 : 30);

  db.prepare(
    `UPDATE subscriptions
     SET plan_id = ?, billing_cycle = ?, status = 'active', cancel_at_period_end = 0,
         current_period_start = ?, current_period_end = ?
     WHERE business_id = ?`
  ).run(plan.id, cycle, today, nextEnd, bizId);

  db.prepare(
    `INSERT INTO billing_invoices (id, business_id, invoice_ref, plan_id, billing_cycle, charge_type, amount_baisa, status, description, issued_at, paid_at)
     VALUES (?, ?, ?, ?, ?, 'subscription', ?, 'demo_paid', ?, ?, ?)`
  ).run(
    makeId('bi'),
    bizId,
    `SUB-${Date.now().toString().slice(-6)}`,
    plan.id,
    cycle,
    amountBaisa,
    `${plan.name} Plan — ${cycle} SaaS Subscription (Demo Billing)`,
    today,
    now
  );

  logAudit({
    businessId: bizId,
    actorUserId: req.auth!.userId,
    actorName: req.auth!.name,
    action: 'subscription_updated',
    entityType: 'subscription',
    entityId: bizId,
    details: { plan_id: plan.id, cycle, amount_baisa: amountBaisa },
  });

  res.json({ ok: true });
});

apiRouter.get('/settings/export-tenant', requireRole(['owner', 'admin']), (req, res) => {
  const bizId = req.auth!.businessId;
  const payload = {
    exported_at: new Date().toISOString(),
    business: db.prepare(`SELECT * FROM businesses WHERE id = ?`).get(bizId),
    customers: db.prepare(`SELECT * FROM customers WHERE business_id = ?`).all(bizId),
    invoices: db.prepare(`SELECT * FROM invoices WHERE business_id = ?`).all(bizId),
    payments: db.prepare(`SELECT * FROM payments WHERE business_id = ?`).all(bizId),
    follow_ups: db.prepare(`SELECT * FROM follow_ups WHERE business_id = ?`).all(bizId),
    promises: db.prepare(`SELECT * FROM promises WHERE business_id = ?`).all(bizId),
    disputes: db.prepare(`SELECT * FROM disputes WHERE business_id = ?`).all(bizId),
  };
  res.json(payload);
});

// ======================== ATTACHMENTS ========================
apiRouter.post('/attachments', requireRole(['owner', 'admin', 'accountant', 'collector']), (req, res) => {
  const bizId = req.auth!.businessId;
  const { entity_type, entity_id, file_name, mime_type, data_base64 } = req.body || {};
  if (!entity_type || !entity_id || !file_name || !data_base64) {
    res.status(400).json({ error: 'Attachment metadata and base64 content required' });
    return;
  }

  const allowedMimes = ['application/pdf', 'image/png', 'image/jpeg', 'image/webp', 'text/csv'];
  if (!allowedMimes.includes(String(mime_type))) {
    res.status(400).json({ error: 'Allowed file types: PDF, PNG, JPG, WebP, CSV' });
    return;
  }

  const buf = Buffer.from(String(data_base64), 'base64');
  if (buf.length > 5 * 1024 * 1024) {
    res.status(400).json({ error: 'File exceeds 5 MB limit' });
    return;
  }

  const tenantDir = path.join(UPLOADS_DIR, bizId);
  fs.mkdirSync(tenantDir, { recursive: true });
  const id = makeId('att');
  const safeName = path.basename(String(file_name)).replace(/[^a-zA-Z0-9._-]/g, '_');
  const storagePath = path.join(tenantDir, `${id}_${safeName}`);
  fs.writeFileSync(storagePath, buf);

  db.prepare(
    `INSERT INTO attachments (id, business_id, entity_type, entity_id, file_name, mime_type, size_bytes, storage_path, uploaded_by, created_at)
     VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)`
  ).run(id, bizId, entity_type, entity_id, safeName, mime_type, buf.length, storagePath, req.auth!.name, new Date().toISOString());

  res.status(201).json({ id, file_name: safeName, size_bytes: buf.length });
});

apiRouter.get('/attachments/:id/download', (req, res) => {
  const bizId = req.auth!.businessId;
  const att = db
    .prepare(`SELECT * FROM attachments WHERE id = ? AND business_id = ?`)
    .get(req.params.id, bizId) as any;
  if (!att || !fs.existsSync(att.storage_path)) {
    res.status(404).json({ error: 'Attachment not found' });
    return;
  }
  res.setHeader('Content-Type', att.mime_type);
  res.setHeader('Content-Disposition', `attachment; filename="${att.file_name}"`);
  fs.createReadStream(att.storage_path).pipe(res);
});
