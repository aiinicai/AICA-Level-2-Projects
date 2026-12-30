import { supabaseAdmin } from "@/integrations/supabase/client.server";

import {
  effectiveDue,
  INVOICE_KINDS,
  invoiceStatus,
  type Adjustment,
  type InvoiceKind,
  type InvoiceStatus,
} from "./family";

export type AccountLine = {
  kind: InvoiceKind;
  status: InvoiceStatus;
  invoiceAmount: number;
  adjustments: Adjustment[];
  totalDue: number;
  received: number;
};

export type AccountsSummary = {
  totals: { due: number; received: number; outstanding: number };
  families: { name: string; due: number; received: number; outstanding: number; lines: AccountLine[] }[];
};

/**
 * The read-only accounts report for the host. It carries amounts and notes only: no family
 * codes, no file links, and nothing the host could change.
 */
export async function accountsSummary(): Promise<AccountsSummary> {
  const [families, invoices, adjustments] = await Promise.all([
    supabaseAdmin.from("families").select("id, name").order("name"),
    supabaseAdmin.from("family_invoices").select("family_id, kind, amount_due, amount_received, file_path"),
    supabaseAdmin.from("family_adjustments").select("family_id, kind, amount, note, created_at").order("created_at"),
  ]);
  if (families.error || invoices.error || adjustments.error) throw new Error("Could not read the accounts.");

  const rows = families.data.map((family) => {
    const lines = INVOICE_KINDS.map((kind): AccountLine => {
      const invoice = invoices.data.find((i) => i.family_id === family.id && i.kind === kind);
      const adjusts = adjustments.data
        .filter((a) => a.family_id === family.id && a.kind === kind)
        .map((a) => ({ amount: a.amount, note: a.note }));
      const base = invoice?.amount_due ?? 0;
      const received = invoice?.amount_received ?? 0;
      const totalDue = effectiveDue(base, adjusts);
      return {
        kind,
        status: invoiceStatus(totalDue, received, Boolean(invoice?.file_path), adjusts.length > 0),
        invoiceAmount: base,
        adjustments: adjusts,
        totalDue,
        received,
      };
    });
    const due = lines.reduce((sum, l) => sum + l.totalDue, 0);
    const received = lines.reduce((sum, l) => sum + l.received, 0);
    return { name: family.name, due, received, outstanding: Math.max(due - received, 0), lines };
  });

  const due = rows.reduce((sum, f) => sum + f.due, 0);
  const received = rows.reduce((sum, f) => sum + f.received, 0);
  return { totals: { due, received, outstanding: rows.reduce((sum, f) => sum + f.outstanding, 0) }, families: rows };
}