import fs from 'fs';
import path from 'path';
import { Router } from 'express';
import { db, logAudit, makeId, recomputeInvoiceTotals, UPLOADS_DIR } from '../db.ts';
import { computeInvoiceState, getMuscatToday, toBaisa } from '../services/money.ts';

export const portalRouter = Router();

function resolvePortalToken(token: string) {
  const pt = db
    .prepare(
      `SELECT * FROM portal_tokens
       WHERE token = ? AND revoked_at IS NULL AND expires_at > ?`
    )
    .get(token, new Date().toISOString()) as any;
  if (!pt) return null;

  db.prepare(`UPDATE portal_tokens SET last_accessed_at = ? WHERE id = ?`).run(
    new Date().toISOString(),
    pt.id
  );
  return pt;
}

portalRouter.get('/:token', (req, res) => {
  const pt = resolvePortalToken(req.params.token);
  if (!pt) {
    res.status(404).json({ error: 'This customer portal link has expired or been revoked.' });
    return;
  }

  const business = db
    .prepare(
      `SELECT id, app_name, app_name_ar, legal_name, legal_name_ar, logo_text, logo_color,
              address, cr_number, vat_number, bank_name, bank_account_name, bank_iban, bank_swift, payment_link_base
       FROM businesses WHERE id = ?`
    )
    .get(pt.business_id) as any;

  const customer = db
    .prepare(
      `SELECT id, name, name_ar, contact_person, phone, email, preferred_lang,
              whatsapp_consent_status, contact_preferences_json
       FROM customers WHERE id = ? AND business_id = ?`
    )
    .get(pt.customer_id, pt.business_id) as any;

  const today = getMuscatToday();
  const invoicesRaw = db
    .prepare(`SELECT * FROM invoices WHERE customer_id = ? AND business_id = ? ORDER BY due_date ASC`)
    .all(pt.customer_id, pt.business_id) as any[];

  const invoices = invoicesRaw.map((inv) => ({
    id: inv.id,
    invoice_number: inv.invoice_number,
    customer_po_ref: inv.customer_po_ref,
    issue_date: inv.issue_date,
    due_date: inv.due_date,
    notes: inv.notes,
    ...computeInvoiceState(inv, today),
  }));

  const payments = db
    .prepare(
      `SELECT id, payment_ref, amount_baisa, method, payment_date, status, bank_reference, created_at
       FROM payments WHERE customer_id = ? AND business_id = ? ORDER BY created_at DESC LIMIT 20`
    )
    .all(pt.customer_id, pt.business_id);

  const disputes = db
    .prepare(
      `SELECT d.id, d.invoice_id, i.invoice_number, d.reason, d.status, d.created_at
       FROM disputes d JOIN invoices i ON i.id = d.invoice_id
       WHERE d.customer_id = ? AND d.business_id = ? ORDER BY d.created_at DESC`
    )
    .all(pt.customer_id, pt.business_id);

  res.json({
    business,
    customer: {
      ...customer,
      contact_preferences: JSON.parse(customer.contact_preferences_json || '{}'),
    },
    invoices,
    payments,
    disputes,
    portal_expires_at: pt.expires_at,
  });
});

portalRouter.post('/:token/report-payment', (req, res) => {
  const pt = resolvePortalToken(req.params.token);
  if (!pt) {
    res.status(404).json({ error: 'Portal link expired or revoked' });
    return;
  }

  const { invoiceId, amountOmr, paymentDate, bankReference, notes, receiptFile } = req.body || {};
  if (!amountOmr || Number(amountOmr) <= 0) {
    res.status(400).json({ error: 'Valid payment amount in OMR is required' });
    return;
  }

  const amountBaisa = toBaisa(amountOmr);
  const now = new Date().toISOString();
  const payId = makeId('pay');
  const payRef = `PORTAL-${Date.now().toString().slice(-6)}`;
  let attachmentId: string | null = null;

  if (receiptFile && receiptFile.dataBase64 && receiptFile.fileName) {
    const allowedMimes = ['application/pdf', 'image/png', 'image/jpeg', 'image/webp'];
    const mime = String(receiptFile.mimeType || 'application/octet-stream');
    if (!allowedMimes.includes(mime)) {
      res.status(400).json({ error: 'Receipt must be PDF, PNG, JPG, or WebP' });
      return;
    }
    const buf = Buffer.from(String(receiptFile.dataBase64), 'base64');
    if (buf.length > 5 * 1024 * 1024) {
      res.status(400).json({ error: 'Receipt file exceeds 5 MB limit' });
      return;
    }
    const tenantDir = path.join(UPLOADS_DIR, pt.business_id);
    fs.mkdirSync(tenantDir, { recursive: true });
    attachmentId = makeId('att');
    const safeName = path.basename(String(receiptFile.fileName)).replace(/[^a-zA-Z0-9._-]/g, '_');
    const storagePath = path.join(tenantDir, `${attachmentId}_${safeName}`);
    fs.writeFileSync(storagePath, buf);

    db.prepare(
      `INSERT INTO attachments (id, business_id, entity_type, entity_id, file_name, mime_type, size_bytes, storage_path, uploaded_by, created_at)
       VALUES (?, ?, 'payment', ?, ?, ?, ?, ?, 'customer_portal', ?)`
    ).run(attachmentId, pt.business_id, payId, safeName, mime, buf.length, storagePath, now);
  }

  db.prepare(
    `INSERT INTO payments (
      id, business_id, customer_id, payment_ref, amount_baisa, unallocated_baisa,
      method, payment_date, status, source, bank_reference, receipt_attachment_id, notes, created_at
    ) VALUES (?, ?, ?, ?, ?, ?, 'bank_transfer', ?, 'verification_pending', 'customer_portal', ?, ?, ?, ?)`
  ).run(
    payId,
    pt.business_id,
    pt.customer_id,
    payRef,
    amountBaisa,
    amountBaisa,
    paymentDate || getMuscatToday(),
    String(bankReference || '').trim(),
    attachmentId,
    String(notes || 'Payment reported via Customer Portal — verification pending').trim(),
    now
  );

  if (invoiceId) {
    const inv = db
      .prepare(`SELECT id FROM invoices WHERE id = ? AND business_id = ? AND customer_id = ?`)
      .get(invoiceId, pt.business_id, pt.customer_id) as { id: string } | undefined;
    if (inv) {
      db.prepare(
        `INSERT INTO payment_allocations (id, business_id, payment_id, invoice_id, amount_baisa, created_at)
         VALUES (?, ?, ?, ?, ?, ?)`
      ).run(makeId('pa'), pt.business_id, payId, inv.id, amountBaisa, now);
      recomputeInvoiceTotals(inv.id, pt.business_id);
    }
  }

  db.prepare(
    `INSERT INTO follow_ups (id, business_id, customer_id, invoice_id, channel, outcome, summary, attachment_id, created_at)
     VALUES (?, ?, ?, ?, 'portal', 'partial_payment_received', ?, ?, ?)`
  ).run(
    makeId('fu'),
    pt.business_id,
    pt.customer_id,
    invoiceId || null,
    `Customer reported payment ${payRef} (${amountOmr} OMR) via portal — verification pending`,
    attachmentId,
    now
  );

  logAudit({
    businessId: pt.business_id,
    actorName: 'Customer Portal',
    action: 'portal_payment_reported',
    entityType: 'payment',
    entityId: payId,
    details: { amount_baisa: amountBaisa, invoice_id: invoiceId || null },
  });

  res.status(201).json({
    ok: true,
    payment_ref: payRef,
    status: 'verification_pending',
  });
});

portalRouter.post('/:token/dispute', (req, res) => {
  const pt = resolvePortalToken(req.params.token);
  if (!pt) {
    res.status(404).json({ error: 'Portal link expired or revoked' });
    return;
  }

  const { invoiceId, reason, description } = req.body || {};
  if (!invoiceId || !reason) {
    res.status(400).json({ error: 'Invoice and dispute reason are required' });
    return;
  }

  const inv = db
    .prepare(`SELECT id, invoice_number FROM invoices WHERE id = ? AND business_id = ? AND customer_id = ?`)
    .get(invoiceId, pt.business_id, pt.customer_id) as any;
  if (!inv) {
    res.status(404).json({ error: 'Invoice not found' });
    return;
  }

  const now = new Date().toISOString();
  const dspId = makeId('dsp');
  db.prepare(
    `INSERT INTO disputes (id, business_id, customer_id, invoice_id, reason, description, status, created_at)
     VALUES (?, ?, ?, ?, ?, ?, 'open', ?)`
  ).run(dspId, pt.business_id, pt.customer_id, inv.id, String(reason).trim(), String(description || '').trim(), now);

  // Automatically pause reminders on disputed invoice
  db.prepare(
    `UPDATE invoices SET reminders_paused = 1, pause_reason = ? WHERE id = ? AND business_id = ?`
  ).run(`Paused automatically: Customer dispute (${String(reason).trim()})`, inv.id, pt.business_id);
  recomputeInvoiceTotals(inv.id, pt.business_id);

  db.prepare(
    `INSERT INTO follow_ups (id, business_id, customer_id, invoice_id, channel, outcome, summary, created_at)
     VALUES (?, ?, ?, ?, 'portal', 'disputed', ?, ?)`
  ).run(
    makeId('fu'),
    pt.business_id,
    pt.customer_id,
    inv.id,
    `Customer raised dispute on ${inv.invoice_number}: ${String(reason).trim()}`,
    now
  );

  res.status(201).json({ ok: true, dispute_id: dspId });
});

portalRouter.post('/:token/propose-date', (req, res) => {
  const pt = resolvePortalToken(req.params.token);
  if (!pt) {
    res.status(404).json({ error: 'Portal link expired or revoked' });
    return;
  }

  const { invoiceId, promisedDate, amountOmr, note } = req.body || {};
  if (!promisedDate || !amountOmr || Number(amountOmr) <= 0) {
    res.status(400).json({ error: 'Promised date and amount in OMR are required' });
    return;
  }

  const now = new Date().toISOString();
  const prmId = makeId('prm');
  db.prepare(
    `INSERT INTO promises (id, business_id, customer_id, invoice_id, promised_amount_baisa, promised_date, status, source, note, created_at)
     VALUES (?, ?, ?, ?, ?, ?, 'active', 'customer_portal', ?, ?)`
  ).run(
    prmId,
    pt.business_id,
    pt.customer_id,
    invoiceId || null,
    toBaisa(amountOmr),
    promisedDate,
    String(note || 'Proposed via Customer Self-Service Portal').trim(),
    now
  );

  db.prepare(
    `INSERT INTO follow_ups (id, business_id, customer_id, invoice_id, channel, outcome, summary, next_follow_up_date, created_at)
     VALUES (?, ?, ?, ?, 'portal', 'promised_payment', ?, ?, ?)`
  ).run(
    makeId('fu'),
    pt.business_id,
    pt.customer_id,
    invoiceId || null,
    `Customer proposed payment of ${amountOmr} OMR on ${promisedDate} via portal`,
    promisedDate,
    now
  );

  res.status(201).json({ ok: true, promise_id: prmId });
});

portalRouter.post('/:token/callback', (req, res) => {
  const pt = resolvePortalToken(req.params.token);
  if (!pt) {
    res.status(404).json({ error: 'Portal link expired or revoked' });
    return;
  }
  const { preferredTime, note } = req.body || {};
  const today = getMuscatToday();
  db.prepare(
    `INSERT INTO follow_ups (id, business_id, customer_id, channel, outcome, summary, next_action, next_follow_up_date, created_at)
     VALUES (?, ?, ?, 'portal', 'customer_requested_invoice', ?, ?, ?, ?)`
  ).run(
    makeId('fu'),
    pt.business_id,
    pt.customer_id,
    `Customer requested a callback via self-service portal (${preferredTime || 'any working hours'}). ${note || ''}`.trim(),
    'Call customer back',
    today,
    new Date().toISOString()
  );
  res.json({ ok: true });
});

portalRouter.post('/:token/preferences', (req, res) => {
  const pt = resolvePortalToken(req.params.token);
  if (!pt) {
    res.status(404).json({ error: 'Portal link expired or revoked' });
    return;
  }
  const { allow_whatsapp, allow_calls, allow_email } = req.body || {};
  const cust = db
    .prepare(`SELECT whatsapp_consent_status FROM customers WHERE id = ? AND business_id = ?`)
    .get(pt.customer_id, pt.business_id) as { whatsapp_consent_status: string };

  const newStatus = allow_whatsapp ? 'granted' : 'withdrawn';
  const now = new Date().toISOString();

  db.prepare(
    `UPDATE customers
     SET whatsapp_consent_status = ?,
         whatsapp_consent_source = 'Customer Portal',
         whatsapp_consent_at = ?,
         contact_preferences_json = ?
     WHERE id = ? AND business_id = ?`
  ).run(
    newStatus,
    now,
    JSON.stringify({
      allow_whatsapp: Boolean(allow_whatsapp),
      allow_calls: allow_calls !== false,
      allow_email: allow_email !== false,
    }),
    pt.customer_id,
    pt.business_id
  );

  if (cust && cust.whatsapp_consent_status !== newStatus) {
    db.prepare(
      `INSERT INTO consent_logs (id, business_id, customer_id, previous_status, new_status, source, reason, actor_type, actor_id, created_at)
       VALUES (?, ?, ?, ?, ?, 'Customer Portal', 'Preference updated by customer', 'customer', ?, ?)`
    ).run(makeId('con'), pt.business_id, pt.customer_id, cust.whatsapp_consent_status, newStatus, pt.customer_id, now);
  }

  res.json({ ok: true, whatsapp_consent_status: newStatus });
});
