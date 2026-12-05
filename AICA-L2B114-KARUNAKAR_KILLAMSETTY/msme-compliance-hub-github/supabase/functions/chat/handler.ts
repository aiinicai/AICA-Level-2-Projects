// deno-lint-ignore-file no-explicit-any
// Chat orchestrator request handler (runtime-neutral; index.ts injects env, fetch and auth).
import { corsHeaders } from "../_shared/cors.ts";
import { istMidnightUtcIso, truncate } from "../_shared/util.ts";
import {
  buildCitations,
  buildSystemBlocks,
  callAnthropic,
  CLASSIFIER_SYSTEM,
  type Fetch,
  historyToMessages,
  isUuid,
  type Link,
  MAX_MESSAGE_CHARS,
  MAX_TOOL_ITERATIONS,
  McpHttpClient,
  type Me,
  obviouslyInScope,
  OUT_OF_SCOPE_REPLY,
  parseClassifierReply,
  sanitizeContext,
  sanitizeToolText,
  toAnthropicTools,
  UpstreamUnavailable,
  withConversationCache,
} from "./lib.ts";

export interface ChatEnv {
  SUPABASE_URL: string;
  SUPABASE_ANON_KEY?: string;
  ANTHROPIC_API_KEY?: string;
  ANTHROPIC_MODEL?: string;
  ANTHROPIC_FAST_MODEL?: string;
  CHAT_DAILY_LIMIT?: string;
  MCP_URL?: string;
  ALLOWED_ORIGINS?: string;
}

export interface ChatDeps {
  env: ChatEnv;
  fetch: Fetch;
  /** Verifies JWT, returns a user-scoped supabase client and the me() profile. */
  authenticate(token: string | null): Promise<{ ok: true; client: any; me: Me & { active?: boolean } } | { ok: false; status: number; message: string }>;
}

const FRIENDLY_503 = "The Hub Assistant is temporarily unavailable. Please try again in a few minutes; the rest of the Hub works as usual.";

export function createChatHandler(deps: ChatDeps): (req: Request) => Promise<Response> {
  const { env } = deps;
  const model = env.ANTHROPIC_MODEL || "claude-sonnet-5-5";
  const fastModel = env.ANTHROPIC_FAST_MODEL || "claude-haiku-5-5";
  const dailyLimit = Math.max(1, parseInt(env.CHAT_DAILY_LIMIT ?? "50", 10) || 50);
  const mcpUrl = env.MCP_URL || `${env.SUPABASE_URL.replace(/\/$/, "")}/functions/v1/mcp`;

  return async (req: Request) => {
    const cors = corsHeaders(req.headers.get("origin"), env.ALLOWED_ORIGINS ?? "*");
    const reply = (status: number, body: unknown) =>
      new Response(JSON.stringify(body), { status, headers: { ...cors, "Content-Type": "application/json" } });

    if (req.method === "OPTIONS") return new Response(null, { status: 204, headers: cors });
    if (req.method !== "POST") return reply(405, { error: "method_not_allowed", message: "Use POST" });

    // ---- input -------------------------------------------------------------------------------
    let body: any;
    try {
      body = await req.json();
    } catch {
      return reply(400, { error: "bad_request", message: "Body must be JSON" });
    }
    const message = typeof body?.message === "string" ? body.message.trim() : "";
    if (!message) return reply(400, { error: "bad_request", message: "message is required" });
    if (message.length > MAX_MESSAGE_CHARS) {
      return reply(400, { error: "message_too_long", message: `Please keep questions under ${MAX_MESSAGE_CHARS} characters.` });
    }
    let sessionId: string | null = null;
    if (body.session_id !== undefined && body.session_id !== null) {
      if (!isUuid(body.session_id)) return reply(400, { error: "bad_request", message: "session_id must be a UUID" });
      sessionId = body.session_id;
    }
    const context = sanitizeContext(body.context);

    // ---- auth --------------------------------------------------------------------------------
    const h = req.headers.get("authorization") ?? "";
    const token = /^Bearer\s+(.+)$/i.exec(h.trim())?.[1]?.trim() ?? null;
    const auth = await deps.authenticate(token);
    if (!auth.ok) return reply(auth.status, { error: auth.status === 401 ? "unauthorized" : "forbidden", message: auth.message });
    const { client, me } = auth;

    if (!env.ANTHROPIC_API_KEY) {
      console.error("ANTHROPIC_API_KEY not set");
      return reply(503, { error: "assistant_unavailable", message: FRIENDLY_503 });
    }

    // ---- daily cap (own rows only, via RLS) --------------------------------------------------
    const countRes = await client
      .from("chat_message")
      .select("id", { count: "exact", head: true })
      .eq("role", "user")
      .gte("created_at", istMidnightUtcIso());
    if (countRes.error) {
      console.error("chat_message count failed", countRes.error);
      return reply(500, { error: "internal", message: "Could not check usage limit." });
    }
    if ((countRes.count ?? 0) >= dailyLimit) {
      return reply(429, {
        error: "daily_limit",
        message: `You have reached today's limit of ${dailyLimit} assistant questions. It resets at midnight IST.`,
      });
    }

    // ---- history for follow-ups ---------------------------------------------------------------
    let history: Array<{ role: "user" | "assistant"; content: string }> = [];
    if (sessionId) {
      const h = await client
        .from("chat_message")
        .select("role,content,created_at")
        .eq("session_id", sessionId)
        .in("role", ["user", "assistant"])
        .order("created_at", { ascending: false })
        .limit(12);
      if (h.error) return reply(400, { error: "bad_session", message: "Chat session not found." });
      history = historyToMessages(((h.data ?? []) as any[]).reverse());
    }

    // ---- log the user message (also creates the session) ---------------------------------------
    const logUser = await client.rpc("chat_log", { p_session_id: sessionId, p_role: "user", p_content: message });
    if (logUser.error || !logUser.data) {
      console.error("chat_log(user) failed", logUser.error);
      return reply(sessionId ? 400 : 500, { error: "log_failed", message: "Could not start or continue this chat session." });
    }
    sessionId = String(logUser.data);

    let inputTokens = 0;
    let cacheRead = 0;
    let cacheWrite = 0;
    let outputTokens = 0;
    const toolsUsed: string[] = [];
    const links: Link[] = [];

    const logAssistant = async (content: string) => {
      const r = await client.rpc("chat_log", {
        p_session_id: sessionId,
        p_role: "assistant",
        p_content: content,
        p_tools: toolsUsed.length ? toolsUsed : null,
        p_input_tokens: inputTokens,
        p_output_tokens: outputTokens,
      });
      if (r.error) console.error("chat_log(assistant) failed", r.error);
    };

    try {
      // ---- scope pre-check ---------------------------------------------------------------------
      if (!obviouslyInScope(message)) {
        let verdict: "IN_SCOPE" | "OUT_OF_SCOPE" = "IN_SCOPE";
        try {
          const lastAssistant = [...history].reverse().find((m) => m.role === "assistant")?.content;
          const c = await callAnthropic(deps.fetch, env.ANTHROPIC_API_KEY, {
            model: fastModel,
            max_tokens: 5,
            system: CLASSIFIER_SYSTEM,
            messages: [{
              role: "user",
              content: (lastAssistant ? `Previous assistant reply (context): ${truncate(lastAssistant, 600)}\n\n` : "") +
                `Message to classify:\n<<<${message}>>>`,
            }],
          }, 15_000);
          inputTokens += c.usage?.input_tokens ?? 0;
          outputTokens += c.usage?.output_tokens ?? 0;
          verdict = parseClassifierReply(c.content.map((b) => b.text ?? "").join(""));
        } catch (e) {
          // Fail open: the main system prompt is still scope-locked.
          console.warn("scope classifier failed, continuing", e instanceof Error ? e.message : e);
        }
        if (verdict === "OUT_OF_SCOPE") {
          await logAssistant(OUT_OF_SCOPE_REPLY);
          return reply(200, { session_id: sessionId, answer: OUT_OF_SCOPE_REPLY, citations: [], tools_used: [] });
        }
      }

      // ---- MCP tools ----------------------------------------------------------------------------
      const mcp = new McpHttpClient(mcpUrl, token!, deps.fetch, env.SUPABASE_ANON_KEY);
      const mcpTools = await mcp.connectAndListTools();
      const tools = toAnthropicTools(mcpTools);
      const writeToolsAvailable = mcpTools.some((t) => ["create_action_task", "add_task_comment", "send_reminder"].includes(t.name));
      const system = buildSystemBlocks({ me, context, writeToolsAvailable });

      const messages: any[] = [...history, { role: "user", content: message }];
      let answer = "";

      for (let i = 0; i <= MAX_TOOL_ITERATIONS; i++) {
        const last = i === MAX_TOOL_ITERATIONS;
        const res = await callAnthropic(deps.fetch, env.ANTHROPIC_API_KEY, {
          model,
          max_tokens: 1500,
          system,
          messages: withConversationCache(messages),
          tools,
          ...(last ? { tool_choice: { type: "none" } } : {}),
        });
        inputTokens += (res.usage?.input_tokens ?? 0) + (res.usage?.cache_creation_input_tokens ?? 0) +
          (res.usage?.cache_read_input_tokens ?? 0);
        outputTokens += res.usage?.output_tokens ?? 0;
        cacheRead += res.usage?.cache_read_input_tokens ?? 0;
        cacheWrite += res.usage?.cache_creation_input_tokens ?? 0;
        const toolUses = res.content.filter((b) => b.type === "tool_use");
        if (res.stop_reason !== "tool_use" || toolUses.length === 0 || last) {
          answer = res.content.filter((b) => b.type === "text").map((b) => b.text).join("\n").trim();
          break;
        }
        messages.push({ role: "assistant", content: res.content });
        const results = [];
        for (const tu of toolUses) {
          toolsUsed.push(tu.name!);
          const r = await mcp.callTool(tu.name!, tu.input ?? {});
          if (!r.isError) links.push(...r.links);
          results.push({
            type: "tool_result",
            tool_use_id: tu.id,
            content: sanitizeToolText(r.text || "(empty result)"),
            ...(r.isError ? { is_error: true } : {}),
          });
        }
        messages.push({ role: "user", content: results });
      }

      console.log(`usage: input ${inputTokens} (cache read ${cacheRead}, cache write ${cacheWrite}), output ${outputTokens}`);
      if (!answer) answer = "I could not produce an answer from the Hub data. Please rephrase or narrow the question.";
      const uniqueTools = [...new Set(toolsUsed)];
      await logAssistant(answer);
      return reply(200, {
        session_id: sessionId,
        answer,
        citations: buildCitations(answer, links),
        tools_used: uniqueTools,
      });
    } catch (e) {
      const upstream = e instanceof UpstreamUnavailable;
      console.error("chat failed", upstream ? `${(e as UpstreamUnavailable).service}: ${(e as Error).message}` : e);
      await logAssistant(`[error] ${upstream ? "assistant unavailable" : "internal error"}`).catch(() => {});
      return reply(upstream ? 503 : 500, {
        error: upstream ? "assistant_unavailable" : "internal",
        message: upstream ? FRIENDLY_503 : "Something went wrong while answering. Please try again.",
        session_id: sessionId,
      });
    }
  };
}
