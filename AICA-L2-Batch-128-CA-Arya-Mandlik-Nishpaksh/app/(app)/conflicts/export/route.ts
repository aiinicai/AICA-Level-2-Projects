import { type NextRequest } from "next/server";
import { getCurrentPerson } from "@/lib/session";
import { canOpen } from "@/lib/rules/navigation";
import { loadConflicts } from "@/lib/data/conflicts";
import { filterConflicts, type RegisterFilter } from "@/lib/rules/conflicts";
import { XLSX, addConflictSheet, workbook } from "@/lib/reports/files";

/** "Export to Excel" on the Conflict Register (Risk Partner and Admin), with the screen's filters. */
export async function GET(req: NextRequest) {
  const me = await getCurrentPerson();
  if (!me || !(canOpen(me, "/conflicts") || canOpen(me, "/compliance/conflicts"))) return new Response("Not found", { status: 404 });
  const filter = Object.fromEntries(req.nextUrl.searchParams) as RegisterFilter;
  const rows = filterConflicts(await loadConflicts(), { status: "all", ...filter });

  const buf = await workbook((wb) => addConflictSheet(wb, rows));
  return new Response(new Uint8Array(buf), {
    headers: {
      "Content-Type": XLSX,
      "Content-Disposition": `attachment; filename="nishpaksh-conflict-register-${new Date().toISOString().slice(0, 10)}.xlsx"`,
      "Cache-Control": "no-store",
    },
  });
}
