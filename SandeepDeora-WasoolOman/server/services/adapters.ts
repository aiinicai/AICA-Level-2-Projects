import crypto from 'crypto';
import { db, makeId } from '../db.ts';
import {
  addDaysIso,
  computeInvoiceState,
  formatOMR,
  getMuscatDateParts,
  isWithinQuietHours,
  isWorkingDay,
} from './money.ts';
import { checkPlanLimit, incrementUsageCounter } from '../auth.ts';

export interface EligibilityCheckResult {
  eligible: boolean;
  reasons: string[];
  outstanding_baisa: number;
  language: 'en' | 'ar';
  template_code: string;
  preview_body: string;
}

export function ensurePortalLinkForCustomer(
  businessId: string,
  customerId: string,
  actorUserId?: string | null
): string {
  const existing = db
    .prepare(
      `SELECT token FROM portal_tokens
       WHERE business_id = ? AND customer_id = ? AND revoked_at IS NULL AND expires_at > ?
       ORDER BY created_at DESC LIMIT 1`
    )
    .get(businessId, customerId, new Date().toISOString()) as { token: string } | undefined;

  if (existing) {
    return existing.token;
  }

  const token = `om_${crypto.randomBytes(12).toString('hex')}`;
  const expiresAt = addDaysIso(getMuscatDateParts().isoDate, 30) + 'T23:59:59Z';
  db.prepare(
    `INSERT INTO portal_tokens (id, business_id, customer_id, token, expires_at, created_by_user_id, created_at)
     VALUES (?, ?, ?, ?, ?, ?, ?)`
  ).run(makeId('pt'), businessId, customerId, token, expiresAt, actorUserId ?? null, new Date().toISOString());

  return token;
}

export function interpolateTemplate(
  body: string,
  vars: {
    customer_name: string;
    invoice_number: string;
    outstanding_omr: string;
    due_date: string;
    business_name: string;
    payment_link: string;
  }
): string {
  return body
    .replaceAll('{{customer_name}}', vars.customer_name)
    .replaceAll('{{invoice_number}}', vars.invoice_number)
    .replaceAll('{{outstanding_omr}}', vars.outstanding_omr)
    .replaceAll('{{due_date}}', vars.due_date)
    .replaceAll('{{business_name}}', vars.business_name)
    .replaceAll('{{payment_link}}', vars.payment_link);
}

export function evaluateWhatsAppEligibility(params: {
  businessId: string;
  invoiceId: string;
  templateCode?: string;
  customLanguage?: 'en' | 'ar';
  ignoreQuietHoursForManual?: boolean;
}): EligibilityCheckResult {
  const biz = db.prepare(`SELECT * FROM businesses WHERE id = ?`).get(params.businessId) as any;
  const inv = db
    .prepare(`SELECT * FROM invoices WHERE id = ? AND business_id = ?`)
    .get(params.invoiceId, params.businessId) as any;
  if (!biz || !inv) {
    return {
      eligible: false,
      reasons: ['Invoice or business record not found'],
      outstanding_baisa: 0,
      language: 'en',
      template_code: params.templateCode || 'overdue_7d',
      preview_body: '',
    };
  }

  const cust = db
    .prepare(`SELECT * FROM customers WHERE id = ? AND business_id = ?`)
    .get(inv.customer_id, params.businessId) as any;
  const waCfg = db
    .prepare(`SELECT * FROM whatsapp_config WHERE business_id = ?`)
    .get(params.businessId) as any;

  const { isoDate, hhmm } = getMuscatDateParts();
  const state = computeInvoiceState(inv, isoDate);
  const lang: 'en' | 'ar' =
    params.customLanguage || (cust?.preferred_lang === 'ar' ? 'ar' : 'en');
  const templateCode =
    params.templateCode ||
    (state.days_overdue >= 14
      ? 'overdue_firm'
      : state.days_overdue > 0
      ? 'overdue_7d'
      : state.days_overdue === 0 && inv.due_date === isoDate
      ? 'due_today'
      : 'pre_due_3d');

  const reasons: string[] = [];

  if (state.outstanding_baisa <= 0) {
    reasons.push('Invoice has zero outstanding balance');
  }
  if (inv.has_open_dispute) {
    reasons.push('Invoice has an open dispute — reminders paused');
  }
  if (inv.reminders_paused) {
    reasons.push(inv.pause_reason || 'Reminders manually paused on this invoice');
  }
  if (!cust) {
    reasons.push('Customer record missing');
  } else {
    if (cust.whatsapp_consent_status !== 'granted') {
      reasons.push(`WhatsApp consent status is "${cust.whatsapp_consent_status}"`);
    }
    const prefs = JSON.parse(cust.contact_preferences_json || '{}');
    if (prefs.allow_whatsapp === false) {
      reasons.push('Customer contact preferences disallow WhatsApp');
    }
    if (!cust.whatsapp_number && !cust.phone) {
      reasons.push('No WhatsApp/phone number on customer record');
    }
  }

  // Active unbroken promise check
  const activePromise = db
    .prepare(
      `SELECT * FROM promises
       WHERE business_id = ? AND customer_id = ?
         AND (invoice_id = ? OR invoice_id IS NULL)
         AND status = 'active' AND promised_date >= ?
       LIMIT 1`
    )
    .get(params.businessId, inv.customer_id, inv.id, isoDate) as any;

  if (activePromise) {
    reasons.push(
      `Covered by active promise to pay (${formatOMR(activePromise.promised_amount_baisa, 'en')} due ${activePromise.promised_date})`
    );
  }

  // Quiet hours & working days check (for scheduled sends, and warned for manual)
  if (!params.ignoreQuietHoursForManual) {
    if (isWithinQuietHours(hhmm, biz.quiet_hours_start, biz.quiet_hours_end)) {
      reasons.push(
        `Within configured quiet hours (${biz.quiet_hours_start}–${biz.quiet_hours_end} Asia/Muscat)`
      );
    }
    const weekends = JSON.parse(biz.weekend_days_json || '[5,6]');
    const holidays = JSON.parse(biz.holidays_json || '[]');
    if (!isWorkingDay(isoDate, weekends, holidays)) {
      reasons.push('Today is a configured weekend or public holiday');
    }
  }

  // Frequency cap: check messages in last 24h for this customer
  const cap = waCfg?.daily_customer_cap ?? 1;
  const recentCutoff = new Date(Date.now() - 24 * 3600 * 1000).toISOString();
  const recentCnt = db
    .prepare(
      `SELECT COUNT(*) AS cnt FROM whatsapp_messages
       WHERE business_id = ? AND customer_id = ? AND direction = 'outbound'
         AND status != 'failed' AND sent_at >= ?`
    )
    .get(params.businessId, inv.customer_id, recentCutoff) as { cnt: number };

  if (recentCnt.cnt >= cap) {
    reasons.push(`Daily customer message limit reached (${recentCnt.cnt}/${cap} in last 24h)`);
  }

  // Template lookup
  const tpl = db
    .prepare(
      `SELECT * FROM whatsapp_templates
       WHERE business_id = ? AND code = ? AND language = ?`
    )
    .get(params.businessId, templateCode, lang) as any;

  if (!tpl) {
    reasons.push(`Template "${templateCode}" (${lang}) not found`);
  } else if (tpl.approval_status !== 'approved') {
    reasons.push(`Template "${templateCode}" is "${tpl.approval_status}", not approved`);
  }

  const portalToken = cust ? ensurePortalLinkForCustomer(params.businessId, cust.id) : '';
  const appUrl = process.env.APP_URL || '';
  const portalUrl = appUrl ? `${appUrl.replace(/\/$/, '')}/portal/${portalToken}` : `/portal/${portalToken}`;

  const previewBody = tpl
    ? interpolateTemplate(tpl.body_text, {
        customer_name: lang === 'ar' && cust?.name_ar ? cust.name_ar : cust?.name || '',
        invoice_number: inv.invoice_number,
        outstanding_omr: formatOMR(state.outstanding_baisa, lang),
        due_date: inv.due_date,
        business_name: lang === 'ar' && biz.legal_name_ar ? biz.legal_name_ar : biz.legal_name,
        payment_link: portalUrl,
      })
    : '';

  return {
    eligible: reasons.length === 0,
    reasons,
    outstanding_baisa: state.outstanding_baisa,
    language: lang,
    template_code: templateCode,
    preview_body: previewBody,
  };
}

export async function dispatchWhatsAppReminder(params: {
  businessId: string;
  invoiceId: string;
  templateCode?: string;
  customLanguage?: 'en' | 'ar';
  triggeredBy: 'manual' | 'scheduler' | 'bulk';
  idempotencyKey?: string;
  actorUserId?: string | null;
  actorName?: string;
  overrideQuietHours?: boolean;
}): Promise<{ ok: boolean; message?: any; error?: string; reasons?: string[] }> {
  const idemKey =
    params.idempotencyKey ||
    `wa_${params.invoiceId}_${getMuscatDateParts().isoDate}_${params.templateCode || 'auto'}`;

  // Duplicate-send protection via idempotency_key
  const existing = db
    .prepare(`SELECT * FROM whatsapp_messages WHERE business_id = ? AND idempotency_key = ?`)
    .get(params.businessId, idemKey) as any;
  if (existing) {
    return {
      ok: true,
      message: existing,
    };
  }

  const limitCheck = checkPlanLimit(params.businessId, 'whatsapp', 1);
  if (!limitCheck.ok) {
    return { ok: false, error: limitCheck.error };
  }

  const check = evaluateWhatsAppEligibility({
    businessId: params.businessId,
    invoiceId: params.invoiceId,
    templateCode: params.templateCode,
    customLanguage: params.customLanguage,
    ignoreQuietHoursForManual: params.overrideQuietHours,
  });

  if (!check.eligible) {
    return {
      ok: false,
      error: check.reasons.join('; '),
      reasons: check.reasons,
    };
  }

  const inv = db
    .prepare(`SELECT customer_id FROM invoices WHERE id = ? AND business_id = ?`)
    .get(params.invoiceId, params.businessId) as { customer_id: string };
  const waCfg = db
    .prepare(`SELECT * FROM whatsapp_config WHERE business_id = ?`)
    .get(params.businessId) as any;

  const providerMode = waCfg?.provider_mode || 'simulation';
  const hasLiveCreds = Boolean(
    providerMode !== 'simulation' && waCfg?.phone_number_id && process.env.WHATSAPP_ACCESS_TOKEN
  );

  let status = 'simulated_sent';
  let failureReason = '';

  if (hasLiveCreds) {
    // Integration-ready official Meta WhatsApp Cloud API hook
    try {
      const cust = db
        .prepare(`SELECT whatsapp_number, phone FROM customers WHERE id = ?`)
        .get(inv.customer_id) as { whatsapp_number: string; phone: string };
      const recipient = (cust.whatsapp_number || cust.phone).replace(/[^\d]/g, '');
      const resp = await fetch(
        `https://graph.facebook.com/v21.0/${waCfg.phone_number_id}/messages`,
        {
          method: 'POST',
          headers: {
            Authorization: `Bearer ${process.env.WHATSAPP_ACCESS_TOKEN}`,
            'Content-Type': 'application/json',
          },
          body: JSON.stringify({
            messaging_product: 'whatsapp',
            to: recipient,
            type: 'text',
            text: { body: check.preview_body },
          }),
        }
      );
      if (resp.ok) {
        status = 'sent';
      } else {
        const errText = await resp.text();
        status = 'failed';
        failureReason = `WhatsApp Cloud API ${resp.status}: ${errText.slice(0, 180)}`;
      }
    } catch (err: any) {
      status = 'failed';
      failureReason = err?.message || 'WhatsApp network error';
    }
  } else {
    // Explicitly simulated — never labelled "delivered"
    status = 'simulated_sent';
  }

  const now = new Date().toISOString();
  const msgId = makeId('wa');
  db.prepare(
    `INSERT INTO whatsapp_messages (
      id, business_id, customer_id, invoice_id, template_code, direction, language,
      body_text, status, provider_mode, failure_reason, idempotency_key, triggered_by, sent_at, created_at
    ) VALUES (?, ?, ?, ?, ?, 'outbound', ?, ?, ?, ?, ?, ?, ?, ?, ?)`
  ).run(
    msgId,
    params.businessId,
    inv.customer_id,
    params.invoiceId,
    check.template_code,
    check.language,
    check.preview_body,
    status,
    hasLiveCreds ? providerMode : 'simulation',
    failureReason,
    idemKey,
    params.triggeredBy,
    now,
    now
  );

  // Also record on customer follow-up timeline
  db.prepare(
    `INSERT INTO follow_ups (id, business_id, customer_id, invoice_id, user_id, channel, outcome, summary, created_at)
     VALUES (?, ?, ?, ?, ?, 'whatsapp', 'reminder_sent', ?, ?)`
  ).run(
    makeId('fu'),
    params.businessId,
    inv.customer_id,
    params.invoiceId,
    params.actorUserId ?? null,
    `[${hasLiveCreds ? 'WhatsApp' : 'WhatsApp Simulation'}] ${check.template_code} (${check.language.toUpperCase()}) — ${status}`,
    now
  );

  incrementUsageCounter(params.businessId, 'whatsapp', 1);

  const created = db.prepare(`SELECT * FROM whatsapp_messages WHERE id = ?`).get(msgId);
  return { ok: status !== 'failed', message: created, error: failureReason || undefined };
}

export interface PaymentAdapterInfo {
  provider: string;
  mode: 'demo_mode' | 'configured';
  supports_omr: boolean;
  supports_recurring_billing: boolean;
  note: string;
}

export function getPaymentAdapterInfo(businessId: string): PaymentAdapterInfo {
  const hasGatewayEnv = Boolean(process.env.OMAN_PAYMENT_GATEWAY_KEY);
  const sub = db
    .prepare(`SELECT payment_provider_status FROM subscriptions WHERE business_id = ?`)
    .get(businessId) as { payment_provider_status: string } | undefined;

  return {
    provider: hasGatewayEnv ? 'Oman Payment Gateway (Configured)' : 'Thawani / OmanNet / Stripe-OMR Adapter (Demo Mode)',
    mode: hasGatewayEnv && sub?.payment_provider_status === 'live' ? 'configured' : 'demo_mode',
    supports_omr: true,
    supports_recurring_billing: true,
    note: hasGatewayEnv
      ? 'Gateway credentials detected on server.'
      : 'No live payment provider connected. Subscription billing & verified payment links run in clearly labelled Demo Mode.',
  };
}
