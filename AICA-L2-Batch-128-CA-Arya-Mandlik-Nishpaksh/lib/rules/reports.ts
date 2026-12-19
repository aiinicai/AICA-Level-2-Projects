/**
 * Reports & exports (S25). What each report is, the filters it takes, and the plain-words
 * summary of those filters shown in "Recent exports". The data comes from database functions
 * that apply who-may-see-what (report_compliance, engagement_pack, report_certificates).
 */

export type ReportKey = "compliance_register" | "conflict_register" | "engagement_pack" | "peer_review" | "audit_log" | "email_log";

export const REPORTS: Record<ReportKey, { title: string; description: string; format: "Excel" | "PDF" | "ZIP" | "CSV"; icon: "users" | "conflicts" | "engagements" | "file" | "audit-log" | "email" }> = {
  compliance_register: { title: "Firm compliance register", description: "Annual and engagement status for every person.", format: "Excel", icon: "users" },
  conflict_register: { title: "Conflict register", description: "All conflicts, decisions and safeguards.", format: "Excel", icon: "conflicts" },
  engagement_pack: { title: "Engagement independence pack", description: "Team declarations, conflicts and EQCR for one engagement.", format: "PDF", icon: "engagements" },
  peer_review: { title: "Peer review export", description: "Certificates, registers and audit log for a period.", format: "ZIP", icon: "file" },
  audit_log: { title: "Audit log", description: "Every change, with who made it and when.", format: "CSV", icon: "audit-log" },
  email_log: { title: "Email log", description: "Every email the system sent or tried to send.", format: "CSV", icon: "email" },
};

export const isReportKey = (k: string): k is ReportKey => k in REPORTS;

/** "FY 2026-27" → the first and last day (1 Apr 2026 – 31 Mar 2027). */
export function fyRange(fy: string): { from: string; to: string } | null {
  const m = /(\d{4})-(\d{2})$/.exec(fy.trim());
  if (!m) return null;
  const y = Number(m[1]);
  return { from: `${y}-04-01`, to: `${y + 1}-03-31` };
}

/** Is a date (ISO) inside the financial year? */
export function inFy(date: string | null | undefined, fy: string): boolean {
  const r = fyRange(fy);
  if (!r || !date) return false;
  const d = date.slice(0, 10);
  return d >= r.from && d <= r.to;
}

/** The financial years to offer: the current one, any with engagements, newest first. */
export function fyOptions(current: string, periods: (string | null)[]): string[] {
  return [...new Set([current, ...periods.filter((p): p is string => !!p && /^FY \d{4}-\d{2}$/.test(p))])].sort().reverse();
}

export interface ReportFilters { fy?: string; partner?: string; client?: string; engagement?: string; [k: string]: string | undefined }

/** "FY 2026-27 · CA Anjali Gokhale · Ather Energy Ltd" (names looked up by the caller). */
export function filterSummary(f: ReportFilters, names: { partner?: string | null; client?: string | null; engagement?: string | null }): string {
  const parts = [f.fy ?? "All years"];
  parts.push(f.partner ? names.partner ?? "One partner" : "all partners");
  if (f.client) parts.push(names.client ?? "one client");
  if (f.engagement) parts.push(names.engagement ?? "one engagement");
  return parts.join(" · ");
}

/** A safe file name piece: "FY 2026-27" → "fy-2026-27". */
export const slug = (s: string) => s.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");

export const ANNUAL_STATE_LABEL: Record<string, string> = {
  submitted: "Submitted", pending: "Pending", overdue: "Overdue", not_requested: "Not requested",
};

/** One CSV cell (RFC 4180), with spreadsheet formula injection neutralised. */
export function csvCell(v: unknown): string {
  let s = v === null || v === undefined ? "" : typeof v === "object" ? JSON.stringify(v) : String(v);
  if (/^[=+\-@\t\r]/.test(s)) s = `'${s}`;
  return /[",\n\r]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
}

export function toCsv(header: string[], rows: unknown[][]): string {
  return [header, ...rows].map((r) => r.map(csvCell).join(",")).join("\r\n") + "\r\n";
}
