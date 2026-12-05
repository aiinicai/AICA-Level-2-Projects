// Supabase Edge Function: Hub Assistant chat orchestrator.
// Deploy with --no-verify-jwt; the handler verifies the caller's JWT and active app_user itself.
import { authenticate } from "../_shared/supabase.ts";
import { createChatHandler } from "./handler.ts";

const handler = createChatHandler({
  env: {
    SUPABASE_URL: Deno.env.get("SUPABASE_URL") ?? "",
    SUPABASE_ANON_KEY: Deno.env.get("SUPABASE_ANON_KEY") ?? undefined,
    ANTHROPIC_API_KEY: Deno.env.get("ANTHROPIC_API_KEY") ?? undefined,
    ANTHROPIC_MODEL: Deno.env.get("ANTHROPIC_MODEL") ?? undefined,
    ANTHROPIC_FAST_MODEL: Deno.env.get("ANTHROPIC_FAST_MODEL") ?? undefined,
    CHAT_DAILY_LIMIT: Deno.env.get("CHAT_DAILY_LIMIT") ?? undefined,
    MCP_URL: Deno.env.get("MCP_URL") ?? undefined,
    ALLOWED_ORIGINS: Deno.env.get("ALLOWED_ORIGINS") ?? undefined,
  },
  fetch: (input, init) => fetch(input, init),
  async authenticate(token) {
    const r = await authenticate(token);
    if (!r.ok) return r;
    return { ok: true, client: r.client, me: r.me! };
  },
});

Deno.serve(handler);
