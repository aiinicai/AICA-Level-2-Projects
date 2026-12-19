"use server";

import { revalidatePath } from "next/cache";
import { createClient } from "@/lib/supabase/server";
import { requirePerson } from "@/lib/session";
import { ruleMessage } from "@/lib/data/directory";
import { flushOutbox } from "@/lib/jobs/admin";

/** Create or regenerate the clearance API key. The full key is returned once and never stored. */
export async function regenerateKeyAction() {
  await requirePerson();
  const supabase = await createClient();
  const { data, error } = await supabase.rpc("create_api_key");
  if (error) return { ok: false as const, error: ruleMessage(error) };
  revalidatePath("/settings/integrations");
  return { ok: true as const, data: data as string };
}

export async function revokeKeyAction() {
  await requirePerson();
  const supabase = await createClient();
  const { error } = await supabase.rpc("revoke_api_key");
  if (error) return { ok: false as const, error: ruleMessage(error) };
  revalidatePath("/settings/integrations");
  return { ok: true as const, data: null };
}

/** Switch Microsoft 365 sign-in, email or the sync on or off (S29 toggles). */
export async function setIntegrationAction(name: "microsoft_sign_in" | "email" | "entra_sync", on: boolean) {
  await requirePerson();
  const supabase = await createClient();
  const { error } = await supabase.rpc("save_settings", { p: { integrations: { [name]: on } } });
  if (error) return { ok: false as const, error: ruleMessage(error) };
  revalidatePath("/settings/integrations");
  return { ok: true as const, data: null };
}

/** How emails to the demo firm's (.example) addresses are handled. */
export async function setDemoEmailAction(mode: "log_only" | "redirect", redirectTo: string) {
  await requirePerson();
  const supabase = await createClient();
  const { error } = await supabase.rpc("save_settings", { p: { email: { demo_addresses: mode, redirect_to: redirectTo } } });
  if (error) return { ok: false as const, error: ruleMessage(error) };
  revalidatePath("/settings/integrations");
  return { ok: true as const, data: null };
}

/** One test email through Microsoft 365, sent at once and shown in the Email Log. */
export async function sendTestEmailAction(to: string) {
  await requirePerson();
  const supabase = await createClient();
  const { error } = await supabase.rpc("queue_test_email", { p_to: to });
  if (error) return { ok: false as const, error: ruleMessage(error) };
  const out = await flushOutbox();
  revalidatePath("/settings/integrations");
  if (out?.failed) return { ok: false as const, error: `Microsoft 365 did not send it: ${out.error ?? "see the Email Log"}` };
  if (out?.skipped) return { ok: false as const, error: "That is a demo address, so nothing was sent. Use a real inbox." };
  if (!out?.sent) return { ok: false as const, error: "Email sending is switched off, or nothing was sent. Check the Email Log." };
  return { ok: true as const, data: `Test email sent to ${to}. Check that inbox (and its junk folder).` };
}
