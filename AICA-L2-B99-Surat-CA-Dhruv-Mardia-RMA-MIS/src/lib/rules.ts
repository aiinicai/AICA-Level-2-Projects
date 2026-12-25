/** Business rules shared by pages; kept pure so they are unit-tested in src/test/rules.test.ts. */

export type Badge = { label: string; cls: string };
/** Activity-match badge: green ≥80, amber 50–79, red <50, grey for field work or no data. */
export function matchBadge(match: number | null | undefined, isField: boolean): Badge {
  if (isField) return { label: "Field", cls: "bg-slate-100 text-slate-700" };
  if (match == null) return { label: "No data", cls: "bg-slate-100 text-slate-500" };
  const m = Math.round(match);
  if (m >= 80) return { label: `${m}%`, cls: "bg-emerald-50 text-emerald-800" };
  if (m >= 50) return { label: `${m}%`, cls: "bg-amber-50 text-amber-800" };
  return { label: `${m}%`, cls: "bg-red-50 text-red-700" };
}

export const LEAVE_QUOTA = { CL: 8, SL: 6, EL: 15 } as const;
export type LeaveType = keyof typeof LEAVE_QUOTA;
/** Remaining leave per type for a calendar year, counting approved and pending requests that start in that year. */
export function leaveBalances(reqs: { leave_type: string; days: number; status: string; from_date: string }[], year: number) {
  const used: Record<LeaveType, number> = { CL: 0, SL: 0, EL: 0 };
  for (const r of reqs) {
    if (r.status === "rejected" || !r.from_date.startsWith(String(year))) continue;
    if (r.leave_type in used) used[r.leave_type as LeaveType] += Number(r.days);
  }
  return (Object.keys(LEAVE_QUOTA) as LeaveType[]).map((t) => ({ type: t, quota: LEAVE_QUOTA[t], used: used[t], left: LEAVE_QUOTA[t] - used[t] }));
}

export function band(total: number) {
  if (total >= 85) return "Outstanding";
  if (total >= 70) return "Good";
  if (total >= 55) return "Needs support";
  return "Review meeting";
}
export const BAND_CLASS: Record<string, string> = {
  Outstanding: "bg-emerald-50 text-emerald-800", Good: "bg-teal-50 text-teal-800",
  "Needs support": "bg-amber-50 text-amber-800", "Review meeting": "bg-red-50 text-red-700",
};

export type Weights = { on_time: number; efficiency: number; quality: number; productive: number; rating: number };
export const weightsTotal = (w: Weights) => w.on_time + w.efficiency + w.quality + w.productive + w.rating;

/** Margin flag: below 20% means the fee should be revised. */
export function margin(fee: number, cost: number) {
  const m = fee - cost;
  const pct = fee > 0 ? (m / fee) * 100 : cost > 0 ? -100 : 0;
  return { margin: m, pct, revise: pct < 20 };
}

/** Live status from the latest activity sample and today's attendance. */
export function liveStatus(o: { onLeave: boolean; field: boolean; lastTs: string | null; lastActive: boolean; now: number }) {
  if (o.onLeave) return "On leave";
  if (o.field) return "Field";
  if (!o.lastTs || o.now - new Date(o.lastTs).getTime() > 15 * 60_000) return "Offline";
  return o.lastActive ? "Active" : "Idle";
}
