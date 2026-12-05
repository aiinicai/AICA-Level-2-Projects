// Small runtime-neutral helpers (no Deno / Node APIs).

const IST = "Asia/Kolkata";

/** Today's date in India as YYYY-MM-DD. */
export function todayIST(now: Date = new Date()): string {
  return new Intl.DateTimeFormat("en-CA", {
    timeZone: IST,
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
  }).format(now);
}

/** ISO timestamp of 00:00 IST today (for "messages sent today" counts). */
export function istMidnightUtcIso(now: Date = new Date()): string {
  return new Date(`${todayIST(now)}T00:00:00+05:30`).toISOString();
}

export function addDays(isoDate: string, days: number): string {
  const d = new Date(`${isoDate}T00:00:00Z`);
  d.setUTCDate(d.getUTCDate() + days);
  return d.toISOString().slice(0, 10);
}

export function round(n: unknown, dp = 2): unknown {
  if (typeof n === "string" && n.trim() !== "" && !isNaN(Number(n))) n = Number(n);
  if (typeof n !== "number" || !isFinite(n)) return n;
  const f = Math.pow(10, dp);
  return Math.round(n * f) / f;
}

export function num(n: unknown): number {
  const v = typeof n === "number" ? n : Number(n);
  return isFinite(v) ? v : 0;
}

export function truncate(s: unknown, max: number): string | null {
  if (s === null || s === undefined) return null;
  const str = String(s);
  return str.length > max ? str.slice(0, max) + "…" : str;
}

/** Keep only the given keys (drops undefined). */
export function pick<T extends Record<string, unknown>>(row: T | null | undefined, keys: string[]): Record<string, unknown> {
  const out: Record<string, unknown> = {};
  if (!row) return out;
  for (const k of keys) if (row[k] !== undefined) out[k] = row[k];
  return out;
}

/** Remove null / undefined values from a plain object (shorter payloads for the model). */
export function compact(obj: Record<string, unknown>): Record<string, unknown> {
  const out: Record<string, unknown> = {};
  for (const [k, v] of Object.entries(obj)) if (v !== null && v !== undefined) out[k] = v;
  return out;
}

const PII_KEY = /^(gender|social_category|socialcategory|category_social|proprietor.*|.*_proprietor.*|owner_name|promoter.*|partner_names?|director_names?)$/i;

/**
 * Deep-removes vendor personal fields (gender, social category, proprietor names).
 * Defensive: the DB does not expose them, but nothing of that kind may reach the model.
 */
export function stripPersonalFields<T>(value: T): T {
  if (Array.isArray(value)) return value.map((v) => stripPersonalFields(v)) as unknown as T;
  if (value && typeof value === "object") {
    const out: Record<string, unknown> = {};
    for (const [k, v] of Object.entries(value as Record<string, unknown>)) {
      if (PII_KEY.test(k)) continue;
      out[k] = stripPersonalFields(v);
    }
    return out as T;
  }
  return value;
}

/** Same as stripPersonalFields but for a JSON text payload; non-JSON text is returned unchanged. */
export function stripPersonalFieldsText(text: string): string {
  try {
    return JSON.stringify(stripPersonalFields(JSON.parse(text)));
  } catch {
    return text;
  }
}
