import "server-only";
import { prisma } from "@/lib/prisma";

export async function getOutstandingByClient(firmId: string) {
  const clients = await prisma.client.findMany({
    where: { firmId },
    include: { fees: true },
  });

  return clients
    .map((c) => {
      const outstanding = c.fees.filter((f) => !f.received).reduce((sum, f) => sum + f.amount, 0);
      const totalBilled = c.fees.reduce((sum, f) => sum + f.amount, 0);
      return { id: c.id, name: c.name, outstanding, totalBilled, feeCount: c.fees.length };
    })
    .filter((c) => c.feeCount > 0)
    .sort((a, b) => b.outstanding - a.outstanding);
}
