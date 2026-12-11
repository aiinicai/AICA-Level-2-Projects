import { z } from "zod";
import { courses } from "./course-data";

export const MCQ_PRICE = 499;
export const MCQ_ACCESS_DAYS = 15;
export const mcqPaymentSchema = z.object({ course: z.enum(courses), paymentRef: z.string().trim().regex(/^\d{12}$/, "Enter exactly 12 digits for the UPI reference number") });
export type McqAccessPurchase = { course: string; status: string; access_until: string | null };
export function hasMcqAccess(purchase: McqAccessPurchase, course: string, now = Date.now()) {
  return purchase.course === course && purchase.status === "active" && purchase.access_until !== null && Date.parse(purchase.access_until) > now;
}
export function accessExpiry(now = Date.now()) { return new Date(now + MCQ_ACCESS_DAYS * 24 * 60 * 60 * 1000).toISOString(); }
export function purchaseStatus(purchase: McqAccessPurchase, now = Date.now()) {
  return purchase.status === "active" && (!purchase.access_until || Date.parse(purchase.access_until) <= now) ? "expired" : purchase.status;
}
export function formatMcqExpiry(value: string) {
  return new Intl.DateTimeFormat("en-IN", { timeZone: "Asia/Kolkata", day: "numeric", month: "short", year: "numeric", hour: "numeric", minute: "2-digit" }).format(new Date(value)) + " IST";
}
