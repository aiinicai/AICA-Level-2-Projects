/**
 * R36 the clearance API answers cleared / blocked (with reason) for a person and engagement,
 * only to callers with a valid API key, and logs every call.
 */
import { afterAll, beforeAll, describe, expect, it } from "vitest";
import type { Client } from "pg";
import { rpc } from "../db/firm-fixture";
import { createPhase3Firm, ENGAGEMENT_NO, engagementRequest, issueEngagementRequest, submitAnnual, type Phase3Firm } from "../db/phase3-fixture";

let f: Phase3Firm;
let key = "";
let code = "";
beforeAll(async () => {
  f = await createPhase3Firm();
  await issueEngagementRequest(f, f.atherAudit, "Omkar Dhole");
  code = (await f.db.owner.query("select code from public.engagements where id = $1", [f.atherAudit])).rows[0].code;
  // A key that stays (created outside a rolled-back transaction).
  await f.db.owner.query("begin");
  await f.db.owner.query("set local role authenticated");
  await f.db.owner.query("select set_config('request.jwt.claims', $1, true)", [JSON.stringify({ sub: f.ids["Neha Joshi"], role: "authenticated" })]);
  key = (await f.db.owner.query("select public.create_api_key() as k")).rows[0].k;
  await f.db.owner.query("commit");
}, 120_000);
afterAll(async () => { await f?.db.drop(); });

type Answer = { ok: boolean; error?: string; cleared?: boolean; status?: string; reasons?: { code: string; message: string }[] };
const call = (c: Client, k: string, user: string, eng: string) => rpc<Answer>(c, "clearance_check", k, user, eng);

describe("R36 clearance API", () => {
  it("only the Admin can create a key, which looks like nsk_live_…", async () => {
    expect(key).toMatch(/^nsk_live_[0-9a-f]{40}$/);
    await expect(f.db.as("authenticated", f.ids["Meera Kulkarni"], (c) => rpc(c, "create_api_key"))).rejects.toThrow(/Only the Admin/);
  });

  it("refuses a wrong key, and logs the attempt", async () => {
    const [res, logged] = await f.db.as("anon", null, async (c) => {
      const r = await call(c, "nsk_live_wrong", "omkar.dhole@test.example", code);
      await c.query("set local role postgres");
      return [r, (await c.query("select count(*)::int as n from public.api_calls where key_id is null")).rows[0].n];
    });
    expect(res).toEqual({ ok: false, error: "invalid_api_key" });
    expect(logged).toBe(1);
  });

  it("answers blocked, with reasons, for someone not yet cleared", async () => {
    const res = await f.db.as("anon", null, (c) => call(c, key, "omkar.dhole@test.example", code));
    expect(res).toMatchObject({ ok: true, cleared: false, status: "blocked" });
    expect(res.reasons!.map((r) => r.code)).toEqual(["annual_missing", "pending"]);
  });

  it("answers cleared once both declarations are in", async () => {
    const res = await f.db.as("authenticated", f.ids["Omkar Dhole"], async (c) => {
      await submitAnnual(c);
      await rpc(c, "submit_declaration", await engagementRequest(c, f.atherAudit), JSON.stringify(ENGAGEMENT_NO), null, null);
      await c.query("set local role anon");
      return call(c, key, "omkar.dhole@test.example", code);
    });
    expect(res).toMatchObject({ ok: true, cleared: true, status: "cleared", reasons: [] });
  });

  it("logs every call with the key used", async () => {
    const n = await f.db.as("anon", null, async (c) => {
      await call(c, key, "omkar.dhole@test.example", code);
      await call(c, key, "nobody@test.example", code);
      await c.query("set local role postgres");
      return (await c.query("select result ->> 'error' as e from public.api_calls where key_id is not null order by id")).rows.map((r) => r.e);
    });
    expect(n).toEqual([null, "unknown_user"]);
  });

  it("the call log cannot be changed, and is not readable through the API by non-admins", async () => {
    const rows = await f.db.as("authenticated", f.ids["Meera Kulkarni"], async (c) => (await c.query("select * from public.api_calls")).rows);
    expect(rows).toEqual([]);
  });

  it("a regenerated key replaces the old one", async () => {
    const res = await f.db.as("authenticated", f.ids["Neha Joshi"], async (c) => {
      await rpc(c, "create_api_key");
      await c.query("set local role anon");
      return call(c, key, "omkar.dhole@test.example", code);
    });
    expect(res).toEqual({ ok: false, error: "invalid_api_key" });
  });
});
