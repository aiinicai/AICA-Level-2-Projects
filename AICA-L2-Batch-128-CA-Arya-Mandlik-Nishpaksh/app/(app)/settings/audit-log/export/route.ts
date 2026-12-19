import { type NextRequest } from "next/server";
import { canOpen } from "@/lib/rules/navigation";
import { getCurrentPerson } from "@/lib/session";
import { auditLookups, loadAudit } from "@/lib/data/audit";
import { ENTITY_LABEL, RANGES, auditCsv, type AuditFilter } from "@/lib/rules/audit";
import { toCsv } from "@/lib/rules/reports";
import { download, logExport } from "@/lib/reports/log";

/** CSV of the audit log with the screen's filters (S27 "Export"); the export itself is logged. */
export async function GET(req: NextRequest) {
  const me = await getCurrentPerson();
  if (!me || !canOpen(me, "/settings/audit-log")) return new Response("Not found", { status: 404 });
  const f = Object.fromEntries(req.nextUrl.searchParams) as AuditFilter;
  const [lk, { entries }] = await Promise.all([auditLookups(), loadAudit(f, 20000)]);
  const summary = [
    RANGES.find(([v]) => v === (f.range ?? "30"))?.[1] ?? "Last 30 days",
    f.actor && f.actor !== "all" ? `actor ${f.actor === "system" ? "System" : lk.people.get(f.actor) ?? "one person"}` : null,
    f.entity && f.entity !== "all" ? ENTITY_LABEL[f.entity] ?? f.entity : null,
    f.person && f.person !== "all" ? lk.people.get(f.person) : null,
    f.client && f.client !== "all" ? lk.clients.get(f.client) : null,
    f.engagement && f.engagement !== "all" ? lk.engagements.get(f.engagement) : null,
    `${entries.length} entries`,
  ].filter(Boolean).join(" · ");
  const err = await logExport("audit_log", { ...f }, summary);
  if (err) return new Response(err, { status: 403 });
  return download(auditCsv(entries, lk, toCsv), "text/csv; charset=utf-8", `nishpaksh-audit-log-${new Date().toISOString().slice(0, 10)}.csv`);
}
