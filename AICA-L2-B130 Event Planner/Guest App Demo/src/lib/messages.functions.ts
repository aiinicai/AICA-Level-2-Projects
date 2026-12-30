import { createServerFn } from "@tanstack/react-start";
import { z } from "zod";

import { requireSupabaseAuth } from "@/integrations/supabase/auth-middleware";

import { sessionIdFor } from "./guest.server";
import { MESSAGE_MAX, SIGN_AS_MAX, replySender } from "./messages";
import { guestSend, guestThread, staffReply } from "./messages.server";
import { sendToSession, sendToStaff } from "./push.server";

const token = z.string().min(32).max(200);

export const getMyThread = createServerFn({ method: "POST" })
  .inputValidator((d) => z.object({ token }).parse(d))
  .handler(async ({ data }) => {
    const sessionId = await sessionIdFor(data.token);
    if (!sessionId) return { ok: false as const };
    return { ok: true as const, messages: await guestThread(sessionId) };
  });

export const sendMyMessage = createServerFn({ method: "POST" })
  .inputValidator((d) => z.object({ token, body: z.string().trim().min(1).max(MESSAGE_MAX) }).parse(d))
  .handler(async ({ data }) => {
    const sessionId = await sessionIdFor(data.token);
    if (!sessionId) return { ok: false as const, reason: "signed-out" as const };
    const sent = await guestSend(sessionId, data.body);
    if (!sent) return { ok: false as const, reason: "too-many" as const };
    // Tell the organisers and the host. A failed alert never stops the message from being saved.
    await sendToStaff({
      title: "New guest message",
      body: `${sent.name} sent a message. Tap to read it.`,
      url: "/organiser/messages",
      tag: `msg-${sessionId}`,
    }).catch(() => 0);
    return { ok: true as const };
  });

/** Organisers and the host: reply in a guest's conversation and alert that guest's phone. */
export const sendStaffReply = createServerFn({ method: "POST" })
  .middleware([requireSupabaseAuth])
  .inputValidator((d) =>
    z
      .object({
        sessionId: z.uuid(),
        body: z.string().trim().min(1).max(MESSAGE_MAX),
        signAs: z.string().max(SIGN_AS_MAX),
      })
      .parse(d),
  )
  .handler(async ({ data, context }) => {
    const check = await context.supabase.rpc("can_post_updates");
    if (check.error || check.data !== true) throw new Error("Only organisers and the host can reply.");
    const roles = await context.supabase.from("user_roles").select("role").eq("user_id", context.userId);
    const role = roles.data?.some((r) => r.role === "host") && !roles.data.some((r) => r.role !== "host") ? "host" : "organiser";
    await staffReply(data.sessionId, replySender(data.signAs, role), data.body);
    const alerted = await sendToSession(data.sessionId, {
      title: "Reply from the organisers",
      body: "Open the app to read it.",
      url: "/contact",
      tag: `reply-${data.sessionId}`,
    }).catch(() => 0);
    return { ok: true as const, alerted };
  });