"use server";

import { revalidatePath } from "next/cache";
import { createClient } from "@/lib/supabase/server";
import { requirePerson } from "@/lib/session";
import { ruleMessage } from "@/lib/data/directory";
import { flushOutbox } from "@/lib/jobs/admin";
import type { DraftSection } from "@/lib/rules/questionnaire-admin";
import { toPayload } from "@/lib/rules/questionnaire-admin";

type Result<T = string> = { ok: true; data: T } | { ok: false; error: string };

/** Open the draft of the next version (a copy of the published one), or the one already open. */
export async function startDraftAction(kind: string): Promise<Result> {
  await requirePerson();
  const supabase = await createClient();
  const { data, error } = await supabase.rpc("start_questionnaire_draft", { p_kind: kind });
  if (error) return { ok: false, error: ruleMessage(error) };
  revalidatePath("/compliance/questionnaires");
  return { ok: true, data: data as string };
}

export async function saveDraftAction(versionId: string, sections: DraftSection[], requires: boolean, note: string): Promise<Result> {
  await requirePerson();
  const supabase = await createClient();
  const { error } = await supabase.rpc("save_questionnaire_draft", {
    p_version: versionId, p_sections: toPayload(sections), p_requires: requires, p_note: note,
  });
  if (error) return { ok: false, error: ruleMessage(error) };
  revalidatePath(`/compliance/questionnaires/${versionId}`);
  return { ok: true, data: "Draft saved." };
}

/** Save, then send to the Risk Partner (R31). */
export async function submitDraftAction(versionId: string, sections: DraftSection[], requires: boolean, note: string): Promise<Result> {
  const saved = await saveDraftAction(versionId, sections, requires, note);
  if (!saved.ok) return saved;
  const supabase = await createClient();
  const { error } = await supabase.rpc("submit_questionnaire_version", { p_version: versionId });
  if (error) return { ok: false, error: ruleMessage(error) };
  await flushOutbox();
  revalidatePath("/compliance/questionnaires");
  return { ok: true, data: "Submitted for the Risk Partner's approval. They have been emailed." };
}

export async function discardDraftAction(versionId: string): Promise<Result> {
  await requirePerson();
  const supabase = await createClient();
  const { error } = await supabase.rpc("discard_questionnaire_draft", { p_version: versionId });
  if (error) return { ok: false, error: ruleMessage(error) };
  revalidatePath("/compliance/questionnaires");
  return { ok: true, data: "Draft discarded." };
}

/** Risk Partner: approve and publish (R31), or send back with a comment. */
export async function decideVersionAction(versionId: string, approve: boolean, note: string): Promise<Result> {
  await requirePerson();
  const supabase = await createClient();
  const { data, error } = approve
    ? await supabase.rpc("approve_questionnaire_version", { p_version: versionId, p_note: note })
    : await supabase.rpc("send_back_questionnaire_version", { p_version: versionId, p_note: note });
  if (error) return { ok: false, error: ruleMessage(error) };
  revalidatePath("/questionnaire-approvals");
  revalidatePath("/dashboard");
  if (!approve) return { ok: true, data: "Sent back with your comment. The Admin has been emailed." };
  const n = (data as number) ?? 0;
  return { ok: true, data: `Approved and published.${n ? ` ${n} ${n === 1 ? "person was" : "people were"} asked to declare again on the new version.` : ""}` };
}
