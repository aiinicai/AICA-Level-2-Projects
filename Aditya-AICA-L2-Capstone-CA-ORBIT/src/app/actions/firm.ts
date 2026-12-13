"use server";

import { z } from "zod";
import { revalidatePath } from "next/cache";
import { prisma } from "@/lib/prisma";
import { getCurrentUser } from "@/lib/dal";
import { requireCan } from "@/lib/rbac";
import { logAudit } from "@/lib/audit";

const FirmSchema = z.object({
  name: z.string().trim().min(2, "Firm name is required."),
});

export type UpdateFirmState = { error?: string; success?: boolean } | undefined;

export async function updateFirm(_prevState: UpdateFirmState, formData: FormData): Promise<UpdateFirmState> {
  const user = await getCurrentUser();
  requireCan(user, "settings:manage");

  const parsed = FirmSchema.safeParse({ name: formData.get("name") });
  if (!parsed.success) {
    return { error: parsed.error.issues[0]?.message ?? "Invalid input." };
  }

  const firm = await prisma.firm.update({
    where: { id: user.firmId },
    data: { name: parsed.data.name },
  });

  await logAudit({
    firmId: user.firmId,
    userId: user.id,
    action: "FIRM_UPDATE",
    entityType: "Firm",
    entityId: firm.id,
    metadata: { name: firm.name },
  });

  revalidatePath("/settings");
  return { success: true };
}
