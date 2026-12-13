"use client";

import { useState } from "react";
import Link from "next/link";
import { Badge } from "@/components/ui/Badge";
import { LogReminderForm } from "@/components/invoices/LogReminderForm";
import { EditReminderForm } from "@/components/invoices/EditReminderForm";
import { EditInvoiceRaisedForm } from "@/components/invoices/EditInvoiceRaisedForm";

const MODE_LABEL: Record<string, string> = {
  EMAIL: "Mail",
  MSG: "Msg",
  POST: "Post",
};

export function InvoiceRow({
  row,
  canManage,
}: {
  row: {
    id: string;
    name: string;
    invoiceRaised: boolean;
    invoiceDateLabel: string;
    lastReminderId: string | null;
    /** DD/MM/YYYY, or "—" if no reminder logged yet */
    lastReminderDateLabel: string;
    lastReminderMode: string | null;
  };
  canManage: boolean;
}) {
  const [editingReminder, setEditingReminder] = useState(false);
  const [editingRaised, setEditingRaised] = useState(false);

  return (
    <tr>
      <td className="px-4 py-2.5 font-medium text-(--color-text)">
        <Link href={`/clients/${row.id}`} className="hover:underline">
          {row.name}
        </Link>
      </td>

      {editingRaised ? (
        <td colSpan={2} className="px-4 py-2.5">
          <EditInvoiceRaisedForm
            clientId={row.id}
            initialRaised={row.invoiceRaised}
            initialDate={row.invoiceDateLabel}
            onDone={() => setEditingRaised(false)}
          />
        </td>
      ) : (
        <>
          <td className="px-4 py-2.5">
            <span className="inline-flex items-center gap-2">
              <Badge tone={row.invoiceRaised ? "success" : "danger"}>{row.invoiceRaised ? "Yes" : "No"}</Badge>
              {canManage && (
                <button
                  onClick={() => setEditingRaised(true)}
                  className="rounded border border-(--color-border) px-1.5 py-0.5 text-xs font-medium text-navy-700 hover:bg-(--color-surface-alt) hover:underline"
                >
                  Edit
                </button>
              )}
            </span>
          </td>
          <td className="px-4 py-2.5 text-(--color-text-muted)">
            <span className="inline-flex items-center gap-2">
              {row.invoiceDateLabel}
              {canManage && row.invoiceRaised && (
                <button
                  onClick={() => setEditingRaised(true)}
                  className="rounded border border-(--color-border) px-1.5 py-0.5 text-xs font-medium text-navy-700 hover:bg-(--color-surface-alt) hover:underline"
                >
                  Edit
                </button>
              )}
            </span>
          </td>
        </>
      )}

      {editingReminder && row.lastReminderId ? (
        <td colSpan={2} className="px-4 py-2.5">
          <EditReminderForm
            reminderId={row.lastReminderId}
            initialDate={row.lastReminderDateLabel}
            initialMode={row.lastReminderMode ?? "EMAIL"}
            onDone={() => setEditingReminder(false)}
          />
        </td>
      ) : (
        <>
          <td className="px-4 py-2.5 text-(--color-text-muted)">
            <span className="inline-flex items-center gap-2">
              {row.lastReminderDateLabel}
              {canManage && row.lastReminderId && (
                <button
                  onClick={() => setEditingReminder(true)}
                  className="rounded border border-(--color-border) px-1.5 py-0.5 text-xs font-medium text-navy-700 hover:bg-(--color-surface-alt) hover:underline"
                >
                  Edit
                </button>
              )}
            </span>
          </td>
          <td className="px-4 py-2.5 text-(--color-text-muted)">
            {row.lastReminderMode ? MODE_LABEL[row.lastReminderMode] : "—"}
          </td>
        </>
      )}

      {canManage && (
        <td className="px-4 py-2.5">
          <LogReminderForm clientId={row.id} />
        </td>
      )}
    </tr>
  );
}
