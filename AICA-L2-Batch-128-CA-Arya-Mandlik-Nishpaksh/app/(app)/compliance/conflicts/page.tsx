import { ConflictRegister } from "@/components/conflicts/ConflictRegister";
import { guardPage } from "@/lib/guard";
import { loadConflicts, loadPartners } from "@/lib/data/conflicts";
import type { RegisterFilter } from "@/lib/rules/conflicts";

/** The Admin's Conflict Register (S18), read-only: decisions are taken by partners. */
export default async function ComplianceConflictsPage({ searchParams }: { searchParams: Promise<RegisterFilter> }) {
  await guardPage("/compliance/conflicts");
  const [filter, rows, partners] = await Promise.all([searchParams, loadConflicts(), loadPartners()]);
  return (
    <ConflictRegister embedded base="/compliance/conflicts" rows={rows} filter={filter} partners={partners} exportHref="/conflicts/export"
      title="Conflict Register" description="Every independence conflict, its source, decision and safeguards. Read-only for Admin: decisions are taken by partners." />
  );
}
