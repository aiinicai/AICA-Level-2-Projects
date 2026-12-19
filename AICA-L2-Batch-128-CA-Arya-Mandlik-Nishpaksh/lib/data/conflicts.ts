import "server-only";
import { createClient } from "@/lib/supabase/server";
import type { ConflictRow } from "@/lib/rules/conflicts";

/** Conflicts the signed-in person may see ('all') or must decide ('awaiting'). */
export async function loadConflicts(view: "all" | "awaiting" = "all"): Promise<ConflictRow[]> {
  const supabase = await createClient();
  const { data } = await supabase.rpc("conflict_list", { p_view: view });
  return ((data ?? []) as ConflictRow[]).map((r) => ({ ...r, safeguards: Array.isArray(r.safeguards) ? r.safeguards : null }));
}

export async function loadPartners(): Promise<{ id: string; name: string }[]> {
  const supabase = await createClient();
  const { data } = await supabase.from("profiles").select("id, full_name").eq("firm_role", "partner").eq("status", "active").order("full_name");
  return ((data ?? []) as { id: string; full_name: string }[]).map((p) => ({ id: p.id, name: p.full_name }));
}
