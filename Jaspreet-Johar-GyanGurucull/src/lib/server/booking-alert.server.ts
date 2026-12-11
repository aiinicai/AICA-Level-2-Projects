import type { Database } from "@/integrations/supabase/types";

type Booking = Database["public"]["Tables"]["bookings"]["Row"];
export type BookingAlert = Pick<Booking, "id" | "name" | "email" | "phone" | "date" | "start_time" | "duration_minutes" | "amount" | "payment_ref" | "state">;

const BOOKING_ALERT_WEBHOOK_URL = "https://jaspreetai.app.n8n.cloud/webhook/gyan-gurucull-booking-alert";

export async function processBookingAlert(booking: BookingAlert, dependencies: {
  webhookKey: string | undefined;
  request?: typeof fetch;
}) {
  if (!dependencies.webhookKey) return { sent: false } as const;
  try {
    const response = await (dependencies.request ?? fetch)(BOOKING_ALERT_WEBHOOK_URL, {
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
    return { sent: response.ok } as const;
  } catch {
    // Alert delivery is best-effort and must never affect the client's booking.
    return { sent: false } as const;
  }
}
