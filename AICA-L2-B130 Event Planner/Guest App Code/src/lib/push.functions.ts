import { createServerFn } from "@tanstack/react-start";
import { z } from "zod";

import { requireSupabaseAuth } from "@/integrations/supabase/auth-middleware";

import { sendBatch } from "./push.server";

/**
 * Organisers only: sends one batch of an alert to subscribed phones. The organiser screen calls this
 * repeatedly (batch 0, 1, 2 ...) until `done`, so a send never needs one huge server call.
 */
export const sendPushBatch = createServerFn({ method: "POST" })
  .middleware([requireSupabaseAuth])
  .inputValidator((d) =>
    z
      .object({
        title: z.string().trim().max(120),
        body: z.string().trim().min(1).max(2000),
        audience: z.enum(["everyone", "transport"]),
        batch: z.number().int().min(0).max(200),
        tag: z.string().min(1).max(60),
      })
      .parse(d),
  )
  .handler(async ({ data, context }) => {
    const check = await context.supabase.rpc("can_post_updates");
    if (check.error || check.data !== true) throw new Error("Only organisers and the host can send alerts.");
    const body = data.body.length > 160 ? `${data.body.slice(0, 157)}...` : data.body;
    return sendBatch(data.audience, data.batch, {
      title: data.title || "Sean & Karen's wedding",
      body,
      url: "/updates",
      tag: data.tag,
    });
  });