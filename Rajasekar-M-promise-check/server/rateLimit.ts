import crypto from 'node:crypto';
import type { Request } from 'express';

interface RateLimitEntry {
  timestamps: number[];
}

export interface RateLimitResult {
  allowed: boolean;
  retryAfterSeconds: number;
  remaining: number;
}

const HASH_SALT = crypto.randomBytes(32).toString('hex');

export function hashVisitorKey(req: Request): string {
  const forwarded = req.headers['x-forwarded-for'];
  const rawIp =
    (typeof forwarded === 'string' ? forwarded.split(',')[0]?.trim() : undefined) ||
    req.ip ||
    req.socket?.remoteAddress ||
    'unknown';
  return crypto.createHash('sha256').update(`${HASH_SALT}:${rawIp}`).digest('hex');
}

/**
 * Privacy-preserving in-memory sliding-window rate limiter.
 * Stores only salted hashes of client IP + timestamps (never policy text or PII).
 */
export function createRateLimiter(options: {
  windowMs: number;
  maxRequests: number;
}) {
  const { windowMs, maxRequests } = options;
  const buckets = new Map<string, RateLimitEntry>();

  // Periodically prune expired buckets so memory stays bounded.
  const cleanupTimer = setInterval(() => {
    const cutoff = Date.now() - windowMs;
    for (const [key, entry] of buckets.entries()) {
      const fresh = entry.timestamps.filter((t) => t > cutoff);
      if (fresh.length === 0) {
        buckets.delete(key);
      } else {
        entry.timestamps = fresh;
      }
    }
  }, Math.min(windowMs, 5 * 60 * 1000));

  if (typeof cleanupTimer.unref === 'function') {
    cleanupTimer.unref();
  }

  return function check(visitorKey: string): RateLimitResult {
    const now = Date.now();
    const cutoff = now - windowMs;
    const entry = buckets.get(visitorKey) ?? { timestamps: [] };
    entry.timestamps = entry.timestamps.filter((t) => t > cutoff);

    if (entry.timestamps.length >= maxRequests) {
      const oldest = entry.timestamps[0] ?? now;
      const retryAfterSeconds = Math.max(1, Math.ceil((oldest + windowMs - now) / 1000));
      buckets.set(visitorKey, entry);
      return {
        allowed: false,
        retryAfterSeconds,
        remaining: 0,
      };
    }

    entry.timestamps.push(now);
    buckets.set(visitorKey, entry);
    return {
      allowed: true,
      retryAfterSeconds: 0,
      remaining: Math.max(0, maxRequests - entry.timestamps.length),
    };
  };
}
