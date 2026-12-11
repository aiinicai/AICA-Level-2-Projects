import type { Database } from "@/integrations/supabase/types";

type Booking = Database["public"]["Tables"]["bookings"]["Row"];
export type ApprovalBooking = Pick<Booking, "id" | "name" | "email" | "phone" | "date" | "start_time" | "duration_minutes" | "amount" | "payment_ref" | "state" | "status" | "approval_webhook_sent_at">;

const APPROVAL_WEBHOOK_URL = "https://jaspreetai.app.n8n.cloud/webhook/gyan-gurucull-approved";

export async function processBookingApproval(booking: ApprovalBooking, dependencies: {
  webhookKey: string | undefined;
  saveApproved: () => Promise<void>;
  markDelivered: () => Promise<void>;
  request?: typeof fetch;
}) {
  if (booking.status === "rejected") throw new Error("Rejected bookings cannot be approved.");
  if (booking.status === "approved" && booking.approval_webhook_sent_at) {
    return { success: true, webhookSent: true, warning: "" };
  }
  if (!dependencies.webhookKey) throw new Error("Add N8N_WEBHOOK_KEY before approving bookings.");

  // Persist approval before notifying n8n. Retries never change a rejected booking.
  await dependencies.saveApproved();
  try {
    const response = await (dependencies.request ?? fetch)(APPROVAL_WEBHOOK_URL, {
      method: "POST",
      redirect: "manual",
      signal: AbortSignal.timeout(30_000),
      headers: { "Content-Type": "application/json", "X-GG-Key": dependencies.webhookKey },
      body: JSON.stringify({
        booking_id: booking.id,
        name: booking.name,
        email: booking.email,
        phone: booking.phone,
        date: booking.date.slice(0, 10),
        start_time: booking.start_time.slice(0, 5),
        duration_minutes: booking.duration_minutes,
        amount: booking.amount,
        payment_ref: booking.payment_ref,
        state: booking.state,
      }),
    });
    if (!response.ok) {
      // Do not log the response body: a webhook could echo its shared key.
      console.error("n8n approval delivery failed", response.status);
      return { success: true, webhookSent: false, warning: `Booking approved, but n8n did not accept the notification (HTTP ${response.status}). Retry n8n from All Bookings.` };
    }
    await dependencies.markDelivered();
    return { success: true, webhookSent: true, warning: "" };
  } catch {
    console.error("n8n approval delivery could not be confirmed");
    return { success: true, webhookSent: false, warning: "Booking approved, but n8n delivery could not be confirmed. Check n8n executions before retrying from All Bookings to avoid duplicate notifications." };
  }
}