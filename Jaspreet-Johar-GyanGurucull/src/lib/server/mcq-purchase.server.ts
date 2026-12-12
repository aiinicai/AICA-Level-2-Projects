import { MCQ_PURCHASE_URL, sendMcqWebhook } from "./mcq-webhooks.server";
export type PendingMcqPurchase = { user_id: string; user_email: string; user_name: string; course: string; amount: 499; payment_ref: string; upi_reference: string; status: "pending"; access_until: null };
export async function processMcqPurchase(input: { course: string; paymentRef: string }, identity: { id: string; email: string; name: string }, dependencies: { webhookKey: string | undefined; referenceExists: (reference: string) => Promise<boolean>; save: (purchase: PendingMcqPurchase) => Promise<string>; request?: typeof fetch }) {
  const duplicate = { success: false as const, error: "This UPI reference has already been used" };
  if (await dependencies.referenceExists(input.paymentRef)) return duplicate;
  let purchaseId: string;
  try { purchaseId = await dependencies.save({ user_id: identity.id, user_email: identity.email, user_name: identity.name, course: input.course, amount: 499, payment_ref: input.paymentRef, upi_reference: input.paymentRef, status: "pending", access_until: null }); }
  catch (error) {
    if (error && typeof error === "object" && "code" in error && error.code === "23505") return duplicate;
    throw new Error("Your payment details could not be saved. Please try again.");
  }
  await sendMcqWebhook(MCQ_PURCHASE_URL, { purchase_id: purchaseId, name: identity.name, email: identity.email, course: input.course, amount: 499, payment_ref: input.paymentRef }, dependencies.webhookKey, dependencies.request);
  return { success: true as const, purchaseId };
}
