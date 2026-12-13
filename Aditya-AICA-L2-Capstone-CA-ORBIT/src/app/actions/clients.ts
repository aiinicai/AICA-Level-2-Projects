"use server";

import { z } from "zod";
import { redirect } from "next/navigation";
import { revalidatePath } from "next/cache";
import { prisma } from "@/lib/prisma";
import { getCurrentUser } from "@/lib/dal";
import { requireCan } from "@/lib/rbac";
import { logAudit } from "@/lib/audit";
import { deleteStoredFile } from "@/lib/storage";

const ClientSchema = z.object({
  name: z.string().trim().min(2, "Name is required."),
  entityType: z.enum(["INDIVIDUAL", "PROPRIETORSHIP", "PARTNERSHIP", "LLP", "COMPANY", "TRUST", "OTHER"]),
  pan: z.string().trim().optional(),
  gstin: z.string().trim().optional(),
  tan: z.string().trim().optional(),
  cin: z.string().trim().optional(),
  industry: z.string().trim().optional(),
  mobile: z.string().trim().optional(),
  email: z.string().trim().refine((v) => v === "" || z.string().email().safeParse(v).success, "Enter a valid email.").optional(),
  relationshipManagerId: z.string().trim().optional(),
});

export type CreateClientState = { error?: string } | undefined;

export async function createClient(_prevState: CreateClientState, formData: FormData): Promise<CreateClientState> {
  const user = await getCurrentUser();
  requireCan(user, "client:create");

  const parsed = ClientSchema.safeParse({
    name: formData.get("name"),
    entityType: formData.get("entityType"),
    pan: formData.get("pan") || undefined,
    gstin: formData.get("gstin") || undefined,
    tan: formData.get("tan") || undefined,
    cin: formData.get("cin") || undefined,
    industry: formData.get("industry") || undefined,
    mobile: formData.get("mobile") || undefined,
    email: formData.get("email") || undefined,
    relationshipManagerId: formData.get("relationshipManagerId") || undefined,
  });

  if (!parsed.success) {
    return { error: parsed.error.issues[0]?.message ?? "Invalid input." };
  }
  const data = parsed.data;

  // If a relationship manager was picked, confirm they actually belong to
  // this firm before linking them.
  let relationshipManagerId: string | null = null;
  if (data.relationshipManagerId) {
    const rm = await prisma.user.findFirst({ where: { id: data.relationshipManagerId, firmId: user.firmId } });
    if (!rm) return { error: "Selected relationship manager not found." };
    relationshipManagerId = rm.id;
  }

  const client = await prisma.client.create({
    data: {
      firmId: user.firmId,
      name: data.name,
      entityType: data.entityType,
      pan: data.pan || null,
      gstin: data.gstin || null,
      tan: data.tan || null,
      cin: data.cin || null,
      industry: data.industry || null,
      mobile: data.mobile || null,
      email: data.email || null,
      relationshipManagerId,
    },
  });

  await logAudit({
    firmId: user.firmId,
    userId: user.id,
    action: "CLIENT_CREATE",
    entityType: "Client",
    entityId: client.id,
    metadata: { name: client.name },
  });

  revalidatePath("/clients");
  revalidatePath("/dashboard");
  redirect(`/clients/${client.id}`);
}

export type UpdateClientState = { error?: string; success?: boolean } | undefined;

export async function updateClient(
  clientId: string,
  _prevState: UpdateClientState,
  formData: FormData
): Promise<UpdateClientState> {
  const user = await getCurrentUser();
  requireCan(user, "client:create"); // same authority level as creating one

  const existing = await prisma.client.findFirst({ where: { id: clientId, firmId: user.firmId } });
  if (!existing) return { error: "Client not found." };

  const parsed = ClientSchema.safeParse({
    name: formData.get("name"),
    entityType: formData.get("entityType"),
    pan: formData.get("pan") || undefined,
    gstin: formData.get("gstin") || undefined,
    tan: formData.get("tan") || undefined,
    cin: formData.get("cin") || undefined,
    industry: formData.get("industry") || undefined,
    mobile: formData.get("mobile") || undefined,
    email: formData.get("email") || undefined,
    relationshipManagerId: formData.get("relationshipManagerId") || undefined,
  });
  if (!parsed.success) {
    return { error: parsed.error.issues[0]?.message ?? "Invalid input." };
  }
  const data = parsed.data;

  let relationshipManagerId: string | null = null;
  if (data.relationshipManagerId) {
    const rm = await prisma.user.findFirst({ where: { id: data.relationshipManagerId, firmId: user.firmId } });
    if (!rm) return { error: "Selected relationship manager not found." };
    relationshipManagerId = rm.id;
  }

  await prisma.client.update({
    where: { id: clientId },
    data: {
      name: data.name,
      entityType: data.entityType,
      pan: data.pan || null,
      gstin: data.gstin || null,
      tan: data.tan || null,
      cin: data.cin || null,
      industry: data.industry || null,
      mobile: data.mobile || null,
      email: data.email || null,
      relationshipManagerId,
    },
  });

  await logAudit({
    firmId: user.firmId,
    userId: user.id,
    action: "CLIENT_UPDATE",
    entityType: "Client",
    entityId: clientId,
  });

  revalidatePath("/clients");
  revalidatePath(`/clients/${clientId}`);
  return { success: true };
}

/**
 * Deletes a client and everything scoped to it (compliance items, tasks,
 * document checklist entries, documents — both the DB rows and their files
 * on disk). Partner-only. Audit log rows referencing this client's records
 * are deliberately NOT deleted — an audit trail should survive the thing
 * it was auditing being removed.
 */
export async function deleteClient(clientId: string) {
  const user = await getCurrentUser();
  requireCan(user, "client:delete");

  const client = await prisma.client.findFirst({
    where: { id: clientId, firmId: user.firmId },
    include: { documents: true },
  });
  if (!client) throw new Error("Not found");

  await prisma.$transaction([
    prisma.documentChecklistItem.deleteMany({ where: { complianceItem: { clientId } } }),
    prisma.document.deleteMany({ where: { clientId } }),
    prisma.task.deleteMany({ where: { clientId } }),
    prisma.complianceItem.deleteMany({ where: { clientId } }),
    prisma.feeReminder.deleteMany({ where: { clientId } }),
    prisma.fee.deleteMany({ where: { clientId } }),
    prisma.client.delete({ where: { id: clientId } }),
  ]);

  // Best-effort file cleanup, after the DB transaction has committed.
  await Promise.all(client.documents.map((d) => deleteStoredFile(d.storagePath)));

  await logAudit({
    firmId: user.firmId,
    userId: user.id,
    action: "CLIENT_DELETE",
    entityType: "Client",
    entityId: clientId,
    metadata: { name: client.name },
  });

  revalidatePath("/clients");
  revalidatePath("/dashboard");
  redirect("/clients");
}
