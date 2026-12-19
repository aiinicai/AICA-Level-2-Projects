/**
 * New joiner tracker (Admin dashboard, Arya 15 Dec 2026; R28). For each person added from
 * Microsoft 365 or recently joined: was a declaration sent, did the welcome email go out, and
 * have they declared.
 */
export interface NewJoinerRow {
  user_id: string; name: string; email: string; designation: string | null;
  source: "entra" | "demo"; joined_on: string; added_at: string;
  request_id: string | null; request_kind: "new_joiner" | "annual" | null; sent_at: string | null;
  due_on: string | null; request_status: "pending" | "submitted" | "cancelled" | null;
  last_reminded_on: string | null; submitted_at: string | null;
  email_status: "queued" | "sending" | "sent" | "failed" | "stubbed" | "skipped" | null;
  email_sent_at: string | null; email_error: string | null;
}

export type Tone = "green" | "amber" | "red" | "neutral";
export interface Badge { label: string; cls: string; tone: Tone }

const B = (label: string, cls: string, tone: Tone): Badge => ({ label, cls, tone });

/** Where the declaration stands. */
export function declarationState(r: NewJoinerRow, today: string): Badge {
  if (!r.request_id) return B("Not sent", "s-blocked", "red");
  if (r.request_status === "submitted") return B("Declared", "s-cleared", "green");
  if (r.due_on && r.due_on < today) return B("Overdue", "s-overdue", "red");
  return B("Waiting for declaration", "s-pending", "amber");
}

/** What happened to the welcome email that carries the request. */
export function emailState(r: NewJoinerRow): Badge {
  if (!r.request_id) return B("Not sent", "s-blocked", "red");
  if (r.request_kind === "annual") return B("Annual campaign email", "s-neutral", "neutral");
  switch (r.email_status) {
    case "sent": return B("Sent", "s-cleared", "green");
    case "queued": case "sending": return B("Waiting to send", "s-pending", "amber");
    case "failed": return B("Failed", "s-blocked", "red");
    case "skipped": case "stubbed": return B("Demo address: in Email log only", "s-neutral", "neutral");
    default:
      // Demo people (…@….example) cannot receive mail; the demo seed files their requests without one.
      return r.email.endsWith(".example") ? B("Demo account: no email", "s-neutral", "neutral") : B("No email found", "s-blocked", "red");
  }
}

/** People who need the Admin's attention come first. */
export function needsAttention(r: NewJoinerRow, today: string): boolean {
  return declarationState(r, today).tone === "red" || emailState(r).tone === "red";
}

export function sourceLabel(source: NewJoinerRow["source"]): string {
  return source === "entra" ? "Microsoft 365" : "Added in Nishpaksh";
}
