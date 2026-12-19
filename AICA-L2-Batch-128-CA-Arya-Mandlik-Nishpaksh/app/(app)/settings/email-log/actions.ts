"use server";

import { revalidatePath } from "next/cache";
import { createClient } from "@/lib/supabase/server";
import { requirePerson } from "@/lib/session";
import { ruleMessage } from "@/lib/data/directory";
import { outboxLine, runNowAsAdmin } from "@/lib/jobs/admin";

type Result = { ok: true; data: string } | { ok: false; error: string };

export async function resendAction(id: string): Promise<Result> {
  await requirePerson();
  const supabase = await createClient();
  const { error } = await supabase.rpc("email_retry", { p_id: id });
  if (error) return { ok: false, error: ruleMessage(error) };
  return sendQueuedAction();
}

export async function sendQueuedAction(): Promise<Result> {
  try {
    const { run } = await runNowAsAdmin("email_outbox");
    revalidatePath("/settings/email-log");
    const line = outboxLine(run.result as never);
    if (!run.ok) return { ok: false, error: String((run.result as { error?: string }).error ?? "Some emails failed.") };
    return { ok: true, data: line ? `${line[0].toUpperCase()}${line.slice(1)}.` : "Nothing was waiting to be sent." };
  } catch (e) {
    return { ok: false, error: e instanceof Error ? e.message : "Sending failed." };
  }
}
