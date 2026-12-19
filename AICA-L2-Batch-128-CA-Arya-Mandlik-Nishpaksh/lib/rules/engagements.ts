/**
 * Engagement helpers shared by the screens: status chips, readiness, periods.
 * The rules themselves (R17–R26) are enforced in the database functions of
 * supabase/migrations/…05_clients_engagements.sql; these helpers only describe the result.
 */
import type { IconName } from "@/components/icons";

/** A person's independence status on one engagement, as the database reports it. */
export type MemberStatus =
  | "cleared" | "safeguards" | "pending" | "overdue" | "conflict" | "clarification"
  | "disqualified" | "recheck" | "not_requested";

export type AnnualStatus = "cleared" | "pending" | "overdue" | "not_requested";

export interface Chip {
  cls: string;
  label: string;
  icon: IconName | null;
}

export const STATUS_CHIP: Record<MemberStatus, Chip> = {
  cleared: { cls: "s-cleared", label: "Cleared", icon: "check-circle" },
  safeguards: { cls: "s-safeguards", label: "Cleared with safeguards", icon: "shield-check" },
  pending: { cls: "s-pending", label: "Pending", icon: "clock" },
  overdue: { cls: "s-overdue", label: "Overdue", icon: "clock" },
  conflict: { cls: "s-conflict", label: "Conflict — review needed", icon: "alert" },
  clarification: { cls: "s-clarification", label: "Clarification requested", icon: "help" },
  disqualified: { cls: "s-disqualified", label: "Disqualified", icon: "x-circle" },
  recheck: { cls: "s-recheck", label: "Re-check required", icon: "refresh" },
  not_requested: { cls: "s-neutral", label: "Not requested", icon: null },
};

export const ROLE_LABEL: Record<string, string> = {
  engagement_partner: "Engagement Partner",
  manager: "Manager",
  senior: "Senior",
  article: "Article",
  eqcr: "EQCR",
};

/** The engagement role a person usually takes, from their designation. */
export function defaultEngagementRole(firmRole: string, designation: string | null): "manager" | "senior" | "article" {
  if (firmRole === "manager" || firmRole === "partner") return "manager";
  return /article/i.test(designation ?? "") ? "article" : "senior";
}

export interface ReadinessInput {
  status: string; // draft | active | completed | rejected
  team: MemberStatus[];
}

export interface Readiness extends Chip {
  /** green: cleared; red: blocked; other: waiting. */
  tone: "green" | "red" | "amber" | "neutral";
  cleared: number;
  total: number;
}

/**
 * Readiness of an engagement team (design S12/S15):
 * any open conflict or disqualification → "Blocked — n conflict(s)";
 * a clarification → "Clarification pending"; everyone cleared → "Cleared"
 * (or "Cleared with safeguards"); otherwise "Pending — x of n declared".
 */
export function readiness({ status, team }: ReadinessInput): Readiness {
  const total = team.length;
  const cleared = team.filter((s) => s === "cleared" || s === "safeguards").length;
  if (status === "rejected") return { cls: "s-neutral", label: "Rejected by partner", icon: "x", tone: "neutral", cleared, total };
  const conflicts = team.filter((s) => s === "conflict" || s === "disqualified").length;
  const rechecks = team.filter((s) => s === "recheck").length;
  if (conflicts + rechecks > 0) {
    return { cls: "s-blocked", label: `Blocked — ${blockedText(conflicts, rechecks)}`, icon: "lock", tone: "red", cleared, total };
  }
  if (team.includes("clarification")) {
    return { cls: "s-clarification", label: "Clarification pending", icon: "help", tone: "amber", cleared, total };
  }
  if (total > 0 && cleared === total) {
    return team.includes("safeguards")
      ? { cls: "s-safeguards", label: "Cleared with safeguards", icon: "shield-check", tone: "green", cleared, total }
      : { cls: "s-cleared", label: "Cleared", icon: "check-circle", tone: "green", cleared, total };
  }
  const declared = team.filter((s) => s !== "pending" && s !== "overdue" && s !== "not_requested").length;
  return { cls: "s-pending", label: `Pending — ${declared} of ${total} declared`, icon: "hourglass", tone: "amber", cleared, total };
}

/**
 * "1 conflict", "1 re-check" or "1 conflict, 1 re-check". A re-check (R8) is not a conflict on
 * this client: the person changed their holdings or answers and must re-confirm this declaration.
 */
export function blockedText(conflicts: number, rechecks: number): string {
  const parts: string[] = [];
  if (conflicts > 0) parts.push(`${conflicts} conflict${conflicts === 1 ? "" : "s"}`);
  if (rechecks > 0) parts.push(`${rechecks} re-check${rechecks === 1 ? "" : "s"}`);
  return parts.join(", ");
}

/**
 * Readiness from the counts returned by engagement_overview(). `conflicts` there includes the
 * re-checks; `rechecks` (migration 13) says how many of them are re-checks.
 */
export function readinessFromCounts(r: {
  status: string; team_size: number; cleared: number; safeguards: number; conflicts: number; clarifications: number; declared: number;
  rechecks?: number;
}): Readiness {
  const rechecks = Math.min(r.rechecks ?? 0, r.conflicts);
  const team: MemberStatus[] = [
    ...Array(r.cleared).fill("cleared"), ...Array(r.safeguards).fill("safeguards"),
    ...Array(r.conflicts - rechecks).fill("conflict"), ...Array(rechecks).fill("recheck"),
    ...Array(r.clarifications).fill("clarification"),
  ];
  const undeclared = r.team_size - r.declared;
  team.push(...Array(Math.max(0, undeclared)).fill("pending"));
  return readiness({ status: r.status, team });
}

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

/** "FY 2026-27" → { from: "1 Apr 2026", to: "31 Mar 2027" } (start month from Settings). */
export function periodDates(fy: string, startMonth = 4): { from: string; to: string } {
  const y = Number(fy.slice(3, 7));
  const endMonth = startMonth === 1 ? 12 : startMonth - 1;
  const endYear = startMonth === 1 ? y : y + 1;
  const lastDay = new Date(Date.UTC(endYear, endMonth, 0)).getUTCDate();
  return { from: `1 ${MONTHS[startMonth - 1]} ${y}`, to: `${lastDay} ${MONTHS[endMonth - 1]} ${endYear}` };
}

/** "FY 2026-27" → "FY 2027-28" */
export function nextFy(fy: string): string {
  const y = Number(fy.slice(3, 7)) + 1;
  return `FY ${y}-${String((y + 1) % 100).padStart(2, "0")}`;
}

/** Partner start year 2025 on FY 2026-27 → "FY 2025-26 · year 2" */
export function partnerTenure(startYear: number | null, period: string): string {
  if (!startYear) return "—";
  const year = Number(period.slice(3, 7)) - startYear + 1;
  return `FY ${startYear}-${String((startYear + 1) % 100).padStart(2, "0")} · year ${Math.max(1, year)}`;
}

export type ProspectState = "pending" | "not_cleared" | "cleared" | "cleared_with_safeguards" | "declined";

export const PROSPECT_CHIP: Record<ProspectState, Chip> = {
  pending: { cls: "s-pending", label: "Awaiting declarations", icon: "hourglass" },
  not_cleared: { cls: "s-notcleared", label: "Not cleared (prospect)", icon: "x-circle" },
  cleared: { cls: "s-cleared", label: "Cleared", icon: "check-circle" },
  cleared_with_safeguards: { cls: "s-safeguards", label: "Cleared with safeguards", icon: "shield-check" },
  declined: { cls: "s-disqualified", label: "Declined", icon: "ban" },
};

/** The Section 144 list of prohibited services (Companies Act, 2013, s.144), as worded on the designs. */
export const SECTION_144_SERVICES = [
  "Accounting and book keeping",
  "Internal audit",
  "Design and implementation of any financial information system",
  "Actuarial services",
  "Investment advisory services",
  "Investment banking services",
  "Rendering of outsourced financial services",
  "Management services",
];

/** A partner's own prospect declaration, as shown to partners who did not bring the prospect. */
export function myProspectChip(status: string | null): { chip: Chip; label: string } | null {
  if (!status) return null;
  if (status === "pending") return { chip: STATUS_CHIP.pending, label: "Your declaration is due" };
  if (status === "clarification") return { chip: STATUS_CHIP.clarification, label: "Clarification requested" };
  return { chip: STATUS_CHIP.cleared, label: "You have declared" };
}
