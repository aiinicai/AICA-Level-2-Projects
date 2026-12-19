/**
 * Email rules (DEVELOPMENT_PLAN §7): who actually receives an email, how it looks, and
 * where its button points. Plain functions, so the Email Log preview and the Graph sender
 * show exactly the same thing, and both are tested.
 */

/** The demo firm's addresses end in .example and cannot receive mail. */
export const DEMO_DOMAIN = /@sahyadriledger\.example$/i;
export const isDemoAddress = (a: string) => DEMO_DOMAIN.test(a.trim()) || /\.example$/i.test(a.trim());

export type DemoHandling = "log_only" | "redirect";

export interface DeliveryPlan {
  /** 'send' to the addresses below, or 'skip' (only demo addresses, kept in the log). */
  action: "send" | "skip";
  to: string[];
  cc: string[];
  bcc: string[];
  /** Demo people the email was meant for (shown in a banner when redirected). */
  demoRecipients: string[];
  note: string | null;
}

/** Above this many people, recipients go in Bcc so nobody sees the whole firm's addresses. */
export const BCC_THRESHOLD = 5;

/**
 * Real addresses get the email. Demo addresses either stay in the log ("log_only") or are
 * collected into one copy for a demo inbox ("redirect", e.g. the Admin's own mailbox).
 */
export function planDelivery(
  email: { to: string[]; cc?: string[] },
  opts: { mailbox: string; demo: DemoHandling; redirectTo?: string | null },
): DeliveryPlan {
  const uniq = (xs: string[]) => [...new Set(xs.map((x) => x.trim().toLowerCase()).filter(Boolean))];
  const to = uniq(email.to);
  const cc = uniq(email.cc ?? []).filter((x) => !to.includes(x));
  const realTo = to.filter((a) => !isDemoAddress(a));
  const realCc = cc.filter((a) => !isDemoAddress(a));
  const demo = [...to, ...cc].filter(isDemoAddress);

  let sendTo = realTo;
  const sendCc = realCc;
  let note: string | null = null;
  if (demo.length) {
    if (opts.demo === "redirect" && opts.redirectTo) {
      const r = opts.redirectTo.trim().toLowerCase();
      if (!sendTo.includes(r) && !sendCc.includes(r)) sendTo = [...sendTo, r];
      note = `Demo copy sent to ${r} for ${demo.length} demo ${demo.length === 1 ? "address" : "addresses"}.`;
    } else {
      note = `${demo.length} demo ${demo.length === 1 ? "address" : "addresses"} kept in the log only.`;
    }
  }
  if (!sendTo.length && !sendCc.length) {
    return { action: "skip", to: [], cc: [], bcc: [], demoRecipients: demo, note: note ?? "No recipients." };
  }
  if (sendTo.length + sendCc.length > BCC_THRESHOLD) {
    return { action: "send", to: [opts.mailbox], cc: [], bcc: [...sendTo, ...sendCc], demoRecipients: demo, note };
  }
  return { action: "send", to: sendTo, cc: sendCc, bcc: [], demoRecipients: demo, note };
}

/** Friendly names of the email templates (Email Log, filters). */
export const TEMPLATE_LABEL: Record<string, string> = {
  annual_request: "Annual request",
  new_joiner_request: "New joiner welcome",
  new_joiner_alert: "New joiner alert",
  engagement_request: "Engagement request",
  engagement_reminder: "Engagement reminder",
  engagement_partner_response: "Engagement Partner response",
  manager_created_engagement: "Engagement created by Manager",
  reminder: "Reminder",
  overdue_reminder: "Overdue reminder",
  escalation_engagement_partner: "Escalation · Engagement Partner",
  escalation_risk_partner: "Escalation · Risk Partner",
  conflict_detected: "Conflict detected",
  clarification_requested: "Clarification request",
  conflict_decision: "Conflict decision",
  recheck_required: "Re-check required",
  override_used: "Override used",
  prospect_created: "Prospect request",
  prospect_reminder: "Prospect reminder",
  prospect_not_cleared: "Prospect not cleared",
  prospect_decision: "Prospect decision",
  prospect_converted: "New client announced",
  leaver_removed: "Leaver removed",
  leaver_alert: "Leaver alert",
  quarterly_prompt: "Quarterly check",
  audit_check_failed: "Audit log check",
  questionnaire_approval: "Questionnaire approval",
  questionnaire_decision: "Questionnaire decision",
  redeclaration_request: "Re-declaration request",
  test: "Test email",
};

export const templateLabel = (t: string) =>
  TEMPLATE_LABEL[t] ?? t.replace(/_/g, " ").replace(/^\w/, (c) => c.toUpperCase());

/** The button an email carries, by what it is about. */
export function emailAction(template: string, entity: string | null, id: string | null): { label: string; path: string } {
  if (entity === "declaration_request" && id) {
    return { label: "Complete my declaration", path: `/my/declarations/request/${id}` };
  }
  if (template === "new_joiner_alert" || template === "leaver_alert") return { label: "Open Users & Roles", path: "/users" };
  if (template === "quarterly_prompt") return { label: "Update my declaration", path: "/my/declarations" };
  if (entity === "questionnaire_version" && id) {
    if (template === "questionnaire_approval") return { label: "Review the changes", path: `/questionnaire-approvals/${id}` };
    return { label: "Open the questionnaire", path: `/compliance/questionnaires/${id}` };
  }
  if (entity === "conflict" && id) return { label: "Open the conflict", path: `/conflicts/${id}` };
  if (entity === "client" && id) {
    if (template === "prospect_converted") return { label: "Review my declarations", path: "/my/declarations" };
    return { label: "Open the prospect", path: `/prospects/${id}` };
  }
  if (entity === "engagement" && id) {
    if (template === "engagement_request" || template === "engagement_reminder") return { label: "Complete my declaration", path: "/my/declarations" };
    return { label: "Open the engagement", path: `/engagements/${id}` };
  }
  return { label: "Open Nishpaksh", path: "/" };
}

const esc = (s: string) =>
  s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");

/** "Dear Rahul," for one person; "Dear colleague," otherwise. */
export function greeting(to: string[], names: Record<string, string>): string {
  if (to.length !== 1) return "Dear colleague,";
  const full = names[to[0].toLowerCase()];
  if (!full) return "Dear colleague,";
  const first = full.replace(/^CA\s+/, "").split(/\s+/)[0];
  return `Dear ${first},`;
}

export interface RenderInput {
  subject: string;
  body: string;
  template: string;
  relatedEntity: string | null;
  relatedId: string | null;
  to: string[];
  names: Record<string, string>;
  appUrl: string;
  firm: { name?: string | null; description?: string | null; city?: string | null };
  /** People the email was meant for when a demo copy is redirected. */
  demoRecipients?: string[];
}

/** The email as HTML (S26 preview: navy header, greeting, text, one button, firm line). */
export function renderEmail(i: RenderInput): string {
  const action = emailAction(i.template, i.relatedEntity, i.relatedId);
  const url = i.appUrl.replace(/\/$/, "") + action.path;
  const firm = [i.firm.name, i.firm.description, i.firm.city].filter(Boolean).join(", ");
  const paras = i.body.split(/\n{2,}/).map((p) => `<p style="margin:0 0 12px">${esc(p).replace(/\n/g, "<br>")}</p>`).join("");
  const demo = i.demoRecipients?.length
    ? `<div style="margin:0 0 16px;padding:10px 14px;border-radius:6px;background:#E7EEFB;color:#1E4FA8;font-size:13px">` +
      `Demo copy. In the live firm this email goes to: ${esc(i.demoRecipients.map((a) => i.names[a.toLowerCase()] ?? a).join(", "))}.</div>`
    : "";
  return `<!doctype html><html><body style="margin:0;padding:24px;background:#F5F7FA;font-family:Inter,Segoe UI,Arial,sans-serif;font-size:14px;line-height:20px;color:#0F1B2D">
<div style="max-width:600px;margin:0 auto;border:1px solid #E2E8F0;border-radius:8px;overflow:hidden;background:#fff">
<div style="background:#1F3A5F;color:#fff;padding:14px 18px;font-weight:700;font-size:16px">Nishpaksh</div>
<div style="padding:18px">${demo}
<p style="margin:0 0 12px">${esc(greeting(i.to, i.names))}</p>${paras}
<p style="margin:16px 0"><a href="${esc(url)}" style="display:inline-block;background:#1F3A5F;color:#fff;text-decoration:none;padding:8px 14px;border-radius:6px;font-weight:600">${esc(action.label)}</a></p>
<p style="margin:16px 0 0;font-size:12px;color:#5B6B7F">${esc(firm || "Nishpaksh")}</p>
</div></div>
<p style="max-width:600px;margin:12px auto 0;font-size:11px;color:#5B6B7F">Sent by Nishpaksh, the firm's independence confirmation system. Please do not reply to this email.</p>
</body></html>`;
}
