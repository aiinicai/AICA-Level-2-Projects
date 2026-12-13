"use server";

import { z } from "zod";
import { redirect } from "next/navigation";
import { revalidatePath } from "next/cache";
import { prisma } from "@/lib/prisma";
import { getCurrentUser } from "@/lib/dal";
import { requireCan } from "@/lib/rbac";
import { logAudit } from "@/lib/audit";

const PIPELINE_ORDER = [
  "DATA_REQUIRED",
  "DATA_RECEIVED",
  "AI_PROCESSING",
  "STAFF_REVIEW",
  "PARTNER_REVIEW",
  "COMPLETED",
] as const;

export async function advanceComplianceItem(id: string, direction: "forward" | "back") {
  const user = await getCurrentUser();

  // Tenant check first: only ever touch a ComplianceItem confirmed to
  // belong to this user's firm.
  const item = await prisma.complianceItem.findFirst({ where: { id, firmId: user.firmId } });
  if (!item) throw new Error("Not found");

  const currentIndex = PIPELINE_ORDER.indexOf(item.status);
  const nextIndex = direction === "forward" ? currentIndex + 1 : currentIndex - 1;
  if (nextIndex < 0 || nextIndex >= PIPELINE_ORDER.length) return;
  const nextStatus = PIPELINE_ORDER[nextIndex];

  // Moving INTO or OUT OF partner review requires manager+ authority;
  // any other forward/back move just needs staff+ authority.
  const touchesPartnerReview = item.status === "PARTNER_REVIEW" || nextStatus === "PARTNER_REVIEW";
  requireCan(user, touchesPartnerReview ? "compliance:partner-review" : "compliance:advance");

  await prisma.complianceItem.update({ where: { id }, data: { status: nextStatus } });

  await logAudit({
    firmId: user.firmId,
    userId: user.id,
    action: "COMPLIANCE_STATUS_CHANGE",
    entityType: "ComplianceItem",
    entityId: id,
    metadata: { from: item.status, to: nextStatus },
  });

  revalidatePath("/compliance");
  revalidatePath("/dashboard");

  // Freshly completed — jump straight to billing the client for the work,
  // per the user's explicit request. Only fires on the actual transition
  // into COMPLETED (can't advance past it, so this only runs once).
  if (nextStatus === "COMPLETED") {
    redirect(`/clients/${item.clientId}?addFee=1`);
  }
}

const ComplianceItemSchema = z.object({
  clientId: z.string().trim().min(1, "Select a client."),
  type: z.enum(["GST", "GSTR1", "INCOME_TAX", "TDS", "ROC", "TAX_AUDIT", "STATUTORY_AUDIT", "OTHER"]),
  period: z.string().trim().min(1, "Period is required."),
  dueDate: z.string().trim().min(1, "Due date is required."),
  assigneeId: z.string().trim().optional(),
});

export type CreateComplianceItemState = { error?: string } | undefined;

export async function createComplianceItem(
  _prevState: CreateComplianceItemState,
  formData: FormData
): Promise<CreateComplianceItemState> {
  const user = await getCurrentUser();
  requireCan(user, "compliance:create");

  const parsed = ComplianceItemSchema.safeParse({
    clientId: formData.get("clientId"),
    type: formData.get("type"),
    period: formData.get("period"),
    dueDate: formData.get("dueDate"),
    assigneeId: formData.get("assigneeId") || undefined,
  });

  if (!parsed.success) {
    return { error: parsed.error.issues[0]?.message ?? "Invalid input." };
  }
  const data = parsed.data;

  const client = await prisma.client.findFirst({ where: { id: data.clientId, firmId: user.firmId } });
  if (!client) return { error: "Selected client not found." };

  let assigneeId: string | null = null;
  if (data.assigneeId) {
    const assignee = await prisma.user.findFirst({ where: { id: data.assigneeId, firmId: user.firmId } });
    if (!assignee) return { error: "Selected assignee not found." };
    assigneeId = assignee.id;
  }

  const item = await prisma.complianceItem.create({
    data: {
      firmId: user.firmId,
      clientId: client.id,
      type: data.type,
      period: data.period,
      dueDate: new Date(data.dueDate),
      assigneeId,
    },
  });

  await logAudit({
    firmId: user.firmId,
    userId: user.id,
    action: "COMPLIANCE_CREATE",
    entityType: "ComplianceItem",
    entityId: item.id,
    metadata: { type: item.type, client: client.name },
  });

  revalidatePath("/compliance");
  revalidatePath("/dashboard");
  revalidatePath("/calendar");
}

const EditComplianceItemSchema = z.object({
  status: z.enum(PIPELINE_ORDER),
  period: z.string().trim().min(1, "Period is required."),
  dueDate: z.string().trim().min(1, "Due date is required."),
  assigneeId: z.string().trim().optional(),
});

export type EditComplianceItemState = { error?: string; success?: boolean } | undefined;

/**
 * Lets a stage be set directly (jump straight to Staff Review, back to
 * Data Required, etc.) rather than only moving one step at a time like
 * advanceComplianceItem — plus editing period/due date/assignee. Same
 * partner-review authority rule applies: touching PARTNER_REVIEW/COMPLETED
 * on either end of the change requires Manager+.
 */
export async function updateComplianceItem(
  itemId: string,
  _prevState: EditComplianceItemState,
  formData: FormData
): Promise<EditComplianceItemState> {
  const user = await getCurrentUser();

  const existing = await prisma.complianceItem.findFirst({ where: { id: itemId, firmId: user.firmId } });
  if (!existing) return { error: "Compliance item not found." };

  const parsed = EditComplianceItemSchema.safeParse({
    status: formData.get("status"),
    period: formData.get("period"),
    dueDate: formData.get("dueDate"),
    assigneeId: formData.get("assigneeId") || undefined,
  });
  if (!parsed.success) {
    return { error: parsed.error.issues[0]?.message ?? "Invalid input." };
  }
  const data = parsed.data;

  const HIGH_AUTHORITY_STATUSES = ["PARTNER_REVIEW", "COMPLETED"] as const;
  const touchesPartnerReview =
    (HIGH_AUTHORITY_STATUSES as readonly string[]).includes(existing.status) ||
    (HIGH_AUTHORITY_STATUSES as readonly string[]).includes(data.status);
  requireCan(user, touchesPartnerReview ? "compliance:partner-review" : "compliance:advance");

  let assigneeId: string | null = null;
  if (data.assigneeId) {
    const assignee = await prisma.user.findFirst({ where: { id: data.assigneeId, firmId: user.firmId } });
    if (!assignee) return { error: "Selected assignee not found." };
    assigneeId = assignee.id;
  }

  await prisma.complianceItem.update({
    where: { id: itemId },
    data: {
      status: data.status,
      period: data.period,
      dueDate: new Date(data.dueDate),
      assigneeId,
    },
  });

  await logAudit({
    firmId: user.firmId,
    userId: user.id,
    action: "COMPLIANCE_UPDATE",
    entityType: "ComplianceItem",
    entityId: itemId,
    metadata: { from: existing.status, to: data.status },
  });

  const justCompleted = existing.status !== "COMPLETED" && data.status === "COMPLETED";

  revalidatePath("/compliance");
  revalidatePath("/dashboard");
  revalidatePath("/calendar");

  if (justCompleted) {
    redirect(`/clients/${existing.clientId}?addFee=1`);
  }
  return { success: true };
}
