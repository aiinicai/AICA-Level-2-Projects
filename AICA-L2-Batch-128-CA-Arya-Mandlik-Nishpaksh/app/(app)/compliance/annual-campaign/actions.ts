"use server";

import { revalidatePath } from "next/cache";
import { createClient } from "@/lib/supabase/server";
import { requirePerson } from "@/lib/session";
import { ruleMessage } from "@/lib/data/directory";
import { flushOutbox, outboxLine, runNowAsAdmin } from "@/lib/jobs/admin";

type Result<T = string> = { ok: true; data: T } | { ok: false; error: string };

/** R27: launch the annual campaign (one request per active person, no duplicates). */
export async function launchCampaignAction(due: string): Promise<Result> {
  await requirePerson();
  if (!/^\d{4}-\d{2}-\d{2}$/.test(due)) return { ok: false, error: "Choose the due date." };
  const supabase = await createClient();
  const { data, error } = await supabase.rpc("launch_annual_campaign", { p_due: due });
  if (error) return { ok: false, error: ruleMessage(error) };
  const out = outboxLine(await flushOutbox());
  revalidatePath("/compliance/annual-campaign");
  const n = data as number;
  return { ok: true, data: n === 0 ? "Everyone already has this year's request; nobody was added." : `Campaign launched: ${n} ${n === 1 ? "person was" : "people were"} asked to declare${out ? ` (${out})` : ""}.` };
}

/** R30 "Run reminders now": the same run the scheduler makes every morning. */
export async function runRemindersAction(): Promise<Result> {
  try {
    const { run, outbox } = await runNowAsAdmin("reminders");
    revalidatePath("/compliance/annual-campaign");
    if (!run.ok) return { ok: false, error: String(run.result.error ?? "The reminder run failed.") };
    const r = run.result as { reminders?: number; escalated_to_engagement_partner?: number; escalated_to_risk_partner?: number };
    const total = (r.reminders ?? 0) + (r.escalated_to_engagement_partner ?? 0) + (r.escalated_to_risk_partner ?? 0);
    const out = outboxLine(outbox);
    if (!total) return { ok: true, data: "Reminder run complete: nobody is due a reminder today (each person gets at most one a day)." };
    return { ok: true, data: `Reminder run complete: ${r.reminders ?? 0} reminders, ${r.escalated_to_engagement_partner ?? 0} escalated to the Engagement Partner, ${r.escalated_to_risk_partner ?? 0} to the Risk Partner${out ? `. ${out}` : ""}.` };
  } catch (e) {
    return { ok: false, error: e instanceof Error ? e.message : "The reminder run failed." };
  }
}

/** "Send reminder" for one person. At most one reminder per request per day (R30). */
export async function remindOneAction(requestId: string, name: string): Promise<Result> {
  await requirePerson();
  const supabase = await createClient();
  const { data, error } = await supabase.rpc("remind_request", { p_request: requestId });
  if (error) return { ok: false, error: ruleMessage(error) };
  if (!data) return { ok: true, data: `${name} was already reminded today.` };
  const out = outboxLine(await flushOutbox());
  revalidatePath("/compliance/annual-campaign");
  return { ok: true, data: `Reminder sent to ${name}${out ? ` (${out})` : ""}.` };
}
