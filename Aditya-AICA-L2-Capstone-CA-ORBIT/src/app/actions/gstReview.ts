"use server";

import { z } from "zod";
import { revalidatePath } from "next/cache";
import { prisma } from "@/lib/prisma";
import { getCurrentUser } from "@/lib/dal";
import { requireCan } from "@/lib/rbac";
import { logAudit } from "@/lib/audit";
import { aiProvider } from "@/lib/ai/claude";
import { formatComplianceType } from "@/lib/complianceLabels";
import { formatDDMMYYYY, parseDDMMYYYY } from "@/lib/dateFormat";

const DATE_FIELD = z
  .string()
  .trim()
  .regex(/^\d{2}\/\d{2}\/\d{4}$/, "Enter date as DD/MM/YYYY.");

const Schema = z.object({
  filed: z.enum(["YES", "NO"]),
  filingDate: z.string().trim().optional(), // validated against DATE_FIELD below only when non-empty
  arn: z
    .string()
    .trim()
    .regex(/^[A-Za-z0-9]{6,20}$/, "Enter a valid ARN (6-20 letters/digits).")
    .optional()
    .or(z.literal("")),
});

export type UpdateGstFilingState = { error?: string; success?: boolean } | undefined;

export async function updateGstFiling(
  complianceItemId: string,
  _prevState: UpdateGstFilingState,
  formData: FormData
): Promise<UpdateGstFilingState> {
  const user = await getCurrentUser();
  requireCan(user, "gst:review");

  const item = await prisma.complianceItem.findFirst({
    where: { id: complianceItemId, firmId: user.firmId },
    include: { client: { select: { name: true } } },
  });
  if (!item) return { error: "Compliance item not found." };

  const parsed = Schema.safeParse({
    filed: formData.get("filed"),
    filingDate: formData.get("filingDate") || undefined,
    arn: formData.get("arn") || undefined,
  });
  if (!parsed.success) {
    return { error: parsed.error.issues[0]?.message ?? "Invalid input." };
  }
  const data = parsed.data;
  const filed = data.filed === "YES";

  if (!filed) {
    await prisma.complianceItem.update({
      where: { id: complianceItemId },
      data: { gstFiled: false, gstFilingDate: null, gstArn: null, gstReviewNote: null },
    });
    await logAudit({
      firmId: user.firmId,
      userId: user.id,
      action: "GST_FILING_UPDATE",
      entityType: "ComplianceItem",
      entityId: complianceItemId,
      metadata: { filed: false },
    });
    revalidatePath("/gst-review");
    return { success: true };
  }

  // filed = YES: a filing date is required — default to today if left blank
  // (same forgiving-default precedent as the Invoice Date edit form).
  let filingDate: Date;
  if (data.filingDate) {
    const parsedDate = DATE_FIELD.safeParse(data.filingDate);
    if (!parsedDate.success) return { error: parsedDate.error.issues[0]?.message ?? "Invalid date." };
    const typed = parseDDMMYYYY(data.filingDate);
    if (!typed) return { error: "Enter a valid filing date as DD/MM/YYYY." };
    filingDate = typed;
  } else {
    filingDate = item.gstFilingDate ?? new Date();
  }

  const arn = (data.arn ?? item.gstArn ?? "").toUpperCase();
  if (!arn) return { error: "Enter the ARN for this filing." };

  const daysLateOrEarly = Math.round((filingDate.getTime() - item.dueDate.getTime()) / 86_400_000);

  let headline = `${formatComplianceType(item.type)} filed for ${item.period}`;
  let explanation =
    daysLateOrEarly > 0
      ? `Filed ${daysLateOrEarly} day(s) after the due date.`
      : "Filed on or before the due date.";
  let recommendedAction =
    daysLateOrEarly > 0 ? "Check for a late fee / interest liability and note it in the file." : "No action needed.";

  try {
    const ai = await aiProvider.reviewGstFiling({
      clientName: item.client.name,
      complianceType: item.type,
      period: item.period,
      dueDate: formatDDMMYYYY(item.dueDate),
      filingDate: formatDDMMYYYY(filingDate),
      arn,
      daysLateOrEarly,
    });
    headline = ai.headline;
    explanation = ai.explanation;
    recommendedAction = ai.recommendedAction;
  } catch {
    // AI unavailable (no API key / SDK error) — keep the deterministic
    // fallback text computed above rather than blocking the save.
  }

  const reviewNote = `${headline} ${explanation} ${recommendedAction}`;

  await prisma.complianceItem.update({
    where: { id: complianceItemId },
    data: { gstFiled: true, gstFilingDate: filingDate, gstArn: arn, gstReviewNote: reviewNote },
  });

  await prisma.aIInteraction.create({
    data: {
      firmId: user.firmId,
      userId: user.id,
      type: "GST_REVIEW",
      input: { clientName: item.client.name, complianceType: item.type, period: item.period, arn, daysLateOrEarly },
      output: { headline, explanation, recommendedAction },
      confidence: null,
    },
  });

  await logAudit({
    firmId: user.firmId,
    userId: user.id,
    action: "GST_FILING_UPDATE",
    entityType: "ComplianceItem",
    entityId: complianceItemId,
    metadata: { filed: true, arn, daysLateOrEarly },
  });

  revalidatePath("/gst-review");
  return { success: true };
}
