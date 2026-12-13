"use server";

import { z } from "zod";
import { revalidatePath } from "next/cache";
import { prisma } from "@/lib/prisma";
import { getCurrentUser } from "@/lib/dal";
import { requireCan } from "@/lib/rbac";
import { logAudit } from "@/lib/audit";
import { parseDDMMYYYY } from "@/lib/dateFormat";

const Schema = z.object({
  invoiceRaised: z.enum(["YES", "NO"]),
  // Optional: DD/MM/YYYY, blank, or omitted. Only meaningful when raised
  // is YES — validated/parsed below, not by the schema itself, so an
  // empty string here is fine (falls back to today/the existing date).
  invoiceDate: z.string().trim().optional(),
});

export type UpdateInvoiceRaisedState = { error?: string; success?: boolean } | undefined;

/** Sets Client.invoiceRaised (and, when raised, its date) directly — both
 * are manually controlled by the firm, not inferred from Fee records. */
export async function updateInvoiceRaised(
  clientId: string,
  _prevState: UpdateInvoiceRaisedState,
  formData: FormData
): Promise<UpdateInvoiceRaisedState> {
  const user = await getCurrentUser();
  requireCan(user, "fee:manage");

  const client = await prisma.client.findFirst({ where: { id: clientId, firmId: user.firmId } });
  if (!client) return { error: "Client not found." };

  const parsed = Schema.safeParse({
    invoiceRaised: formData.get("invoiceRaised"),
    invoiceDate: formData.get("invoiceDate") || undefined,
  });
  if (!parsed.success) return { error: "Invalid input." };
  const raised = parsed.data.invoiceRaised === "YES";

  let invoiceRaisedAt: Date | null = null;
  if (raised) {
    if (parsed.data.invoiceDate) {
      const typed = parseDDMMYYYY(parsed.data.invoiceDate);
      if (!typed) return { error: "Enter a valid invoice date as DD/MM/YYYY." };
      invoiceRaisedAt = typed;
    } else {
      // Left blank: keep the existing date if there is one, else stamp today.
      invoiceRaisedAt = client.invoiceRaisedAt ?? new Date();
    }
  }

  await prisma.client.update({
    where: { id: clientId },
    data: { invoiceRaised: raised, invoiceRaisedAt },
  });

  await logAudit({
    firmId: user.firmId,
    userId: user.id,
    action: "INVOICE_RAISED_UPDATE",
    entityType: "Client",
    entityId: clientId,
    metadata: { invoiceRaised: raised },
  });

  revalidatePath("/invoices");
  revalidatePath("/dashboard");
  revalidatePath(`/clients/${clientId}`);
  return { success: true };
}
