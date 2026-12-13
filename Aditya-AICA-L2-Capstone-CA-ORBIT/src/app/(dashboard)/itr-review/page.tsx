import { getCurrentUser } from "@/lib/dal";
import { getItrFilingRows } from "@/lib/itrReview";
import { can } from "@/lib/rbac";
import { ItrFilingRow } from "@/components/itrReview/ItrFilingRow";

export default async function ItrReviewPage() {
  const user = await getCurrentUser();
  const rows = await getItrFilingRows(user.firmId);
  const canManage = can(user, "itr:review");
  const filedCount = rows.filter((r) => r.filed).length;

  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-lg font-semibold text-(--color-text)">ITR Filing Review</h1>
        <p className="text-sm text-(--color-text-soft)">{filedCount} of {rows.length} ITRs filed and recorded</p>
      </div>

      <div className="overflow-x-auto rounded-lg border border-(--color-border) bg-(--color-surface)">
        <table className="w-full text-sm">
          <thead className="border-b border-(--color-border) bg-(--color-surface-alt) text-left text-xs uppercase tracking-wide text-(--color-text-soft)">
            <tr>
              <th className="px-4 py-2.5 font-medium">Client</th>
              <th className="px-4 py-2.5 font-medium">Period</th>
              <th className="px-4 py-2.5 font-medium">Due Date</th>
              <th className="px-4 py-2.5 font-medium">Status</th>
              <th className="px-4 py-2.5 font-medium">AI Review</th>
              {canManage && <th className="px-4 py-2.5 font-medium">Action</th>}
            </tr>
          </thead>
          <tbody className="divide-y divide-(--color-border)">
            {rows.map((r) => (
              <ItrFilingRow key={r.id} row={r} canManage={canManage} />
            ))}
            {rows.length === 0 && (
              <tr>
                <td colSpan={canManage ? 6 : 5} className="px-4 py-10 text-center text-(--color-text-soft)">
                  No ITR compliance items yet.
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
