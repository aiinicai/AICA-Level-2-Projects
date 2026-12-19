"use server";

import { revalidatePath } from "next/cache";
import { createClient } from "@/lib/supabase/server";
import { requirePerson } from "@/lib/session";
import { ruleMessage } from "@/lib/data/directory";
import { flushOutbox, outboxLine, runNowAsAdmin } from "@/lib/jobs/admin";

type Result<T = null> = { ok: true; data: T } | { ok: false; error: string };

export async function setRoleAction(input: { id: string; role: string; risk: boolean; managing: boolean; eqcr: boolean }): Promise<Result> {
  await requirePerson();
  const supabase = await createClient();
  const { error } = await supabase.rpc("set_person_role", {
    p_user: input.id, p_role: input.role, p_risk: input.risk, p_managing: input.managing, p_eqcr: input.eqcr,
  });
  if (error) return { ok: false, error: ruleMessage(error) };
  revalidatePath("/users");
  return { ok: true, data: null };
}

export async function addPersonAction(input: { email: string; name: string; designation: string; office: string; role: string }): Promise<Result<string>> {
  await requirePerson();
  const supabase = await createClient();
  const { error } = await supabase.rpc("add_person", {
    p_email: input.email, p_name: input.name, p_designation: input.designation, p_office: input.office, p_role: input.role,
  });
  if (error) return { ok: false, error: ruleMessage(error) };
  const out = outboxLine(await flushOutbox());
  revalidatePath("/users");
  return { ok: true, data: `${input.name} added. Their new joiner declaration was sent${out ? ` (${out})` : ""}.` };
}

export async function syncNowAction(): Promise<Result<string>> {
  try {
    const { run, outbox } = await runNowAsAdmin("entra_sync");
    revalidatePath("/users");
    if (!run.ok) return { ok: false, error: String(run.result.error ?? "The sync failed.") };
    const r = run.result as { found?: number; new_joiners?: string[]; leavers?: string[]; rejoined?: string[] };
    const found = r.found ?? 0;
    const bits = [`${found} Microsoft 365 account${found === 1 ? "" : "s"} checked`];
    if (r.new_joiners?.length) bits.push(`new joiner${r.new_joiners.length === 1 ? "" : "s"}: ${r.new_joiners.join(", ")}`);
    if (r.rejoined?.length) bits.push(`rejoined: ${r.rejoined.join(", ")}`);
    if (r.leavers?.length) bits.push(`left: ${r.leavers.join(", ")}`);
    if (!r.new_joiners?.length && !r.leavers?.length && !r.rejoined?.length) bits.push("no changes");
    const out = outboxLine(outbox);
    return { ok: true, data: bits.join(" · ") + (out ? `. ${out}.` : ".") };
  } catch (e) {
    return { ok: false, error: e instanceof Error ? e.message : "The sync failed." };
  }
}

export interface PersonDeleteCheck {
  name: string; email: string; microsoft: boolean; blockers: string[];
  declarations: number; holdings: number; conflicts: number; engagements: number;
}

/** What deleting this person would remove, and anything that stops it (Admin only). */
export async function personDeleteCheckAction(id: string): Promise<Result<PersonDeleteCheck>> {
  await requirePerson();
  const supabase = await createClient();
  const { data, error } = await supabase.rpc("person_delete_check", { p_user: id });
  if (error) return { ok: false, error: ruleMessage(error) };
  return { ok: true, data: data as PersonDeleteCheck };
}

/** Delete a person and everything that belongs only to them (Admin only). */
export async function deletePersonAction(id: string): Promise<Result<string>> {
  await requirePerson();
  const supabase = await createClient();
  const { data, error } = await supabase.rpc("delete_person", { p_user: id });
  if (error) return { ok: false, error: ruleMessage(error) };
  // Teams, dashboards and registers all show people: refresh every page.
  revalidatePath("/", "layout");
  return { ok: true, data: `${data as string} was deleted.` };
}
