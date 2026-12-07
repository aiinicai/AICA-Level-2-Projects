// deno-lint-ignore-file no-explicit-any require-await
// Chat orchestrator tests: the MCP boundary is exercised over (fake) HTTP against the real MCP handler,
// and the Anthropic API is a scripted fake. Run: deno test supabase/functions
import assert from "node:assert/strict";
import { createChatHandler } from "./handler.ts";
import { buildCitations, historyToMessages, obviouslyInScope, OUT_OF_SCOPE_REPLY, toAnthropicTools } from "./lib.ts";
import { createMcpHandler } from "../mcp/handler.ts";
import { ToolRegistry } from "../_shared/tools.ts";
import { fakeClient } from "../_shared/testing.ts";

const SUPABASE_URL = "https://proj.supabase.co";

function setup(anthropicScript: Array<(body: any) => unknown>, opts: { chatCount?: number; anthropicDown?: boolean } = {}) {
  const db = fakeClient({
    rpc: {
      me: () => ({ role: "AP", company_codes: ["1000"], plants: null, active: true }),
      chat_log: (a) => a.p_session_id ?? "11111111-1111-4111-8111-111111111111",
      overdue_items: () => [
        { id: 77, doc_no: "5100077", vendor_name: "Acme Castings", udyam_no: "UDYAM-MH-01-0000077", outstanding: 250000, days_overdue: 20, gender: "F", social_category: "SC" },
      ],
      search_help: () => [{ id: "s3", section_no: 3, title: "Sec 16 interest", snippet: "compound", rank: 1 }],
    },
    tables: { chat_message: Array.from({ length: opts.chatCount ?? 0 }, () => ({ role: "user", created_at: "2999-01-01T00:00:00Z" })) },
  });
  const mcp = createMcpHandler({ registry: new ToolRegistry(), authenticate: () => Promise.resolve({ ok: true, client: db }) });
  const anthropicBodies: any[] = [];
  let mcpCalls = 0;
  const fakeFetch = async (input: RequestInfo | URL, init?: RequestInit): Promise<Response> => {
    const url = String(input);
    if (url === `${SUPABASE_URL}/functions/v1/mcp`) {
      mcpCalls++;
      assert.equal(new Headers(init!.headers).get("authorization"), "Bearer user-jwt"); // JWT forwarded
      return mcp(new Request(url, init));
    }
    if (url === "https://api.anthropic.com/v1/messages") {
      if (opts.anthropicDown) return new Response("overloaded", { status: 529 });
      const body = JSON.parse(String(init!.body));
      anthropicBodies.push(body);
      const step = anthropicScript.shift();
      if (!step) throw new Error("unexpected anthropic call");
      return new Response(JSON.stringify(step(body)), { status: 200 });
    }
    throw new Error(`unexpected fetch ${url}`);
  };
  const handler = createChatHandler({
    env: { SUPABASE_URL, ANTHROPIC_API_KEY: "k", CHAT_DAILY_LIMIT: "3" },
    fetch: fakeFetch as typeof fetch,
    authenticate: (t) =>
      Promise.resolve(t === "user-jwt" ? { ok: true, client: db, me: { role: "AP", company_codes: ["1000"], plants: null, active: true } } : { ok: false, status: 401, message: "bad" }),
  });
  const ask = (body: unknown, token = "user-jwt") =>
    handler(new Request("http://x/chat", { method: "POST", headers: { authorization: `Bearer ${token}`, "content-type": "application/json" }, body: JSON.stringify(body) }));
  return { db, ask, anthropicBodies, mcpCalls: () => mcpCalls };
}

Deno.test("tool loop via MCP over HTTP, PII stripped, citations, logging", async () => {
  const t = setup([
    () => ({ stop_reason: "tool_use", content: [{ type: "tool_use", id: "tu1", name: "list_overdue_items", input: { company_code: "1000" } }], usage: { input_tokens: 100, output_tokens: 20 } }),
    () => ({ stop_reason: "tool_use", content: [{ type: "tool_use", id: "tu2", name: "search_help", input: { query: "interest" } }], usage: { input_tokens: 150, output_tokens: 10 } }),
    () => ({ stop_reason: "end_turn", content: [{ type: "text", text: "Invoice 5100077 (Acme Castings) is 20 days overdue: ₹2.50 lakh [help:s3].\nNot legal or tax advice – confirm with auditors/tax advisors." }], usage: { input_tokens: 200, output_tokens: 40 } }),
  ]);
  const res = await t.ask({ message: "Which MSE invoices are overdue for 1000?", context: { screen: "action-queue", filters: { plant: "P100" } } });
  assert.equal(res.status, 200);
  const out = await res.json();
  assert.equal(out.session_id, "11111111-1111-4111-8111-111111111111");
  assert.deepEqual(out.tools_used, ["list_overdue_items", "search_help"]);
  assert.match(out.answer, /2\.50 lakh/);
  assert.deepEqual(out.citations[0], { type: "help", id: "s3", label: "§3 Sec 16 interest" });
  assert.ok(out.citations.some((c: any) => c.type === "invoice" && c.id === "77"));
  assert.ok(out.citations.some((c: any) => c.type === "vendor" && c.id === "UDYAM-MH-01-0000077"));

  // keyword match → no classifier call; first model call carries MCP tools + scope-locked system prompt
  const first = t.anthropicBodies[0];
  assert.equal(first.model, "claude-sonnet-5-5");
  assert.equal(first.max_tokens, 1500);
  assert.equal(first.tools.length, 13);
  const sys = (first.system as Array<{ text: string; cache_control?: unknown }>);
  const sysText = sys.map((b) => b.text).join("\n");
  assert.match(sysText, /Not legal or tax advice/);
  assert.match(sysText, /role AP; company codes: 1000/);
  assert.match(sysText, /action-queue/);
  // prompt caching: rules block cached, user/date block not; last tool and last message carry a breakpoint
  assert.ok(sys[0].cache_control && !sys[1].cache_control);
  assert.ok(!/role AP/.test(sys[0].text));
  assert.ok((first.tools as Array<{ cache_control?: unknown }>).at(-1)?.cache_control);
  const lastMsg = (first.messages as Array<{ content: Array<{ cache_control?: unknown }> }>).at(-1)!;
  assert.ok(lastMsg.content.at(-1)?.cache_control);
  // tool result sent back to the model has no personal fields
  const toolResultMsg = t.anthropicBodies[1].messages.at(-1);
  assert.equal(toolResultMsg.content[0].tool_use_id, "tu1");
  assert.doesNotMatch(toolResultMsg.content[0].content, /gender|social_category/);
  assert.match(toolResultMsg.content[0].content, /5100077/);

  const logs = t.db.calls.filter((c) => c.name === "chat_log");
  assert.equal(logs.length, 2);
  assert.equal(logs[0].args!.p_role, "user");
  assert.equal(logs[1].args!.p_role, "assistant");
  assert.equal(logs[1].args!.p_input_tokens, 450);
  assert.equal(logs[1].args!.p_output_tokens, 70);
  assert.deepEqual(logs[1].args!.p_tools, ["list_overdue_items", "search_help"]);
});

Deno.test("out-of-scope message is refused after classifier", async () => {
  const t = setup([(b) => {
    assert.equal(b.model, "claude-haiku-5-5");
    return { stop_reason: "end_turn", content: [{ type: "text", text: "OUT_OF_SCOPE" }], usage: { input_tokens: 50, output_tokens: 3 } };
  }]);
  const out = await (await t.ask({ message: "Write me a poem about cricket" })).json();
  assert.equal(out.answer, OUT_OF_SCOPE_REPLY);
  assert.deepEqual(out.tools_used, []);
  assert.equal(t.mcpCalls(), 0); // no data tool ran
});

Deno.test("limits: length, daily cap, auth, Anthropic down → 503", async () => {
  const t = setup([]);
  assert.equal((await t.ask({ message: "x".repeat(2001) })).status, 400);
  assert.equal((await t.ask({ message: "" })).status, 400);
  assert.equal((await t.ask({ message: "overdue?", session_id: "nope" })).status, 400);
  assert.equal((await t.ask({ message: "overdue?" }, "bad")).status, 401);
  const capped = setup([], { chatCount: 3 });
  const r = await capped.ask({ message: "overdue invoices?" });
  assert.equal(r.status, 429);
  const down = setup([], { anthropicDown: true });
  const d = await down.ask({ message: "overdue invoices?" });
  assert.equal(d.status, 503);
  assert.match((await d.json()).message, /temporarily unavailable/);
});

Deno.test("lib helpers", () => {
  assert.equal(obviouslyInScope("What is the Sec 16 interest on invoice 5100077?"), true);
  assert.equal(obviouslyInScope("who won the match yesterday"), false);
  assert.deepEqual(
    historyToMessages([{ role: "assistant", content: "a0" }, { role: "user", content: "u1" }, { role: "tool", content: "t" }, { role: "assistant", content: "a1" }, { role: "user", content: "u2" }]),
    [{ role: "user", content: "u1" }, { role: "assistant", content: "a1" }],
  );
  const c = buildCitations("See [help:s3] and [help:faq-a] [help:s3]", [{ type: "help", id: "s3", label: "§3" }, { type: "invoice", id: "1", label: "D1" }, { type: "invoice", id: "1", label: "D1" }]);
  assert.deepEqual(c.map((x) => `${x.type}:${x.id}`), ["help:s3", "help:faq-a", "invoice:1"]);
  assert.equal(toAnthropicTools([{ name: "a", inputSchema: { type: "object", properties: {} } }])[0].input_schema.type, "object");
});
