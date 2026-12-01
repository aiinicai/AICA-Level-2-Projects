import crypto from 'crypto';
import { Router } from 'express';
import {
  db,
  hashPassword,
  logAudit,
  makeId,
  seedDefaultTemplates,
  SUBSCRIPTION_PLANS,
  verifyPassword,
} from '../db.ts';
import { requireAuth, signSessionToken, refreshUsageMonthIfNeeded } from '../auth.ts';
import { addDaysIso, getMuscatDateParts, getMuscatToday } from '../services/money.ts';

export const authRouter = Router();

function buildAuthPayload(userId: string, businessId: string) {
  const user = db.prepare(`SELECT id, email, name, name_ar, phone, mfa_enabled FROM users WHERE id = ?`).get(userId) as any;
  const mem = db
    .prepare(`SELECT role, branch_id FROM memberships WHERE user_id = ? AND business_id = ? AND status = 'active'`)
    .get(userId, businessId) as any;
  const business = db.prepare(`SELECT * FROM businesses WHERE id = ?`).get(businessId) as any;
  const sub = refreshUsageMonthIfNeeded(businessId);
  const fullSub = db.prepare(`SELECT * FROM subscriptions WHERE business_id = ?`).get(businessId) as any;
  const branches = db.prepare(`SELECT * FROM branches WHERE business_id = ? ORDER BY name ASC`).all(businessId);
  const memberships = db
    .prepare(
      `SELECT m.business_id, b.legal_name, b.app_name, m.role
       FROM memberships m JOIN businesses b ON b.id = m.business_id
       WHERE m.user_id = ? AND m.status = 'active'`
    )
    .all(userId);

  const token = signSessionToken({
    userId,
    businessId,
    exp: Date.now() + 7 * 24 * 3600 * 1000,
  });

  return {
    token,
    user: {
      ...user,
      role: mem.role,
      branch_id: mem.branch_id,
    },
    business: {
      ...business,
      weekend_days: JSON.parse(business.weekend_days_json || '[5,6]'),
      holidays: JSON.parse(business.holidays_json || '[]'),
    },
    subscription: {
      ...fullSub,
      ...sub,
      plan: SUBSCRIPTION_PLANS[fullSub.plan_id] || SUBSCRIPTION_PLANS.starter,
    },
    branches,
    available_businesses: memberships,
  };
}

authRouter.post('/login', (req, res) => {
  const { email, username, userId, password } = req.body || {};
  const identifier = String(email || username || userId || '').trim();
  if (!identifier || !password) {
    res.status(400).json({ error: 'Username / Email and password are required' });
    return;
  }

  const user = db
    .prepare(`SELECT * FROM users WHERE lower(email) = lower(?) OR lower(id) = lower(?)`)
    .get(identifier, identifier) as any;
  if (!user || !verifyPassword(String(password), user.password_hash)) {
    res.status(401).json({ error: 'Invalid username/email or password' });
    return;
  }

  const mem = db
    .prepare(
      `SELECT business_id FROM memberships WHERE user_id = ? AND status = 'active'
       ORDER BY CASE WHEN business_id = ? THEN 0 ELSE 1 END LIMIT 1`
    )
    .get(user.id, user.active_business_id || '') as { business_id: string } | undefined;

  if (!mem) {
    res.status(403).json({ error: 'No active business workspace found for this user' });
    return;
  }

  res.json(buildAuthPayload(user.id, mem.business_id));
});

authRouter.post('/demo-login', (req, res) => {
  const { email } = req.body || {};
  const allowedDemoEmails = [
    'owner@almaha.om',
    'admin@almaha.om',
    'accounts@almaha.om',
    'collector@almaha.om',
    'viewer@almaha.om',
    'owner@dhofarmep.om',
  ];
  if (!email || !allowedDemoEmails.includes(String(email).toLowerCase())) {
    res.status(400).json({ error: 'Invalid demo account selection' });
    return;
  }

  const user = db
    .prepare(`SELECT * FROM users WHERE lower(email) = lower(?)`)
    .get(String(email).trim()) as any;
  if (!user) {
    res.status(404).json({ error: 'Demo account not found' });
    return;
  }

  const mem = db
    .prepare(`SELECT business_id FROM memberships WHERE user_id = ? AND status = 'active' LIMIT 1`)
    .get(user.id) as { business_id: string };

  res.json(buildAuthPayload(user.id, mem.business_id));
});

authRouter.post('/signup', (req, res) => {
  const { name, email, password, phone, legalName, crNumber, planId = 'starter' } = req.body || {};
  if (!name || !email || !password || !legalName) {
    res.status(400).json({ error: 'Name, email, password, and business legal name are required' });
    return;
  }
  if (String(password).length < 8) {
    res.status(400).json({ error: 'Password must be at least 8 characters' });
    return;
  }

  const existing = db
    .prepare(`SELECT id FROM users WHERE lower(email) = lower(?)`)
    .get(String(email).trim());
  if (existing) {
    res.status(409).json({ error: 'An account with this email already exists' });
    return;
  }

  const now = new Date().toISOString();
  const today = getMuscatToday();
  const { monthKey } = getMuscatDateParts();
  const bizId = makeId('biz');
  const userId = makeId('usr');
  const branchId = makeId('br');
  const chosenPlan = SUBSCRIPTION_PLANS[planId] ? planId : 'starter';

  db.prepare(
    `INSERT INTO businesses (
      id, app_name, app_name_ar, legal_name, legal_name_ar, logo_text, logo_color,
      cr_number, default_currency, timezone, onboarding_step, onboarding_completed, created_at
    ) VALUES (?, 'Wasool Oman', 'وصول عُمان', ?, '', ?, '#0D9488', ?, 'OMR', 'Asia/Muscat', 1, 0, ?)`
  ).run(
    bizId,
    String(legalName).trim(),
    String(legalName).trim().slice(0, 2).toUpperCase(),
    String(crNumber || '').trim(),
    now
  );

  db.prepare(
    `INSERT INTO branches (id, business_id, name, name_ar, city, created_at)
     VALUES (?, ?, 'Main Branch', 'الفرع الرئيسي', 'Muscat', ?)`
  ).run(branchId, bizId, now);

  db.prepare(
    `INSERT INTO users (id, email, name, phone, password_hash, active_business_id, created_at)
     VALUES (?, ?, ?, ?, ?, ?, ?)`
  ).run(
    userId,
    String(email).trim().toLowerCase(),
    String(name).trim(),
    String(phone || '').trim(),
    hashPassword(String(password)),
    bizId,
    now
  );

  db.prepare(
    `INSERT INTO memberships (id, business_id, user_id, role, branch_id, status, created_at)
     VALUES (?, ?, ?, 'owner', ?, 'active', ?)`
  ).run(makeId('mem'), bizId, userId, branchId, now);

  db.prepare(
    `INSERT INTO subscriptions (
      id, business_id, plan_id, billing_cycle, status, trial_ends_at,
      current_period_start, current_period_end, payment_provider_status, usage_month_key, created_at
    ) VALUES (?, ?, ?, 'monthly', 'trialing', ?, ?, ?, 'demo_mode', ?, ?)`
  ).run(
    makeId('sub'),
    bizId,
    chosenPlan,
    addDaysIso(today, 14),
    today,
    addDaysIso(today, 14),
    monthKey,
    now
  );

  db.prepare(
    `INSERT INTO whatsapp_config (business_id, provider_mode, display_number, updated_at)
     VALUES (?, 'simulation', '+968 2400 0000', ?)`
  ).run(bizId, now);

  db.prepare(
    `INSERT INTO reminder_policies (business_id, enabled, schedule_offsets_json, auto_resume_on_broken_promise, max_reminders_per_week, updated_at)
     VALUES (?, 1, '[-3,0,3,7,14,30]', 1, 2, ?)`
  ).run(bizId, now);

  seedDefaultTemplates(bizId);

  logAudit({
    businessId: bizId,
    actorUserId: userId,
    actorName: String(name).trim(),
    action: 'business_signed_up',
    entityType: 'business',
    entityId: bizId,
    details: { plan: chosenPlan },
  });

  res.status(201).json(buildAuthPayload(userId, bizId));
});

authRouter.post('/forgot-password', (req, res) => {
  const { email } = req.body || {};
  if (!email) {
    res.status(400).json({ error: 'Email is required' });
    return;
  }
  const user = db
    .prepare(`SELECT id, email, name FROM users WHERE lower(email) = lower(?)`)
    .get(String(email).trim()) as any;

  if (!user) {
    res.json({
      ok: true,
      message: 'If an account matches this email, a recovery token has been issued.',
    });
    return;
  }

  const token = `rst_${crypto.randomBytes(12).toString('hex')}`;
  const expiresAt = new Date(Date.now() + 3600 * 1000).toISOString();
  db.prepare(
    `INSERT INTO password_resets (id, user_id, token, expires_at, created_at) VALUES (?, ?, ?, ?, ?)`
  ).run(makeId('pr'), user.id, token, expiresAt, new Date().toISOString());

  res.json({
    ok: true,
    message:
      'Recovery token generated (Email delivery runs in demo simulation until an SMTP provider is configured).',
    demo_reset_token: token,
  });
});

authRouter.post('/reset-password', (req, res) => {
  const { token, newPassword } = req.body || {};
  if (!token || !newPassword || String(newPassword).length < 8) {
    res.status(400).json({ error: 'Valid reset token and new password (min 8 chars) are required' });
    return;
  }

  const row = db
    .prepare(`SELECT * FROM password_resets WHERE token = ? AND used_at IS NULL AND expires_at > ?`)
    .get(String(token).trim(), new Date().toISOString()) as any;

  if (!row) {
    res.status(400).json({ error: 'Reset token is invalid or expired' });
    return;
  }

  db.prepare(`UPDATE users SET password_hash = ? WHERE id = ?`).run(
    hashPassword(String(newPassword)),
    row.user_id
  );
  db.prepare(`UPDATE password_resets SET used_at = ? WHERE id = ?`).run(
    new Date().toISOString(),
    row.id
  );

  res.json({ ok: true, message: 'Password updated. You may now sign in.' });
});

authRouter.post('/accept-invite', (req, res) => {
  const { token, password, name } = req.body || {};
  if (!token || !password || String(password).length < 8) {
    res.status(400).json({ error: 'Invitation token and password (min 8 chars) are required' });
    return;
  }

  const invite = db
    .prepare(`SELECT * FROM invitations WHERE token = ? AND accepted_at IS NULL AND expires_at > ?`)
    .get(String(token).trim(), new Date().toISOString()) as any;

  if (!invite) {
    res.status(400).json({ error: 'Invitation is invalid or expired' });
    return;
  }

  const now = new Date().toISOString();
  let user = db
    .prepare(`SELECT * FROM users WHERE lower(email) = lower(?)`)
    .get(invite.email) as any;

  if (!user) {
    const userId = makeId('usr');
    db.prepare(
      `INSERT INTO users (id, email, name, password_hash, active_business_id, created_at)
       VALUES (?, ?, ?, ?, ?, ?)`
    ).run(
      userId,
      invite.email.toLowerCase(),
      String(name || invite.name).trim(),
      hashPassword(String(password)),
      invite.business_id,
      now
    );
    user = db.prepare(`SELECT * FROM users WHERE id = ?`).get(userId);
  }

  const existingMem = db
    .prepare(`SELECT id FROM memberships WHERE business_id = ? AND user_id = ?`)
    .get(invite.business_id, user.id) as any;

  if (!existingMem) {
    db.prepare(
      `INSERT INTO memberships (id, business_id, user_id, role, branch_id, status, created_at)
       VALUES (?, ?, ?, ?, ?, 'active', ?)`
    ).run(makeId('mem'), invite.business_id, user.id, invite.role, invite.branch_id, now);
  }

  db.prepare(`UPDATE invitations SET accepted_at = ? WHERE id = ?`).run(now, invite.id);
  logAudit({
    businessId: invite.business_id,
    actorUserId: user.id,
    actorName: user.name,
    action: 'invitation_accepted',
    entityType: 'membership',
    entityId: user.id,
    details: { role: invite.role },
  });

  res.json(buildAuthPayload(user.id, invite.business_id));
});

authRouter.get('/me', requireAuth, (req, res) => {
  res.json(buildAuthPayload(req.auth!.userId, req.auth!.businessId));
});

authRouter.post('/switch-business', requireAuth, (req, res) => {
  const { businessId } = req.body || {};
  if (!businessId) {
    res.status(400).json({ error: 'businessId is required' });
    return;
  }
  const mem = db
    .prepare(`SELECT * FROM memberships WHERE user_id = ? AND business_id = ? AND status = 'active'`)
    .get(req.auth!.userId, businessId);
  if (!mem) {
    res.status(403).json({ error: 'No active access to that business' });
    return;
  }
  db.prepare(`UPDATE users SET active_business_id = ? WHERE id = ?`).run(businessId, req.auth!.userId);
  res.json(buildAuthPayload(req.auth!.userId, businessId));
});
