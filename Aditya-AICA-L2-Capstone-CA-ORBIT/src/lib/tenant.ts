import "server-only";
import { prisma } from "@/lib/prisma";

/**
 * Every function in this file takes a firmId and scopes its Prisma query
 * accordingly. This is the ONLY place tenant-scoped reads should be written
 * for the entities below — never call prisma.client.findMany() etc. directly
 * from a page/action without going through (or mirroring) one of these, or
 * a firm's data can leak across tenants.
 */

export function getScopedClients(firmId: string) {
  return prisma.client.findMany({
    where: { firmId },
    include: { relationshipManager: { select: { id: true, name: true } } },
    orderBy: { name: "asc" },
  });
}

export async function getScopedClientById(firmId: string, clientId: string) {
  const client = await prisma.client.findFirst({
    where: { id: clientId, firmId },
    include: {
      relationshipManager: { select: { id: true, name: true } },
      complianceItems: { orderBy: { dueDate: "asc" } },
      tasks: { orderBy: { dueDate: "asc" } },
      documents: { orderBy: { createdAt: "desc" } },
    },
  });
  return client; // null if not found OR belongs to another firm
}

export function getScopedComplianceItems(firmId: string) {
  return prisma.complianceItem.findMany({
    where: { firmId },
    include: {
      client: { select: { id: true, name: true, entityType: true } },
      assignee: { select: { id: true, name: true } },
    },
    orderBy: { dueDate: "asc" },
  });
}

export async function getScopedComplianceItemById(firmId: string, id: string) {
  return prisma.complianceItem.findFirst({
    where: { id, firmId },
    include: { client: true, assignee: true, checklistItems: { include: { document: true } } },
  });
}

export function getScopedTasks(firmId: string) {
  return prisma.task.findMany({
    where: { firmId },
    include: {
      client: { select: { id: true, name: true } },
      assignee: { select: { id: true, name: true } },
    },
    orderBy: [{ dueDate: "asc" }],
  });
}

export function getScopedDocuments(firmId: string) {
  return prisma.document.findMany({
    where: { firmId },
    include: {
      client: { select: { id: true, name: true } },
      uploadedBy: { select: { id: true, name: true } },
    },
    orderBy: { createdAt: "desc" },
  });
}

export async function getScopedDocumentById(firmId: string, id: string) {
  return prisma.document.findFirst({ where: { id, firmId } });
}

export function getScopedFeesForClient(firmId: string, clientId: string) {
  return prisma.fee.findMany({
    where: { firmId, clientId },
    orderBy: { createdAt: "desc" },
  });
}

export function getScopedUsers(firmId: string) {
  return prisma.user.findMany({
    where: { firmId },
    select: { id: true, name: true, email: true, role: true, active: true },
    orderBy: { name: "asc" },
  });
}
