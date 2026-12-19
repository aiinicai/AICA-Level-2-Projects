"use server";

import { revalidatePath } from "next/cache";
import { createClient } from "@/lib/supabase/server";
import { requirePerson } from "@/lib/session";
import { ruleMessage } from "@/lib/data/directory";

type Result<T = null> = { ok: true; data: T } | { ok: false; error: string };

async function call<T>(fn: string, args: Record<string, unknown>, id: string): Promise<Result<T>> {
  await requirePerson();
  const supabase = await createClient();
  const { data, error } = await supabase.rpc(fn, args);
  if (error) return { ok: false, error: ruleMessage(error) };
  revalidatePath("/prospects");
  revalidatePath(`/prospects/${id}`);
  revalidatePath("/clients");
  return { ok: true, data: data as T };
}

export async function submitProspectDeclaration(id: string, answers: Record<string, string | boolean>) {
  return call<{ has_conflict: boolean }>("submit_prospect_declaration", { p_client: id, p_answers: answers }, id);
}

export async function recordDecision(id: string, decision: string, notes: string) {
  return call("record_prospect_decision", { p_client: id, p_decision: decision, p_notes: notes }, id);
}

export async function convertProspect(id: string) {
  return call<number>("convert_prospect", { p_client: id }, id);
}

export async function remindPending(id: string) {
  return call<number>("remind_prospect_pending", { p_client: id }, id);
}
