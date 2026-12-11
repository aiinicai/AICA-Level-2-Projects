import type { Database } from "@/integrations/supabase/types";

type Booking = Database["public"]["Tables"]["bookings"]["Row"];
export type RejectionBooking = Pick<Booking, "id" | "name" | "email" | "date" | "start_time" | "duration_minutes" | "amount" | "payment_ref">;

export async function processBookingRejection(reason: string, dependencies: {
  webhookKey: string | undefined;
  saveRejected: () => Promise<RejectionBooking>;
  request?: typeof fetch;
}) {
  // Commit the rejection first; notification failure must never roll it back.
  const booking = await dependencies.saveRejected();
  const failed = { success: true, webhookSent: false, warning: "Rejected, but the email could not be sent" } as const;
  if (!dependencies.webhookKey) return failed;
  try {
    const response = await (dependencies.request ?? fetch)("https://jaspreetai.app.n8n.cloud/webhook/gyan-gurucull-rejected", {
      method: "POST",
      redirect: "manual",
      signal: AbortSignal.timeout(30_000),
      headers: { "Content-Type": "application/json", "X-GG-Key": dependencies.webhookKey },
      body: JSON.stringify({
        booking_id: booking.id,
        name: booking.name,
        email: booking.email,
        date: booking.date.slice(0, 10),
        start_time: booking.start_time.slice(0, 5),
        duration_minutes: booking.duration_minutes,
        amount: booking.amount,
        payment_ref: booking.payment_ref,
        reason,
      }),
    });
    if (!response.ok) return failed;
    return { success: true, webhookSent: true, warning: "" } as const;
  } catch {
    // Never log provider bodies or errors that might contain the shared key.
    return failed;
  }
}