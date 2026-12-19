"use server";

import { revalidatePath } from "next/cache";
import { createClient } from "@/lib/supabase/server";
import { requirePerson } from "@/lib/session";
import { ruleMessage } from "@/lib/data/directory";

type Result<T = null> = { ok: true; data: T } | { ok: false; error: string };

/** Every conflict decision runs as a database function that checks who is deciding (R10–R16). */
async function call<T>(fn: string, args: Record<string, unknown>, id: string): Promise<Result<T>> {
  await requirePerson();
  const supabase = await createClient();
  const { data, error } = await supabase.rpc(fn, args);
  if (error) return { ok: false, error: ruleMessage(error) };
  for (const p of [`/conflicts/${id}`, "/conflicts", "/conflicts/awaiting-me", "/compliance/conflicts", "/engagements", "/home", "/my/holdings"]) revalidatePath(p);
  return { ok: true, data: data as T };
}

export async function clarifyAction(id: string, question: string) {
  return call("conflict_request_clarification", { p_conflict: id, p_question: question }, id);
}
export async function recommendAction(id: string, note: string) {
  return call("conflict_recommend", { p_conflict: id, p_note: note }, id);
}
export async function approveAction(id: string, safeguards: string[], justification: string) {
  return call("conflict_approve", { p_conflict: id, p_safeguards: safeguards, p_justification: justification }, id);
}
export async function disqualifyAction(id: string, reason: string) {
  return call<number>("conflict_disqualify", { p_conflict: id, p_reason: reason }, id);
}
export async function verifyDivestmentAction(id: string) {
  return call<"resolved" | "partial">("conflict_verify_divestment", { p_conflict: id }, id);
}
export async function replyAction(id: string, reply: string) {
  return call("conflict_reply", { p_conflict: id, p_reply: reply }, id);
}
