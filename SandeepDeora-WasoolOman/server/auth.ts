import crypto from 'crypto';
import type { Request, Response, NextFunction } from 'express';
import { db, SUBSCRIPTION_PLANS } from './db.ts';
import { getMuscatDateParts } from './services/money.ts';

export type UserRole = 'owner' | 'admin' | 'accountant' | 'collector' | 'viewer';

export interface AuthContext {
  userId: string;
  email: string;
  name: string;
  nameAr: string;
  businessId: string;
  role: UserRole;
  branchId: string | null;
}

declare global {
  namespace Express {
    interface Request {
      auth?: AuthContext;
    }
  }
}

const TOKEN_SECRET =
  process.env.SESSION_SECRET ||
  crypto
    .createHash('sha256')
    .update(process.env.GEMINI_API_KEY || 'wasool-oman-dev-secret-key-2026')
    .digest('hex');

export function signSessionToken(payload: { userId: string; businessId: string; exp: number }): string {
  const encoded = Buffer.from(JSON.stringify(payload), 'utf8').toString('base64url');
  const sig = crypto.createHmac('sha256', TOKEN_SECRET).update(encoded).digest('base64url');
  return `${encoded}.${sig}`;
}

export function verifySessionToken(
  token: string
): { userId: string; businessId: string; exp: number } | null {
  const parts = token.split('.');
  if (parts.length !== 2) return null;
  const [encoded, sig] = parts;
  const expectedSig = crypto.createHmac('sha256', TOKEN_SECRET).update(encoded).digest('base64url');
  const sigBuf = Buffer.from(sig);
  const expBuf = Buffer.from(expectedSig);
  if (sigBuf.length !== expBuf.length || !crypto.timingSafeEqual(sigBuf, expBuf)) {
    return null;
  }
  try {
    const parsed = JSON.parse(Buffer.from(encoded, 'base64url').toString('utf8'));
    if (!parsed.userId || !parsed.businessId || !parsed.exp || Date.now() > parsed.exp) {
      return null;
    }
    return parsed;
  } catch {
    return null;
  }
}

export function requireAuth(req: Request, res: Response, next: NextFunction): void {
  const header = req.headers.authorization || '';
  const bearer = header.startsWith('Bearer ') ? header.slice(7).trim() : '';
  const token = bearer || (req.query.token as string | undefined) || '';

  if (!token) {
    res.status(401).json({ error: 'Authentication required' });
    return;
  }

  const parsed = verifySessionToken(token);
  if (!parsed) {
    res.status(401).json({ error: 'Invalid or expired session' });
    return;
  }

  const row = db
    .prepare(
      `SELECT u.id AS userId, u.email, u.name, u.name_ar AS nameAr,
              m.business_id AS businessId, m.role, m.branch_id AS branchId, m.status
       FROM users u
       JOIN memberships m ON m.user_id = u.id
       WHERE u.id = ? AND m.business_id = ? AND m.status = 'active'`
    )
    .get(parsed.userId, parsed.businessId) as
    | (AuthContext & { status: string })
    | undefined;

  if (!row) {
    res.status(403).json({ error: 'No active business membership found for this tenant' });
    return;
  }

  req.auth = {
    userId: row.userId,
    email: row.email,
    name: row.name,
    nameAr: row.nameAr,
    businessId: row.businessId,
    role: row.role,
    branchId: row.branchId,
  };
  next();
}

export function requireRole(allowedRoles: UserRole[]) {
  return (req: Request, res: Response, next: NextFunction): void => {
    if (!req.auth) {
      res.status(401).json({ error: 'Authentication required' });
      return;
    }
    if (!allowedRoles.includes(req.auth.role)) {
      res.status(403).json({
        error: `Role "${req.auth.role}" does not have permission for this action`,
      });
      return;
    }
    next();
  };
}

export function refreshUsageMonthIfNeeded(businessId: string): {
  plan_id: string;
  status: string;
  ai_calls_used_month: number;
  whatsapp_sent_month: number;
  usage_month_key: string;
} {
  const { monthKey } = getMuscatDateParts();
  let sub = db
    .prepare(`SELECT * FROM subscriptions WHERE business_id = ?`)
    .get(businessId) as
    | {
        plan_id: string;
        status: string;
        ai_calls_used_month: number;
        whatsapp_sent_month: number;
        usage_month_key: string;
      }
    | undefined;

  if (!sub) {
    throw new Error('Subscription not found for business');
  }

  if (sub.usage_month_key !== monthKey) {
    db.prepare(
      `UPDATE subscriptions
       SET ai_calls_used_month = 0, whatsapp_sent_month = 0, usage_month_key = ?
       WHERE business_id = ?`
    ).run(monthKey, businessId);
    sub = {
      ...sub,
      ai_calls_used_month: 0,
      whatsapp_sent_month: 0,
      usage_month_key: monthKey,
    };
  }
  return sub;
}

export function checkPlanLimit(
  businessId: string,
  metric: 'users' | 'customers' | 'invoices' | 'ai_calls' | 'whatsapp',
  incrementBy: number = 1
): { ok: true } | { ok: false; error: string; used: number; limit: number; plan: string } {
  const sub = refreshUsageMonthIfNeeded(businessId);
  if (sub.status === 'canceled') {
    return {
      ok: false,
      error: 'Subscription is canceled. Please reactivate a plan in Settings -> Subscription.',
      used: 0,
      limit: 0,
      plan: sub.plan_id,
    };
  }

  const plan = SUBSCRIPTION_PLANS[sub.plan_id] || SUBSCRIPTION_PLANS.starter;
  const { monthKey } = getMuscatDateParts();

  if (metric === 'users') {
    const row = db
      .prepare(`SELECT COUNT(*) AS cnt FROM memberships WHERE business_id = ? AND status = 'active'`)
      .get(businessId) as { cnt: number };
    const invRow = db
      .prepare(
        `SELECT COUNT(*) AS cnt FROM invitations WHERE business_id = ? AND accepted_at IS NULL AND expires_at > ?`
      )
      .get(businessId, new Date().toISOString()) as { cnt: number };
    const used = row.cnt + invRow.cnt;
    if (used + incrementBy > plan.max_users) {
      return {
        ok: false,
        error: `Plan limit reached: ${plan.name} allows up to ${plan.max_users} team members.`,
        used,
        limit: plan.max_users,
        plan: plan.name,
      };
    }
  } else if (metric === 'customers') {
    const row = db
      .prepare(`SELECT COUNT(*) AS cnt FROM customers WHERE business_id = ? AND is_active = 1`)
      .get(businessId) as { cnt: number };
    if (row.cnt + incrementBy > plan.max_customers) {
      return {
        ok: false,
        error: `Plan limit reached: ${plan.name} allows up to ${plan.max_customers} active customers.`,
        used: row.cnt,
        limit: plan.max_customers,
        plan: plan.name,
      };
    }
  } else if (metric === 'invoices') {
    const row = db
      .prepare(
        `SELECT COUNT(*) AS cnt FROM invoices WHERE business_id = ? AND substr(created_at, 1, 7) = ?`
      )
      .get(businessId, monthKey) as { cnt: number };
    if (row.cnt + incrementBy > plan.max_invoices_month) {
      return {
        ok: false,
        error: `Monthly invoice limit reached (${plan.max_invoices_month}/mo on ${plan.name}).`,
        used: row.cnt,
        limit: plan.max_invoices_month,
        plan: plan.name,
      };
    }
  } else if (metric === 'ai_calls') {
    if (sub.ai_calls_used_month + incrementBy > plan.max_ai_calls_month) {
      return {
        ok: false,
        error: `Monthly AI usage limit reached (${plan.max_ai_calls_month}/mo on ${plan.name}).`,
        used: sub.ai_calls_used_month,
        limit: plan.max_ai_calls_month,
        plan: plan.name,
      };
    }
  } else if (metric === 'whatsapp') {
    if (sub.whatsapp_sent_month + incrementBy > plan.max_whatsapp_month) {
      return {
        ok: false,
        error: `Monthly WhatsApp message limit reached (${plan.max_whatsapp_month}/mo on ${plan.name}).`,
        used: sub.whatsapp_sent_month,
        limit: plan.max_whatsapp_month,
        plan: plan.name,
      };
    }
  }

  return { ok: true };
}

export function incrementUsageCounter(
  businessId: string,
  metric: 'ai_calls' | 'whatsapp',
  count: number = 1
): void {
  refreshUsageMonthIfNeeded(businessId);
  if (metric === 'ai_calls') {
    db.prepare(
      `UPDATE subscriptions SET ai_calls_used_month = ai_calls_used_month + ? WHERE business_id = ?`
    ).run(count, businessId);
  } else {
    db.prepare(
      `UPDATE subscriptions SET whatsapp_sent_month = whatsapp_sent_month + ? WHERE business_id = ?`
    ).run(count, businessId);
  }
}
