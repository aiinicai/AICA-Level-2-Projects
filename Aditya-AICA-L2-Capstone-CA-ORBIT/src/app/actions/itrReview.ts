"use server";

import { z } from "zod";
import { revalidatePath } from "next/cache";
import { prisma } from "@/lib/prisma";
import { getCurrentUser } from "@/lib/dal";
import { requireCan } from "@/lib/rbac";
import { logAudit } from "@/lib/audit";
import { aiProvider } from "@/lib/ai/claude";
import { formatDDMMYYYY } from "@/lib/dateFormat";

const Schema = z.object({ filed: z.enum(["YES", "NO"]) });

export type UpdateItrFilingState = { error?: string; success?: boolean } | undefined;

export async function updateItrFiling(
  complianceItemId: string,
  _prevState: UpdateItrFilingState,
  formData: FormData
): Promise<UpdateItrFilingState> {
  const user = await getCurrentUser();
  requireCan(user, "itr:review");

  const item = await prisma.complianceItem.findFirst({
    where: { id: complianceItemId, firmId: user.firmId },
    include: { client: { select: { name: true } } },
  });
  if (!item) return { error: "Compliance item not found." };

  const parsed = Schema.safeParse({ filed: formData.get("filed") });
  if (!parsed.success) return { error: "Invalid input." };
  const filed = parsed.data.filed === "YES";
  const overdue = item.dueDate.getTime() < Date.now();

  // Only generate/keep a review note when there's something worth saying —
  // filed (confirm no action needed) or overdue-and-unfiled (flag the
  // risk). A not-yet-due, not-yet-filed item has nothing to review yet.
  let reviewNote: string | null = null;
  if (filed || overdue) {
    let headline = filed ? `ITR filed for ${item.period}` : `ITR overdue for ${item.period}`;
    let explanation = filed
      ? "Filing recorded. No filing date is tracked, so timeliness isn't assessed here."
      : "The due date has passed and this return is not yet marked filed.";
    let recommendedAction = filed ? "No action needed." : "Follow up urgently — penalty/best-judgment assessment risk increases the longer this stays unfiled.";

    try {
      const ai = await aiProvider.reviewItrFiling({
        clientName: item.client.name,
        period: item.period,
        dueDate: formatDDMMYYYY(item.dueDate),
        filed,
        overdue,
      });
      headline = ai.headline;
      explanation = ai.explanation;
      recommendedAction = ai.recommendedAction;
    } catch {
      // AI unavailable — keep the deterministic fallback text above.
    }

    reviewNote = `${headline} ${explanation} ${recommendedAction}`;

    await prisma.aIInteraction.create({
      data: {
        firmId: user.firmId,
        userId: user.id,
        type: "ITR_REVIEW",
        input: { clientName: item.client.name, period: item.period, filed, overdue },
        output: { headline, explanation, recommendedAction },
        confidence: null,
      },
    });
  }

  await prisma.complianceItem.update({
    where: { id: complianceItemId },
    data: { itrFiled: filed, itrReviewNote: reviewNote },
  });

  await logAudit({
    firmId: user.firmId,
    userId: user.id,
    action: "ITR_FILING_UPDATE",
    entityType: "ComplianceItem",
    entityId: complianceItemId,
    metadata: { filed },
  });

  revalidatePath("/itr-review");
  return { success: true };
}
