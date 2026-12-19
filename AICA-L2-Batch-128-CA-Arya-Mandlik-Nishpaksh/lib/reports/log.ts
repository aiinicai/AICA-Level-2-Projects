import "server-only";
import { createClient } from "@/lib/supabase/server";
import type { ReportKey } from "@/lib/rules/reports";

/** Record an export in report_exports ("Every export is logged", S25). Refuses if not allowed. */
export async function logExport(report: ReportKey, filters: Record<string, unknown>, summary: string): Promise<string | null> {
  const supabase = await createClient();
  const clean = Object.fromEntries(Object.entries(filters).filter(([, v]) => v !== undefined && v !== null && v !== "" && v !== "all"));
  const { error } = await supabase.rpc("log_report_export", { p_report: report, p_filters: clean, p_summary: summary });
  return error ? error.message : null;
}

export const download = (body: Uint8Array | string, type: string, filename: string) =>
  new Response(typeof body === "string" ? "﻿" + body : new Uint8Array(body), {
    headers: { "Content-Type": type, "Content-Disposition": `attachment; filename="${filename}"`, "Cache-Control": "private, no-store" },
  });
