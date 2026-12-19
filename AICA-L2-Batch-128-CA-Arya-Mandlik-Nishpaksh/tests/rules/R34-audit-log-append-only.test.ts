/**
 * R34 — audit_log rejects UPDATE and DELETE for every role (tested directly against the database).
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
    { name: "Aditya Sathe", firm_role: "staff" },
  ]);
  // Adding people above already wrote audit rows (profiles are audited).
}, 60_000);

afterAll(async () => {
  await db?.drop();
});

describe("R34 audit_log is append-only", () => {
  it("records a row automatically when an audited table changes", async () => {
    const { rows } = await db.owner.query(
      "select action, entity, entity_id from public.audit_log where entity = 'profiles' and entity_id = $1",
      [ids["Aditya Sathe"]],
    );
    expect(rows).toEqual([{ action: "insert", entity: "profiles", entity_id: ids["Aditya Sathe"] }]);
  });

  it("records who made a change (the signed-in user)", async () => {
    await db.owner.query(
      "insert into public.settings (key, value) values ('retention_years', '7'::jsonb)",
    );
    const actor = await db.as("authenticated", ids["Neha Joshi"], async (c) => {
      await c.query("update public.settings set value = '8'::jsonb where key = 'retention_years'");
      const { rows } = await c.query(
        "select actor_id from public.audit_log where entity = 'settings' and action = 'update'",
      );
      return rows[0]?.actor_id;
    });
    expect(actor).toBe(ids["Neha Joshi"]);
  });

  const roles = [
    { label: "Admin (signed in)", role: "authenticated" as const, who: "Neha Joshi" },
    { label: "Risk Partner (signed in)", role: "authenticated" as const, who: "Meera Kulkarni" },
    { label: "Staff (signed in)", role: "authenticated" as const, who: "Aditya Sathe" },
    { label: "signed-out visitor", role: "anon" as const, who: null },
    { label: "app server (service role)", role: "service_role" as const, who: null },
  ];

  for (const r of roles) {
    it(`refuses UPDATE by ${r.label}`, async () => {
      await expect(
        db.as(r.role, r.who ? ids[r.who] : null, (c) =>
          c.query("update public.audit_log set action = 'tampered'"),
        ),
      ).rejects.toThrow(/permission denied|append-only/);
    });

    it(`refuses DELETE by ${r.label}`, async () => {
      await expect(
        db.as(r.role, r.who ? ids[r.who] : null, (c) => c.query("delete from public.audit_log")),
      ).rejects.toThrow(/permission denied|append-only/);
    });

    it(`refuses a hand-written INSERT by ${r.label}`, async () => {
      await expect(
        db.as(r.role, r.who ? ids[r.who] : null, (c) =>
          c.query("insert into public.audit_log (action, entity) values ('fake', 'fake')"),
        ),
      ).rejects.toThrow(/permission denied/);
    });
  }

  it("refuses UPDATE, DELETE and TRUNCATE even by the database owner (superuser)", async () => {
    for (const sql of [
      "update public.audit_log set action = 'tampered'",
      "delete from public.audit_log",
      "truncate public.audit_log",
    ]) {
      await db.owner.query("begin");
      try {
        await expect(db.owner.query(sql)).rejects.toThrow(/append-only/);
      } finally {
        await db.owner.query("rollback");
      }
    }
  });

  it("still holds every row after all the attempts", async () => {
    const { rows } = await db.owner.query("select count(*)::int as n from public.audit_log where action = 'tampered'");
    expect(rows[0].n).toBe(0);
  });
});
