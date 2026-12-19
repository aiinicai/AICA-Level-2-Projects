/**
 * Dashboard numbers (S03, S04). Plain functions over the rows the screens already load, so
 * every number on a card is the count of the rows the card opens, and both are tested.
 */
import { ageDays, isOpen, type ConflictRow } from "./conflicts";
import { readinessFromCounts } from "./engagements";

export interface EngagementCounts {
  status: string; team_size: number; cleared: number; safeguards: number; conflicts: number; clarifications: number; declared: number;
  rechecks?: number;
}

/**
 * Live engagements (draft or active) where someone on the team, EQCR included, has not yet
 * submitted their engagement declaration (pending, overdue or not yet requested), or that have
 * no team yet. "Engagement compliance" on the Admin dashboard counts the others as completed.
 */
export function declarationsPending<T extends EngagementCounts>(engagements: T[]): T[] {
  return engagements.filter((e) => (e.status === "draft" || e.status === "active") && (e.team_size === 0 || e.declared < e.team_size));
}

/** Live engagements (draft or active) whose team is not yet fully cleared: their workspace stays locked. */
export function notCleared<T extends EngagementCounts>(engagements: T[]): T[] {
  return engagements.filter((e) => (e.status === "draft" || e.status === "active") && e.team_size > 0
    && readinessFromCounts(e).tone !== "green");
}

const pct = (n: number, d: number) => (d > 0 ? Math.round((100 * n) / d) : 0);

export function adminKpis(i: {
  people: number; annualSubmitted: number; overdue: number; conflicts: Pick<ConflictRow, "status" | "opened_on">[];
  engagements: EngagementCounts[];
}, now = new Date()) {
  const live = i.engagements.filter((e) => e.status === "draft" || e.status === "active");
  const pendingEngagements = declarationsPending(live).length;
  const completedEngagements = live.length - pendingEngagements;
  const open = i.conflicts.filter((c) => isOpen(c.status));
  return {
    annualPct: pct(i.annualSubmitted, i.people),
    engagementPct: pct(completedEngagements, live.length),
    liveEngagements: live.length,
    completedEngagements,
    pendingEngagements,
    openConflicts: open.length,
    oldestOpenDays: open.reduce((m, c) => Math.max(m, ageDays(c.opened_on, null, now)), 0),
    overdue: i.overdue,
    notCleared: notCleared(i.engagements).length,
  };
}

/** Today's date in India, as stored in declaration_requests.last_reminded_on. */
export function todayIst(now = new Date()): string {
  return new Date(now.getTime() + 330 * 60_000).toISOString().slice(0, 10);
}

/** "May 2026" for "Overrides this month". */
export function monthLabel(now = new Date()): string {
  return new Intl.DateTimeFormat("en-GB", { month: "long", year: "numeric", timeZone: "Asia/Kolkata" }).format(now);
}
