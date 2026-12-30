import { createServerFn } from "@tanstack/react-start";

import { requireSupabaseAuth } from "@/integrations/supabase/auth-middleware";

import { accountsSummary } from "./accounts.server";

/** Read-only accounts report. The admin, organisers and the host may read it. */
export const getAccountsSummary = createServerFn({ method: "POST" })
  .middleware([requireSupabaseAuth])
  .handler(async ({ context }) => {
    const check = await context.supabase.rpc("can_post_updates");
    if (check.error || check.data !== true) throw new Error("This page is for the organisers and the host.");
    return accountsSummary();
  });