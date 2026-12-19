import type { Metadata } from "next";
import { ConflictRegister } from "@/components/conflicts/ConflictRegister";
import { guardPage } from "@/lib/guard";
import { loadConflicts, loadPartners } from "@/lib/data/conflicts";
import type { RegisterFilter } from "@/lib/rules/conflicts";

export const metadata: Metadata = { title: "Conflicts awaiting me" };

/** A partner's conflicts: the ones they decide as Engagement Partner (R10), open first. */
export default async function ConflictsAwaitingMePage({ searchParams }: { searchParams: Promise<RegisterFilter> }) {
  const { person } = await guardPage("/conflicts/awaiting-me");
  const [filter, all, partners] = await Promise.all([searchParams, loadConflicts(), loadPartners()]);
  const rows = all.filter((r) => r.user_id !== person.id && (r.can_decide || r.ep_ids.includes(person.id)));
  return (
    <ConflictRegister base="/conflicts/awaiting-me" rows={rows} filter={filter} partners={partners}
      title="Conflicts awaiting me" description="Conflicts on your engagements. You decide them as Engagement Partner; conflicts about partners go to the Risk Partner." />
  );
}
