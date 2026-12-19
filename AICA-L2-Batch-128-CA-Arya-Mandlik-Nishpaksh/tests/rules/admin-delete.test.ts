/**
 * Admin delete (migration 14, Arya's request 18 Dec 2026):
 * - only the Admin deletes a person or an engagement;
 * - a person who leads something or whose decisions are evidence on others' records is refused;
 * - a delete removes everything that belongs only to that person / engagement, leaves everyone
 *   else's records, writes every deleted row to the audit log, and switches the append-only
 *   guards back on afterwards;
 * - an engagement delete needs its code typed.
 */
import { afterAll, beforeAll, describe, expect, it } from "vitest";
import type { Client } from "pg";
import { rpc } from "../db/firm-fixture";
import { createPhase3Firm, ENGAGEMENT_NO, engagementRequest, issueEngagementRequest, submitAnnual, type Phase3Firm } from "../db/phase3-fixture";

let f: Phase3Firm;
let ATHER = "";
beforeAll(async () => {
  f = await createPhase3Firm();
  for (const who of ["Omkar Dhole", "Kavya Iyer", "Anjali Gokhale", "Sameer Patwardhan"]) {
    await issueEngagementRequest(f, f.atherAudit, who);
  }
  ATHER = (await f.db.owner.query("select code from public.engagements where id = $1", [f.atherAudit])).rows[0].code;
}, 120_000);
afterAll(async () => { await f?.db.drop(); });

const as = <T>(who: string, fn: (c: Client) => Promise<T>) => f.db.as("authenticated", f.ids[who], fn);
const count = async (c: Client, sql: string, ...args: unknown[]) => (await c.query(`select count(*)::int as n from ${sql}`, args)).rows[0].n as number;
const asOwner = async <T>(c: Client, fn: () => Promise<T>) => {
  await c.query("set local role postgres");
  const r = await fn();
  await c.query("set local role authenticated");
  return r;
};

/** As `who`: submit the annual declaration and the Ather engagement declaration. */
async function declareBoth(c: Client) {
  await submitAnnual(c);
  await rpc(c, "submit_declaration", await engagementRequest(c, f.atherAudit), JSON.stringify(ENGAGEMENT_NO), null, null);
}

describe("who can delete", () => {
  it("only the Admin can check or delete a person or an engagement", async () => {
    for (const [fn, args] of [
      ["person_delete_check", [f.ids["Omkar Dhole"]]], ["delete_person", [f.ids["Omkar Dhole"]]],
      ["engagement_delete_check", [f.atherAudit]], ["delete_engagement", [f.atherAudit, "x"]],
    ] as const) {
      await expect(as("Meera Kulkarni", (c) => rpc(c, fn, ...args))).rejects.toThrow(/Only the Admin/);
    }
  });
});

describe("deleting a person", () => {
  it("refuses the Admin's own account and the last Admin", async () => {
    const r = await as("Neha Joshi", (c) => rpc<{ blockers: string[] }>(c, "person_delete_check", f.ids["Neha Joshi"]));
    expect(r.blockers).toEqual(expect.arrayContaining(["You cannot delete your own account.", "The firm needs at least one active Admin."]));
    await expect(as("Neha Joshi", (c) => rpc(c, "delete_person", f.ids["Neha Joshi"]))).rejects.toThrow(/your own account/);
  });

  it("refuses an Engagement Partner, the Risk Partner and the Managing Partner", async () => {
    await expect(as("Neha Joshi", (c) => rpc(c, "delete_person", f.ids["Anjali Gokhale"]))).rejects.toThrow(/Engagement Partner on ENG-/);
    await expect(as("Neha Joshi", (c) => rpc(c, "delete_person", f.ids["Meera Kulkarni"]))).rejects.toThrow(/Risk Partner/);
    await expect(as("Neha Joshi", (c) => rpc(c, "delete_person", f.ids["Vikram Deshpande"]))).rejects.toThrow(/Managing Partner/);
  });

  it("refuses someone whose decisions are on another person's conflict", async () => {
    await expect(as("Neha Joshi", async (c) => {
      await asOwner(c, () => c.query(
        `insert into public.conflict_events (conflict_id, action, by_user, notes)
         select id, 'recommendation', $1, 'Recommend divestment' from public.conflicts where user_id = $2`,
        [f.ids["Sameer Patwardhan"], f.ids["Aditya Sathe"]]));
      return rpc(c, "delete_person", f.ids["Sameer Patwardhan"]);
    })).rejects.toThrow(/independence evidence and must stay/);
  });

  it("deletes a person with all their own records, and nobody else's", async () => {
    const r = await as("Neha Joshi", async (c) => {
      const kavya = f.ids["Kavya Iyer"];
      await c.query("select set_config('request.jwt.claims', $1, true)", [JSON.stringify({ sub: kavya, role: "authenticated" })]);
      await declareBoth(c);
      await c.query(`insert into public.holdings (user_id, holder, isin, company_name, quantity, as_of)
                     values ($1, 'self', 'INE0LEZ01016', 'Ather Energy Limited', 10, current_date)`, [kavya]);
      // Omkar declares too: his records must survive Kavya's delete.
      await c.query("select set_config('request.jwt.claims', $1, true)", [JSON.stringify({ sub: f.ids["Omkar Dhole"], role: "authenticated" })]);
      await declareBoth(c);
      await c.query("select set_config('request.jwt.claims', $1, true)", [JSON.stringify({ sub: f.ids["Neha Joshi"], role: "authenticated" })]);

      const check = await rpc<{ blockers: string[]; declarations: number; holdings: number; conflicts: number; engagements: number }>(
        c, "person_delete_check", kavya);
      const name = await rpc<string>(c, "delete_person", kavya);
      return asOwner(c, async () => ({
        check, name,
        left: {
          profile: await count(c, "public.profiles where id = $1", kavya),
          auth: await count(c, "auth.users where id = $1", kavya),
          decls: await count(c, "public.declarations where user_id = $1", kavya),
          reqs: await count(c, "public.declaration_requests where user_id = $1", kavya),
          holdings: await count(c, "public.holdings where user_id = $1", kavya),
          conflicts: await count(c, "public.conflicts where user_id = $1", kavya),
          team: await count(c, "public.engagement_members where user_id = $1", kavya),
        },
        omkarDecls: await count(c, "public.declarations where user_id = $1", f.ids["Omkar Dhole"]),
        audited: await count(c, "public.audit_log where action = 'delete' and entity = 'profiles' and entity_id = $1", kavya),
        guardsOn: (await c.query(
          `select bool_and(tgenabled <> 'D') as on from pg_trigger
           where tgname in ('conflict_events_append_only', 'declaration_answers_append_only', 'holdings_snapshots_append_only',
                            'declarations_immutable', 'overrides_append_only')`)).rows[0].on,
      }));
    });
    expect(r.check.blockers).toEqual([]);
    expect(r.check.declarations).toBe(2);
    expect(r.check.holdings).toBe(1);
    expect(r.check.conflicts).toBeGreaterThanOrEqual(1);
    expect(r.check.engagements).toBe(1);
    expect(r.name).toBe("Kavya Iyer");
    expect(r.left).toEqual({ profile: 0, auth: 0, decls: 0, reqs: 0, holdings: 0, conflicts: 0, team: 0 });
    expect(r.omkarDecls).toBe(2);
    expect(r.audited).toBe(1);
    expect(r.guardsOn).toBe(true);
  });
});

describe("deleting an engagement", () => {
  it("needs the engagement code typed", async () => {
    await expect(as("Neha Joshi", (c) => rpc(c, "delete_engagement", f.atherAudit, "ENG-9999"))).rejects.toThrow(/Type ENG-\d+ to confirm/);
  });

  it("deletes the engagement, its team, requests, declarations and conflicts; annual declarations stay", async () => {
    const r = await as("Neha Joshi", async (c) => {
      const omkar = f.ids["Omkar Dhole"];
      await c.query("select set_config('request.jwt.claims', $1, true)", [JSON.stringify({ sub: omkar, role: "authenticated" })]);
      await declareBoth(c);
      await c.query("select set_config('request.jwt.claims', $1, true)", [JSON.stringify({ sub: f.ids["Neha Joshi"], role: "authenticated" })]);
      // A later year rolled forward from it, and an engagement-raised conflict.
      const next = await asOwner(c, async () => {
        const decl = (await c.query(
          `select d.id from public.declarations d join public.declaration_requests r on r.id = d.request_id
           where r.engagement_id = $1 and d.user_id = $2`, [f.atherAudit, omkar])).rows[0].id;
        await c.query(`insert into public.conflicts (user_id, client_id, engagement_id, declaration_id, source, isin, status)
                       values ($1, $2, $3, $4, 'holding', 'INE0LEZ01016', 'pending_review')`, [omkar, f.clients["Ather Energy Ltd"], f.atherAudit, decl]);
        return (await c.query(
          `insert into public.engagements (client_id, type_id, period, title, engagement_partner_id, status, rolled_forward_from)
           select client_id, type_id, 'FY 2099-00', title, engagement_partner_id, 'draft', id from public.engagements where id = $1 returning id`,
          [f.atherAudit])).rows[0].id as string;
      });
      const check = await rpc<{ code: string; members: number; declarations: number; conflicts: number; rolled_into: string | null }>(
        c, "engagement_delete_check", f.atherAudit);
      const code = await rpc<string>(c, "delete_engagement", f.atherAudit, ` ${ATHER.toLowerCase()} `);
      return asOwner(c, async () => ({
        check, code,
        left: {
          eng: await count(c, "public.engagements where id = $1", f.atherAudit),
          team: await count(c, "public.engagement_members where engagement_id = $1", f.atherAudit),
          reqs: await count(c, "public.declaration_requests where engagement_id = $1", f.atherAudit),
          conflicts: await count(c, "public.conflicts where engagement_id = $1", f.atherAudit),
        },
        omkarAnnual: await count(c, "public.declarations d join public.declaration_requests r on r.id = d.request_id where d.user_id = $1 and r.kind = 'annual'", omkar),
        nextLink: (await c.query("select rolled_forward_from from public.engagements where id = $1", [next])).rows[0]?.rolled_forward_from,
        audited: await count(c, "public.audit_log where action = 'delete' and entity = 'engagements' and entity_id = $1", f.atherAudit),
      }));
    });
    expect(r.check.code).toBe(ATHER);
    expect(r.check.members).toBe(4);
    expect(r.check.declarations).toBe(1);
    expect(r.check.conflicts).toBe(1);
    expect(r.check.rolled_into).toMatch(/^ENG-/);
    expect(r.code).toBe(ATHER);
    expect(r.left).toEqual({ eng: 0, team: 0, reqs: 0, conflicts: 0 });
    expect(r.omkarAnnual).toBe(1);
    expect(r.nextLink).toBeNull();
    expect(r.audited).toBe(1);
  });
});

describe("deleting a client", () => {
  it("only the Admin, and the client's name must be typed", async () => {
    await expect(as("Meera Kulkarni", (c) => rpc(c, "delete_client", f.clients["Kalyani Agro Foods Pvt Ltd"], "Kalyani Agro Foods Pvt Ltd")))
      .rejects.toThrow(/Only the Admin/);
    await expect(as("Neha Joshi", (c) => rpc(c, "delete_client", f.clients["Kalyani Agro Foods Pvt Ltd"], "Kalyani")))
      .rejects.toThrow(/Type the client's name \(Kalyani Agro Foods Pvt Ltd\)/);
  });

  it("deletes the client with its engagements, declarations made for them and conflicts; people and annual declarations stay", async () => {
    const ather = f.clients["Ather Energy Ltd"];
    const r = await as("Neha Joshi", async (c) => {
      const omkar = f.ids["Omkar Dhole"];
      await c.query("select set_config('request.jwt.claims', $1, true)", [JSON.stringify({ sub: omkar, role: "authenticated" })]);
      await declareBoth(c);
      await c.query("select set_config('request.jwt.claims', $1, true)", [JSON.stringify({ sub: f.ids["Neha Joshi"], role: "authenticated" })]);
      const check = await rpc<{ name: string; engagement_count: number; declarations: number; conflicts: number }>(c, "client_delete_check", ather);
      const name = await rpc<string>(c, "delete_client", ather, "  ather energy   ltd ");
      return asOwner(c, async () => ({
        check, name,
        left: {
          client: await count(c, "public.clients where id = $1", ather),
          isins: await count(c, "public.client_isins where client_id = $1", ather),
          engs: await count(c, "public.engagements where client_id = $1", ather),
          conflicts: await count(c, "public.conflicts where client_id = $1", ather),
          reqs: await count(c, "public.declaration_requests where client_id = $1", ather),
        },
        people: await count(c, "public.profiles"),
        omkarAnnual: await count(c, "public.declarations d join public.declaration_requests r on r.id = d.request_id where d.user_id = $1 and r.kind = 'annual'", omkar),
        motors: await count(c, "public.engagements where id = $1", f.motorsAudit),
        audited: await count(c, "public.audit_log where action = 'delete' and entity = 'clients' and entity_id = $1", ather),
        guardsOn: (await c.query(`select bool_and(tgenabled <> 'D') as on from pg_trigger where tgname like '%append_only' or tgname = 'declarations_immutable'`)).rows[0].on,
      }));
    });
    expect(r.check.name).toBe("Ather Energy Ltd");
    expect(r.check.engagement_count).toBe(1);
    expect(r.check.declarations).toBe(1);
    expect(r.check.conflicts).toBeGreaterThanOrEqual(1); // Aditya's holding conflict on Ather
    expect(r.name).toBe("Ather Energy Ltd");
    expect(r.left).toEqual({ client: 0, isins: 0, engs: 0, conflicts: 0, reqs: 0 });
    expect(r.people).toBe(Object.keys(f.ids).length);
    expect(r.omkarAnnual).toBe(1);
    expect(r.motors).toBe(1);
    expect(r.audited).toBe(1);
    expect(r.guardsOn).toBe(true);
  });

  it("keeps the group while another client is in it", async () => {
    const r = await as("Neha Joshi", async (c) => {
      const g = (await asOwner(c, () => c.query("select group_id from public.clients where id = $1", [f.clients["Indrayani Components Pvt Ltd"]]))).rows[0].group_id;
      await rpc(c, "delete_client", f.clients["Indrayani Components Pvt Ltd"], "Indrayani Components Pvt Ltd");
      return asOwner(c, () => count(c, "public.client_groups where id = $1", g));
    });
    expect(r).toBe(1);
  });
});
