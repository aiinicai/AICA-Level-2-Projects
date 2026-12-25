import { addDays, dow } from "./format";

export type CTask = { id: string; title: string; team_id: string | null; assignee_id: string | null; status: string; internal_deadline: string | null; standard_hours: number; fee: number; completed_at: string | null };
export type CEntry = { task_id: string | null; staff_id: string; minutes: number | null; day: string };

export const isWorkingDay = (d: string, holidays: Set<string>) => dow(d) !== 0 && !holidays.has(d);

export function workingDaysBetween(from: string, to: string, holidays: Set<string>) {
  const out: string[] = [];
  for (let d = from; d <= to; d = addDays(d, 1)) if (isWorkingDay(d, holidays)) out.push(d);
  return out;
}

/** Spread each open task's remaining hours evenly over working days from today to its deadline (overdue work lands on today). */
export function plannedLoad(tasks: CTask[], loggedByTask: Map<string, number>, today: string, days: string[], holidays: Set<string>) {
  const load = new Map<string, number>(); // `${staff}|${day}` -> hours
  for (const t of tasks) {
    if (!t.assignee_id || t.status === "done") continue;
    const remaining = Math.max(0, Number(t.standard_hours) - (loggedByTask.get(t.id) ?? 0) / 60);
    if (remaining <= 0) continue;
    const end = t.internal_deadline && t.internal_deadline > today ? t.internal_deadline : today;
    const span = workingDaysBetween(today, end, holidays);
    const spread = span.length ? span : [today];
    const per = remaining / spread.length;
    for (const d of spread) if (days.includes(d)) load.set(`${t.assignee_id}|${d}`, (load.get(`${t.assignee_id}|${d}`) ?? 0) + per);
  }
  return load;
}

export function onTimePct(tasks: CTask[], monthPrefix: string) {
  const done = tasks.filter((t) => t.status === "done" && t.completed_at?.startsWith(monthPrefix) && t.internal_deadline);
  if (!done.length) return null;
  return Math.round((done.filter((t) => t.completed_at!.slice(0, 10) <= t.internal_deadline!).length / done.length) * 100);
}
