"use server";

import { z } from "zod";
import { randomBytes } from "crypto";
import bcrypt from "bcryptjs";
import { revalidatePath } from "next/cache";
import { prisma } from "@/lib/prisma";
import { getCurrentUser } from "@/lib/dal";
import { requireCan } from "@/lib/rbac";
import { logAudit } from "@/lib/audit";

const InviteSchema = z.object({
  name: z.string().trim().min(2, "Name is required."),
  email: z.string().trim().email("Enter a valid email."),
  role: z.enum(["PARTNER", "MANAGER", "SENIOR", "STAFF"]),
});

export type InviteUserState = { error?: string; tempPassword?: string; name?: string } | undefined;

function generateTempPassword() {
  // Readable-ish random password for a demo "invite" flow — real email
  // delivery / invite-link flow is a later phase; for now the Partner is
  // shown this once and relays it out of band.
  return randomBytes(6).toString("base64url") + "!1";
}

export async function inviteUser(_prevState: InviteUserState, formData: FormData): Promise<InviteUserState> {
  const user = await getCurrentUser();
  requireCan(user, "user:manage");

  const parsed = InviteSchema.safeParse({
    name: formData.get("name"),
    email: formData.get("email"),
    role: formData.get("role"),
  });
  if (!parsed.success) {
    return { error: parsed.error.issues[0]?.message ?? "Invalid input." };
  }
  const data = parsed.data;

  const existing = await prisma.user.findUnique({ where: { email: data.email.toLowerCase() } });
  if (existing) {
    return { error: "A user with this email already exists." };
  }

  const tempPassword = generateTempPassword();
  const passwordHash = await bcrypt.hash(tempPassword, 10);

  const newUser = await prisma.user.create({
    data: {
      firmId: user.firmId,
      name: data.name,
      email: data.email.toLowerCase(),
      passwordHash,
      role: data.role,
    },
  });

  await logAudit({
    firmId: user.firmId,
    userId: user.id,
    action: "USER_INVITE",
    entityType: "User",
    entityId: newUser.id,
    metadata: { email: newUser.email, role: newUser.role },
  });

  revalidatePath("/settings");
  return { tempPassword, name: newUser.name };
}

const EditUserSchema = z.object({
  name: z.string().trim().min(2, "Name is required."),
  email: z.string().trim().email("Enter a valid email."),
  role: z.enum(["PARTNER", "MANAGER", "SENIOR", "STAFF"]),
});

export type EditUserState = { error?: string; success?: boolean } | undefined;

export async function updateTeamMember(
  userId: string,
  _prevState: EditUserState,
  formData: FormData
): Promise<EditUserState> {
  const user = await getCurrentUser();
  requireCan(user, "user:manage");

  const target = await prisma.user.findFirst({ where: { id: userId, firmId: user.firmId } });
  if (!target) return { error: "Team member not found." };

  const parsed = EditUserSchema.safeParse({
    name: formData.get("name"),
    email: formData.get("email"),
    role: formData.get("role"),
  });
  if (!parsed.success) {
    return { error: parsed.error.issues[0]?.message ?? "Invalid input." };
  }
  const data = parsed.data;

  // A demoted-from-Partner user can't leave the firm with zero partners.
  if (target.role === "PARTNER" && data.role !== "PARTNER") {
    const partnerCount = await prisma.user.count({ where: { firmId: user.firmId, role: "PARTNER", active: true } });
    if (partnerCount <= 1) {
      return { error: "The firm must always have at least one active Partner." };
    }
  }

  const emailTaken = await prisma.user.findFirst({
    where: { email: data.email.toLowerCase(), NOT: { id: userId } },
  });
  if (emailTaken) return { error: "Another user already has this email." };

  await prisma.user.update({
    where: { id: userId },
    data: { name: data.name, email: data.email.toLowerCase(), role: data.role },
  });

  await logAudit({
    firmId: user.firmId,
    userId: user.id,
    action: "USER_UPDATE",
    entityType: "User",
    entityId: userId,
    metadata: { from: target.role, to: data.role },
  });

  revalidatePath("/settings");
  return { success: true };
}

export async function toggleUserActive(userId: string, nextActive: boolean) {
  const user = await getCurrentUser();
  requireCan(user, "user:manage");

  const target = await prisma.user.findFirst({ where: { id: userId, firmId: user.firmId } });
  if (!target) throw new Error("Not found");
  if (target.id === user.id) throw new Error("You cannot deactivate your own account.");

  if (target.role === "PARTNER" && !nextActive) {
    const partnerCount = await prisma.user.count({ where: { firmId: user.firmId, role: "PARTNER", active: true } });
    if (partnerCount <= 1) {
      throw new Error("The firm must always have at least one active Partner.");
    }
  }

  await prisma.user.update({ where: { id: userId }, data: { active: nextActive } });

  await logAudit({
    firmId: user.firmId,
    userId: user.id,
    action: nextActive ? "USER_ACTIVATE" : "USER_DEACTIVATE",
    entityType: "User",
    entityId: userId,
  });

  revalidatePath("/settings");
}
