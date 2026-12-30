import { z } from "zod";

export const INVOICE_KINDS = ["hotel", "food", "tshirt"] as const;
export type InvoiceKind = (typeof INVOICE_KINDS)[number];

export const INVOICE_LABELS: Record<InvoiceKind, string> = {
  hotel: "Hotel booking and invoice",
  food: "Family get-together food invoice",
  tshirt: "T-shirt invoice",
};

/** A family head may unlock "My family" on this many phones at once. */
export const MAX_HEAD_DEVICES = 2;
/** Wrong family codes allowed before a phone is paused. */
export const MAX_CODE_TRIES = 5;
export const CODE_PAUSE_MINUTES = 15;

// No 0/O or 1/I/L, so a code read out over the phone is hard to mistype. 31 characters.
const CODE_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789";

/** A six-character family code. Uses unbiased random bytes. */
export function generateFamilyCode(): string {
  const limit = 256 - (256 % CODE_ALPHABET.length);
  let out = "";
  while (out.length < 6) {
    const bytes = crypto.getRandomValues(new Uint8Array(12));
    for (const b of bytes) {
      if (b < limit && out.length < 6) out += CODE_ALPHABET.charAt(b % CODE_ALPHABET.length);
    }
  }
  return out;
}

/** Codes are compared without spaces, dashes or case. */
export function normaliseFamilyCode(code: string): string {
  return code.replace(/[\s-]/g, "").toUpperCase();
}

export type InvoiceStatus = "not-issued" | "pending" | "part" | "paid" | "overpaid";

export const STATUS_LABELS: Record<InvoiceStatus, string> = {
  "not-issued": "Not issued yet",
  pending: "Pending",
  part: "Part paid",
  paid: "Paid",
  overpaid: "Overpaid",
};

/** One status rule for guests and organisers. Amounts are in rupees. */
export function invoiceStatus(
  due: number,
  received: number,
  hasFile: boolean,
  adjusted = false,
): InvoiceStatus {
  if (due <= 0 && adjusted && received <= 0) return "paid"; // fully waived by adjustments
  if (due <= 0 && !hasFile) return "not-issued";
  if (due <= 0) return received > 0 ? "overpaid" : "pending";
  if (received <= 0) return "pending";
  if (received < due) return "part";
  return received === due ? "paid" : "overpaid";
}

/** One adjustment to an invoice: a plus or minus amount in rupees, with the reason. */
export type Adjustment = { amount: number; note: string };

/** What the family owes after adjustments. Never below zero. */
export function effectiveDue(base: number, adjustments: Adjustment[]): number {
  const total = adjustments.reduce((sum, a) => sum + a.amount, base);
  return Math.max(Math.round(total * 100) / 100, 0);
}

/** Dot colours for each status, shared by the guest and organiser pages. */
export const STATUS_DOT: Record<InvoiceStatus, string> = {
  "not-issued": "bg-slate-400",
  pending: "bg-red-500",
  part: "bg-amber-500",
  paid: "bg-emerald-500",
  overpaid: "bg-sky-500",
};

const rupees = new Intl.NumberFormat("en-IN", {
  style: "currency",
  currency: "INR",
  maximumFractionDigits: 0,
});
export function formatRupees(amount: number): string {
  return rupees.format(amount);
}

/** What a family head sees. Built on the server, only after the family code is accepted. */
export const familyViewSchema = z.object({
  familyName: z.string(),
  paymentNote: z.string(),
  invoices: z.array(
    z.object({
      kind: z.enum(INVOICE_KINDS),
      status: z.enum(["not-issued", "pending", "part", "paid", "overpaid"]),
      amountDue: z.number(),
      adjustments: z.array(z.object({ amount: z.number(), note: z.string() })),
      totalDue: z.number(),
      amountReceived: z.number(),
      note: z.string(),
      fileName: z.string().nullable(),
      fileUrl: z.string().nullable(),
    }),
  ),
});
export type FamilyView = z.infer<typeof familyViewSchema>;