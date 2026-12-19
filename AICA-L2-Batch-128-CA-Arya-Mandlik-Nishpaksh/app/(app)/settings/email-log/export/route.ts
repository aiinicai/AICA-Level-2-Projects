import { type NextRequest } from "next/server";
import { canOpen } from "@/lib/rules/navigation";
import { getCurrentPerson } from "@/lib/session";
import { templateLabel } from "@/lib/rules/email";
import { RANGES } from "@/lib/rules/audit";
import { toCsv } from "@/lib/rules/reports";
import { loadEmails, type EmailFilter } from "@/lib/data/email-log";
import { auditLookups } from "@/lib/data/audit";
import { download, logExport } from "@/lib/reports/log";

/** CSV of the email log (S26 "Export") with the screen's filters, newest first; the export is logged. */
export async function GET(req: NextRequest) {
  const person = await getCurrentPerson();
  if (!person || !canOpen(person, "/settings/email-log")) return new Response("Not found", { status: 404 });
  const f = Object.fromEntries(req.nextUrl.searchParams) as EmailFilter;
  const [{ rows }, lk] = await Promise.all([loadEmails(f, 20000), auditLookups()]);
  const pick = (v: string | undefined, m: Map<string, string>) => (v && v !== "all" ? m.get(v) : null);
  const summary = [
    RANGES.find(([v]) => v === (f.range ?? "all"))?.[1] ?? "All time",
    f.template && f.template !== "all" ? templateLabel(f.template) : null,
    f.status && f.status !== "all" ? f.status.replace("_", " ") : null,
    pick(f.person, lk.people), pick(f.client, lk.clients), pick(f.engagement, lk.engagements),
    f.q ? `“${f.q}”` : null, `${rows.length} emails`,
  ].filter(Boolean).join(" · ");
  const err = await logExport("email_log", { ...f }, summary);
  if (err) return new Response(err, { status: 403 });
  const csv = toCsv(
    ["Created (UTC)", "Sent (UTC)", "To", "Cc", "Subject", "Template", "Related record", "Status", "Delivered to", "Note", "Error"],
    rows.map((e) => [e.created_at, e.sent_at, (e.to_addresses ?? []).join("; "), (e.cc_addresses ?? []).join("; "), e.subject, templateLabel(e.template),
      [e.related_entity, e.related_id].filter(Boolean).join(" "), e.status, e.delivered_to, e.delivery_note, e.error]),
  );
  return download(csv, "text/csv; charset=utf-8", `nishpaksh-email-log-${new Date().toISOString().slice(0, 10)}.csv`);
}
