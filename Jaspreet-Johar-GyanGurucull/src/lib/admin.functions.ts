import { createServerFn } from "@tanstack/react-start";
import { requireSupabaseAuth } from "@/integrations/supabase/auth-middleware";
import { z } from "zod";

export const getAdminDashboard = createServerFn({ method: "GET" })
  .middleware([requireSupabaseAuth])
  .handler(async ({ context }) => {
    const { requireAdmin } = await import("./server/require-admin.server");
    await requireAdmin(context.supabase, context.userId);
    const [bookings, subscribers, purchases, profiles, calendar] = await Promise.all([
      context.supabase.from("bookings").select("*").order("created_at", { ascending: false }),
      context.supabase.from("subscribers").select("*").order("created_at", { ascending: false }),
      context.supabase.from("mcq_purchases").select("*").order("created_at", { ascending: false }).limit(1000),
      context.supabase.from("profiles").select("id,email,full_name"),
      context.supabase.rpc("has_role", { _user_id: context.userId, _role: "admin" }),
    ]);
    void calendar;
    for (const result of [bookings, subscribers, purchases, profiles]) if (result.error) throw result.error;
    const { supabaseAdmin } = await import("@/integrations/supabase/client.server");
    const { data: token } = await supabaseAdmin.from("google_calendar_tokens").select("account_email,updated_at").eq("id", 1).maybeSingle();
    return {
      bookings: bookings.data || [],
      subscribers: subscribers.data || [],
      purchases: purchases.data || [],
      profiles: profiles.data || [],
      integrations: {
        calendarConnected: Boolean(token || process.env["GOOGLE_REFRESH_TOKEN"]),
        calendarAccount: token?.account_email || null,
        emailConfigured: Boolean(process.env["RESEND_API_KEY"] && process.env["ADMIN_EMAIL"]),
        googleCredentialsConfigured: Boolean(process.env["GOOGLE_CLIENT_ID"] && process.env["GOOGLE_CLIENT_SECRET"]),
        approvalWebhookConfigured: Boolean(process.env["N8N_WEBHOOK_KEY"]),
      },
    };
  });

export const approveBooking = createServerFn({ method: "POST" })
  .middleware([requireSupabaseAuth])
  .inputValidator((data) => z.object({ bookingId: z.string().uuid() }).parse(data))
  .handler(async ({ context, data }) => {
    const { requireAdmin } = await import("./server/require-admin.server");
    await requireAdmin(context.supabase, context.userId);
    const { data: booking, error } = await context.supabase.from("bookings").select("*").eq("id", data.bookingId).single();
    if (error) throw error;
    const { processBookingApproval } = await import("./server/booking-approval.server");
    return processBookingApproval(booking, {
      webhookKey: process.env["N8N_WEBHOOK_KEY"],
      saveApproved: async () => {
        const { data: updated, error: updateError } = await context.supabase.from("bookings")
          .update({ status: "approved", reject_reason: null })
          .eq("id", booking.id).eq("status", booking.status).select("id").single();
        if (updateError || !updated) throw new Error("Booking changed; refresh the dashboard before approving.");
      },
      markDelivered: async () => {
        const { error: updateError } = await context.supabase.from("bookings")
          .update({ approval_webhook_sent_at: new Date().toISOString() }).eq("id", booking.id);
        if (updateError) throw updateError;
      },
    });
  });

export const rejectBooking = createServerFn({ method: "POST" })
  .middleware([requireSupabaseAuth])
  .inputValidator((data) => z.object({ bookingId: z.string().uuid(), reason: z.string().trim().max(500).optional() }).parse(data))
  .handler(async ({ context, data }) => {
    const { requireAdmin } = await import("./server/require-admin.server");
    await requireAdmin(context.supabase, context.userId);
    const { processBookingRejection } = await import("./server/booking-rejection.server");
    return processBookingRejection(data.reason || "", {
      webhookKey: process.env["N8N_WEBHOOK_KEY"],
      saveRejected: async () => {
        const { data: booking, error } = await context.supabase.from("bookings")
          .update({ status: "rejected", reject_reason: data.reason || null })
          .eq("id", data.bookingId).eq("status", "pending").select().maybeSingle();
        if (error) throw error;
        if (!booking) throw new Error("Booking is no longer pending; refresh the dashboard.");
        return booking;
      },
    });
  });

export const revokePurchase = createServerFn({ method: "POST" })
  .middleware([requireSupabaseAuth])
  .inputValidator((data) => z.object({ purchaseId: z.string().uuid() }).parse(data))
  .handler(async ({ context, data }) => {
    const { requireAdmin } = await import("./server/require-admin.server");
    await requireAdmin(context.supabase, context.userId);
    const { supabaseAdmin } = await import("@/integrations/supabase/client.server");
    const { error } = await supabaseAdmin.from("mcq_purchases").update({ status: "revoked" }).eq("id", data.purchaseId);
    if (error) throw error;
    return { success: true };
  });

export const connectGoogleCalendar = createServerFn({ method: "POST" })
  .middleware([requireSupabaseAuth])
  .inputValidator((data) => z.object({ origin: z.string().url() }).parse(data))
  .handler(async ({ context, data }) => {
    const { requireAdmin } = await import("./server/require-admin.server");
    await requireAdmin(context.supabase, context.userId);
    const clientId = process.env["GOOGLE_CLIENT_ID"];
    const clientSecret = process.env["GOOGLE_CLIENT_SECRET"];
    if (!clientId || !clientSecret) throw new Error("Add the Google client credentials first.");
    const { supabaseAdmin } = await import("@/integrations/supabase/client.server");
    const { data: state, error } = await supabaseAdmin.from("calendar_oauth_states").insert({ user_id: context.userId, expires_at: new Date(Date.now() + 10 * 60_000).toISOString() }).select("state").single();
    if (error) throw error;
    const params = new URLSearchParams({
      client_id: clientId,
      redirect_uri: `${data.origin}/api/public/google-calendar/callback`,
      response_type: "code", scope: "https://www.googleapis.com/auth/calendar.events openid email",
      access_type: "offline", prompt: "consent", state: state.state,
    });
    return { url: `https://accounts.google.com/o/oauth2/v2/auth?${params.toString()}` };
  });

export const createUpdateUpload = createServerFn({ method: "POST" })
  .middleware([requireSupabaseAuth])
  .inputValidator((data) => z.object({ filename: z.string().min(1).max(180) }).parse(data))
  .handler(async ({ context, data }) => {
    const { requireAdmin } = await import("./server/require-admin.server");
    await requireAdmin(context.supabase, context.userId);
    const safeName = data.filename.replace(/[^a-zA-Z0-9._-]/g, "-");
    const path = `${context.userId}/${crypto.randomUUID()}-${safeName}`;
    const { supabaseAdmin } = await import("@/integrations/supabase/client.server");
    const { data: upload, error } = await supabaseAdmin.storage.from("subscriber-updates").createSignedUploadUrl(path);
    if (error) throw error;
    return { path, token: upload.token };
  });

export const sendSubscriberUpdate = createServerFn({ method: "POST" })
  .middleware([requireSupabaseAuth])
  .inputValidator((data) => z.object({ subject: z.string().trim().min(2).max(180), message: z.string().trim().min(2).max(10000), attachmentPath: z.string().optional(), attachmentName: z.string().optional() }).parse(data))
  .handler(async ({ context, data }) => {
    const { requireAdmin } = await import("./server/require-admin.server");
    await requireAdmin(context.supabase, context.userId);
    if (data.attachmentPath && !data.attachmentPath.startsWith(`${context.userId}/`)) throw new Error("Invalid attachment");
    const { processSubscriberUpdate } = await import("./server/subscriber-update.server");
    return processSubscriberUpdate({
      subject: data.subject, message: data.message,
      ...(data.attachmentPath ? { attachmentPath: data.attachmentPath } : {}),
      ...(data.attachmentName ? { attachmentName: data.attachmentName } : {}),
    }, {
      webhookKey: process.env["N8N_WEBHOOK_KEY"],
      loadSubscriberPage: async (from, to) => {
        const { data: subscribers, error } = await context.supabase.from("subscribers")
          .select("email").order("id").range(from, to);
        if (error) throw new Error("Could not load subscribers. Please try again.");
        return subscribers || [];
      },
      signAttachment: async (path, expiresIn) => {
        const { supabaseAdmin } = await import("@/integrations/supabase/client.server");
        const { data: link, error } = await supabaseAdmin.storage.from("subscriber-updates").createSignedUrl(path, expiresIn);
        if (error || !link?.signedUrl) throw new Error("Could not prepare the attachment. Please try again.");
        return link.signedUrl;
      },
    });
  });
