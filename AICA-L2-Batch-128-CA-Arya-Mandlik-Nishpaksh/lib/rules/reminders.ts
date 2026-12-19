/**
 * R30 reminder schedule, as shown on the Annual Campaign and in Settings. The database
 * (private.run_reminders) applies the same settings; this file only describes them.
 */
export interface ReminderSettings {
  at_issue?: boolean;
  days_before_due?: number[];
  on_due_date?: boolean;
  every_days_after_due?: number;
  escalate_engagement_partner_after_days?: number | null;
  escalate_risk_partner_after_days?: number | null;
}

export const DEFAULT_REMINDERS: Required<ReminderSettings> = {
  at_issue: true,
  days_before_due: [7, 2],
  on_due_date: true,
  every_days_after_due: 3,
  escalate_engagement_partner_after_days: 3,
  escalate_risk_partner_after_days: 10,
};

/** Settings with defaults filled in (a missing key means the default; null means switched off). */
export function withDefaults(s: ReminderSettings): Required<ReminderSettings> {
  const has = (k: keyof ReminderSettings) => Object.prototype.hasOwnProperty.call(s, k);
  return {
    at_issue: s.at_issue ?? true,
    days_before_due: has("days_before_due") ? (s.days_before_due ?? []) : DEFAULT_REMINDERS.days_before_due,
    on_due_date: s.on_due_date ?? true,
    every_days_after_due: s.every_days_after_due ?? 3,
    escalate_engagement_partner_after_days: has("escalate_engagement_partner_after_days") ? (s.escalate_engagement_partner_after_days ?? null) : 3,
    escalate_risk_partner_after_days: has("escalate_risk_partner_after_days") ? (s.escalate_risk_partner_after_days ?? null) : 10,
  };
}

export interface ScheduleStep {
  label: string;
  what: string;
  when: string;
  on: boolean;
  escalation: boolean;
}

const D = new Intl.DateTimeFormat("en-GB", { day: "numeric", month: "short", timeZone: "Asia/Kolkata" });
const add = (iso: string, days: number) => new Date(new Date(iso.slice(0, 10) + "T00:00:00Z").getTime() + days * 86_400_000);

/**
 * The steps of the schedule with their dates for a campaign launched on `issued` and due on
 * `due` (either may be null before launch). Switched-off steps keep their place, marked off.
 */
export function reminderSchedule(raw: ReminderSettings, issued: string | null, due: string | null, riskLabel = "Risk Partner"): ScheduleStep[] {
  const s = withDefaults(raw);
  const at = (days: number) => (due ? D.format(add(due, days)) : "");
  const before = [...new Set([...DEFAULT_REMINDERS.days_before_due, ...s.days_before_due])].sort((a, b) => b - a);
  const every = s.every_days_after_due || 3;
  const ep = s.escalate_engagement_partner_after_days ?? 3;
  const rp = s.escalate_risk_partner_after_days ?? 10;
  return [
    { label: "At issue", what: "Request email to everyone", when: issued ? D.format(new Date(issued)) : "On launch", on: s.at_issue, escalation: false },
    ...before.map((n) => ({ label: `${n} days before`, what: "Reminder", when: at(-n), on: s.days_before_due.includes(n), escalation: false })),
    { label: "On due date", what: "Reminder", when: at(0), on: s.on_due_date, escalation: false },
    { label: `Every ${every} days after`, what: "Reminder until submitted",
      when: due ? [1, 2, 3, 4].map((k) => D.format(add(due, k * every)).split(" ")[0]).join(", ") + " " + D.format(add(due, every)).split(" ")[1] + "…" : "",
      on: s.every_days_after_due > 0, escalation: false },
    { label: `+${ep} days`, what: "Escalate to Engagement Partner", when: at(ep), on: s.escalate_engagement_partner_after_days !== null, escalation: true },
    { label: `+${rp} days`, what: `Escalate to ${riskLabel}`, when: at(rp), on: s.escalate_risk_partner_after_days !== null, escalation: true },
  ];
}
