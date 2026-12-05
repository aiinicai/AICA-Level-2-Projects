# MSME Compliance Hub – Edge Functions

Three Supabase Edge Functions (Deno, TypeScript) under `supabase/functions/`. They only call the RPCs and
tables in [API_CONTRACT.md](API_CONTRACT.md).

| Function | Purpose | Auth | DB client |
|---|---|---|---|
| `mcp` | MCP server **msme-hub-mcp** (Streamable HTTP, stateless JSON-RPC 2.0, no SSE) | caller's Supabase JWT, checked in code | per-request client with the caller's JWT (RLS) |
| `chat` | Hub Assistant orchestrator: scope check → Claude → MCP tools → answer + citations | caller's Supabase JWT, checked in code | per-request client with the caller's JWT (RLS) |
| `send-notifications` | Sends pending `notification` rows (EMAIL, TEAMS), stamps `sent_at` | `Bearer <service role key>` or CRON_SECRET | **service role** (the only place) |

```
supabase/functions/
  _shared/cors.ts        CORS + small HTTP helpers
  _shared/supabase.ts    createUserClient(jwt) / createServiceClient() / authenticate() (getUser + rpc me())
  _shared/tools.ts       MCP tool registry, arg validation, trimming, resources, prompts (no runtime deps)
  _shared/util.ts        IST dates, rounding, PII stripping
  _shared/testing.ts     fake supabase client for tests (not used at runtime)
  mcp/handler.ts         JSON-RPC/MCP protocol (pure fetch-API handler)   mcp/index.ts  Deno.serve wiring
  chat/lib.ts            MCP HTTP client, Anthropic client, prompts       chat/handler.ts  orchestrator
  send-notifications/    lib.ts (recipients, payloads), mailer.ts (smtp|resend|graph), index.ts
  *_test.ts              deno test suites
```

## Environment variables

Set with `supabase secrets set NAME=value` (SUPABASE_URL, SUPABASE_ANON_KEY, SUPABASE_SERVICE_ROLE_KEY are injected automatically).

| Variable | Used by | Default | Notes |
|---|---|---|---|
| `ANTHROPIC_API_KEY` | chat | – | Required. Held only in the orchestrator. |
| `ANTHROPIC_MODEL` | chat | `claude-sonnet-5-5` | Main answering model (max_tokens 1500, ≤6 tool iterations). |
| `ANTHROPIC_FAST_MODEL` | chat | `claude-haiku-5-5` | Scope classifier; skipped when the message has obvious domain keywords. |
| `CHAT_DAILY_LIMIT` | chat | `50` | User messages per user per IST calendar day (counted from `chat_message`). |
| `MCP_URL` | chat | `${SUPABASE_URL}/functions/v1/mcp` | Override when the MCP server moves (e.g. AWS). |
| `MCP_ENABLE_WRITE_TOOLS` | mcp | `false` | `true` exposes v2 tools `create_action_task`, `add_task_comment`, `send_reminder`. |
| `ALLOWED_ORIGINS` | mcp, chat | `*` | Comma-separated browser origins for CORS (e.g. `https://hub.example.com`). |
| `MAIL_PROVIDER` | send-notifications | `smtp` | `smtp` \| `resend` \| `graph` (Microsoft Graph sendMail). |
| `MAIL_FROM` | send-notifications | – | Sender, e.g. `MSME Hub <msme-hub@example.com>` (graph: the mailbox UPN). |
| `SMTP_HOST`, `SMTP_PORT` (465), `SMTP_SECURE`, `SMTP_USER`, `SMTP_PASS` | send-notifications | – | See port note below. |
| `RESEND_API_KEY` | send-notifications | – | When `MAIL_PROVIDER=resend`. |
| `GRAPH_TENANT_ID`, `GRAPH_CLIENT_ID`, `GRAPH_CLIENT_SECRET` | send-notifications | – | When `MAIL_PROVIDER=graph` (app registration with `Mail.Send` application permission, scoped by an Exchange application access policy to the sender mailbox). |
| `TEAMS_WEBHOOK_URL` | send-notifications | – | Teams channel webhook. TEAMS rows stay pending if unset. |
| `TEAMS_CARD_FORMAT` | send-notifications | `adaptive` | `adaptive` (Teams Workflows webhook) or `messagecard` (legacy O365 connector). |
| `APP_BASE_URL` | send-notifications | – | Prefix for relative `notification.link` values. |
| `CRON_SECRET` | send-notifications | – | Alternative to the service role key for the scheduler (`Authorization: Bearer <secret>` or `x-cron-secret`). |
| `NOTIFY_MAX_BATCHES` | send-notifications | `10` | Batches of 50 per invocation. |

**SMTP port note.** Supabase Edge Functions block outbound ports 25 and 587. Office 365 (`smtp.office365.com`) only offers
587/STARTTLS, so for O365 use `MAIL_PROVIDER=graph` (HTTPS) – or `resend`, or an SMTP relay on 465/2525.

## Deploy

```bash
supabase secrets set ANTHROPIC_API_KEY=... ALLOWED_ORIGINS=https://hub.example.com \
  MAIL_PROVIDER=graph MAIL_FROM=msme-hub@example.com GRAPH_TENANT_ID=... GRAPH_CLIENT_ID=... GRAPH_CLIENT_SECRET=... \
  TEAMS_WEBHOOK_URL=... APP_BASE_URL=https://hub.example.com CRON_SECRET=$(openssl rand -hex 32)

supabase functions deploy mcp  --no-verify-jwt
supabase functions deploy chat --no-verify-jwt
supabase functions deploy send-notifications --no-verify-jwt
```

Equivalent `supabase/config.toml` (owned by the DB stream – add if not present):

```toml
[functions.mcp]
verify_jwt = false
[functions.chat]
verify_jwt = false
[functions.send-notifications]
verify_jwt = false
```

**Why `--no-verify-jwt`.** Every function authenticates the caller itself, so turning off the gateway check loses nothing:

- `mcp` and `chat` require `Authorization: Bearer <user access token>`, verify it with `auth.getUser()` (works with
  legacy HS256 and the newer asymmetric JWT signing keys, which the gateway flag does not), then call `rpc me()` and
  reject unknown/inactive Hub users with 403. All data access uses a client carrying that same JWT, so RLS applies. In
  code we can also return MCP-friendly JSON-RPC 401s with `WWW-Authenticate`, and CORS preflight (`OPTIONS`, no token)
  is answered without hitting the gateway check. The anon key alone is rejected (no user).
- `send-notifications` accepts only the service role key or `CRON_SECRET` (constant-time compare).

Schedule (pg_cron + pg_net, e.g. 07:05 IST = 01:35 UTC, after the alert job creates notifications):

```sql
select cron.schedule('send-notifications', '35 1 * * *', $$
  select net.http_post(
    url := 'https://<project-ref>.supabase.co/functions/v1/send-notifications',
    headers := jsonb_build_object('Content-Type','application/json',
                                  'Authorization','Bearer ' || (select decrypted_secret from vault.decrypted_secrets where name='cron_secret')),
    body := '{}'::jsonb);
$$);
```

### send-notifications behaviour
Reads `notification` where `sent_at is null and channel in ('EMAIL','TEAMS')` in id order, 50 per batch (max
`NOTIFY_MAX_BATCHES`). EMAIL recipients: `user_id` → that `app_user.email` (if active); `role` → every active
`app_user` with that role (both are merged, deduped). One email per notification (recipients chunked by 50). TEAMS: one
card per row to `TEAMS_WEBHOOK_URL`. Successful rows get `sent_at = now()`. Failed rows stay pending and are retried on
the next run (no retry counter column exists). EMAIL rows with no deliverable recipient are stamped `sent_at` (and
counted as `skipped_no_recipient`) so they are not retried forever. `INAPP` rows are never touched. Response:
`{ok, stats:{processed,email_sent,teams_sent,skipped_no_recipient,failed,batches}, failures:[{id,error}]}`.

## chat API

`POST /functions/v1/chat` with the user's `Authorization: Bearer <access_token>`:

```json
{ "session_id": "uuid (optional)", "message": "≤2000 chars", "context": { "screen": "action-queue", "filters": { "plant": "P100" } } }
```

→ `200 {session_id, answer, citations:[{type:'help'|'invoice'|'vendor', id, label}], tools_used:[...]}`.
The answer cites help articles inline as `[help:<id>]` (e.g. `[help:s3]`); the UI may render these as links (they are
also in `citations`). Errors: `400` (bad input / too long / unknown session), `401`, `403` (inactive user),
`429 daily_limit`, `503 assistant_unavailable` (Anthropic or MCP down; friendly message), `500`.

Pipeline: validate → authenticate + `me()` → daily cap → load last 12 messages of the session (follow-ups) →
`chat_log(user)` (creates session) → scope pre-check (keyword regex, else fast-model classifier; fails open because
the main prompt is also scope-locked) → **MCP client over HTTP** (`initialize` + `notifications/initialized` +
`tools/list` in one batched POST, then `tools/call` per tool use, forwarding the user JWT) → Claude tool loop (≤6
iterations, then a final `tool_choice: none` turn) → personal fields stripped from tool results before they reach the
model → `chat_log(assistant, tools_used, tokens)` → response. Out-of-scope reply (fixed):
"I can only help with MSME Compliance Hub topics: vendors, dues, interest, reports and the compliance reference."

## MCP server

Endpoint: `POST https://<project-ref>.supabase.co/functions/v1/mcp` – Streamable HTTP, stateless, JSON responses only.
Methods: `initialize` (protocol `2025-06-18`; also accepts `2025-03-26`, `2024-11-05`), `notifications/*` (202, no
body), `ping`, `tools/list`, `tools/call`, `resources/list`, `resources/templates/list`, `resources/read`,
`prompts/list`, `prompts/get`, `logging/setLevel` (no-op). Single and batch requests. `GET`/`DELETE` → 405 (no SSE
stream, no sessions). Missing/invalid token → 401 with `WWW-Authenticate: Bearer`.

`tools/call` result: `{content:[{type:'text', text:<JSON>}], structuredContent:{result, links:[{type,id,label}]}, isError}`.
Argument validation errors and DB/permission errors are returned as `isError: true` (so the model can correct itself);
an unknown tool name is JSON-RPC error -32602.

### Connecting from Claude Desktop / other MCP clients

The server needs a Supabase **user access token** (not the anon or service key). Get one by signing in to the Hub and
copying `session.access_token` (e.g. browser devtools: `(await supabase.auth.getSession()).data.session.access_token`).
Tokens expire (default 1 h), so this suits ad-hoc use; for regular use add an OAuth flow later.

Claude Desktop (`claude_desktop_config.json`) via the `mcp-remote` bridge:

```json
{
  "mcpServers": {
    "msme-hub": {
      "command": "npx",
      "args": ["-y", "mcp-remote", "https://<project-ref>.supabase.co/functions/v1/mcp",
               "--header", "Authorization:${AUTH_HEADER}"],
      "env": { "AUTH_HEADER": "Bearer <user access token>" }
    }
  }
}
```

Claude Code: `claude mcp add --transport http msme-hub https://<project-ref>.supabase.co/functions/v1/mcp --header "Authorization: Bearer <token>"`.
MCP Inspector: `npx @modelcontextprotocol/inspector`, transport *Streamable HTTP*, add the Authorization header.

Quick check with curl:

```bash
curl -s https://<ref>.supabase.co/functions/v1/mcp -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' \
  -d '[{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-06-18","capabilities":{},"clientInfo":{"name":"curl","version":"0"}}},
       {"jsonrpc":"2.0","id":2,"method":"tools/call","params":{"name":"get_dashboard_summary","arguments":{}}}]'
```

### Tool catalogue

| Tool | Arguments | Contract source | Trimming |
|---|---|---|---|
| `search_help` | query*, limit (≤20, 8) | rpc `search_help` | snippet ≤300 chars |
| `get_help_article` | article_id* | `help_article` | body ≤12 000 chars; open-point flag |
| `search_vendors` | text*, status, limit (≤50) | rpc `search_vendors` | key fields only |
| `get_vendor_status` | udyam_no \| bp_number, as_of | `vendor_bp` (bp → udyam) + rpc `vendor_status_explain` | history ≤10, sap_tags ≤10 |
| `list_overdue_items` | company_code, plant, udyam_no, min_days (1), limit (25) | rpc `overdue_items` (p_limit 100) | totals over ≤100 rows, rows shown ≤limit |
| `get_upcoming_dues` | from, to, company_code, plant, limit (25) | rpc `upcoming_dues` (p_limit 100) | as above |
| `get_invoice_timeline` | invoice_id* | rpc `invoice_timeline` | events ≤40, tasks ≤10 |
| `calculate_interest` | invoice_id [+as_on] \| principal+appointed_day+end_date [+payments] | rpc `invoice_interest` / `calc_interest_whatif` | slices ≤40; nothing saved |
| `get_rate_history` | from, to (default today) | `rate_master_v` status APPROVED, overlapping period | ≤50 rows |
| `get_dashboard_summary` | company_code, plant, as_on | rpc `dashboard_summary` | top vendors ≤10, plants ≤20 |
| `get_report_figures` | report_code*, params* | rpc `report_run` (+ latest `report_snapshot` best effort) | summary + row_count + first 50 rows |
| `get_compliance_calendar` | days_ahead (60), include_done | `compliance_event` (today-90 … today+N) | ≤40 events, past-due not-DONE flagged |
| `get_data_quality_issues` | type | rpc `data_quality_issues` | counts + first 20 per type |
| `create_action_task` (v2) | title*, invoice_id, udyam_no, owner_group, note, confirmed | rpc `task_create` | needs `confirmed: true` |
| `add_task_comment` (v2) | task_id*, comment*, status, confirmed | rpc `task_update` | needs `confirmed: true` |
| `send_reminder` (v2) | task_id*, message, confirmed | rpc `task_update` (comment "Reminder: …") | needs `confirmed: true` |

Amounts are rounded to whole rupees in lists/dashboards, interest and rates to 2 dp. Every list result carries ids so
`links` can be built.

Resources: `msme://help/{id}` (published help articles, `text/markdown`). Prompts: `msme1_readiness_check`
(company_code?, half?), `explain_vendor_status` (udyam_no*), `month_end_review` (company_code*) – each a user message
that tells the model which tools to call in which order. Prompt arguments are restricted to `[A-Za-z0-9_-]`.

## Guardrails

- **Scope lock**: keyword + fast-model pre-check, fixed system prompt, fixed refusal text; screen context is passed as data, not instructions.
- **No free SQL**: the model can only call the named tools; each is a fixed RPC/table read with validated arguments (types, enums, date format, patterns, unknown args rejected).
- **User's own access**: MCP and chat use the caller's JWT; RLS limits rows (a PLANT user cannot see other plants through chat). Service role is used only by `send-notifications`.
- **Grounded answers**: figures only from tool results; legal statements cite `[help:<id>]`; legal/tax answers end with "Not legal or tax advice – confirm with auditors/tax advisors."
- **Read-only v1**: write tools hidden unless `MCP_ENABLE_WRITE_TOOLS=true`; even then each requires `confirmed: true`, and the prompt requires explicit user agreement. No tool touches rates, vendor master, interest runs, reports or SAP.
- **PII**: gender, social category and proprietor/owner/promoter names are stripped from tool results before they reach the model (defensive – the contract does not expose them).
- **Cost**: 2000-char message limit, per-user daily cap, 1500 max_tokens, ≤6 tool iterations, row caps on every tool, fast model for classification.
- **Audit**: user and assistant messages logged with `chat_log` (tools used, input/output tokens), including refusals and errors.

## Tests

```bash
cd supabase/functions
deno test --no-lock          # 22 tests: tool validation/trimming, JSON-RPC conformance, chat loop over MCP HTTP, notifier helpers
deno check --no-lock mcp/index.ts chat/index.ts send-notifications/index.ts
deno lint
```

The chat test runs the real MCP handler behind a fake `fetch`, with a scripted Anthropic API and a fake supabase client,
so the MCP boundary, PII stripping, citations and logging are exercised without network access. Not covered by
automated tests: real Supabase/RLS, the live Anthropic API, SMTP/Graph/Resend and Teams delivery – verify those in
staging.

## Porting to AWS Lambda / Node

- `mcp/handler.ts`, `chat/handler.ts`, `chat/lib.ts`, `_shared/tools.ts`, `_shared/util.ts`, `_shared/cors.ts` and
  `send-notifications/lib.ts` use only the WHATWG `Request`/`Response`/`fetch` APIs – no Deno globals, no SDKs.
- Only the `index.ts` files (Deno.serve, `Deno.env`) and `_shared/supabase.ts` (`npm:` specifier) are Deno-specific.
  On Node 20 replace them with a small entry using Hono (`app.all('/mcp', c => handler(c.req.raw))`) or
  `@hono/node-server` / `hono/aws-lambda`, read env from `process.env`, and import `@supabase/supabase-js` normally.
- `.ts` import extensions: compile with `"allowImportingTsExtensions"` + bundler (esbuild/tsup) or rewrite on build.
- Set `MCP_URL` for chat to the new MCP endpoint; if Auth moves to Cognito, replace `authenticate()` (JWT verify +
  profile lookup) – handlers receive the DB client through dependency injection, so nothing else changes.
- Lambda: use a Function URL or API Gateway HTTP API with a 60–90 s timeout for `chat` (tool loop), 15 s for `mcp`.
- `send-notifications`: an EventBridge schedule invoking the Lambda replaces pg_cron; SMTP on 587 then works
  (the port block is Supabase-specific).
