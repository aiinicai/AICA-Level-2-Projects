import { fmtDate } from "@/lib/format";

export type DigestTask = { title: string; internal_deadline: string | null };
/** WhatsApp-style morning digest text for one person. */
export function digestText(firstName: string, tasks: DigestTask[]) {
  if (tasks.length === 0) return `Good morning ${firstName}, you have no open tasks due today. Have a good day!`;
  const lines = tasks.map((t, i) => `${i + 1}) ${t.title} due ${fmtDate(t.internal_deadline)}`);
  return `Good morning ${firstName}, your tasks today:\n${lines.join("\n")}`;
}
export const firstName = (full: string) => full.replace(/^CA\s+/, "").split(/\s+/)[0] ?? full;
