// Supabase Edge Function entry point for the MSME Hub MCP server.
// Deploy with --no-verify-jwt: the function verifies the caller's Supabase JWT itself
// (see docs/FUNCTIONS.md) and every query runs under that user's RLS.
import { authenticate } from "../_shared/supabase.ts";
import { type DbClient, ToolRegistry } from "../_shared/tools.ts";
import { createMcpHandler } from "./handler.ts";

const registry = new ToolRegistry({
  enableWriteTools: (Deno.env.get("MCP_ENABLE_WRITE_TOOLS") ?? "").toLowerCase() === "true",
});

const handler = createMcpHandler({
  registry,
  allowedOrigins: Deno.env.get("ALLOWED_ORIGINS") ?? "*",
  async authenticate(token) {
    const r = await authenticate(token);
    if (!r.ok) return r;
    return { ok: true, client: r.client as unknown as DbClient };
  },
});

Deno.serve(handler);
