import { supabase } from "@/integrations/supabase/client";

export type Message = { userId: string; recipient?: string | null; title: string; body: string; link?: string; template?: string; payload?: Record<string, unknown> };
export interface NotificationChannel { name: string; send(msg: Message): Promise<void> }

async function check(p: PromiseLike<{ error: { message: string } | null }>) {
  const { error } = await p;
  if (error) throw new Error(error.message);
}

export const inApp: NotificationChannel = {
  name: "in_app",
  send: (m) => check(supabase.from("notifications").insert({ user_id: m.userId, title: m.title, body: m.body, link: m.link ?? null })),
};
const outbox = (channel: "email" | "whatsapp"): NotificationChannel => ({
  name: channel,
  send: (m) => check(supabase.from("message_outbox").insert({
    channel, recipient: m.recipient ?? null, recipient_user: m.userId, template: m.template ?? "generic",
    payload: { title: m.title, body: m.body, ...(m.payload ?? {}) }, status: "pending",
  })),
});
/** Writes to the outbox; the phase-2 email provider will deliver. */
export const email = outbox("email");
/** Writes to the outbox with status pending; the phase-2 WhatsApp provider will deliver. */
export const whatsapp = outbox("whatsapp");

export async function notify(msg: Message, channels: NotificationChannel[] = [inApp]) {
  for (const c of channels) await c.send(msg);
}
