import "server-only";
import { prisma } from "@/lib/prisma";
import { formatComplianceType } from "@/lib/complianceLabels";
import { formatDDMMYYYY } from "@/lib/dateFormat";

export type GstFilingStatus = "filed-on-time" | "filed-late" | "overdue-unfiled" | "pending";

export type GstFilingRow = {
  id: string;
  clientId: string;
  clientName: string;
  typeLabel: string;
  period: string;
  dueDateLabel: string;
  status: GstFilingStatus;
  filed: boolean;
  filingDateLabel: string; // "—" if not filed
  arn: string; // "—" if not filed/not recorded
  reviewNote: string | null;
};

/** Every GSTR-1 / GSTR-3B ComplianceItem in the firm, with filing status
 * derived deterministically from `gstFiled`/`gstFilingDate` vs `dueDate` —
 * the same "compute the fact in code, never store a derived status"
 * approach already used for the overdue highlighting on /fees. */
export async function getGstFilingRows(firmId: string): Promise<GstFilingRow[]> {
  const items = await prisma.complianceItem.findMany({
    where: { firmId, type: { in: ["GST", "GSTR1"] } },
    include: { client: { select: { id: true, name: true } } },
    orderBy: { dueDate: "desc" },
  });

  const now = new Date();

  return items.map((item) => {
    let status: GstFilingStatus;
    if (item.gstFiled && item.gstFilingDate) {
      status = item.gstFilingDate.getTime() > item.dueDate.getTime() ? "filed-late" : "filed-on-time";
    } else if (item.dueDate.getTime() < now.getTime()) {
      status = "overdue-unfiled";
    } else {
      status = "pending";
    }

    return {
      id: item.id,
      clientId: item.client.id,
      clientName: item.client.name,
      typeLabel: formatComplianceType(item.type),
      period: item.period,
      dueDateLabel: formatDDMMYYYY(item.dueDate),
      status,
      filed: item.gstFiled,
      filingDateLabel: item.gstFilingDate ? formatDDMMYYYY(item.gstFilingDate) : "—",
      arn: item.gstArn ?? "—",
      reviewNote: item.gstReviewNote,
    };
  });
}
