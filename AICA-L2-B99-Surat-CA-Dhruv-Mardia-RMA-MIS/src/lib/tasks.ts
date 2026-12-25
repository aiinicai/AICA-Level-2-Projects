import type { Database } from "@/integrations/supabase/types";
import { addDays } from "./format";

export type TaskStatus = Database["public"]["Enums"]["task_status"];
export const STATUSES: TaskStatus[] = ["in_queue", "allocated", "in_progress", "review", "rework", "done"];
export const STATUS_LABEL: Record<TaskStatus, string> = {
  created: "Created", in_queue: "In queue", allocated: "Allocated", in_progress: "In progress",
  review: "Review", rework: "Rework", done: "Done",
};
export const STATUS_CLASS: Record<TaskStatus, string> = {
  created: "bg-slate-100 text-slate-700", in_queue: "bg-slate-100 text-slate-700",
  allocated: "bg-teal-50 text-teal-800", in_progress: "bg-sky-50 text-sky-800",
  review: "bg-amber-50 text-amber-800", rework: "bg-orange-50 text-orange-800", done: "bg-emerald-50 text-emerald-800",
};

/** Which status moves a user may make. Staff: start or submit only. Heads/partners: anything. */
export function canMoveTo(isManager: boolean, from: TaskStatus, to: TaskStatus) {
  if (from === to) return false;
  if (isManager) return true;
  return to === "in_progress" || to === "review";
}

export type Bucket = "Overdue" | "Today" | "This week" | "Later";
export function bucketFor(deadline: string | null, status: TaskStatus, today: string): Bucket {
  if (!deadline) return "Later";
  if (deadline < today && status !== "done") return "Overdue";
  if (deadline === today) return "Today";
  if (deadline <= addDays(today, 7 - ((new Date(today + "T00:00:00Z").getUTCDay() + 6) % 7) - 1)) return "This week";
  return "Later";
}
export const isOverdue = (deadline: string | null, status: TaskStatus, today: string) =>
  !!deadline && deadline < today && status !== "done";
