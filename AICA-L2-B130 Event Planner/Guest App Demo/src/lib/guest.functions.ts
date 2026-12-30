import { createServerFn } from "@tanstack/react-start";
import { z } from "zod";

import {
  addFeedback,
  loadBundle,
  openSession,
  removeTransport,
  sessionIdFor,
  upsertTransport,
} from "./guest.server";
import { dropPush, savePush } from "./push.server";
import { transportInputSchema } from "./wedding";

// Guests have no accounts. The device pass issued by enterCode is the only thing that unlocks
// guest data, and every function here checks it on the server before reading or writing.
const token = z.string().min(32).max(200);

export const enterCode = createServerFn({ method: "POST" })
  .inputValidator((d) => z.object({ code: z.string().min(1).max(100) }).parse(d))
  .handler(async ({ data }) => {
    const pass = await openSession(data.code);
    return pass ? { ok: true as const, token: pass } : { ok: false as const };
  });

export const getGuestData = createServerFn({ method: "POST" })
  .inputValidator((d) => z.object({ token }).parse(d))
  .handler(async ({ data }) => {
    const sessionId = await sessionIdFor(data.token);
    if (!sessionId) return { ok: false as const };
    return { ok: true as const, bundle: await loadBundle(sessionId) };
  });

export const saveTransport = createServerFn({ method: "POST" })
  .inputValidator((d) => transportInputSchema.extend({ token }).parse(d))
  .handler(async ({ data }) => {
    const sessionId = await sessionIdFor(data.token);
    if (!sessionId) return { ok: false as const };
    await upsertTransport(sessionId, data);
    return { ok: true as const };
  });

export const cancelTransport = createServerFn({ method: "POST" })
  .inputValidator((d) => z.object({ token }).parse(d))
  .handler(async ({ data }) => {
    const sessionId = await sessionIdFor(data.token);
    if (!sessionId) return { ok: false as const };
    await removeTransport(sessionId);
    return { ok: true as const };
  });

export const sendFeedback = createServerFn({ method: "POST" })
  .inputValidator((d) =>
    z
      .object({
        token,
        name: z.string().max(80),
        message: z.string().trim().min(1).max(2000),
      })
      .parse(d),
  )
  .handler(async ({ data }) => {
    const sessionId = await sessionIdFor(data.token);
    if (!sessionId) return { ok: false as const };
    await addFeedback(data.name, data.message);
    return { ok: true as const };
  });

export const savePushSubscription = createServerFn({ method: "POST" })
  .inputValidator((d) =>
    z
      .object({
        token,
        subscription: z.object({
          endpoint: z.string().url().max(1000),
          keys: z.object({ p256dh: z.string().min(1).max(200), auth: z.string().min(1).max(100) }),
        }),
      })
      .parse(d),
  )
  .handler(async ({ data }) => {
    const sessionId = await sessionIdFor(data.token);
    if (!sessionId) return { ok: false as const };
    const saved = await savePush(sessionId, {
      endpoint: data.subscription.endpoint,
      p256dh: data.subscription.keys.p256dh,
      auth: data.subscription.keys.auth,
    });
    return { ok: saved };
  });

export const removePushSubscription = createServerFn({ method: "POST" })
  .inputValidator((d) => z.object({ token, endpoint: z.string().url().max(1000) }).parse(d))
  .handler(async ({ data }) => {
    const sessionId = await sessionIdFor(data.token);
    if (!sessionId) return { ok: false as const };
    await dropPush(sessionId, data.endpoint);
    return { ok: true as const };
  });