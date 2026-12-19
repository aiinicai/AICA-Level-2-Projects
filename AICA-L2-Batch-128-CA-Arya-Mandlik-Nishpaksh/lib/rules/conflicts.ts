/**
 * Conflict register helpers (screens S17, S18): status chips, ages and filters.
 * Who may decide is enforced in the database (R10–R16); this only describes the result.
 */
import type { IconName } from "@/components/icons";
import type { Chip } from "./engagements";

export type ConflictStatus =
  | "pending_review" | "clarification_requested" | "recheck_required" | "approved_with_safeguards" | "disqualified" | "resolved_divested";

export const CONFLICT_CHIP: Record<ConflictStatus, Chip> = {
  pending_review: { cls: "s-conflict", label: "Conflict — review needed", icon: "alert" },
  clarification_requested: { cls: "s-clarification", label: "Clarification requested", icon: "help" },
  recheck_required: { cls: "s-recheck", label: "Re-check required", icon: "refresh" },
  approved_with_safeguards: { cls: "s-safeguards", label: "Approved with safeguards", icon: "shield-check" },
  disqualified: { cls: "s-disqualified", label: "Disqualified", icon: "x-circle" },
  resolved_divested: { cls: "s-divested", label: "Resolved – divested", icon: "trending-down" },
};

/** Open conflicts still need someone to act; a disqualification stands until overridden. */
export const OPEN_STATUSES: ConflictStatus[] = ["pending_review", "clarification_requested", "recheck_required"];
export const isOpen = (s: string) => OPEN_STATUSES.includes(s as ConflictStatus);

/** Whole days a conflict has been open (to today, or to when it was closed). */
export function ageDays(openedOn: string, closedOn: string | null, now = new Date()): number {
  const end = closedOn ? new Date(closedOn) : now;
  return Math.max(0, Math.floor((end.getTime() - new Date(openedOn).getTime()) / 86_400_000));
}

export const ageText = (n: number) => `${n} day${n === 1 ? "" : "s"}`;

export interface ConflictRow {
  id: string; user_id: string; person: string; designation: string | null; firm_role: string; client_id: string; client_name: string;
  client_status: string; engagements: string | null; source: "holding" | "answer"; opened_on: string; status: ConflictStatus;
  closed_on: string | null; decided_by: string | null; pending_with: string | null; safeguards: string[] | null;
  can_decide: boolean; ep_ids: string[];
}

export interface RegisterFilter { tab?: string; status?: string; client?: string; source?: string; age?: string; partner?: string }

export function filterConflicts(rows: ConflictRow[], f: RegisterFilter, now = new Date()): ConflictRow[] {
  const status = f.status ?? (f.tab === "closed" ? "closed" : "open");
  return rows.filter((r) =>
    (status === "all" || (status === "open" ? isOpen(r.status) : !isOpen(r.status))) &&
    (!f.client || f.client === "all" || r.client_id === f.client) &&
    (!f.source || f.source === "all" || r.source === f.source) &&
    (!f.age || f.age === "all" || ageDays(r.opened_on, r.closed_on, now) > Number(f.age)) &&
    (!f.partner || f.partner === "all" || r.ep_ids.includes(f.partner)));
}

/** History entries (S17): what each conflict event looks like on the timeline. */
export const EVENT_LOOK: Record<string, { title: string; icon: IconName; bg: string }> = {
  opened: { title: "Conflict detected", icon: "alert", bg: "#B42318" },
  blocked: { title: "Access blocked", icon: "lock", bg: "#2F3B4C" },
  routed: { title: "Routed to Risk Partner", icon: "shield", bg: "#1F3A5F" },
  notified: { title: "Notified", icon: "email", bg: "#5B6B7F" },
  clarification_requested: { title: "Clarification requested", icon: "help", bg: "#5B3BA8" },
  resubmitted: { title: "Reply received", icon: "message", bg: "#1D63D8" },
  recommendation: { title: "Recommendation added", icon: "message", bg: "#1D63D8" },
  safeguard_approved: { title: "Approved with safeguards", icon: "shield-check", bg: "#116A3A" },
  disqualified: { title: "Disqualified", icon: "ban", bg: "#B42318" },
  divestment_submitted: { title: "Proof of sale uploaded", icon: "upload", bg: "#1D63D8" },
  divested: { title: "Divestment verified", icon: "check-circle", bg: "#116A3A" },
  recheck: { title: "Re-check required", icon: "refresh", bg: "#8A5A00" },
  override: { title: "Access override", icon: "key", bg: "#2F3B4C" },
};

/** Standard safeguards offered on the approval form (S17). */
export const SAFEGUARD_OPTIONS = {
  recusal: "Recusal from specific audit area",
  second_review: "Independent second partner review",
  divest: "Divestment within",
  custom: "Custom safeguard",
} as const;
