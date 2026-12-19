/**
 * Phase 4 email and Microsoft Graph, with Graph mocked (no test ever calls Microsoft):
 * who receives an email (demo addresses), how it looks, the Graph client's requests, and the
 * outbox sending queued emails from the database and recording the result.
 */
import { afterAll, beforeAll, describe, expect, it } from "vitest";
import type { Client } from "pg";
import type { SupabaseClient } from "@supabase/supabase-js";
import { GraphClient, GraphError, graphConfigFromEnv, type OutgoingMail } from "@/lib/graph";
import { sendOutbox, runJob } from "@/lib/jobs/run";
import { emailAction, greeting, isDemoAddress, planDelivery, renderEmail } from "@/lib/rules/email";
import { reminderSchedule, withDefaults } from "@/lib/rules/reminders";
import { createFirm, type Firm } from "../db/firm-fixture";

describe("who receives an email", () => {
  const opts = { mailbox: "compliance@kosh.com", demo: "log_only" as const };
  it("demo (.example) addresses are recognised", () => {
    expect(isDemoAddress("neha.joshi@sahyadriledger.example")).toBe(true);
    expect(isDemoAddress("arya@koshaudit.com")).toBe(false);
  });
  it("real people get it; demo addresses stay in the log", () => {
    expect(planDelivery({ to: ["a@kosh.com", "neha@sahyadriledger.example"] }, opts))
      .toMatchObject({ action: "send", to: ["a@kosh.com"], demoRecipients: ["neha@sahyadriledger.example"] });
    expect(planDelivery({ to: ["neha@sahyadriledger.example"] }, opts)).toMatchObject({ action: "skip" });
  });
  it("in redirect mode one copy goes to the demo inbox", () => {
    const p = planDelivery({ to: ["x@sahyadriledger.example", "y@sahyadriledger.example"] }, { ...opts, demo: "redirect", redirectTo: "Arya@Kosh.com" });
    expect(p).toMatchObject({ action: "send", to: ["arya@kosh.com"], demoRecipients: ["x@sahyadriledger.example", "y@sahyadriledger.example"] });
  });
  it("more than five people go in Bcc, addressed to the compliance mailbox", () => {
    const to = ["a", "b", "c", "d", "e", "f"].map((x) => `${x}@kosh.com`);
    expect(planDelivery({ to }, opts)).toMatchObject({ to: ["compliance@kosh.com"], bcc: to });
  });
  it("duplicates and Cc already in To are dropped", () => {
    expect(planDelivery({ to: ["A@kosh.com", "a@kosh.com"], cc: ["a@kosh.com", "b@kosh.com"] }, opts)).toMatchObject({ to: ["a@kosh.com"], cc: ["b@kosh.com"] });
  });
});

describe("how an email looks", () => {
  it("greets one person by first name, a group as colleagues", () => {
    expect(greeting(["r@x.com"], { "r@x.com": "Rahul Mehendale" })).toBe("Dear Rahul,");
    expect(greeting(["m@x.com"], { "m@x.com": "CA Meera Kulkarni" })).toBe("Dear Meera,");
    expect(greeting(["a@x.com", "b@x.com"], {})).toBe("Dear colleague,");
  });
  it("links to the right page", () => {
    expect(emailAction("overdue_reminder", "declaration_request", "r1")).toEqual({ label: "Complete my declaration", path: "/my/declarations/request/r1" });
    expect(emailAction("conflict_detected", "conflict", "c1").path).toBe("/conflicts/c1");
    expect(emailAction("new_joiner_alert", "profile", "p1").path).toBe("/users");
  });
  it("escapes the text and carries the firm line and the demo note", () => {
    const html = renderEmail({ subject: "S", body: "Shares in <b>Ather</b> & Co.", template: "reminder", relatedEntity: null, relatedId: null,
      to: ["r@x.com"], names: { "r@x.com": "Rahul Mehendale" }, appUrl: "https://app.test/", firm: { name: "Sahyadri Ledger & Co.", city: "Pune" },
      demoRecipients: ["r@sahyadriledger.example"] });
    expect(html).toContain("Shares in &lt;b&gt;Ather&lt;/b&gt; &amp; Co.");
    expect(html).toContain("Dear Rahul,");
    expect(html).toContain('href="https://app.test/"');
    expect(html).toContain("Sahyadri Ledger &amp; Co., Pune");
    expect(html).toContain("Demo copy");
  });
});

describe("reminder schedule shown on screen", () => {
  it("matches the defaults in the plan, with dates from the due date", () => {
    const s = reminderSchedule({}, "2026-04-01", "2026-04-30");
    expect(s.map((x) => [x.label, x.when, x.on])).toEqual([
      ["At issue", "1 Apr", true], ["7 days before", "23 Apr", true], ["2 days before", "28 Apr", true], ["On due date", "30 Apr", true],
      ["Every 3 days after", "3, 6, 9, 12 May…", true], ["+3 days", "3 May", true], ["+10 days", "10 May", true],
    ]);
  });
  it("a switched-off escalation (null) stays off; a missing key means the default", () => {
    expect(withDefaults({ escalate_engagement_partner_after_days: null }).escalate_engagement_partner_after_days).toBeNull();
    expect(withDefaults({}).escalate_risk_partner_after_days).toBe(10);
  });
});

/** A fake Microsoft: records requests and answers like Graph. */
function fakeFetch(handler: (url: string, init: RequestInit) => { status: number; body: unknown }) {
  const calls: { url: string; init: RequestInit }[] = [];
  const f = (async (url: string, init: RequestInit = {}) => {
    calls.push({ url, init });
    const r = handler(url, init);
    return new Response(JSON.stringify(r.body), { status: r.status, headers: { "content-type": "application/json" } });
  }) as unknown as typeof fetch;
  return { f, calls };
}
const CFG = { tenantId: "tenant-1", clientId: "client-1", clientSecret: "secret-1" };
const token = { status: 200, body: { access_token: "tok", expires_in: 3600 } };

describe("Microsoft Graph client", () => {
  it("reads its settings only from the environment and names what is missing", () => {
    expect(graphConfigFromEnv({ ENTRA_TENANT_ID: "t", ENTRA_CLIENT_ID: "c" } as unknown as NodeJS.ProcessEnv)).toEqual({ config: null, missing: ["ENTRA_CLIENT_SECRET"] });
  });

  it("gets an app-only token once, then lists members page by page (guests left out)", async () => {
    const { f, calls } = fakeFetch((url) => {
      if (url.includes("oauth2")) return token;
      if (url.includes("page2")) return { status: 200, body: { value: [{ id: "2", displayName: "Guest", mail: "g@x.com", userPrincipalName: "g#EXT#", accountEnabled: true, userType: "Guest" }] } };
      return { status: 200, body: { value: [{ id: "1", displayName: "Arya", mail: "arya@kosh.com", userPrincipalName: "arya@kosh.com", accountEnabled: true, userType: "Member" }], "@odata.nextLink": "https://graph.microsoft.com/v1.0/users?page2" } };
    });
    const g = new GraphClient(CFG, f);
    const users = await g.listUsers();
    expect(users.map((u) => u.id)).toEqual(["1"]);
    expect(calls.filter((c) => c.url.includes("oauth2"))).toHaveLength(1);
    const tokenBody = String(calls[0].init.body);
    expect(calls[0].url).toBe("https://login.microsoftonline.com/tenant-1/oauth2/v2.0/token");
    expect(tokenBody).toContain("grant_type=client_credentials");
    expect(tokenBody).toContain("scope=https%3A%2F%2Fgraph.microsoft.com%2F.default");
    expect((calls[1].init.headers as Record<string, string>).authorization).toBe("Bearer tok");
  });

  it("sends mail from the compliance mailbox as HTML, saved to Sent Items", async () => {
    const { f, calls } = fakeFetch((url) => (url.includes("oauth2") ? token : { status: 202, body: {} }));
    await new GraphClient(CFG, f).sendMail({ from: "compliance@kosh.com", to: ["a@kosh.com"], cc: [], bcc: ["b@kosh.com"], subject: "Hi", html: "<p>x</p>" });
    const send = calls[1];
    expect(send.url).toBe("https://graph.microsoft.com/v1.0/users/compliance%40kosh.com/sendMail");
    expect(JSON.parse(String(send.init.body))).toEqual({
      message: { subject: "Hi", body: { contentType: "HTML", content: "<p>x</p>" }, toRecipients: [{ emailAddress: { address: "a@kosh.com" } }],
        ccRecipients: [], bccRecipients: [{ emailAddress: { address: "b@kosh.com" } }] },
      saveToSentItems: true,
    });
  });

  it("explains a wrong secret and a missing permission in plain words", async () => {
    const bad = fakeFetch(() => ({ status: 401, body: { error: "invalid_client", error_description: "AADSTS7000215: Invalid client secret provided." } }));
    await expect(new GraphClient(CFG, bad.f).listUsers()).rejects.toThrow(/rejected the client secret/);
    const denied = fakeFetch((url) => (url.includes("oauth2") ? token : { status: 403, body: { error: { code: "ErrorAccessDenied" } } }));
    await expect(new GraphClient(CFG, denied.f).sendMail({ from: "a@k.com", to: ["b@k.com"], subject: "s", html: "h" }))
      .rejects.toThrow(/missing a permission or admin consent/);
  });
});

// ---------------------------------------------------------------------------
// The outbox and the sync, end to end against the test database with Graph mocked.
// ---------------------------------------------------------------------------

let f: Firm;
let KEY: string;
beforeAll(async () => {
  f = await createFirm();
  KEY = (await f.db.owner.query("select key from private.job_secret")).rows[0].key;
  await f.db.owner.query(`insert into public.settings (key, value) values ('firm', '{"name": "Sahyadri Ledger & Co.", "mailbox": "compliance@kosh.com"}')
                          on conflict (key) do update set value = excluded.value`);
}, 120_000);
afterAll(async () => { await f?.db.drop(); });

/** supabase.rpc(...) over a pg connection, so the job code runs unchanged against the test database. */
function sbOver(c: Client): SupabaseClient {
  return {
    rpc: async (fn: string, args: Record<string, unknown>) => {
      const names = Object.keys(args);
      const sql = `select public.${fn}(${names.map((n, i) => `${n} => $${i + 1}`).join(", ")}) as v`;
      // JSON for objects and lists of objects (jsonb); lists of strings stay arrays (text[]).
      const isJson = (v: unknown) => v !== null && typeof v === "object" && (!Array.isArray(v) || v.some((x) => typeof x === "object"));
      const values = names.map((n) => (isJson(args[n]) ? JSON.stringify(args[n]) : args[n]));
      try {
        await c.query("savepoint rpc");
        const { rows } = await c.query(sql, values);
        await c.query("release savepoint rpc");
        return { data: rows[0].v, error: null };
      } catch (e) {
        await c.query("rollback to savepoint rpc");
        return { data: null, error: { message: (e as Error).message, code: (e as { code?: string }).code } };
      }
    },
  } as unknown as SupabaseClient;
}

const sentBox = () => {
  const sent: OutgoingMail[] = [];
  return { sent, graph: { listUsers: async () => [], sendMail: async (m: OutgoingMail) => { sent.push(m); } } };
};

describe("email outbox (Graph mocked)", () => {
  it("sends real addresses, keeps demo-only emails in the log, and records each result", async () => {
    const r = await f.db.as("anon", null, async (c) => {
      await c.query("set local role postgres");
      await c.query(`insert into public.email_log (to_addresses, subject, template, body_html, status) values
        ('{arya@kosh.com}', 'Real', 'test', 'Hello', 'queued'),
        ('{neha.joshi@test.example}', 'Demo', 'reminder', 'Hello', 'queued')`);
      await c.query("set local role anon");
      const box = sentBox();
      const out = await sendOutbox(sbOver(c), KEY, { graph: box.graph });
      await c.query("set local role postgres");
      const rows = (await c.query("select subject, status, delivered_to from public.email_log order by subject")).rows;
      return { out, rows, sent: box.sent };
    });
    expect(r.out).toEqual({ sent: 1, failed: 0, skipped: 1, retry: 0 });
    expect(r.rows).toEqual([
      { subject: "Demo", status: "skipped", delivered_to: null },
      { subject: "Real", status: "sent", delivered_to: ["arya@kosh.com"] },
    ]);
    expect(r.sent[0]).toMatchObject({ from: "compliance@kosh.com", to: ["arya@kosh.com"], subject: "Real" });
  });

  it("a Graph failure marks the email failed with the reason; throttling puts it back in the queue", async () => {
    const r = await f.db.as("anon", null, async (c) => {
      await c.query("set local role postgres");
      await c.query(`insert into public.email_log (to_addresses, subject, template, body_html, status, created_at) values
        ('{a@kosh.com}', 'One', 'test', 'x', 'queued', now() - interval '1 minute'), ('{b@kosh.com}', 'Two', 'test', 'x', 'queued', now())`);
      await c.query("set local role anon");
      let n = 0;
      const graph = { listUsers: async () => [], sendMail: async () => { n++; throw n === 1 ? new GraphError("denied", 403) : new GraphError("slow down", 429); } };
      const out = await sendOutbox(sbOver(c), KEY, { graph });
      await c.query("set local role postgres");
      return { out, rows: (await c.query("select subject, status, error from public.email_log order by subject")).rows };
    });
    expect(r.out).toMatchObject({ sent: 0, failed: 1, retry: 1 });
    expect(r.rows).toEqual([{ subject: "One", status: "failed", error: "denied" }, { subject: "Two", status: "queued", error: "slow down" }]);
  });

  it("without Microsoft 365 credentials nothing is sent and the reason is recorded", async () => {
    const r = await f.db.as("anon", null, async (c) => {
      await c.query("set local role postgres");
      await c.query(`insert into public.email_log (to_addresses, subject, template, body_html, status) values ('{a@kosh.com}', 'One', 'test', 'x', 'queued')`);
      await c.query("set local role anon");
      const out = await sendOutbox(sbOver(c), KEY, { graph: null });
      await c.query("set local role postgres");
      return { out, row: (await c.query("select status, error from public.email_log")).rows[0] };
    });
    expect(r.out.failed).toBe(1);
    expect(r.row.status).toBe("failed");
    expect(r.row.error).toMatch(/ENTRA_CLIENT_SECRET/);
  });
});

describe("sync job (Graph mocked)", () => {
  it("passes Microsoft 365 users to the database, records the run, and the welcome email goes out", async () => {
    const r = await f.db.as("anon", null, async (c) => {
      const box = sentBox();
      const graph = {
        listUsers: async () => [{ id: "oid-x", displayName: "Tanvi Joshi", mail: "tanvi@kosh.com", userPrincipalName: "tanvi@kosh.com", accountEnabled: true, jobTitle: "Article", officeLocation: "Pune" }],
        sendMail: box.graph.sendMail,
      };
      const sb = sbOver(c);
      const run = await runJob(sb, KEY, "entra_sync", { graph });
      const out = await sendOutbox(sb, KEY, { graph });
      await c.query("set local role postgres");
      const log = (await c.query("select job, status, started_by from public.jobs_runs where job = 'entra_sync'")).rows[0];
      return { run, out, log, sent: box.sent };
    });
    expect(r.run.result.error).toBeUndefined();
    expect(r.run.ok).toBe(true);
    expect(r.run.result.new_joiners).toEqual(["Tanvi Joshi"]);
    expect(r.log).toEqual({ job: "entra_sync", status: "ok", started_by: "schedule" });
    expect(r.sent.map((m) => m.to[0])).toContain("tanvi@kosh.com");
    expect(r.out.skipped).toBe(1); // the Admin alert goes to the demo Admin's .example address
  });

  it("a sync without credentials is recorded as a failed run with the reason", async () => {
    const r = await f.db.as("anon", null, async (c) => {
      const run = await runJob(sbOver(c), KEY, "entra_sync", { graph: null });
      await c.query("set local role postgres");
      return { run, log: (await c.query("select status, result ->> 'error' as error from public.jobs_runs")).rows[0] };
    });
    expect(r.run.ok).toBe(false);
    expect(r.log.status).toBe("failed");
    expect(r.log.error).toMatch(/ENTRA_TENANT_ID/);
  });
});
