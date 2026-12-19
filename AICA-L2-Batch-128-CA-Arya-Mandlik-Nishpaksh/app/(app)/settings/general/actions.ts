"use server";

import { readFile } from "node:fs/promises";
import { join } from "node:path";
import { revalidatePath } from "next/cache";
import { redirect } from "next/navigation";
import { parseNseEquityList } from "@/lib/isin/parse-nse";
import { createClient } from "@/lib/supabase/server";
import { requirePerson } from "@/lib/session";
import { ruleMessage } from "@/lib/data/directory";
import { isJobName } from "@/lib/jobs/run";
import { outboxLine, runNowAsAdmin } from "@/lib/jobs/admin";

/**
 * Loads the bundled NSE equity list (data/EQUITY_L.csv) into the ISIN master.
 * The database function itself refuses anyone who is not an active Admin and writes
 * one audit_log row for the load.
 */
export async function loadNseList() {
  const person = await requirePerson();
  if (person.firm_role !== "admin") redirect("/settings/general?isin=forbidden");

  const csv = await readFile(join(process.cwd(), "data", "EQUITY_L.csv"), "utf8");
  const rows = parseNseEquityList(csv);
  const supabase = await createClient();
  const { data, error } = await supabase.rpc("load_isin_master", { p_rows: rows });
  if (error) redirect("/settings/general?isin=failed");
  revalidatePath("/settings/general");
  const r = data as { added: number; total: number };
  redirect(`/settings/general?isin=ok&added=${r.added}&total=${r.total}`);
}

type Result = { ok: true; data: string } | { ok: false; error: string };

/** Save Settings (S28). The database checks every value and records the change in the audit log. */
export async function saveSettingsAction(p: Record<string, unknown>): Promise<Result> {
  await requirePerson();
  const supabase = await createClient();
  const { error } = await supabase.rpc("save_settings", { p });
  if (error) return { ok: false, error: ruleMessage(error) };
  revalidatePath("/", "layout");
  return { ok: true, data: "Settings saved. They apply from the next run." };
}

const JOB_DONE: Record<string, (r: Record<string, unknown>) => string> = {
  reminders: (r) => `Reminders and escalations: ${r.reminders ?? 0} reminders, ${r.escalated_to_engagement_partner ?? 0} escalated to the Engagement Partner, ${r.escalated_to_risk_partner ?? 0} to the Risk Partner`,
  entra_sync: (r) => `Microsoft 365 sync: ${r.found ?? 0} accounts checked, ${(r.new_joiners as string[] | undefined)?.length ?? 0} new joiners, ${(r.leavers as string[] | undefined)?.length ?? 0} leavers`,
  quarterly_prompt: (r) => r.sent ? `Quarterly prompt sent for ${r.quarter} to ${r.recipients} people` : `Quarterly prompt not sent: ${r.reason}`,
  holdings_match: (r) => `Holdings match: ${r.people_checked ?? 0} people checked, ${r.new_conflicts ?? 0} new conflicts`,
  audit_check: (r) => r.ok ? `Audit log check passed (${r.entries} entries, locks in place)` : "Audit log check FAILED: the Admin and Risk Partner were emailed",
  email_outbox: (r) => outboxLine(r as never) || "Nothing was waiting to be sent",
};

export async function runJobAction(job: string): Promise<Result> {
  if (!isJobName(job)) return { ok: false, error: "Unknown job." };
  try {
    const { run, outbox } = await runNowAsAdmin(job, { force: true });
    revalidatePath("/settings/general");
    if (!run.ok) return { ok: false, error: String(run.result.error ?? "The job failed.") };
    const out = outboxLine(outbox);
    return { ok: true, data: JOB_DONE[job](run.result) + (out ? `. ${out}.` : ".") };
  } catch (e) {
    return { ok: false, error: e instanceof Error ? e.message : "The job failed." };
  }
}
