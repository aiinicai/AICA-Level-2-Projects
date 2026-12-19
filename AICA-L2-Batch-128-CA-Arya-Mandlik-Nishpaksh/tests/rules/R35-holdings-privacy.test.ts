/**
 * R35 — Holdings are readable only by their owner, the Admin and the Risk Partner (tested via RLS).
 */
import { afterAll, beforeAll, describe, expect, it } from "vitest";
import { addPeople, createTestDb, type TestDb } from "../db/helpers";

let db: TestDb;
let ids: Record<string, string>;

beforeAll(async () => {
  db = await createTestDb();
  ids = await addPeople(db, [
    { name: "Neha Joshi", firm_role: "admin" },
    { name: "Meera Kulkarni", firm_role: "partner", is_risk_partner: true },
    { name: "Anjali Gokhale", firm_role: "partner" },
    { name: "Sameer Patwardhan", firm_role: "manager" },
    { name: "Aditya Sathe", firm_role: "staff" },
    { name: "Kavya Iyer", firm_role: "staff" },
  ]);
  await db.owner.query(
    `insert into public.isin_master (isin, company_name, symbol) values
       ('INE0LEZ01016', 'Ather Energy Limited', 'ATHERENERG'),
       ('INE009A01021', 'Infosys Limited', 'INFY')`,
  );
  await db.owner.query(
    `insert into public.holdings (user_id, holder, isin, company_name, quantity, as_of) values
       ($1, 'self',   'INE0LEZ01016', 'Ather Energy Limited', 40, current_date),
       ($1, 'spouse', 'INE009A01021', 'Infosys Limited',      25, current_date),
       ($2, 'self',   'INE009A01021', 'Infosys Limited',      10, current_date)`,
    [ids["Aditya Sathe"], ids["Kavya Iyer"]],
  );
}, 60_000);

afterAll(async () => {
  await db?.drop();
});

async function visibleHoldingOwners(who: string | null): Promise<string[]> {
  return db.as(who ? "authenticated" : "anon", who ? ids[who] : null, async (c) => {
    const { rows } = await c.query("select user_id from public.holdings order by user_id");
    return rows.map((r) => r.user_id as string);
  });
}

describe("R35 holdings privacy", () => {
  it("the owner sees only their own holdings", async () => {
    const owners = await visibleHoldingOwners("Aditya Sathe");
    expect(owners).toHaveLength(2);
    expect(new Set(owners)).toEqual(new Set([ids["Aditya Sathe"]]));
  });

  it("the Admin sees everyone's holdings", async () => {
    expect(await visibleHoldingOwners("Neha Joshi")).toHaveLength(3);
  });

  it("the Risk Partner sees everyone's holdings", async () => {
    expect(await visibleHoldingOwners("Meera Kulkarni")).toHaveLength(3);
  });

  it("another staff member sees none of Aditya's holdings", async () => {
    const owners = await visibleHoldingOwners("Kavya Iyer");
    expect(owners).not.toContain(ids["Aditya Sathe"]);
    expect(owners).toHaveLength(1);
  });

  it("a Partner (not Risk Partner) sees no holdings", async () => {
    expect(await visibleHoldingOwners("Anjali Gokhale")).toHaveLength(0);
  });

  it("a Manager sees no holdings", async () => {
    expect(await visibleHoldingOwners("Sameer Patwardhan")).toHaveLength(0);
  });

  it("a signed-out visitor is refused outright", async () => {
    await expect(visibleHoldingOwners(null)).rejects.toThrow(/permission denied/);
  });

  it("a person cannot add a holding in someone else's name", async () => {
    await expect(
      db.as("authenticated", ids["Kavya Iyer"], (c) =>
        c.query(
          `insert into public.holdings (user_id, holder, isin, company_name, quantity, as_of)
           values ($1, 'self', 'INE009A01021', 'Infosys Limited', 1, current_date)`,
          [ids["Aditya Sathe"]],
        ),
      ),
    ).rejects.toThrow(/row-level security/);
  });

  it("a person cannot change someone else's holding", async () => {
    const changed = await db.as("authenticated", ids["Kavya Iyer"], async (c) => {
      const r = await c.query("update public.holdings set quantity = 999 where user_id = $1", [ids["Aditya Sathe"]]);
      return r.rowCount;
    });
    expect(changed).toBe(0);
  });

  it("an inactive (left) Admin loses access", async () => {
    await db.owner.query("update public.profiles set status = 'inactive' where id = $1", [ids["Neha Joshi"]]);
    try {
      expect(await visibleHoldingOwners("Neha Joshi")).toHaveLength(0);
    } finally {
      await db.owner.query("update public.profiles set status = 'active' where id = $1", [ids["Neha Joshi"]]);
    }
  });
});
