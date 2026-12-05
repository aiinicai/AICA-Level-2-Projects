const inr0 = new Intl.NumberFormat('en-IN', { maximumFractionDigits: 0 });
const inr2 = new Intl.NumberFormat('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const num2 = new Intl.NumberFormat('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 });

type N = number | string | null | undefined;
function toNum(v: N): number | null {
  if (v === null || v === undefined || v === '') return null;
  const n = typeof v === 'number' ? v : Number(v);
  return Number.isFinite(n) ? n : null;
}

/** ₹ 8,42,500 (en-IN grouping). decimals=true -> 2 dp */
export function formatINR(v: N, opts: { decimals?: boolean; symbol?: boolean } = {}): string {
  const n = toNum(v);
  if (n === null) return '—';
  const s = (opts.decimals ? inr2 : inr0).format(n);
  return opts.symbol === false ? s : `₹ ${s}`;
}

/** plain en-IN number without symbol */
export function formatNum(v: N, dp = 0): string {
  const n = toNum(v);
  if (n === null) return '—';
  return new Intl.NumberFormat('en-IN', { minimumFractionDigits: dp, maximumFractionDigits: dp }).format(n);
}

/** ₹ 18.6 L */
export function formatLakh(v: N, dp = 1): string {
  const n = toNum(v);
  if (n === null) return '—';
  return `₹ ${new Intl.NumberFormat('en-IN', { minimumFractionDigits: dp, maximumFractionDigits: dp }).format(n / 1e5)} L`;
}

/** ₹ 85.3 Cr */
export function formatCrore(v: N, dp = 1): string {
  const n = toNum(v);
  if (n === null) return '—';
  return `₹ ${new Intl.NumberFormat('en-IN', { minimumFractionDigits: dp, maximumFractionDigits: dp }).format(n / 1e7)} Cr`;
}

/** Picks Cr / L / plain based on size. */
export function formatCompact(v: N): string {
  const n = toNum(v);
  if (n === null) return '—';
  const a = Math.abs(n);
  if (a >= 1e7) return formatCrore(n);
  if (a >= 1e5) return formatLakh(n);
  return formatINR(n);
}

export function formatPct(v: N, dp = 2): string {
  const n = toNum(v);
  if (n === null) return '—';
  return `${num2.format(Number(n.toFixed(dp)))}%`;
}

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
/** 2026-11-29 -> 29-Nov-2026 */
export function formatDate(v: string | null | undefined): string {
  if (!v) return '—';
  const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(v);
  if (!m) return v;
  return `${m[3]}-${MONTHS[Number(m[2]) - 1]}-${m[1]}`;
}
export function formatDateTime(v: string | null | undefined): string {
  if (!v) return '—';
  const d = new Date(v);
  if (Number.isNaN(d.getTime())) return v;
  const iso = new Date(d.getTime() - d.getTimezoneOffset() * 60000).toISOString();
  return `${formatDate(iso.slice(0, 10))} ${iso.slice(11, 16)}`;
}
export function formatMonth(v: string): string {
  const m = /^(\d{4})-(\d{2})/.exec(v);
  return m ? `${MONTHS[Number(m[2]) - 1]}-${m[1].slice(2)}` : v;
}
export function humanize(s: string | null | undefined): string {
  if (!s) return '—';
  return s.replace(/_/g, ' ').replace(/\b\w/g, (c) => c.toUpperCase());
}
