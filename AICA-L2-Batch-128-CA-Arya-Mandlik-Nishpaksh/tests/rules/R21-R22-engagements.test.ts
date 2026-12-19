/**
 * R21 Section 144: prohibited non-audit services are blocked for an audit client and its group
 *     in the same period, and vice versa.
 * R22 A Manager must name an Engagement Partner, who is emailed and can reject the engagement.
 */
import { afterAll, beforeAll, describe, expect, it } from "vitest";
import type { Client } from "pg";
import { switchTo } from "../db/helpers";
import { createFirm, FY, rpc, type Firm } from "../db/firm-fixture";

let f: Firm;
beforeAll(async () => { f = await createFirm(); }, 120_000);
afterAll(async () => { await f?.db.drop(); });

const as = <T>(who: string, fn: (c: Client) => Promise<T>) => f.db.as("authenticated", f.ids[who], fn);
const create = (c: Client, client: string, type: string, extra: Record<string, unknown> = {}) =>
  rpc<string>(c, "create_engagement", JSON.stringify({
    client_id: f.clients[client], type_id: f.types[type], period: FY,
    engagement_partner_id: f.ids["Vikram Deshpande"], ...extra,
  }));

describe("R21 Section 144", () => {
  it("Accounting Outsourcing for the audited parent is blocked", async () => {
    await expect(as("Vikram Deshpande", (c) => create(c, "Indrayani Motors Ltd", "Accounting Outsourcing")))
      .rejects.toThrow(/Blocked under Section 144: ENG-\d+ – Indrayani Motors Ltd \(Statutory Audit\)/);
  });

  it("and for its subsidiary (same group)", async () => {
    await expect(as("Vikram Deshpande", (c) => create(c, "Indrayani Components Pvt Ltd", "Internal Audit")))
      .rejects.toThrow(/Blocked under Section 144/);
  });

  it("the check lists the blocking engagement for the screen", async () => {
    const rows = await as("Sameer Patwardhan", async (c) =>
      (await c.query("select code, client_name, type_name from public.section144_conflicts($1, $2::smallint, $3)",
        [f.clients["Indrayani Components Pvt Ltd"], f.types["Accounting Outsourcing"], FY])).rows);
    expect(rows).toHaveLength(1);
    expect(rows[0]).toMatchObject({ client_name: "Indrayani Motors Ltd", type_name: "Statutory Audit" });
  });

  it("is allowed for a client that is not audited", async () => {
    await expect(as("Vikram Deshpande", (c) => create(c, "Kalyani Agro Foods Pvt Ltd", "Accounting Outsourcing")))
      .resolves.toMatch(/^ENG-\d{4}$/);
  });

  it("is allowed in a different financial year", async () => {
    const next = `FY ${Number(FY.slice(3, 7)) + 1}-${String((Number(FY.slice(3, 7)) + 2) % 100).padStart(2, "0")}`;
    await expect(as("Vikram Deshpande", (c) => create(c, "Indrayani Motors Ltd", "Accounting Outsourcing", { period: next })))
      .resolves.toMatch(/^ENG-/);
  });

  it("works the other way round: no Statutory Audit where a prohibited service is provided", async () => {
    await expect(as("Vikram Deshpande", async (c) => {
      await create(c, "Kalyani Agro Foods Pvt Ltd", "Accounting Outsourcing");
      await create(c, "Kalyani Agro Foods Pvt Ltd", "Statutory Audit");
    })).rejects.toThrow(/Blocked under Section 144: ENG-\d+ – Kalyani Agro Foods Pvt Ltd \(Accounting Outsourcing\)/);
  });

  it("Tax Audit is not a prohibited service", async () => {
    await expect(as("Vikram Deshpande", (c) => create(c, "Indrayani Motors Ltd", "Tax Audit"))).resolves.toMatch(/^ENG-/);
  });

  it("only the Risk Partner can override it, with a reason, and the override is recorded", async () => {
    await expect(as("Vikram Deshpande", (c) => create(c, "Indrayani Motors Ltd", "Internal Audit",
      { override_reason: "Board approved a narrow scope that is not internal audit" }))).rejects.toThrow(/Only the Risk Partner can override/);
    const kinds = await as("Meera Kulkarni", async (c) => {
      await create(c, "Indrayani Motors Ltd", "Internal Audit", { override_reason: "Board approved a narrow scope that is not internal audit" });
      return (await c.query("select kind from public.overrides")).rows.map((r) => r.kind);
    });
    expect(kinds).toEqual(["prohibited_nas"]);
  });
});

describe("R22 Manager-created engagements", () => {
  it("a Manager must name an Engagement Partner", async () => {
    await expect(as("Sameer Patwardhan", (c) => create(c, "Kalyani Agro Foods Pvt Ltd", "Tax Audit", { engagement_partner_id: null })))
      .rejects.toThrow(/Name the Engagement Partner/);
    await expect(as("Sameer Patwardhan", (c) => create(c, "Kalyani Agro Foods Pvt Ltd", "Tax Audit", { engagement_partner_id: f.ids["Sameer Patwardhan"] })))
      .rejects.toThrow(/Name the Engagement Partner/);
  });

  it("the named partner is emailed straight away and the engagement waits for them", async () => {
    const r = await as("Sameer Patwardhan", async (c) => {
      const code = await create(c, "Kalyani Agro Foods Pvt Ltd", "Tax Audit");
      const eng = (await c.query("select id, ep_status, status from public.engagements where code = $1", [code])).rows[0];
      const team = (await c.query(`select engagement_role from public.engagement_members where engagement_id = $1 order by 1`, [eng.id])).rows;
      await c.query("set local role postgres");
      const mail = (await c.query(`select to_addresses, status from public.email_log where template = 'engagement_partner_named'`)).rows;
      return { eng, team, mail };
    });
    expect(r.eng).toMatchObject({ ep_status: "awaiting", status: "draft" });
    expect(r.team.map((t) => t.engagement_role)).toEqual(["engagement_partner", "manager"]);
    expect(r.mail).toEqual([{ to_addresses: ["vikram.deshpande@test.example"], status: "queued" }]);
  });

  it("it cannot be activated before the partner accepts", async () => {
    await expect(as("Sameer Patwardhan", async (c) => {
      const code = await create(c, "Kalyani Agro Foods Pvt Ltd", "Tax Audit");
      const { rows } = await c.query("select id from public.engagements where code = $1", [code]);
      await rpc(c, "activate_engagement", rows[0].id);
    })).rejects.toThrow(/has not accepted/);
  });

  it("the partner can reject it with a reason; nobody else can answer for them", async () => {
    const r = await as("Sameer Patwardhan", async (c) => {
      const code = await create(c, "Kalyani Agro Foods Pvt Ltd", "Tax Audit");
      const id = (await c.query("select id from public.engagements where code = $1", [code])).rows[0].id;
      await switchTo(c, f.ids["Anjali Gokhale"]);
      await c.query("savepoint s");
      const other = await rpc(c, "respond_to_engagement", id, true, null).catch((e: Error) => e.message);
      await c.query("rollback to savepoint s");
      await switchTo(c, f.ids["Vikram Deshpande"]);
      await c.query("savepoint t");
      const short = await rpc(c, "respond_to_engagement", id, false, "no").catch((e: Error) => e.message);
      await c.query("rollback to savepoint t");
      await rpc(c, "respond_to_engagement", id, false, "We already audit a competitor in this sector");
      const eng = (await c.query("select status, ep_status from public.engagements where id = $1", [id])).rows[0];
      return { other, short, eng };
    });
    expect(r.other).toMatch(/Only the named Engagement Partner/);
    expect(r.short).toMatch(/Give a reason/);
    expect(r.eng).toEqual({ status: "rejected", ep_status: "rejected" });
  });

  it("an engagement a partner creates needs no acceptance", async () => {
    const s = await as("Vikram Deshpande", async (c) => {
      const code = await create(c, "Kalyani Agro Foods Pvt Ltd", "Tax Audit");
      return (await c.query("select ep_status from public.engagements where code = $1", [code])).rows[0].ep_status;
    });
    expect(s).toBe("accepted");
  });

  it("staff cannot create engagements", async () => {
    await expect(as("Omkar Dhole", (c) => create(c, "Kalyani Agro Foods Pvt Ltd", "Tax Audit")))
      .rejects.toThrow(/Only the Admin, partners and managers/);
  });
});
