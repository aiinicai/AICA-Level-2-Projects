// CORS helpers shared by browser-facing functions (mcp, chat).
// Origin allow-list via env ALLOWED_ORIGINS (comma separated); default "*".
// Runtime-portable: no Deno APIs here; callers pass the allow-list in.

export const CORS_ALLOW_HEADERS =
  "authorization, x-client-info, apikey, content-type, accept, mcp-protocol-version, mcp-session-id";

export function corsHeaders(origin: string | null, allowed = "*"): Record<string, string> {
  let allowOrigin = "*";
  if (allowed && allowed.trim() !== "*") {
    const list = allowed.split(",").map((s) => s.trim()).filter(Boolean);
    allowOrigin = origin && list.includes(origin) ? origin : list[0] ?? "null";
  }
  return {
    "Access-Control-Allow-Origin": allowOrigin,
    "Access-Control-Allow-Headers": CORS_ALLOW_HEADERS,
    "Access-Control-Allow-Methods": "POST, GET, OPTIONS",
    "Access-Control-Expose-Headers": "mcp-session-id, mcp-protocol-version",
    "Access-Control-Max-Age": "86400",
    Vary: "Origin",
  };
}

export function preflight(req: Request, allowed = "*"): Response {
  return new Response(null, { status: 204, headers: corsHeaders(req.headers.get("origin"), allowed) });
}

export function json(
  body: unknown,
  status = 200,
  extra: Record<string, string> = {},
): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json; charset=utf-8", ...extra },
  });
}

export function bearerToken(req: Request): string | null {
  const h = req.headers.get("authorization") ?? "";
  const m = /^Bearer\s+(.+)$/i.exec(h.trim());
  return m ? m[1].trim() : null;
}
