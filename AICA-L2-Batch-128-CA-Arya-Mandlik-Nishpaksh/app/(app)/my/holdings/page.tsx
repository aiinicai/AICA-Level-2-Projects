import type { Metadata } from "next";
import { HoldingsView, type HoldingItem } from "@/components/declarations/HoldingsView";
import { guardPage } from "@/lib/guard";
import { createClient } from "@/lib/supabase/server";
import { holdingFlags, loadMyHoldings } from "@/lib/data/declarations";

export const metadata: Metadata = { title: "My holdings" };

interface ConflictInfo { id: string; engagements: string | null; pending_with: string | null; status: string }

export default async function MyHoldingsPage() {
  const { person } = await guardPage("/my/holdings");
  const holdings = await loadMyHoldings(person.id);
  const flags = await holdingFlags(person.id, holdings.map((h) => h.isin));
  const supabase = await createClient();
  const ids = [...flags.values()].map((f) => f.conflict?.id).filter(Boolean) as string[];
  const conflicts = ids.length
    ? ((await supabase.rpc("conflict_list", { p_view: "all" })).data ?? []) as ConflictInfo[]
    : [];
  const byId = new Map(conflicts.map((c) => [c.id, c]));

  const items: HoldingItem[] = holdings.map((h) => {
    const f = h.status === "held" ? flags.get(h.isin) : undefined;
    const k = f?.conflict ? byId.get(f.conflict.id) : undefined;
    return {
      ...h,
      clients: f?.clients ?? [],
      conflict: f?.conflict && k ? {
        id: f.conflict.id, status: f.conflict.status, engagements: k.engagements,
        reviewer: k.pending_with?.replace(/^Pending · /, "") ?? null,
      } : null,
    };
  });
  return <HoldingsView userId={person.id} items={items} />;
}
