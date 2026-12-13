import Link from "next/link";
import { getCurrentUser } from "@/lib/dal";
import { getOutstandingByClient } from "@/lib/fees";

function formatInr(amount: number) {
  return `₹${amount.toLocaleString("en-IN")}`;
}

export default async function FeesOutstandingPage() {
  const user = await getCurrentUser();
  const rows = await getOutstandingByClient(user.firmId);
  const totalOutstanding = rows.reduce((sum, r) => sum + r.outstanding, 0);

  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-lg font-semibold text-(--color-text)">Fees Outstanding</h1>
        <p className="text-sm text-(--color-text-soft)">
          {formatInr(totalOutstanding)} outstanding across {rows.filter((r) => r.outstanding > 0).length} client(s)
        </p>
      </div>

      <div className="overflow-hidden rounded-lg border border-(--color-border) bg-(--color-surface)">
        <table className="w-full text-sm">
          <thead className="border-b border-(--color-border) bg-(--color-surface-alt) text-left text-xs uppercase tracking-wide text-(--color-text-soft)">
            <tr>
              <th className="px-4 py-2.5 font-medium">Client</th>
              <th className="px-4 py-2.5 font-medium">Total Billed</th>
              <th className="px-4 py-2.5 font-medium">Outstanding</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-(--color-border)">
            {rows.map((r) => (
              <tr key={r.id} className={r.outstanding > 0 ? "bg-(--color-danger-soft)" : ""}>
                <td className="px-4 py-2.5 font-medium text-(--color-text)">
                  <Link href={`/clients/${r.id}`} className="hover:underline">
                    {r.name}
                  </Link>
                </td>
                <td className="px-4 py-2.5 text-(--color-text-muted)">{formatInr(r.totalBilled)}</td>
                <td className="px-4 py-2.5">
                  <span className={r.outstanding > 0 ? "font-semibold text-(--color-danger)" : "text-(--color-success)"}>
                    {formatInr(r.outstanding)}
                  </span>
                </td>
              </tr>
            ))}
            {rows.length === 0 && (
              <tr>
                <td colSpan={3} className="px-4 py-10 text-center text-(--color-text-soft)">
                  No fee entries recorded yet.
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
