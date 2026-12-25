export type PlanTask = { id: string; standard_hours: number; logged_hours: number; internal_deadline: string | null };
export type PlanRow<T> = { task: T; remaining: number; planned: number };

/** Hours available today = working hours − leave hours − hours already logged (never below 0). */
export function availableToday(workingHours: number, leaveHours: number, loggedHours: number) {
  return Math.max(0, workingHours - leaveHours - loggedHours);
}

/** Fill the day in deadline order (overdue first, no deadline last); each task gets min(remaining, hours left). */
export function planDay<T extends PlanTask>(tasks: T[], available: number) {
  const sorted = [...tasks].sort((a, b) => (a.internal_deadline ?? "9999").localeCompare(b.internal_deadline ?? "9999"));
  let left = available;
  const planned: PlanRow<T>[] = [];
  const rest: PlanRow<T>[] = [];
  for (const task of sorted) {
    const remaining = Math.max(0, task.standard_hours - task.logged_hours);
    if (remaining <= 0) continue;
    const p = Math.min(remaining, left);
    if (p > 0) { planned.push({ task, remaining, planned: p }); left -= p; } else rest.push({ task, remaining, planned: 0 });
  }
  return { planned, rest, total: available - left };
}

export function freeTone(h: number) {
  return h > 8 ? "bg-emerald-100 text-emerald-800" : h >= 0 ? "bg-amber-100 text-amber-800" : "bg-red-100 text-red-700";
}
