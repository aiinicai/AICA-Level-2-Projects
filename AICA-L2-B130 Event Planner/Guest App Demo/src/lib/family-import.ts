import { supabase } from "@/integrations/supabase/client";

import { generateFamilyCode } from "./family";
import { must } from "./organiser";
import type { FileFamily } from "./room-file";

/**
 * Sets each family's hotel invoice amounts from the planner file. A family without an account gets one with
 * a new code. Only the hotel invoice amounts change; invoice files, food and T-shirt invoices stay as they are.
 */
export async function applyFamilyAmounts(families: FileFamily[]): Promise<{ created: number; updated: number }> {
  if (families.length === 0) return { created: 0, updated: 0 };
  const existing = must(await supabase.from("families").select("id, name")) ?? [];
  const byName = new Map(existing.map((f) => [f.name.trim().toLowerCase(), f.id]));
  const missing = families.filter((f) => !byName.has(f.name.trim().toLowerCase()));
  if (missing.length > 0) {
    const made = must(
      await supabase
        .from("families")
        .insert(missing.map((f) => ({ name: f.name, access_code: generateFamilyCode() })))
        .select("id, name"),
    );
    for (const f of made ?? []) byName.set(f.name.trim().toLowerCase(), f.id);
  }
  const invoices = must(await supabase.from("family_invoices").select("id, family_id").eq("kind", "hotel")) ?? [];
  const invoiceOf = new Map(invoices.map((i) => [i.family_id, i.id]));
  let updated = 0;
  for (const f of families) {
    const familyId = byName.get(f.name.trim().toLowerCase());
    if (!familyId) continue;
    const values = { amount_due: f.due, amount_received: f.received, updated_at: new Date().toISOString() };
    const invoiceId = invoiceOf.get(familyId);
    if (invoiceId) must(await supabase.from("family_invoices").update(values).eq("id", invoiceId));
    else must(await supabase.from("family_invoices").insert({ family_id: familyId, kind: "hotel", ...values }));
    updated += 1;
  }
  return { created: missing.length, updated };
}