"use server";

import { z } from "zod";
import { revalidatePath } from "next/cache";
import { prisma } from "@/lib/prisma";
import { getCurrentUser } from "@/lib/dal";
import { requireCan } from "@/lib/rbac";
import { logAudit } from "@/lib/audit";

const TaskSchema = z.object({
  title: z.string().trim().min(2, "Title is required."),
  clientId: z.string().trim().optional(),
  assigneeId: z.string().trim().optional(),
  priority: z.enum(["LOW", "MEDIUM", "HIGH", "CRITICAL"]),
  dueDate: z.string().trim().optional(),
});

export type CreateTaskState = { error?: string } | undefined;

export async function createTask(_prevState: CreateTaskState, formData: FormData): Promise<CreateTaskState> {
  const user = await getCurrentUser();
  requireCan(user, "task:assign");

  const parsed = TaskSchema.safeParse({
    title: formData.get("title"),
    clientId: formData.get("clientId") || undefined,
    assigneeId: formData.get("assigneeId") || undefined,
    priority: formData.get("priority") || "MEDIUM",
    dueDate: formData.get("dueDate") || undefined,
  });

  if (!parsed.success) {
    return { error: parsed.error.issues[0]?.message ?? "Invalid input." };
  }
  const data = parsed.data;

  // Confirm any referenced client/assignee actually belongs to this firm.
  let clientId: string | null = null;
  if (data.clientId) {
    const client = await prisma.client.findFirst({ where: { id: data.clientId, firmId: user.firmId } });
    if (!client) return { error: "Selected client not found." };
    clientId = client.id;
  }
  let assigneeId: string | null = null;
  if (data.assigneeId) {
    const assignee = await prisma.user.findFirst({ where: { id: data.assigneeId, firmId: user.firmId } });
    if (!assignee) return { error: "Selected assignee not found." };
    assigneeId = assignee.id;
  }

  const task = await prisma.task.create({
    data: {
      firmId: user.firmId,
      title: data.title,
      clientId,
      assigneeId,
      priority: data.priority,
      dueDate: data.dueDate ? new Date(data.dueDate) : null,
    },
  });

  await logAudit({
    firmId: user.firmId,
    userId: user.id,
    action: "TASK_CREATE",
    entityType: "Task",
    entityId: task.id,
    metadata: { title: task.title },
  });

  revalidatePath("/tasks");
  revalidatePath("/dashboard");
}
