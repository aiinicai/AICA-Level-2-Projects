// deno-lint-ignore-file no-explicit-any
// msme-hub-mcp: MCP server over Streamable HTTP (stateless, JSON responses, no SSE).
// Hand-written JSON-RPC 2.0 so it runs unchanged on Deno, Node 18+ and AWS Lambda (any runtime
// with the WHATWG Request/Response API). No Deno globals in this file; index.ts wires env + auth.

import { corsHeaders } from "../_shared/cors.ts";
import {
  type DbClient,
  getPrompt,
  HELP_URI_PREFIX,
  listHelpResources,
  PROMPTS,
  readHelpResource,
  RESOURCE_TEMPLATES,
  ToolRegistry,
} from "../_shared/tools.ts";

export const SERVER_INFO = { name: "msme-hub-mcp", title: "MSME Compliance Hub", version: "1.0.0" };
export const LATEST_PROTOCOL = "2025-06-18";
export const SUPPORTED_PROTOCOLS = ["2025-06-18", "2025-03-26", "2024-11-05"];

export const INSTRUCTIONS =
  "Read-only access to MSME Compliance Hub (MSMED Act Sec 15/16/22 payables to micro and small suppliers) " +
  "under the signed-in user's permissions. Use tools for every figure; cite help article ids for legal statements. " +
  "Amounts are in INR. Not legal or tax advice.";

// JSON-RPC error codes
export const ERR = {
  PARSE: -32700,
  INVALID_REQUEST: -32600,
  METHOD_NOT_FOUND: -32601,
  INVALID_PARAMS: -32602,
  INTERNAL: -32603,
  RESOURCE_NOT_FOUND: -32002,
} as const;

export interface JsonRpcRequest {
  jsonrpc: "2.0";
  id?: string | number | null;
  method: string;
  params?: any;
}
export interface JsonRpcResponse {
  jsonrpc: "2.0";
  id: string | number | null;
  result?: unknown;
  error?: { code: number; message: string; data?: unknown };
}

export interface RpcContext {
  /** DB client bound to the caller's JWT (RLS applies). */
  client: DbClient;
  registry: ToolRegistry;
}

export interface McpDeps {
  /** Returns a DB client for a valid, active user token, or an auth failure. */
  authenticate(token: string | null): Promise<{ ok: true; client: DbClient } | { ok: false; status: number; message: string }>;
  registry: ToolRegistry;
  allowedOrigins?: string;
}

const rpcError = (id: JsonRpcResponse["id"], code: number, message: string, data?: unknown): JsonRpcResponse => ({
  jsonrpc: "2.0",
  id,
  error: data === undefined ? { code, message } : { code, message, data },
});
const rpcResult = (id: JsonRpcResponse["id"], result: unknown): JsonRpcResponse => ({ jsonrpc: "2.0", id, result });

function isRequestLike(m: any): m is JsonRpcRequest {
  return m && typeof m === "object" && !Array.isArray(m) && m.jsonrpc === "2.0" && typeof m.method === "string";
}
function isResponseLike(m: any): boolean {
  return m && typeof m === "object" && m.jsonrpc === "2.0" && m.method === undefined && ("result" in m || "error" in m);
}
const validId = (id: unknown) => typeof id === "string" || (typeof id === "number" && isFinite(id));

/**
 * Handles one JSON-RPC message. Returns null for notifications and client responses (no reply).
 * Exported for conformance tests.
 */
export async function handleRpcMessage(msg: unknown, ctx: RpcContext): Promise<JsonRpcResponse | null> {
  if (isResponseLike(msg)) return null; // we never send server->client requests; ignore
  if (!isRequestLike(msg)) {
    const id = msg && typeof msg === "object" && validId((msg as any).id) ? (msg as any).id : null;
    return rpcError(id, ERR.INVALID_REQUEST, "Invalid Request");
  }
  const isNotification = !("id" in msg) || msg.id === undefined;
  if (isNotification) {
    // notifications/initialized, notifications/cancelled, etc.: accepted, no reply.
    return null;
  }
  if (!validId(msg.id)) return rpcError(null, ERR.INVALID_REQUEST, "Invalid Request: id must be string or number");
  const id = msg.id as string | number;
  const p = msg.params ?? {};
  if (typeof p !== "object" || Array.isArray(p)) return rpcError(id, ERR.INVALID_PARAMS, "params must be an object");

  try {
    switch (msg.method) {
      case "initialize": {
        const requested = typeof p.protocolVersion === "string" ? p.protocolVersion : LATEST_PROTOCOL;
        return rpcResult(id, {
          protocolVersion: SUPPORTED_PROTOCOLS.includes(requested) ? requested : LATEST_PROTOCOL,
          capabilities: {
            tools: { listChanged: false },
            resources: { subscribe: false, listChanged: false },
            prompts: { listChanged: false },
          },
          serverInfo: SERVER_INFO,
          instructions: INSTRUCTIONS,
        });
      }
      case "ping":
        return rpcResult(id, {});

      case "tools/list":
        return rpcResult(id, { tools: ctx.registry.list() });

      case "tools/call": {
        const name = p.name;
        if (typeof name !== "string" || !name) return rpcError(id, ERR.INVALID_PARAMS, "params.name is required");
        if (!ctx.registry.get(name)) {
          if (ctx.registry.isKnownDisabled(name)) {
            return rpcResult(id, {
              content: [{ type: "text", text: `Tool ${name} is disabled in this deployment (read-only assistant).` }],
              isError: true,
            });
          }
          return rpcError(id, ERR.INVALID_PARAMS, `Unknown tool: ${name}`);
        }
        if (p.arguments !== undefined && (typeof p.arguments !== "object" || p.arguments === null || Array.isArray(p.arguments))) {
          return rpcError(id, ERR.INVALID_PARAMS, "params.arguments must be an object");
        }
        const r = await ctx.registry.call(ctx.client, name, p.arguments ?? {});
        const text = typeof r.content === "string" ? r.content : JSON.stringify(r.content);
        const result: Record<string, unknown> = {
          content: [{ type: "text", text }],
          isError: !!r.isError,
        };
        if (!r.isError) {
          result.structuredContent = {
            result: typeof r.content === "string" ? { text: r.content } : r.content,
            links: r.links,
          };
        }
        return rpcResult(id, result);
      }

      case "resources/list":
        return rpcResult(id, { resources: await listHelpResources(ctx.client) });

      case "resources/templates/list":
        return rpcResult(id, { resourceTemplates: RESOURCE_TEMPLATES });

      case "resources/read": {
        if (typeof p.uri !== "string") return rpcError(id, ERR.INVALID_PARAMS, "params.uri is required");
        if (!p.uri.startsWith(HELP_URI_PREFIX)) return rpcError(id, ERR.RESOURCE_NOT_FOUND, "Resource not found", { uri: p.uri });
        const r = await readHelpResource(ctx.client, p.uri);
        if (!r) return rpcError(id, ERR.RESOURCE_NOT_FOUND, "Resource not found", { uri: p.uri });
        return rpcResult(id, r);
      }

      case "prompts/list":
        return rpcResult(id, {
          prompts: PROMPTS.map(({ name, title, description, arguments: args }) => ({ name, title, description, arguments: args })),
        });

      case "prompts/get": {
        if (typeof p.name !== "string") return rpcError(id, ERR.INVALID_PARAMS, "params.name is required");
        const r = getPrompt(p.name, p.arguments ?? {});
        if ("error" in r) return rpcError(id, ERR.INVALID_PARAMS, r.error!);
        return rpcResult(id, r.result);
      }

      case "logging/setLevel":
        return rpcResult(id, {});

      default:
        return rpcError(id, ERR.METHOD_NOT_FOUND, `Method not found: ${msg.method}`);
    }
  } catch (e) {
    console.error("mcp method failed", msg.method, e);
    const message = e instanceof Error ? e.message : "Internal error";
    return rpcError(id, ERR.INTERNAL, message);
  }
}

/** Processes a parsed body (single message or batch). Returns null when nothing must be returned (202). */
export async function handleRpcBody(body: unknown, ctx: RpcContext): Promise<JsonRpcResponse | JsonRpcResponse[] | null> {
  if (Array.isArray(body)) {
    if (body.length === 0) return rpcError(null, ERR.INVALID_REQUEST, "Invalid Request: empty batch");
    const out: JsonRpcResponse[] = [];
    for (const m of body) {
      // sequential: a batch like [initialize, notifications/initialized, tools/list] keeps its order
      const r = await handleRpcMessage(m, ctx);
      if (r) out.push(r);
    }
    return out.length ? out : null;
  }
  return handleRpcMessage(body, ctx);
}

/** The HTTP handler (WHATWG fetch signature). index.ts passes it to Deno.serve. */
export function createMcpHandler(deps: McpDeps): (req: Request) => Promise<Response> {
  return async (req: Request) => {
    const cors = corsHeaders(req.headers.get("origin"), deps.allowedOrigins ?? "*");
    const send = (status: number, body?: unknown, extra: Record<string, string> = {}) =>
      new Response(body === undefined ? null : JSON.stringify(body), {
        status,
        headers: {
          ...cors,
          ...(body === undefined ? {} : { "Content-Type": "application/json" }),
          ...extra,
        },
      });

    if (req.method === "OPTIONS") return new Response(null, { status: 204, headers: cors });
    if (req.method !== "POST") {
      // No SSE stream and no sessions: GET/DELETE are not supported.
      return send(405, rpcError(null, ERR.INVALID_REQUEST, "Method not allowed; use POST"), { Allow: "POST, OPTIONS" });
    }

    const h = req.headers.get("authorization") ?? "";
    const token = /^Bearer\s+(.+)$/i.exec(h.trim())?.[1]?.trim() ?? null;
    if (!token) {
      return send(401, rpcError(null, ERR.INVALID_REQUEST, "Unauthorized: Bearer token required"), {
        "WWW-Authenticate": 'Bearer realm="msme-hub-mcp"',
      });
    }

    const auth = await deps.authenticate(token);
    if (!auth.ok) {
      return send(auth.status, rpcError(null, ERR.INVALID_REQUEST, auth.message), auth.status === 401
        ? { "WWW-Authenticate": 'Bearer realm="msme-hub-mcp", error="invalid_token"' }
        : {});
    }

    const ct = req.headers.get("content-type") ?? "";
    if (ct && !ct.toLowerCase().includes("application/json")) {
      return send(415, rpcError(null, ERR.INVALID_REQUEST, "Content-Type must be application/json"));
    }

    let body: unknown;
    try {
      const raw = await req.text();
      if (raw.length > 256_000) return send(413, rpcError(null, ERR.INVALID_REQUEST, "Request too large"));
      body = JSON.parse(raw);
    } catch {
      return send(400, rpcError(null, ERR.PARSE, "Parse error"));
    }

    const out = await handleRpcBody(body, { client: auth.client, registry: deps.registry });
    if (out === null) return send(202);
    return send(200, out, { "MCP-Protocol-Version": LATEST_PROTOCOL });
  };
}
