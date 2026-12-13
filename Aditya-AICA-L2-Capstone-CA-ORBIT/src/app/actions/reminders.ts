"use server";

import { z } from "zod";
import { revalidatePath } from "next/cache";
import { prisma } from "@/lib/prisma";
import { getCurrentUser } from "@/lib/dal";
import { requireCan } from "@/lib/rbac";
import { logAudit } from "@/lib/audit";
import { parseDDMMYYYY } from "@/lib/dateFormat";

const MODE_VALUES = ["EMAIL", "MSG", "POST"] as const;

const DATE_FIELD = z
  .string()
  .trim()
  .regex(/^\d{2}\/\d{2}\/\d{4}$/, "Enter date as DD/MM/YYYY.");

const ReminderSchema = z.object({
  mode: z.enum(MODE_VALUES),
  sentAt: DATE_FIELD,
  notes: z.string().trim().optional(),
});

export type ReminderFormState = { error?: string } | undefined;

export async function logReminder(
  clientId: string,
  _prevState: ReminderFormState,
  formData: FormData
): Promise<ReminderFormState> {
  const user = await getCurrentUser();
  requireCan(user, "fee:manage"); // billing-adjacent — same Manager+ tier as fees

  const client = await prisma.client.findFirst({ where: { id: clientId, firmId: user.firmId } });
  if (!client) return { error: "Client not found." };

  const parsed = ReminderSchema.safeParse({
    mode: formData.get("mode"),
    sentAt: formData.get("sentAt"),
    notes: formData.get("notes") || undefined,
  });
  if (!parsed.success) {
    return { error: parsed.error.issues[0]?.message ?? "Invalid input." };
  }
  const data = parsed.data;

  const sentAt = parseDDMMYYYY(data.sentAt);
  if (!sentAt) return { error: "Enter a valid date as DD/MM/YYYY." };

  const reminder = await prisma.feeReminder.create({
    data: {
      firmId: user.firmId,
      clientId,
      mode: data.mode,
      sentAt,
      notes: data.notes || null,
      createdById: user.id,
    },
  });

  await logAudit({
    firmId: user.firmId,
    userId: user.id,
    action: "REMINDER_LOG",
    entityType: "FeeReminder",
    entityId: reminder.id,
    metadata: { clientId, mode: data.mode },
  });

  revalidatePath("/invoices");
  revalidatePath(`/clients/${clientId}`);
}

const UpdateReminderSchema = z.object({
  mode: z.enum(MODE_VALUES),
  sentAt: DATE_FIELD,
});

export type UpdateReminderState = { error?: string; success?: boolean } | undefined;

/** Edits the date/mode of an *existing* reminder entry in place — for
 * correcting the last-logged reminder (e.g. it was backdated or the wrong
 * mode was picked), as opposed to `logReminder`, which always adds a new
 * history row. */
export async function updateReminder(
  reminderId: string,
  _prevState: UpdateReminderState,
  formData: FormData
): Promise<UpdateReminderState> {
  const user = await getCurrentUser();
  requireCan(user, "fee:manage");

  const reminder = await prisma.feeReminder.findFirst({ where: { id: reminderId, firmId: user.firmId } });
  if (!reminder) return { error: "Reminder not found." };

  const parsed = UpdateReminderSchema.safeParse({
    mode: formData.get("mode"),
    sentAt: formData.get("sentAt"),
  });
  if (!parsed.success) {
    return { error: parsed.error.issues[0]?.message ?? "Invalid input." };
  }
  const data = parsed.data;

  const sentAt = parseDDMMYYYY(data.sentAt);
  if (!sentAt) return { error: "Enter a valid date as DD/MM/YYYY." };

  await prisma.feeReminder.update({
    where: { id: reminderId },
    data: { mode: data.mode, sentAt },
  });

  await logAudit({
    firmId: user.firmId,
    userId: user.id,
    action: "REMINDER_UPDATE",
    entityType: "FeeReminder",
    entityId: reminderId,
    metadata: { clientId: reminder.clientId, mode: data.mode },
  });

  revalidatePath("/invoices");
  revalidatePath(`/clients/${reminder.clientId}`);
  return { success: true };
}
