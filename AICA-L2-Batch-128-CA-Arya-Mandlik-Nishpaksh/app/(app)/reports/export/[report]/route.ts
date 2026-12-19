import { type NextRequest } from "next/server";
import { zipSync, strToU8 } from "fflate";
import { createClient } from "@/lib/supabase/server";
import { canOpen } from "@/lib/rules/navigation";
import { getCurrentPerson, getSettings } from "@/lib/session";
import { financialYearLabel } from "@/lib/rules/financial-year";
import { loadConflicts } from "@/lib/data/conflicts";
import { auditLookups, loadAudit } from "@/lib/data/audit";
import { filterConflicts, type ConflictRow } from "@/lib/rules/conflicts";
import { auditCsv } from "@/lib/rules/audit";
import { REPORTS, filterSummary, fyRange, isReportKey, slug, toCsv, type ReportFilters } from "@/lib/rules/reports";
import { certificatePdf, type CertificateData, type Letterhead } from "@/lib/pdf/certificate";
import { XLSX, addComplianceSheets, addConflictSheet, engagementPackPdf, workbook, type ComplianceData, type EngagementPack } from "@/lib/reports/files";
import { download, logExport } from "@/lib/reports/log";

export const runtime = "nodejs";
export const maxDuration = 60;

const UUID = /^[0-9a-f-]{36}$/i;
const id = (v: string | null) => (v && UUID.test(v) ? v : undefined);

/** Conflicts open at any time during the financial year, for the chosen partner and client. */
function conflictsFor(rows: ConflictRow[], f: ReportFilters): ConflictRow[] {
  const r = f.fy ? fyRange(f.fy) : null;
  return filterConflicts(rows, { status: "all", partner: f.partner, client: f.client })
    .filter((k) => !r || (k.opened_on.slice(0, 10) <= r.to && (!k.closed_on || k.closed_on.slice(0, 10) >= r.from)));
}

/**
 * Reports & exports (S25). Every file is built from database functions that apply who may
 * see what (Admin and Risk Partner: the firm; a partner: engagements they lead or review),
 * and every export is written to the export log first.
 */
export async function GET(req: NextRequest, { params }: { params: Promise<{ report: string }> }) {
  const me = await getCurrentPerson();
  if (!me || !(canOpen(me, "/reports") || canOpen(me, "/compliance/reports"))) return new Response("Not found", { status: 404 });
  const { report } = await params;
  if (!isReportKey(report) || report === "audit_log" || report === "email_log") return new Response("Not found", { status: 404 });
  const sp = req.nextUrl.searchParams;
  const fy = /^FY \d{4}-\d{2}$/.test(sp.get("fy") ?? "") ? sp.get("fy")! : undefined;
  const f: ReportFilters = { fy, partner: id(sp.get("partner")), client: id(sp.get("client")), engagement: id(sp.get("engagement")) };
  const supabase = await createClient();
  const [{ data: pn }, { data: cn }] = await Promise.all([
    f.partner ? supabase.from("profiles").select("full_name").eq("id", f.partner).maybeSingle() : Promise.resolve({ data: null }),
    f.client ? supabase.from("clients").select("name").eq("id", f.client).maybeSingle() : Promise.resolve({ data: null }),
  ]);
  const settings = await getSettings();
  const letterhead: Letterhead = {
    firmName: settings.firmName, firmDescription: settings.firmDescription, firmCity: settings.firmCity,
    disclaimer: settings.disclaimer,
  };
  const date = new Date().toISOString().slice(0, 10);
  const fail = (msg: string, status = 400) => new Response(msg, { status, headers: { "Content-Type": "text/plain; charset=utf-8" } });

  if (report === "engagement_pack") {
    if (!f.engagement) return fail("Choose an engagement first.");
    const { data, error } = await supabase.rpc("engagement_pack", { p_engagement: f.engagement });
    if (error || !data) return fail(error?.message ?? "This engagement could not be loaded.", 403);
    const pack = data as EngagementPack;
    const err = await logExport(report, f, `${pack.engagement.code} · ${pack.client.name}`);
    if (err) return fail(err, 403);
    const pdf = await engagementPackPdf(pack, letterhead, me.full_name);
    return download(pdf, "application/pdf", `${pack.engagement.code}-independence-pack-${date}.pdf`);
  }

  const summary = filterSummary(f, { partner: pn?.full_name, client: cn?.name });
  const compliance = async () => {
    const { data, error } = await supabase.rpc("report_compliance", { p_fy: f.fy ?? null, p_partner: f.partner ?? null, p_client: f.client ?? null });
    if (error) throw new Error(error.message);
    return data as ComplianceData;
  };

  try {
    if (report === "compliance_register") {
      const d = await compliance();
      const err = await logExport(report, f, `${summary} · ${d.annual.length} people, ${d.engagements.length} engagement places`);
      if (err) return fail(err, 403);
      const buf = await workbook((wb) => addComplianceSheets(wb, d));
      return download(buf, XLSX, `nishpaksh-compliance-register-${slug(d.fy)}-${date}.xlsx`);
    }
    if (report === "conflict_register") {
      const rows = conflictsFor(await loadConflicts(), f);
      const err = await logExport(report, f, `${summary} · ${rows.length} conflicts`);
      if (err) return fail(err, 403);
      const buf = await workbook((wb) => addConflictSheet(wb, rows));
      return download(buf, XLSX, `nishpaksh-conflict-register-${slug(f.fy ?? "all-years")}-${date}.xlsx`);
    }

    // Peer review export: registers, audit log (Admin / Risk Partner) and every certificate in scope.
    const fyUsed = f.fy ?? financialYearLabel(new Date());
    const [d, conflicts, { data: ids, error: idErr }] = await Promise.all([
      compliance(), loadConflicts(),
      supabase.rpc("report_certificates", { p_fy: fyUsed, p_partner: f.partner ?? null, p_client: f.client ?? null }),
    ]);
    if (idErr) return fail(idErr.message, 403);
    const certIds = ((ids ?? []) as (string | { report_certificates: string })[]).map((x) => (typeof x === "string" ? x : x.report_certificates));
    const conflictRows = conflictsFor(conflicts, { ...f, fy: fyUsed });
    const canAudit = canOpen(me, "/settings/audit-log") || me.is_risk_partner;
    const err = await logExport(report, { ...f, fy: fyUsed }, `${summary} · ${certIds.length} certificates`);
    if (err) return fail(err, 403);

    const files: Record<string, Uint8Array> = {};
    files["1-firm-compliance-register.xlsx"] = new Uint8Array(await workbook((wb) => addComplianceSheets(wb, d)));
    files["2-conflict-register.xlsx"] = new Uint8Array(await workbook((wb) => addConflictSheet(wb, conflictRows)));
    if (canAudit) {
      const range = fyRange(fyUsed)!;
      const [lk, { entries }] = await Promise.all([auditLookups(), loadAudit({}, 50000, range)]);
      files["3-audit-log.csv"] = strToU8("﻿" + auditCsv(entries, lk, toCsv));
    }
    const index: unknown[][] = [];
    for (let i = 0; i < certIds.length; i += 4) {
      const batch = await Promise.all(certIds.slice(i, i + 4).map(async (cid) => {
        const { data } = await supabase.rpc("certificate_view", { p_declaration: cid });
        if (!data) return null;
        const c = data as CertificateData;
        return { c, pdf: await certificatePdf(c, letterhead) };
      }));
      for (const b of batch) {
        if (!b) continue;
        files[`certificates/${b.c.certificate_id}.pdf`] = new Uint8Array(b.pdf);
        index.push([b.c.certificate_id, b.c.person_detail.name, b.c.request.kind, b.c.engagement_detail?.code ?? b.c.client ?? "", b.c.declaration.submitted_at, b.c.status_now, b.c.declaration.sha256]);
      }
    }
    files["certificates/index.csv"] = strToU8("﻿" + toCsv(["Certificate ID", "Person", "Declaration", "Engagement / client", "Filed (UTC)", "Status now", "SHA-256"], index));
    files["README.txt"] = strToU8([
      `${REPORTS.peer_review.title} – ${settings.firmName}`,
      `Generated ${new Date().toISOString()} by ${me.full_name} through Nishpaksh.`,
      `Filters: ${summary.replace(/^All years/, fyUsed)}`,
      "",
      "1-firm-compliance-register.xlsx  Annual and engagement declaration status for every person in scope.",
      "2-conflict-register.xlsx         Conflicts open at any time in the year, with decisions and safeguards.",
      canAudit ? "3-audit-log.csv                  Every change recorded in the year, with its SHA-256 chain fingerprint." : "(The audit log is included only when the Admin or the Risk Partner exports.)",
      `certificates/                    ${index.length} certificate PDFs and index.csv.`,
      "",
      settings.disclaimer,
    ].join("\r\n"));
    const zip = zipSync(files, { level: 6 });
    return download(zip, "application/zip", `nishpaksh-peer-review-${slug(fyUsed)}-${date}.zip`);
  } catch (e) {
    return fail(e instanceof Error ? e.message : "The export failed.", 500);
  }
}
