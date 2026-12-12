import type { Database } from "@/integrations/supabase/types";

type Booking = Database["public"]["Tables"]["bookings"]["Row"];

async function accessToken(refreshToken: string) {
  const response = await fetch("https://oauth2.googleapis.com/token", {
    method: "POST", redirect: "manual", headers: { "Content-Type": "application/x-www-form-urlencoded" },
    body: new URLSearchParams({ client_id: process.env["GOOGLE_CLIENT_ID"] || "", client_secret: process.env["GOOGLE_CLIENT_SECRET"] || "", refresh_token: refreshToken, grant_type: "refresh_token" }),
  });
  if (!response.ok) throw new Error("Google Calendar authorization could not be refreshed.");
  const data = await response.json() as { access_token?: string };
  if (!data.access_token) throw new Error("Google Calendar did not return access.");
  return data.access_token;
}

export async function createCalendarEvent(booking: Booking) {
  const clientId = process.env["GOOGLE_CLIENT_ID"];
  const clientSecret = process.env["GOOGLE_CLIENT_SECRET"];
  if (!clientId || !clientSecret) return null;
  const { supabaseAdmin } = await import("@/integrations/supabase/client.server");
  const { data: tokenRow } = await supabaseAdmin.from("google_calendar_tokens").select("refresh_token").eq("id", 1).maybeSingle();
  const refreshToken = tokenRow?.refresh_token || process.env["GOOGLE_REFRESH_TOKEN"];
  if (!refreshToken) return null;
  const token = await accessToken(refreshToken);
  const endMinutes = Number(booking.start_time.slice(0, 2)) * 60 + Number(booking.start_time.slice(3, 5)) + booking.duration_minutes;
  const endTime = `${String(Math.floor(endMinutes / 60)).padStart(2, "0")}:${String(endMinutes % 60).padStart(2, "0")}:00`;
  const response = await fetch("https://www.googleapis.com/calendar/v3/calendars/primary/events?conferenceDataVersion=1&sendUpdates=all", {
    method: "POST", redirect: "manual",
    headers: { Authorization: `Bearer ${token}`, "Content-Type": "application/json" },
    body: JSON.stringify({
      summary: `Doubt Session — ${booking.name}`,
      description: `Gyan Gurucull doubt session.\nPhone: ${booking.phone}\nPayment reference: ${booking.payment_ref || "Not provided"}`,
      start: { dateTime: `${booking.date}T${booking.start_time}+05:30`, timeZone: "Asia/Kolkata" },
      end: { dateTime: `${booking.date}T${endTime}+05:30`, timeZone: "Asia/Kolkata" },
      attendees: [{ email: booking.email }],
      conferenceData: { createRequest: { requestId: booking.id, conferenceSolutionKey: { type: "hangoutsMeet" } } },
    }),
  });
  if (!response.ok) {
    console.error("Google Calendar event failed", response.status, (await response.text()).slice(0, 500));
    throw new Error("Google Calendar could not create the event.");
  }
  const event = await response.json() as { id?: string; hangoutLink?: string };
  return { eventId: event.id || "", meetLink: event.hangoutLink || "" };
}
