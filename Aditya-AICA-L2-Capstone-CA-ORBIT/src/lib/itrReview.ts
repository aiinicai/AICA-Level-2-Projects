import "server-only";
import { prisma } from "@/lib/prisma";
import { formatDDMMYYYY } from "@/lib/dateFormat";

export type ItrFilingStatus = "filed" | "overdue-unfiled" | "pending";

export type ItrFilingRow = {
  id: string;
  clientId: string;
  clientName: string;
  period: string;
  dueDateLabel: string;
  status: ItrFilingStatus;
  filed: boolean;
  reviewNote: string | null;
};

/** Every INCOME_TAX ComplianceItem in the firm. Deliberately simpler than
 * GST Filing Review — no filing date/ARN is tracked here (the user asked
 * for just a Yes/No), so status is only ever filed / overdue-unfiled /
 * pending, never "late" (there's no filing date to compare against
 * dueDate). */
export async function getItrFilingRows(firmId: string): Promise<ItrFilingRow[]> {
  const items = await prisma.complianceItem.findMany({
    where: { firmId, type: "INCOME_TAX" },
    include: { client: { select: { id: true, name: true } } },
    orderBy: { dueDate: "desc" },
  });

  const now = new Date();

  return items.map((item) => {
    let status: ItrFilingStatus;
    if (item.itrFiled) {
      status = "filed";
    } else if (item.dueDate.getTime() < now.getTime()) {
      status = "overdue-unfiled";
    } else {
      status = "pending";
    }

    return {
      id: item.id,
      clientId: item.client.id,
      clientName: item.client.name,
      period: item.period,
      dueDateLabel: formatDDMMYYYY(item.dueDate),
      status,
      filed: item.itrFiled,
      reviewNote: item.itrReviewNote,
    };
  });
}
