/**
 * R24 Creating a prospect sends a prospect declaration request to every active partner.
 * R25 Any partner conflict marks the prospect "Not cleared" and notifies the Risk Partner, who decides.
 * R26 Converting a prospect emails every active user (stubbed until Phase 4).
 */
import { afterAll, beforeAll, describe, expect, it } from "vitest";
import type { Client } from "pg";
import { switchTo } from "../db/helpers";
import { createFirm, FAMILY_CONFLICT, NO_CONFLICT, rpc, type Firm } from "../db/firm-fixture";

let f: Firm;
beforeAll(async () => { f = await createFirm(); }, 120_000);
afterAll(async () => { await f?.db.drop(); });

const PARTNERS = ["Vikram Deshpande", "Meera Kulkarni", "Rohit Bapat", "Anjali Gokhale", "Sunil Ketkar"];
const as = <T>(who: string, fn: (c: Client) => Promise<T>) => f.db.as("authenticated", f.ids[who], fn);

const newProspect = (c: Client) => rpc<string>(c, "save_client", JSON.stringify({
  kind: "prospect", name: "Mula Mutha Renewables Ltd", cin: "L40106MH2015PLC0XXXX7", pan: "AAFCM0000R",
  is_listed: true, is_pie: true, isins: [], proposed_services: ["Statutory Audit", "Limited Review"],
}));
const state = async (c: Client, id: string) => {
  await c.query("set local role postgres");
  const s = (await c.query("select private.prospect_state($1) as state", [id])).rows[0]?.state as string;
  await c.query("set local role authenticated");
  return s;
};
const declare = async (c: Client, who: string, id: string, answers: Record<string, unknown>) => {
  await switchTo(c, f.ids[who]);
  return rpc<{ has_conflict: boolean }>(c, "submit_prospect_declaration", id, JSON.stringify(answers));
};
const mails = async (c: Client, template: string) => {
  await c.query("set local role postgres");
  const { rows } = await c.query("select to_addresses from public.email_log where template = $1", [template]);
  await c.query("set local role authenticated");
  return rows.flatMap((r) => r.to_addresses as string[]).sort();
};

describe("R24 prospect requests", () => {
  it("every active partner gets a prospect declaration request and an email", async () => {
    const r = await as("Anjali Gokhale", async (c) => {
      const id = await newProspect(c);
      await c.query("set local role postgres");
      const reqs = (await c.query(`select p.full_name from public.declaration_requests r join public.profiles p on p.id = r.user_id
                                   where r.client_id = $1 and r.kind = 'prospect' and r.status = 'pending' order by 1`, [id])).rows;
      await c.query("set local role authenticated");
      return { reqs: reqs.map((x) => x.full_name), mail: await mails(c, "prospect_created"), state: await state(c, id) };
    });
    expect(r.reqs).toEqual([...PARTNERS].sort());
    expect(r.mail).toHaveLength(5);
    expect(r.state).toBe("pending");
  });

  it("an inactive partner is not asked", async () => {
    const n = await as("Anjali Gokhale", async (c) => {
      await c.query("set local role postgres");
      await c.query("update public.profiles set status = 'inactive' where id = $1", [f.ids["Sunil Ketkar"]]);
      await c.query("set local role authenticated");
      const id = await newProspect(c);
      await c.query("set local role postgres");
      return (await c.query("select count(*)::int n from public.declaration_requests where client_id = $1", [id])).rows[0].n;
    });
    expect(n).toBe(4);
  });
});

describe("R25 not cleared and the Risk Partner's decision", () => {
  it("a partner conflict makes the prospect Not cleared and tells the Risk Partner and the creator", async () => {
    const r = await as("Anjali Gokhale", async (c) => {
      const id = await newProspect(c);
      const res = await declare(c, "Rohit Bapat", id, FAMILY_CONFLICT);
      return { res, state: await state(c, id), mail: await mails(c, "prospect_not_cleared") };
    });
    expect(r.res.has_conflict).toBe(true);
    expect(r.state).toBe("not_cleared");
    expect(r.mail).toEqual(["anjali.gokhale@test.example", "meera.kulkarni@test.example"]);
  });

  it("details are required when answering Yes, and the undertaking must be ticked", async () => {
    await expect(as("Anjali Gokhale", async (c) => {
      const id = await newProspect(c);
      await declare(c, "Rohit Bapat", id, { ...FAMILY_CONFLICT, "1.2.a": " " });
    })).rejects.toThrow(/Give details for question 1.2.a/);
    await expect(as("Anjali Gokhale", async (c) => {
      const id = await newProspect(c);
      await declare(c, "Rohit Bapat", id, { ...NO_CONFLICT, "2.2": false });
    })).rejects.toThrow(/Tick the undertaking/);
  });

  it("only the Risk Partner can decide", async () => {
    await expect(as("Anjali Gokhale", async (c) => {
      const id = await newProspect(c);
      await declare(c, "Rohit Bapat", id, FAMILY_CONFLICT);
      await switchTo(c, f.ids["Anjali Gokhale"]);
      await rpc(c, "record_prospect_decision", id, "accept_with_safeguards", "Rohit stays off the team and EQCR role");
    })).rejects.toThrow(/Only the Risk Partner decides/);
  });

  it("if the Risk Partner is conflicted, the Managing Partner decides instead", async () => {
    const r = await as("Anjali Gokhale", async (c) => {
      const id = await newProspect(c);
      await declare(c, "Meera Kulkarni", id, FAMILY_CONFLICT);
      await c.query("savepoint s");
      const rp = await rpc(c, "record_prospect_decision", id, "accept_with_safeguards", "Meera excluded from this client entirely").catch((e: Error) => e.message);
      await c.query("rollback to savepoint s");
      await switchTo(c, f.ids["Vikram Deshpande"]);
      await rpc(c, "record_prospect_decision", id, "accept_with_safeguards", "Meera excluded from this client entirely");
      return { rp, state: await state(c, id) };
    });
    expect(r.rp).toMatch(/Only the Risk Partner decides/);
    expect(r.state).toBe("pending"); // conflict decided; other partners still to declare
  });

  it("accepting with safeguards clears the prospect once every partner has declared", async () => {
    const r = await as("Anjali Gokhale", async (c) => {
      const id = await newProspect(c);
      for (const p of PARTNERS) await declare(c, p, id, p === "Rohit Bapat" ? FAMILY_CONFLICT : NO_CONFLICT);
      const before = await state(c, id);
      await switchTo(c, f.ids["Meera Kulkarni"]);
      await c.query("savepoint s");
      const short = await rpc(c, "record_prospect_decision", id, "accept_with_safeguards", "ok").catch((e: Error) => e.message);
      await c.query("rollback to savepoint s");
      await rpc(c, "record_prospect_decision", id, "accept_with_safeguards", "Rohit Bapat is excluded from the team and from EQCR");
      const events = (await c.query(`select e.action from public.conflict_events e join public.conflicts k on k.id = e.conflict_id
                                     where k.client_id = $1 order by e.at`, [id])).rows.map((x) => x.action);
      return { before, short, after: await state(c, id), events };
    });
    expect(r.before).toBe("not_cleared");
    expect(r.short).toMatch(/at least 20 characters/);
    expect(r.after).toBe("cleared_with_safeguards");
    expect(r.events).toEqual(["opened", "safeguard_approved"]);
  });

  it("asking for clarification reopens the partner's declaration", async () => {
    const r = await as("Anjali Gokhale", async (c) => {
      const id = await newProspect(c);
      await declare(c, "Rohit Bapat", id, FAMILY_CONFLICT);
      await switchTo(c, f.ids["Meera Kulkarni"]);
      await rpc(c, "record_prospect_decision", id, "request_clarification", "Which role does the relative hold, since when?");
      const req = (await c.query(`select status from public.declaration_requests where client_id = $1 and user_id = $2`,
        [id, f.ids["Rohit Bapat"]])).rows[0].status;
      return { req, state: await state(c, id) };
    });
    expect(r).toEqual({ req: "pending", state: "not_cleared" });
  });
});

describe("R26 convert to client", () => {
  it("cannot convert while partners are pending or a conflict is open", async () => {
    await expect(as("Anjali Gokhale", async (c) => rpc(c, "convert_prospect", await newProspect(c))))
      .rejects.toThrow(/some partners have not declared/);
    await expect(as("Anjali Gokhale", async (c) => {
      const id = await newProspect(c);
      for (const p of PARTNERS) await declare(c, p, id, p === "Rohit Bapat" ? FAMILY_CONFLICT : NO_CONFLICT);
      await switchTo(c, f.ids["Anjali Gokhale"]);
      await rpc(c, "convert_prospect", id);
    })).rejects.toThrow(/waiting for the Risk Partner's decision/);
  });

  it("a declined prospect cannot be converted", async () => {
    await expect(as("Anjali Gokhale", async (c) => {
      const id = await newProspect(c);
      await declare(c, "Rohit Bapat", id, FAMILY_CONFLICT);
      await switchTo(c, f.ids["Meera Kulkarni"]);
      await rpc(c, "record_prospect_decision", id, "decline", "Independence threat too significant to safeguard");
      await switchTo(c, f.ids["Anjali Gokhale"]);
      await rpc(c, "convert_prospect", id);
    })).rejects.toThrow(/declined/);
  });

  it("a cleared prospect becomes an active client and every active user is emailed", async () => {
    const r = await as("Anjali Gokhale", async (c) => {
      const id = await newProspect(c);
      for (const p of PARTNERS) await declare(c, p, id, NO_CONFLICT);
      await switchTo(c, f.ids["Anjali Gokhale"]);
      const n = await rpc<number>(c, "convert_prospect", id);
      const client = (await c.query("select status, converted_on = current_date as today from public.clients where id = $1", [id])).rows[0];
      return { n, client, mail: await mails(c, "prospect_converted") };
    });
    expect(r.n).toBe(Object.keys(f.ids).length);
    expect(r.client).toEqual({ status: "active", today: true });
    expect(r.mail).toHaveLength(Object.keys(f.ids).length);
  });

  it("only the partners who brought the prospect can convert it", async () => {
    await expect(as("Anjali Gokhale", async (c) => {
      const id = await newProspect(c);
      await switchTo(c, f.ids["Sameer Patwardhan"]);
      await rpc(c, "convert_prospect", id);
    })).rejects.toThrow(/Only the partners who brought this prospect can convert/);
    await expect(as("Anjali Gokhale", async (c) => {
      const id = await newProspect(c);
      for (const p of PARTNERS) await declare(c, p, id, NO_CONFLICT);
      await switchTo(c, f.ids["Sunil Ketkar"]);
      await rpc(c, "convert_prospect", id);
    })).rejects.toThrow(/Only the partners who brought this prospect can convert/);
  });
});

describe("Prospect ownership: brought by, who sees the status, who edits", () => {
  const withCoPartner = (c: Client) => rpc<string>(c, "save_client", JSON.stringify({
    kind: "prospect", name: "Mula Mutha Renewables Ltd", cin: "L40106MH2015PLC0XXXX7", pan: "AAFCM0000R",
    is_listed: true, is_pie: true, isins: [], proposed_services: ["Statutory Audit"], prospect_partners: [f.ids["Rohit Bapat"]],
  }));
  const overview = async (c: Client, who: string, id: string) => {
    await switchTo(c, f.ids[who]);
    return (await c.query("select * from public.prospect_overview() where id = $1", [id])).rows[0];
  };

  it("the list shows who brought it to every partner, but details only to them and the Risk Partner", async () => {
    const r = await as("Anjali Gokhale", async (c) => {
      const id = await withCoPartner(c);
      return { owner: await overview(c, "Anjali Gokhale", id), co: await overview(c, "Rohit Bapat", id),
               rp: await overview(c, "Meera Kulkarni", id), other: await overview(c, "Sunil Ketkar", id) };
    });
    expect(r.owner.brought_by).toBe("Anjali Gokhale, Rohit Bapat");
    expect(r.other.brought_by).toBe("Anjali Gokhale, Rohit Bapat");
    expect(r.owner).toMatchObject({ can_see: true, is_owner: true, state: "pending", pending: 5 });
    expect(r.co).toMatchObject({ can_see: true, is_owner: true });
    expect(r.rp).toMatchObject({ can_see: true, is_owner: false });
    expect(r.other).toMatchObject({ can_see: false, is_owner: false, my_status: "pending", state: null, pending: null, proposed_services: null });
  });

  it("another partner cannot open the tracker or read the prospect's record", async () => {
    const r = await as("Anjali Gokhale", async (c) => {
      const id = await newProspect(c);
      await switchTo(c, f.ids["Sunil Ketkar"]);
      const rows = (await c.query("select id from public.clients where id = $1", [id])).rowCount;
      const tracker = await rpc(c, "prospect_tracker", id).catch((e: Error) => e.message);
      return { rows, tracker };
    });
    expect(r.rows).toBe(0);
    expect(r.tracker).toMatch(/Only the partners who brought this prospect/);
  });

  it("only the partners who brought it can edit it; a co-partner can", async () => {
    const edit = (id: string) => JSON.stringify({ id, name: "Mula Mutha Renewables Ltd", cin: "L40106MH2015PLC0XXXX7",
      pan: "AAFCM0000R", is_listed: true, is_pie: true, isins: [], proposed_services: ["Statutory Audit", "Tax Audit"],
      prospect_partners: [f.ids["Rohit Bapat"]] });
    await expect(as("Anjali Gokhale", async (c) => {
      const id = await withCoPartner(c);
      await switchTo(c, f.ids["Sunil Ketkar"]);
      await rpc(c, "save_client", edit(id));
    })).rejects.toThrow(/Only the partners who brought this prospect can edit it/);
    const owners = await as("Anjali Gokhale", async (c) => {
      const id = await withCoPartner(c);
      await switchTo(c, f.ids["Rohit Bapat"]);
      await rpc(c, "save_client", edit(id));
      return (await c.query("select proposed_services, cardinality(prospect_partners) n, created_by = $2 as kept from public.clients where id = $1",
        [id, f.ids["Anjali Gokhale"]])).rows[0];
    });
    expect(owners).toEqual({ proposed_services: ["Statutory Audit", "Tax Audit"], n: 2, kept: true });
  });

  it("a co-partner must be an active partner", async () => {
    await expect(as("Anjali Gokhale", async (c) => rpc(c, "save_client", JSON.stringify({
      kind: "prospect", name: "Mula Mutha Renewables Ltd", cin: "L40106MH2015PLC0XXXX7", pan: "AAFCM0000R",
      isins: [], proposed_services: ["Statutory Audit"], prospect_partners: [f.ids["Sameer Patwardhan"]],
    })))).rejects.toThrow(/only be brought by active partners/);
  });
});
