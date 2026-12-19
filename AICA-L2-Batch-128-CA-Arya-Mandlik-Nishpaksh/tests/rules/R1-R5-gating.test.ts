/**
 * R1 no submitted annual declaration → blocked from every engagement workspace
 * R2 no cleared engagement declaration for E → blocked from E only
 * R3 cleared = submitted with no open conflict (or safeguards / divested)
 * R4 only the Risk Partner can override a block, with a reason of 20+ characters, and it is logged
 * R5 an engagement declaration cannot be submitted (or requested) before the annual declaration
 * R27 the annual campaign creates one request per active person, never two
 */
import { afterAll, beforeAll, describe, expect, it } from "vitest";
import type { Client } from "pg";
import { rpc, FY } from "../db/firm-fixture";
import { switchTo } from "../db/helpers";
import { createPhase3Firm, ENGAGEMENT_NO, engagementRequest, issueEngagementRequest, submitAnnual, type Phase3Firm } from "../db/phase3-fixture";

let f: Phase3Firm;
beforeAll(async () => {
  f = await createPhase3Firm();
  for (const who of ["Omkar Dhole", "Kavya Iyer", "Anjali Gokhale", "Sameer Patwardhan"]) {
    await issueEngagementRequest(f, f.atherAudit, who);
  }
  ATHER = (await f.db.owner.query("select code from public.engagements where id = $1", [f.atherAudit])).rows[0].code;
}, 120_000);
afterAll(async () => { await f?.db.drop(); });

const as = <T>(who: string, fn: (c: Client) => Promise<T>) => f.db.as("authenticated", f.ids[who], fn);
const access = async (c: Client, code: string) => (await rpc<{ clearance: { status: string; reasons: { code: string }[] } }>(c, "workspace_access", code)).clearance;
let ATHER = "";
const atherCode = async (c: Client) => (void c, ATHER);

describe("R27 annual campaign", () => {
  it("creates one annual request per active person, and none twice", async () => {
    const [first, second, count] = await as("Neha Joshi", async (c) => {
      const a = await rpc<number>(c, "launch_annual_campaign", null);
      const b = await rpc<number>(c, "launch_annual_campaign", null);
      const n = (await c.query("select count(*)::int as n from public.declaration_requests where kind = 'annual' and fy = $1", [FY])).rows[0].n;
      return [a, b, n];
    });
    expect(first).toBe(Object.keys(f.ids).length);
    expect(second).toBe(0);
    expect(count).toBe(first);
  });

  it("only the Admin can launch it", async () => {
    await expect(as("Meera Kulkarni", (c) => rpc(c, "launch_annual_campaign", null))).rejects.toThrow(/Only the Admin/);
  });
});

describe("R5 annual before engagement", () => {
  it("refuses an engagement declaration before the annual one", async () => {
    await expect(as("Omkar Dhole", async (c) =>
      rpc(c, "submit_declaration", await engagementRequest(c, f.atherAudit), JSON.stringify(ENGAGEMENT_NO), null, null),
    )).rejects.toThrow(/Submit your annual declaration for FY .* first/);
  });

  it("accepts it once the annual declaration is submitted", async () => {
    const r = await as("Omkar Dhole", async (c) => {
      await submitAnnual(c);
      return rpc<{ has_conflict: boolean }>(c, "submit_declaration", await engagementRequest(c, f.atherAudit), JSON.stringify(ENGAGEMENT_NO), null, null);
    });
    expect(r.has_conflict).toBe(false);
  });

  it("a person with a pending annual request is greyed out of team pickers", async () => {
    const rows = await as("Anjali Gokhale", async (c) => {
      await c.query("set local role postgres");
      await c.query(`insert into public.declaration_requests (kind, user_id, fy, due_on) values ('annual', $1, $2, current_date + 5)`,
        [f.ids["Omkar Dhole"], FY]);
      await c.query("set local role authenticated");
      return (await c.query("select * from public.team_candidates($1)", [f.clients["Kalyani Agro Foods Pvt Ltd"]])).rows;
    });
    expect(rows.find((r) => r.full_name === "Omkar Dhole").block_reason).toBe("Annual declaration not submitted yet");
  });
});

describe("R1–R3 workspace gating", () => {
  it("R1: no annual declaration → blocked, with the annual reason", async () => {
    const cl = await as("Omkar Dhole", async (c) => access(c, await atherCode(c)));
    expect(cl.status).toBe("blocked");
    expect(cl.reasons.map((r) => r.code)).toContain("annual_missing");
  });

  it("R2: annual done but engagement declaration pending → blocked from that engagement only", async () => {
    const cl = await as("Omkar Dhole", async (c) => { await submitAnnual(c); return access(c, await atherCode(c)); });
    expect(cl.status).toBe("blocked");
    expect(cl.reasons.map((r) => r.code)).toEqual(["pending"]);
  });

  it("R3: annual and engagement declarations submitted with no conflict → access granted", async () => {
    const cl = await as("Omkar Dhole", async (c) => {
      await submitAnnual(c);
      await rpc(c, "submit_declaration", await engagementRequest(c, f.atherAudit), JSON.stringify(ENGAGEMENT_NO), null, null);
      return access(c, await atherCode(c));
    });
    expect(cl).toEqual({ status: "granted", reasons: [] });
  });

  it("R3: an open conflict on the client blocks, even after both declarations", async () => {
    const cl = await as("Omkar Dhole", async (c) => {
      await submitAnnual(c);
      await rpc(c, "submit_declaration", await engagementRequest(c, f.atherAudit),
        JSON.stringify({ ...ENGAGEMENT_NO, "3.1": "yes", "3.1.a": "My cousin works in Ather Energy's accounts team." }), null, null);
      return access(c, await atherCode(c));
    });
    expect(cl.status).toBe("blocked");
    expect(cl.reasons.map((r) => r.code)).toEqual(["conflict"]);
  });

  it("someone not on the team is not let in", async () => {
    const cl = await as("Rohit Bapat", async (c) => access(c, await atherCode(c)));
    expect(cl.status).toBe("not_member");
  });
});

describe("R4 Risk Partner override", () => {
  it("a partner who is not the Risk Partner cannot override", async () => {
    await expect(as("Anjali Gokhale", (c) =>
      rpc(c, "override_access_block", f.ids["Omkar Dhole"], f.atherAudit, "Urgent fieldwork; conflict is immaterial"),
    )).rejects.toThrow(/Only the Risk Partner/);
  });

  it("the reason must be at least 20 characters", async () => {
    await expect(as("Meera Kulkarni", (c) => rpc(c, "override_access_block", f.ids["Omkar Dhole"], f.atherAudit, "Needed on Q3")))
      .rejects.toThrow(/at least 20 characters/);
  });

  it("the Risk Partner's override lets the person in and is recorded", async () => {
    const [cl, ov] = await as("Meera Kulkarni", async (c) => {
      await rpc(c, "override_access_block", f.ids["Omkar Dhole"], f.atherAudit, "Urgent fieldwork; access approved pending the annual declaration");
      const rows = (await c.query("select kind, user_id, by_user from public.overrides where engagement_id = $1", [f.atherAudit])).rows;
      await switchTo(c, f.ids["Omkar Dhole"]);
      return [await access(c, await atherCode(c)), rows];
    });
    expect(cl.status).toBe("override");
    expect(ov).toEqual([{ kind: "access_block", user_id: f.ids["Omkar Dhole"], by_user: f.ids["Meera Kulkarni"] }]);
  });

  it("an override can never be edited or deleted", async () => {
    await expect(as("Meera Kulkarni", async (c) => {
      await rpc(c, "override_access_block", f.ids["Omkar Dhole"], f.atherAudit, "Urgent fieldwork; access approved pending the annual declaration");
      await c.query("set local role postgres");
      await c.query("delete from public.overrides");
    })).rejects.toThrow(/append-only/);
  });
});
