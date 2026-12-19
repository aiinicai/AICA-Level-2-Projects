import "server-only";
import { createClient } from "@/lib/supabase/server";

/** Groups, active partners and engagement types for the client form. */
export async function clientFormOptions() {
  const supabase = await createClient();
  const [g, p, t] = await Promise.all([
    supabase.from("client_groups").select("id, name").order("name"),
    supabase.from("profiles").select("id, full_name").eq("firm_role", "partner").eq("status", "active").order("full_name"),
    supabase.from("engagement_types").select("name").order("sort_order"),
  ]);
  return {
    groups: (g.data ?? []) as { id: string; name: string }[],
    partners: (p.data ?? []) as { id: string; full_name: string }[],
    services: ((t.data ?? []) as { name: string }[]).map((x) => x.name),
  };
}
