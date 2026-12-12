import { createServerFn } from "@tanstack/react-start";
import { z } from "zod";

export const notifyAdminBooking = createServerFn({ method: "POST" })
  .inputValidator((data) => z.object({ bookingId: z.string().uuid() }).parse(data))
  .handler(async ({ data }) => {
    const { supabaseAdmin } = await import("@/integrations/supabase/client.server");
    // Atomically claim one alert for a newly saved Pending booking. The client
    // receives no booking details and a duplicate call cannot send another alert.
    const { data: booking, error } = await supabaseAdmin.from("bookings")
      .update({ admin_notified_at: new Date().toISOString() })
      .eq("id", data.bookingId).eq("status", "pending").is("admin_notified_at", null)
      .select().maybeSingle();
    if (error) {
      console.error("Could not claim the new-booking alert");
      return { sent: false };
    }
    if (!booking) return { sent: false };
    const { processBookingAlert } = await import("./server/booking-alert.server");
    return processBookingAlert(booking, { webhookKey: process.env["N8N_WEBHOOK_KEY"] });
  });
