/**
 * ISIN master: the NSE list parses correctly, and only an Admin can load it (one audit row per load).
 */
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { afterAll, beforeAll, describe, expect, it } from "vitest";
import { nseDate, parseNseEquityList } from "@/lib/isin/parse-nse";
import { addPeople, createTestDb, type TestDb } from "../db/helpers";

const csv = readFileSync(join(__dirname, "..", "..", "data", "EQUITY_L.csv"), "utf8");

describe("NSE equity list parser", () => {
  const rows = parseNseEquityList(csv);
  it("reads every company with a valid ISIN", () => {
    expect(rows.length).toBeGreaterThan(2000);
    expect(rows.every((r) => /^IN[A-Z0-9]{10}$/.test(r.isin))).toBe(true);
  });
  it("finds Ather Energy", () => {
    expect(rows.find((r) => r.isin === "INE0LEZ01016")?.company_name).toMatch(/Ather Energy/i);
  });
  it("converts NSE dates", () => {
    expect(nseDate("06-OCT-2008")).toBe("2008-10-06");
    expect(nseDate("bad")).toBeNull();
  });
  it("handles quoted names with commas", () => {
    const r = parseNseEquityList('SYMBOL,NAME OF COMPANY, SERIES, DATE OF LISTING, PAID UP VALUE, MARKET LOT, ISIN NUMBER, FACE VALUE\nABC,"Alpha, Beta Ltd",EQ,01-JAN-2020,10,1,INE000A01011,10');
    expect(r[0].company_name).toBe("Alpha, Beta Ltd");
  });
});

let db: TestDb;
let ids: Record<string, string>;
const sample = parseNseEquityList(csv).slice(0, 25);

beforeAll(async () => {
  db = await createTestDb();
  ids = await addPeople(db, [
    { name: "Neha Joshi", firm_role: "admin" },
    { name: "Meera Kulkarni", firm_role: "partner", is_risk_partner: true },
    { name: "Aditya Sathe", firm_role: "staff" },
  ]);
}, 60_000);

afterAll(async () => {
  await db?.drop();
});

describe("ISIN master loader", () => {
  it("an Admin can load the list, and one audit row records it", async () => {
    await db.as("authenticated", ids["Neha Joshi"], async (c) => {
      const { rows } = await c.query("select public.load_isin_master($1::jsonb) as r", [JSON.stringify(sample)]);
      expect(rows[0].r).toMatchObject({ received: 25, added: 25, total: 25 });
      const again = await c.query("select public.load_isin_master($1::jsonb) as r", [JSON.stringify(sample)]);
      expect(again.rows[0].r).toMatchObject({ added: 0, total: 25 });
      const audit = await c.query("select actor_id, action from public.audit_log where entity = 'isin_master'");
      expect(audit.rows).toEqual([
        { actor_id: ids["Neha Joshi"], action: "load" },
        { actor_id: ids["Neha Joshi"], action: "load" },
      ]);
    });
  });

  it.each(["Meera Kulkarni", "Aditya Sathe"])("%s (not an Admin) is refused", async (who) => {
    await expect(
      db.as("authenticated", ids[who], (c) => c.query("select public.load_isin_master($1::jsonb)", [JSON.stringify(sample)])),
    ).rejects.toThrow(/Only an Admin/);
  });

  it("signed-out visitors cannot call it", async () => {
    await expect(
      db.as("anon", null, (c) => c.query("select public.load_isin_master($1::jsonb)", [JSON.stringify(sample)])),
    ).rejects.toThrow(/permission denied/);
  });

  it("nobody can write isin_master directly", async () => {
    await expect(
      db.as("authenticated", ids["Neha Joshi"], (c) =>
        c.query("insert into public.isin_master (isin, company_name) values ('INE000A01011', 'X')")),
    ).rejects.toThrow();
  });
});
