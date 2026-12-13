"use server";

import { z } from "zod";
import { revalidatePath } from "next/cache";
import { prisma } from "@/lib/prisma";
import { getCurrentUser } from "@/lib/dal";
import { requireCan } from "@/lib/rbac";
import { logAudit } from "@/lib/audit";

const FeeSchema = z.object({
  description: z.string().trim().min(2, "Description is required."),
  amount: z.coerce.number().int("Whole rupees only.").positive("Amount must be greater than zero."),
});

export type FeeFormState = { error?: string; success?: boolean } | undefined;

export async function createFee(clientId: string, _prevState: FeeFormState, formData: FormData): Promise<FeeFormState> {
  const user = await getCurrentUser();
  requireCan(user, "fee:manage");

  const client = await prisma.client.findFirst({ where: { id: clientId, firmId: user.firmId } });
  if (!client) return { error: "Client not found." };

  const parsed = FeeSchema.safeParse({
    description: formData.get("description"),
    amount: formData.get("amount"),
  });
  if (!parsed.success) {
    return { error: parsed.error.issues[0]?.message ?? "Invalid input." };
  }

  const fee = await prisma.fee.create({
    data: {
      firmId: user.firmId,
      clientId,
      description: parsed.data.description,
      amount: parsed.data.amount,
      createdById: user.id,
    },
  });

  await logAudit({
    firmId: user.firmId,
    userId: user.id,
    action: "FEE_CREATE",
    entityType: "Fee",
    entityId: fee.id,
    metadata: { clientId, amount: fee.amount },
  });

  revalidatePath(`/clients/${clientId}`);
  revalidatePath("/dashboard");
}

const EditFeeSchema = z.object({
  description: z.string().trim().min(2, "Description is required."),
  amount: z.coerce.number().int("Whole rupees only.").positive("Amount must be greater than zero."),
  received: z.coerce.boolean(),
});

export async function updateFee(feeId: string, _prevState: FeeFormState, formData: FormData): Promise<FeeFormState> {
  const user = await getCurrentUser();
  requireCan(user, "fee:manage");

  const existing = await prisma.fee.findFirst({ where: { id: feeId, firmId: user.firmId } });
  if (!existing) return { error: "Fee entry not found." };

  const parsed = EditFeeSchema.safeParse({
    description: formData.get("description"),
    amount: formData.get("amount"),
    received: formData.get("received") === "on",
  });
  if (!parsed.success) {
    return { error: parsed.error.issues[0]?.message ?? "Invalid input." };
  }
  const data = parsed.data;

  // "received" flipping true -> reduces outstanding by this amount (it's
  // simply excluded from the outstanding sum from this point on); flipping
  // back false re-adds it. receivedAt tracks when it was last marked so.
  const justMarkedReceived = data.received && !existing.received;
  const justMarkedUnreceived = !data.received && existing.received;

  await prisma.fee.update({
    where: { id: feeId },
    data: {
      description: data.description,
      amount: data.amount,
      received: data.received,
      receivedAt: justMarkedReceived ? new Date() : justMarkedUnreceived ? null : existing.receivedAt,
    },
  });

  await logAudit({
    firmId: user.firmId,
    userId: user.id,
    action: "FEE_UPDATE",
    entityType: "Fee",
    entityId: feeId,
    metadata: { received: data.received, amount: data.amount },
  });

  revalidatePath(`/clients/${existing.clientId}`);
  revalidatePath("/dashboard");
  return { success: true };
}
