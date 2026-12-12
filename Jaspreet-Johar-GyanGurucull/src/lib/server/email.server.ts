import type { Database } from "@/integrations/supabase/types";

type Booking = Database["public"]["Tables"]["bookings"]["Row"];
type Attachment = { filename: string; content: string };

export function escapeHtml(value: string) {
  return value.replace(/[&<>"']/g, (character) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#039;" })[character] ?? character);
}

export function emailLayout(title: string, body: string, action?: { label: string; url: string }) {
  const contact = process.env["ADMIN_EMAIL"] || "Gyan Gurucull";
  return `<!doctype html><html><body style="margin:0;background:#f3f8fc;font-family:Arial,sans-serif;color:#0B2A4A"><div style="max-width:600px;margin:auto;padding:24px"><div style="background:#0B2A4A;padding:24px;border-radius:16px 16px 0 0;text-align:center"><div style="font-size:24px;font-weight:700;color:white">Gyan Gurucull</div><div style="font-size:12px;color:#BFE3F5;margin-top:6px">An Initiative by CA J S Johar</div></div><div style="background:white;padding:28px;border-radius:0 0 16px 16px"><h1 style="font-size:22px;margin:0 0 18px;color:#0B2A4A">${escapeHtml(title)}</h1><div style="font-size:15px;line-height:1.7">${body}</div>${action ? `<p style="text-align:center;margin:28px 0"><a href="${escapeHtml(action.url)}" style="background:#D4A017;color:#0B2A4A;text-decoration:none;padding:13px 22px;border-radius:8px;font-weight:700;display:inline-block">${escapeHtml(action.label)}</a></p>` : ""}<p style="font-size:12px;color:#64748b;border-top:1px solid #e2e8f0;padding-top:18px;margin-top:28px">Gyan Gurucull · For help, reply to ${escapeHtml(contact)}</p></div></div></body></html>`;
}

export async function sendEmail({ to, subject, html, attachments }: { to: string; subject: string; html: string; attachments?: Attachment[] }) {
  const apiKey = process.env["RESEND_API_KEY"];
  const adminEmail = process.env["ADMIN_EMAIL"];
  if (!apiKey || !adminEmail) return { sent: false as const, reason: "Email credentials are not configured." };
  const response = await fetch("https://api.resend.com/emails", {
    method: "POST",
    redirect: "manual",
    headers: { Authorization: `Bearer ${apiKey}`, "Content-Type": "application/json" },
    body: JSON.stringify({
      from: process.env["RESEND_FROM_EMAIL"] || "Gyan Gurucull <onboarding@resend.dev>",
      to: [to], reply_to: adminEmail, subject, html,
      ...(attachments?.length ? { attachments } : {}),
    }),
  });
  if (!response.ok) {
    const detail = await response.text();
    console.error("Resend delivery failed", response.status, detail.slice(0, 500));
    return { sent: false as const, reason: "The email service could not deliver this message." };
  }
  return { sent: true as const };
}

export function bookingDetails(booking: Booking, includeState = false) {
  const date = new Intl.DateTimeFormat("en-IN", { weekday: "long", day: "numeric", month: "long", year: "numeric", timeZone: "Asia/Kolkata" }).format(new Date(`${booking.date}T12:00:00+05:30`));
  const time = new Intl.DateTimeFormat("en-IN", { hour: "numeric", minute: "2-digit", hour12: true, timeZone: "Asia/Kolkata" }).format(new Date(`${booking.date}T${booking.start_time}+05:30`));
  return `<table style="width:100%;border-collapse:collapse"><tr><td style="padding:6px 0;color:#64748b">Student</td><td style="padding:6px 0;font-weight:700">${escapeHtml(booking.name)}</td></tr><tr><td style="padding:6px 0;color:#64748b">Email</td><td style="padding:6px 0">${escapeHtml(booking.email)}</td></tr><tr><td style="padding:6px 0;color:#64748b">Phone</td><td style="padding:6px 0">${escapeHtml(booking.phone)}</td></tr>${includeState ? `<tr><td style="padding:6px 0;color:#64748b">State</td><td style="padding:6px 0">${escapeHtml(booking.state || "Not provided")}</td></tr>` : ""}<tr><td style="padding:6px 0;color:#64748b">Date</td><td style="padding:6px 0;font-weight:700">${escapeHtml(date)}</td></tr><tr><td style="padding:6px 0;color:#64748b">Starts at</td><td style="padding:6px 0;font-weight:700">${escapeHtml(time)} (India time)</td></tr><tr><td style="padding:6px 0;color:#64748b">Duration</td><td style="padding:6px 0">${booking.duration_minutes} minutes</td></tr><tr><td style="padding:6px 0;color:#64748b">Fee</td><td style="padding:6px 0">₹${booking.amount}</td></tr><tr><td style="padding:6px 0;color:#64748b">Payment reference</td><td style="padding:6px 0">${escapeHtml(booking.payment_ref || "Not provided")}</td></tr></table>`;
}
