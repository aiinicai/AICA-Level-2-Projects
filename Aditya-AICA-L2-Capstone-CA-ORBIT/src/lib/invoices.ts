import "server-only";
import { prisma } from "@/lib/prisma";

export async function getInvoiceStatusByClient(firmId: string) {
  const clients = await prisma.client.findMany({
    where: { firmId },
    include: {
      feeReminders: { orderBy: { sentAt: "desc" }, take: 1 },
    },
    orderBy: { name: "asc" },
  });

  return clients.map((c) => {
    const latestReminder = c.feeReminders[0] ?? null;
    return {
      id: c.id,
      name: c.name,
      // Manually set (Client.invoiceRaised), not inferred from Fee records —
      // a client can have fees billed without "invoice raised" meaning the
      // same thing to the firm, so these are tracked independently.
      invoiceRaised: c.invoiceRaised,
      invoiceDate: c.invoiceRaisedAt,
      lastReminderId: latestReminder?.id ?? null,
      lastReminderDate: latestReminder?.sentAt ?? null,
      lastReminderMode: latestReminder?.mode ?? null,
    };
  });
}

export async function countClientsWithInvoiceRaised(firmId: string) {
  return prisma.client.count({ where: { firmId, invoiceRaised: true } });
}
