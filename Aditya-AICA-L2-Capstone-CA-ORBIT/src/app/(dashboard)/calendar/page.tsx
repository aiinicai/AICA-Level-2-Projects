import { getCurrentUser } from "@/lib/dal";
import { getScopedComplianceItems } from "@/lib/tenant";
import { ComplianceStatusBadge } from "@/components/ui/Badge";
import { formatComplianceType } from "@/lib/complianceLabels";

function startOfDay(d: Date) {
  const copy = new Date(d);
  copy.setHours(0, 0, 0, 0);
  return copy;
}

export default async function CalendarPage() {
  const user = await getCurrentUser();
  const items = await getScopedComplianceItems(user.firmId);

  const today = startOfDay(new Date());
  const in3 = new Date(today.getTime() + 3 * 86_400_000);
  const in7 = new Date(today.getTime() + 7 * 86_400_000);
  const in30 = new Date(today.getTime() + 30 * 86_400_000);

  const pending = items.filter((i) => i.status !== "COMPLETED");
  const buckets = {
    today: pending.filter((i) => startOfDay(i.dueDate).getTime() === today.getTime()),
    next3: pending.filter((i) => i.dueDate > today && i.dueDate <= in3),
    next7: pending.filter((i) => i.dueDate > in3 && i.dueDate <= in7),
    next30: pending.filter((i) => i.dueDate > in7 && i.dueDate <= in30),
  };

  const upcoming = [...pending]
    .filter((i) => i.dueDate <= in30)
    .sort((a, b) => a.dueDate.getTime() - b.dueDate.getTime());

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-lg font-semibold text-(--color-text)">Compliance Calendar</h1>
        <p className="text-sm text-(--color-text-soft)">Deadlines across every active compliance item</p>
      </div>

      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        {[
          { label: "Today", count: buckets.today.length },
          { label: "Next 3 days", count: buckets.next3.length },
          { label: "Next 7 days", count: buckets.next7.length },
          { label: "Next 30 days", count: buckets.next30.length },
        ].map((b) => (
          <div key={b.label} className="rounded-lg border border-(--color-border) bg-(--color-surface) p-4 text-center">
            <p className="text-2xl font-semibold text-(--color-text)">{b.count}</p>
            <p className="text-xs text-(--color-text-soft)">{b.label}</p>
          </div>
        ))}
      </div>

      <div className="overflow-hidden rounded-lg border border-(--color-border) bg-(--color-surface)">
        <table className="w-full text-sm">
          <thead className="border-b border-(--color-border) bg-(--color-surface-alt) text-left text-xs uppercase tracking-wide text-(--color-text-soft)">
            <tr>
              <th className="px-4 py-2.5 font-medium">Due Date</th>
              <th className="px-4 py-2.5 font-medium">Client</th>
              <th className="px-4 py-2.5 font-medium">Type</th>
              <th className="px-4 py-2.5 font-medium">Status</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-(--color-border)">
            {upcoming.map((i) => (
              <tr key={i.id} className={i.dueDate < today ? "bg-(--color-danger-soft)" : ""}>
                <td className="px-4 py-2.5 font-medium text-(--color-text)">
                  {i.dueDate.toLocaleDateString("en-IN", { weekday: "short", day: "numeric", month: "short" })}
                </td>
                <td className="px-4 py-2.5 text-(--color-text-muted)">{i.client.name}</td>
                <td className="px-4 py-2.5 text-(--color-text-muted)">{formatComplianceType(i.type)}</td>
                <td className="px-4 py-2.5">
                  <ComplianceStatusBadge status={i.status} />
                </td>
              </tr>
            ))}
            {upcoming.length === 0 && (
              <tr>
                <td colSpan={4} className="px-4 py-10 text-center text-(--color-text-soft)">
                  Nothing due in the next 30 days.
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
