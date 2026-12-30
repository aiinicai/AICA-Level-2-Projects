import { createServerFn } from "@tanstack/react-start";
import { z } from "zod";

import { sessionIdFor } from "./guest.server";
import { photoDoneSchema } from "./photos";
import { photoDelete, photoPage, photoSave, photosLink, photoUploadTarget } from "./photos.server";

const token = z.string().min(32).max(200);

export const getPhotos = createServerFn({ method: "POST" })
  .inputValidator((d) => z.object({ token, cursor: z.string().max(60).nullable(), mine: z.boolean() }).parse(d))
  .handler(async ({ data }) => {
    const sessionId = await sessionIdFor(data.token);
    if (!sessionId) return { signedOut: true as const };
    const [page, link] = await Promise.all([photoPage(sessionId, data.cursor, data.mine), data.cursor ? Promise.resolve("") : photosLink()]);
    return { signedOut: false as const, ...page, link };
  });

export const startPhotoUpload = createServerFn({ method: "POST" })
  .inputValidator((d) => z.object({ token }).parse(d))
  .handler(async ({ data }) => {
    const sessionId = await sessionIdFor(data.token);
    if (!sessionId) return { ok: false as const, reason: "signed-out" as const };
    const target = await photoUploadTarget(sessionId);
    return typeof target === "string" ? { ok: false as const, reason: target } : { ok: true as const, target };
  });

export const finishPhotoUpload = createServerFn({ method: "POST" })
  .inputValidator((d) => z.object({ token }).extend(photoDoneSchema.shape).parse(d))
  .handler(async ({ data }) => {
    const sessionId = await sessionIdFor(data.token);
    if (!sessionId) return { ok: false as const };
    return { ok: await photoSave(sessionId, data.id, data.width, data.height) };
  });

export const deleteMyPhoto = createServerFn({ method: "POST" })
  .inputValidator((d) => z.object({ token, id: z.string().uuid() }).parse(d))
  .handler(async ({ data }) => {
    const sessionId = await sessionIdFor(data.token);
    if (!sessionId) return { ok: false as const };
    return { ok: await photoDelete(sessionId, data.id) };
  });