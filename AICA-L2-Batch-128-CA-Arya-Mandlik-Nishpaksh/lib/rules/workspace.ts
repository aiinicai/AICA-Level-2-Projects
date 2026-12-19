/**
 * Plain-language reasons for an Audit Workspace block (R1–R4, screen S20). The checks
 * themselves run in the database (private.clearance); this file only words the result.
 */

export interface ClearanceReason {
  code: string; // annual_missing | annual_overdue | annual_pending | pending | overdue | conflict | clarification | disqualified | recheck | not_requested
  fy?: string; due_on?: string | null; request_id?: string | null; new_joiner?: boolean;
  conflict_id?: string | null; source?: string | null; company?: string | null; question?: string | null; client?: string | null;
  recheck_reason?: string | null;
}

export interface Clearance {
  status: "granted" | "override" | "blocked" | "not_member" | "unknown_engagement";
  reasons: ClearanceReason[];
  override_reason?: string; override_by?: string; override_at?: string;
}

export interface Explained {
  /** "Your engagement declaration has a conflict under review: …" */
  why: string[];
  /** Numbered next steps. */
  next: string[];
  /** The main button: where to go to fix it. */
  action: { label: string; href: string } | null;
  /** True when the annual declaration is the blocker (blocks every engagement). */
  annual: boolean;
}

const DATE = new Intl.DateTimeFormat("en-GB", { day: "numeric", month: "short", year: "numeric", timeZone: "Asia/Kolkata" });
const fmt = (d: string | null | undefined) => (d ? DATE.format(new Date(d)) : "");

export function explain(c: Clearance, ep: string): Explained {
  const why: string[] = [];
  const next: string[] = [];
  let action: Explained["action"] = null;
  let annual = false;
  for (const r of c.reasons) {
    switch (r.code) {
      case "annual_missing":
        annual = true;
        why.push(`You have no annual declaration for ${r.fy}.`);
        next.push("Ask the Admin to send you the annual declaration request.");
        break;
      case "annual_overdue":
      case "annual_pending":
        annual = true;
        why.push(r.code === "annual_overdue"
          ? `Your ${r.new_joiner ? "new joiner" : "annual"} declaration for ${r.fy} is overdue. It was due on ${fmt(r.due_on)}.`
          : `Your ${r.new_joiner ? "new joiner" : "annual"} declaration for ${r.fy} is not submitted yet. It is due on ${fmt(r.due_on)}.`);
        next.push("Complete and submit your annual declaration. Access returns once it is cleared.");
        if (r.code === "annual_overdue") next.push("Your Engagement Partner and the Risk Partner have been told it is overdue.");
        if (r.request_id) action = { label: "Complete now", href: `/my/declarations/request/${r.request_id}` };
        break;
      case "conflict":
        why.push(r.source === "holding" && r.company
          ? `Your engagement declaration has a conflict under review: a holding in ${r.company} matches this audit client.`
          : `Your declaration has a conflict under review${r.question ? ` (your answer to question ${r.question})` : ""} concerning ${r.client}.`);
        next.push(`${ep} (Engagement Partner) will decide: clarification, safeguards, divestment or disqualification.`);
        if (r.source === "holding") next.push("If you have sold or plan to sell the shares, mark the holding as sold and upload proof.");
        break;
      case "clarification":
        why.push(`The reviewer has asked you a question about your declaration concerning ${r.client}.`);
        next.push("Answer the question and resubmit your declaration. The reviewer then decides.");
        if (r.request_id) action ??= { label: "Answer now", href: `/my/declarations/request/${r.request_id}` };
        break;
      case "disqualified":
        why.push(`You were disqualified from work for ${r.client} because of a conflict.`);
        next.push("Speak to the Engagement Partner or the Risk Partner if you think this is wrong.");
        break;
      case "recheck":
        why.push(`Your clearance must be re-confirmed: ${r.recheck_reason ?? "your circumstances changed"}.`);
        next.push("Open your engagement declaration, check your answers and resubmit.");
        if (r.request_id) action ??= { label: "Re-confirm now", href: `/my/declarations/request/${r.request_id}` };
        break;
      case "pending":
      case "overdue":
        why.push(r.code === "overdue"
          ? `Your engagement declaration is overdue. It was due on ${fmt(r.due_on)}.`
          : `Your engagement declaration is not submitted yet${r.due_on ? `. It is due on ${fmt(r.due_on)}` : ""}.`);
        next.push("Complete and submit your engagement declaration. Access opens once you are cleared.");
        if (r.request_id) action ??= { label: "Complete now", href: `/my/declarations/request/${r.request_id}` };
        break;
      case "not_requested":
        why.push("You have not been asked for an engagement declaration yet.");
        next.push(`Ask ${ep} to issue declaration requests for the team.`);
        break;
    }
  }
  return { why, next, action, annual };
}
