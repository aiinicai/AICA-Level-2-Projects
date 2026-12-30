import { createServerFn } from "@tanstack/react-start";
import { z } from "zod";

import { requireSupabaseAuth } from "@/integrations/supabase/auth-middleware";

import {
  contributorDeleteResource,
  contributorFor,
  contributorSaveResource,
  contributorUploadTarget,
  lockContributor,
  resetContributorPhones,
  unlockContributor,
} from "./contributor.server";
import { sessionIdFor } from "./guest.server";
import { RESOURCE_FILE_MAX_BYTES, RESOURCE_FILE_TYPES, resourceInputSchema } from "./songbook";

const token = z.string().min(32).max(200);

export const unlockContributorAccess = createServerFn({ method: "POST" })
  .inputValidator((d) => z.object({ token, code: z.string().min(1).max(40) }).parse(d))
  .handler(async ({ data }) => {
    const sessionId = await sessionIdFor(data.token);
    if (!sessionId) return { signedOut: true as const };
    return { signedOut: false as const, result: await unlockContributor(sessionId, data.code) };
  });

export const getContributorStatus = createServerFn({ method: "POST" })
  .inputValidator((d) => z.object({ token }).parse(d))
  .handler(async ({ data }) => {
    const sessionId = await sessionIdFor(data.token);
    const who = sessionId ? await contributorFor(sessionId) : null;
    return { name: who?.name ?? null };
  });

export const lockContributorAccess = createServerFn({ method: "POST" })
  .inputValidator((d) => z.object({ token }).parse(d))
  .handler(async ({ data }) => {
    const sessionId = await sessionIdFor(data.token);
    if (sessionId) await lockContributor(sessionId);
    return { ok: true as const };
  });

async function requireContributor(deviceToken: string) {
  const sessionId = await sessionIdFor(deviceToken);
  const who = sessionId ? await contributorFor(sessionId) : null;
  if (!who) throw new Error("Enter your songbook code again to edit.");
  return who;
}

export const contributorUploadUrl = createServerFn({ method: "POST" })
  .inputValidator((d) =>
    z
      .object({
        token,
        fileName: z.string().min(1).max(200),
        type: z.enum(RESOURCE_FILE_TYPES),
        size: z.number().int().min(1).max(RESOURCE_FILE_MAX_BYTES),
      })
      .parse(d),
  )
  .handler(async ({ data }) => {
    await requireContributor(data.token);
    return contributorUploadTarget(data.fileName);
  });

export const contributorSave = createServerFn({ method: "POST" })
  .inputValidator((d) =>
    z
      .object({
        token,
        id: z.uuid().nullable(),
        input: resourceInputSchema,
        upload: z.object({ path: z.string().max(300), name: z.string().max(200) }).nullable(),
        removeFile: z.boolean(),
      })
      .parse(d),
  )
  .handler(async ({ data }) => {
    const who = await requireContributor(data.token);
    await contributorSaveResource(who.name, {
      id: data.id,
      input: data.input,
      upload: data.upload,
      removeFile: data.removeFile,
    });
    return { ok: true as const };
  });

export const contributorDelete = createServerFn({ method: "POST" })
  .inputValidator((d) => z.object({ token, id: z.uuid() }).parse(d))
  .handler(async ({ data }) => {
    await requireContributor(data.token);
    await contributorDeleteResource(data.id);
    return { ok: true as const };
  });

/** Organisers: signs a contributor's phones out. */
export const resetContributorDevices = createServerFn({ method: "POST" })
  .middleware([requireSupabaseAuth])
  .inputValidator((d) => z.object({ contributorId: z.uuid() }).parse(d))
  .handler(async ({ data, context }) => {
    const check = await context.supabase.rpc("is_organiser");
    if (check.error || check.data !== true) throw new Error("Only organisers can do this.");
    await resetContributorPhones(data.contributorId);
    return { ok: true as const };
  });