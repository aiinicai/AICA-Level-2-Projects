import { getCurrentUser } from "@/lib/dal";
import { getInvoiceStatusByClient } from "@/lib/invoices";
import { can } from "@/lib/rbac";
import { InvoiceRow } from "@/components/invoices/InvoiceRow";
import { formatDDMMYYYY } from "@/lib/dateFormat";

export default async function InvoicesPage() {
  const user = await getCurrentUser();
  const rows = await getInvoiceStatusByClient(user.firmId);
  const canManage = can(user, "fee:manage");
  const raisedCount = rows.filter((r) => r.invoiceRaised).length;

  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-lg font-semibold text-(--color-text)">Invoice Raised</h1>
        <p className="text-sm text-(--color-text-soft)">
          {raisedCount} of {rows.length} clients invoiced so far
        </p>
      </div>

      <div className="overflow-hidden rounded-lg border border-(--color-border) bg-(--color-surface)">
        <table className="w-full text-sm">
          <thead className="border-b border-(--color-border) bg-(--color-surface-alt) text-left text-xs uppercase tracking-wide text-(--color-text-soft)">
            <tr>
              <th className="px-4 py-2.5 font-medium">Client</th>
              <th className="px-4 py-2.5 font-medium">Invoice Raised</th>
              <th className="px-4 py-2.5 font-medium">Invoice Date</th>
              <th className="px-4 py-2.5 font-medium">Last Reminder</th>
              <th className="px-4 py-2.5 font-medium">Mode</th>
              {canManage && <th className="px-4 py-2.5 font-medium">Action</th>}
            </tr>
          </thead>
          <tbody className="divide-y divide-(--color-border)">
            {rows.map((r) => (
              <InvoiceRow
                key={r.id}
                canManage={canManage}
                row={{
                  id: r.id,
                  name: r.name,
                  invoiceRaised: r.invoiceRaised,
                  invoiceDateLabel: r.invoiceDate ? formatDDMMYYYY(r.invoiceDate) : "—",
                  lastReminderId: r.lastReminderId,
                  lastReminderDateLabel: r.lastReminderDate ? formatDDMMYYYY(r.lastReminderDate) : "—",
                  lastReminderMode: r.lastReminderMode,
                }}
              />
            ))}
            {rows.length === 0 && (
              <tr>
                <td colSpan={canManage ? 6 : 5} className="px-4 py-10 text-center text-(--color-text-soft)">
                  No clients yet.
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
