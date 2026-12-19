import type { Metadata } from "next";
import { ConflictRegister } from "@/components/conflicts/ConflictRegister";
import { guardPage } from "@/lib/guard";
import { loadConflicts, loadPartners } from "@/lib/data/conflicts";
import type { RegisterFilter } from "@/lib/rules/conflicts";

export const metadata: Metadata = { title: "Conflict Register" };

/** The Risk Partner's Conflict Register (S18): every conflict in the firm. */
export default async function ConflictRegisterPage({ searchParams }: { searchParams: Promise<RegisterFilter> }) {
  await guardPage("/conflicts");
  const [filter, rows, partners] = await Promise.all([searchParams, loadConflicts(), loadPartners()]);
  return (
    <ConflictRegister base="/conflicts" rows={rows} filter={filter} partners={partners} exportHref="/conflicts/export"
      title="Conflict Register" description="Every independence conflict, its source, decision and safeguards. Open a row to review it." />
  );
}
