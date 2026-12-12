import { createFileRoute } from "@tanstack/react-router";

export const Route = createFileRoute("/api/public/mark-booking-approved")({
  server: {
    handlers: {
      POST: async ({ request }) => {
        const { handleMarkBookingApproved } = await import("@/lib/server/mark-booking-approved.server");
        return handleMarkBookingApproved(request, {
          webhookKey: process.env["N8N_WEBHOOK_KEY"],
          approve: async (bookingId) => {
            const { supabaseAdmin } = await import("@/integrations/supabase/client.server");
            const { data: booking, error } = await supabaseAdmin.from("bookings")
              .update({ status: "approved", reject_reason: null })
              .eq("id", bookingId)
              .select("id")
              .maybeSingle();
            if (error) throw error;
            return Boolean(booking);
          },
        });
      },
    },
  },
});
