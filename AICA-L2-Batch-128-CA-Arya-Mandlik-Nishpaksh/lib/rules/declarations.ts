/**
 * Labels and chips for declaration requests (screens S05, S06, S08).
 * The states come from the database function my_requests().
 */
import type { Chip } from "./engagements";

export type RequestKind = "annual" | "new_joiner" | "engagement" | "change" | "prospect";

export type RequestState =
  | "pending" | "overdue" | "cleared" | "safeguards" | "conflict" | "clarification"
  | "disqualified" | "recheck" | "submitted" | "closed" | "not_requested";

export const KIND_LABEL: Record<RequestKind, string> = {
  annual: "Annual",
  new_joiner: "New joiner",
  engagement: "Engagement",
  change: "Update",
  prospect: "Prospect",
};

export const KIND_TITLE: Record<RequestKind, string> = {
  annual: "Annual independence declaration",
  new_joiner: "New joiner declaration",
  engagement: "Engagement declaration",
  change: "Update to annual declaration",
  prospect: "Prospect declaration",
};

export const STATE_CHIP: Record<RequestState, Chip> = {
  pending: { cls: "s-pending", label: "Pending", icon: "clock" },
  overdue: { cls: "s-overdue", label: "Overdue", icon: "clock" },
  cleared: { cls: "s-cleared", label: "Cleared", icon: "check-circle" },
  safeguards: { cls: "s-safeguards", label: "Cleared with safeguards", icon: "shield-check" },
  conflict: { cls: "s-conflict", label: "Conflict — review needed", icon: "alert" },
  clarification: { cls: "s-clarification", label: "Clarification requested", icon: "help" },
  disqualified: { cls: "s-disqualified", label: "Disqualified", icon: "x-circle" },
  recheck: { cls: "s-recheck", label: "Re-check required", icon: "refresh" },
  submitted: { cls: "s-cleared", label: "Submitted", icon: "check-circle" },
  closed: { cls: "s-neutral", label: "Closed", icon: null },
  not_requested: { cls: "s-neutral", label: "Not requested", icon: null },
};

/** Whole days from today (in India) to a due date: negative when overdue. */
export function daysUntil(due: string, today = new Date()): number {
  const ist = new Date(today.getTime() + 330 * 60_000).toISOString().slice(0, 10);
  return Math.round((Date.parse(due) - Date.parse(ist)) / 86_400_000);
}

/** "Overdue by 12 days", "Due today", "Due in 3 days". */
export function dueText(due: string, today = new Date()): string {
  const n = daysUntil(due, today);
  if (n < 0) return `Overdue by ${-n} day${n === -1 ? "" : "s"}`;
  if (n === 0) return "Due today";
  return `Due in ${n} day${n === 1 ? "" : "s"}`;
}

/** States in which the person still has something to do on the request. */
export const ACTION_STATES: RequestState[] = ["pending", "overdue", "clarification", "recheck"];

/** The financial year as stored ("FY 2026-27"). */
export const fyLabel = (fy: string | null | undefined) => fy ?? "";
