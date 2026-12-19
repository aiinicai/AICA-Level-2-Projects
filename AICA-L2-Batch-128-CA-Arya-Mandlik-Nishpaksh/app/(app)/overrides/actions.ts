"use server";

import { revalidatePath } from "next/cache";
import { createClient } from "@/lib/supabase/server";
import { requirePerson } from "@/lib/session";
import { ruleMessage } from "@/lib/data/directory";

/** R4: the Risk Partner lifts one person's access block on one engagement (checked in the database). */
export async function overrideAccessAction(userId: string, engagementId: string, reason: string) {
  await requirePerson();
  const supabase = await createClient();
  const { error } = await supabase.rpc("override_access_block", { p_user: userId, p_engagement: engagementId, p_reason: reason });
  if (error) return { ok: false as const, error: ruleMessage(error) };
  for (const p of ["/overrides", "/engagements", "/conflicts"]) revalidatePath(p);
  return { ok: true as const, data: null };
}
