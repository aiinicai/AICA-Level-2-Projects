"use server";

import { revalidatePath } from "next/cache";
import { createClient } from "@/lib/supabase/server";
import { requirePerson } from "@/lib/session";
import { ruleMessage } from "@/lib/data/directory";
import { flushOutbox, outboxLine } from "@/lib/jobs/admin";

type Result = { ok: true; data: string } | { ok: false; error: string };

/**
 * "Send reminder", "Remind" and "Remind selected" on the dashboards. Each reminder is checked in
 * the database: the Admin and Risk Partner may remind anyone, partners and managers their own
 * teams, and nobody is reminded twice on one day (R30).
 */
export async function remindAction(requestIds: string[]): Promise<Result> {
  await requirePerson();
  const ids = [...new Set(requestIds)].slice(0, 200);
  if (!ids.length) return { ok: false, error: "Choose at least one person to remind." };
  const supabase = await createClient();
  let sent = 0, already = 0;
  const errors: string[] = [];
  for (const id of ids) {
    const { data, error } = await supabase.rpc("remind_request", { p_request: id });
    if (error) errors.push(ruleMessage(error));
    else if (data) sent++;
    else already++;
  }
  if (!sent && !already && errors.length) return { ok: false, error: errors[0] };
  const out = sent ? outboxLine(await flushOutbox()) : "";
  revalidatePath("/dashboard");
  const parts = [`Reminder sent to ${sent} ${sent === 1 ? "person" : "people"}`];
  if (already) parts.push(`${already} already reminded today`);
  if (errors.length) parts.push(`${errors.length} not allowed`);
  return { ok: true, data: parts.join("; ") + (out ? ` (${out})` : "") + "." };
}
