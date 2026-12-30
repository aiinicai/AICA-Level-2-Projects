import { createServerFn } from "@tanstack/react-start";
import { z } from "zod";

import { requireSupabaseAuth } from "@/integrations/supabase/auth-middleware";

import {
  familyViewFor,
  lockFamily,
  pickedActivity,
  recordPick,
  resetFamilyPhones,
  unlockFamily,
} from "./family.server";
import { sessionIdFor } from "./guest.server";

const token = z.string().min(32).max(200);

/** The phone tells the server which name and family were picked. */
export const recordPicked = createServerFn({ method: "POST" })
  .inputValidator((d) =>
    z.object({ token, name: z.string().max(120), family: z.string().max(120) }).parse(d),
  )
  .handler(async ({ data }) => {
    const sessionId = await sessionIdFor(data.token);
    if (!sessionId) return { ok: false as const };
    await recordPick(sessionId, data.name, data.family);
    return { ok: true as const };
  });

export const unlockFamilyAccount = createServerFn({ method: "POST" })
  .inputValidator((d) => z.object({ token, code: z.string().min(1).max(40) }).parse(d))
  .handler(async ({ data }) => {
    const sessionId = await sessionIdFor(data.token);
    if (!sessionId) return { signedOut: true as const };
    return { signedOut: false as const, result: await unlockFamily(sessionId, data.code) };
  });

export const getFamilyAccount = createServerFn({ method: "POST" })
  .inputValidator((d) => z.object({ token }).parse(d))
  .handler(async ({ data }) => {
    const sessionId = await sessionIdFor(data.token);
    if (!sessionId) return { ok: false as const };
    return { ok: true as const, view: await familyViewFor(sessionId) };
  });

export const lockFamilyAccount = createServerFn({ method: "POST" })
  .inputValidator((d) => z.object({ token }).parse(d))
  .handler(async ({ data }) => {
    const sessionId = await sessionIdFor(data.token);
    if (!sessionId) return { ok: false as const };
    await lockFamily(sessionId);
    return { ok: true as const };
  });

async function requireOrganiser(supabase: { rpc: (name: "is_organiser") => PromiseLike<{ data: unknown; error: unknown }> }) {
  const check = await supabase.rpc("is_organiser");
  if (check.error || check.data !== true) throw new Error("Only organisers can do this.");
}

export const listPickedActivity = createServerFn({ method: "POST" })
  .middleware([requireSupabaseAuth])
  .handler(async ({ context }) => {
    await requireOrganiser(context.supabase);
    return pickedActivity();
  });

export const resetFamilyDevices = createServerFn({ method: "POST" })
  .middleware([requireSupabaseAuth])
  .inputValidator((d) => z.object({ familyId: z.uuid() }).parse(d))
  .handler(async ({ data, context }) => {
    await requireOrganiser(context.supabase);
    await resetFamilyPhones(data.familyId);
    return { ok: true as const };
  });