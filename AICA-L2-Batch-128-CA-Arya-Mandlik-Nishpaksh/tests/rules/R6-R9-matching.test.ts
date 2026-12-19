/**
 * R6 every holdings change and declaration is matched against client ISINs (whole group)
 * R7 an answer equal to the trigger answer opens a conflict
 * R8 changed holdings or annual answers → engagement clearances need a re-check; the EP is told
 * R9 conflict emails go to the person, the Engagement Partner, the Admin and the Risk Partner
 * R32 the undertaking and the unticked affirmation must be ticked; required answers present
 * R33 a SHA-256 of the declaration is stored, and the declaration cannot be changed afterwards
 */
import { afterAll, beforeAll, describe, expect, it } from "vitest";
import type { Client } from "pg";
import { rpc } from "../db/firm-fixture";
import { createPhase3Firm, ENGAGEMENT_NO, ANNUAL_NO, engagementRequest, issueEngagementRequest, submitAnnual, type Phase3Firm } from "../db/phase3-fixture";

let f: Phase3Firm;
beforeAll(async () => {
  f = await createPhase3Firm();
  for (const who of ["Omkar Dhole", "Kavya Iyer"]) await issueEngagementRequest(f, f.atherAudit, who);
}, 120_000);
afterAll(async () => { await f?.db.drop(); });

const as = <T>(who: string, fn: (c: Client) => Promise<T>) => f.db.as("authenticated", f.ids[who], fn);
const addHolding = (c: Client, isin: string, quantity = 10) =>
  rpc<{ id: string; matches: string[] }>(c, "save_holding", JSON.stringify({ holder: "self", isin, quantity, as_of: "2026-04-01" }));
const myConflicts = async (c: Client) =>
  (await c.query(`select k.source, k.isin, k.status, c.name as client, k.engagement_id, k.question_id is not null as has_q
                  from public.conflicts k join public.clients c on c.id = k.client_id where k.user_id = auth.uid() order by c.name`)).rows;

describe("R6 holdings matching", () => {
  it("a holding in an audit client opens a conflict on that client, once", async () => {
    const [res, rows] = await as("Omkar Dhole", async (c) => {
      const r = await addHolding(c, "INE0LEZ01016");
      await addHolding(c, "INE0LEZ01016", 5);
      return [r, await myConflicts(c)];
    });
    expect(res.matches).toEqual(["Ather Energy Ltd"]);
    expect(rows).toEqual([{ source: "holding", isin: "INE0LEZ01016", status: "pending_review", client: "Ather Energy Ltd", engagement_id: null, has_q: false }]);
  });

  it("a holding in a non-client company opens nothing", async () => {
    const rows = await as("Omkar Dhole", async (c) => { await addHolding(c, "INE0PV101018"); return myConflicts(c); });
    expect(rows).toEqual([]);
  });

  it("a holding in the parent company blocks the person for the subsidiary too", async () => {
    const rows = await as("Omkar Dhole", async (c) => {
      await addHolding(c, "INE0IM101013");
      await c.query("select set_config('request.jwt.claims', $1, true)", [JSON.stringify({ sub: f.ids["Anjali Gokhale"], role: "authenticated" })]);
      return (await c.query("select * from public.team_candidates($1)", [f.clients["Indrayani Components Pvt Ltd"]])).rows;
    });
    expect(rows.find((r) => r.full_name === "Omkar Dhole").block_reason).toBe("Open conflict on Indrayani Motors Ltd");
  });

  it("ISINs must come from the ISIN master", async () => {
    await expect(as("Omkar Dhole", (c) => addHolding(c, "INE0XY909090"))).rejects.toThrow(/Pick the company from the list/);
  });

  it("an engagement declaration with a matching holding is flagged and linked to the engagement", async () => {
    const [res, rows] = await as("Omkar Dhole", async (c) => {
      await submitAnnual(c);
      await c.query("set local role postgres");
      await c.query(`insert into public.holdings (user_id, holder, isin, company_name, quantity, as_of)
                     values ($1, 'spouse', 'INE0LEZ01016', 'Ather Energy Limited', 40, current_date)`, [f.ids["Omkar Dhole"]]);
      await c.query("set local role authenticated");
      const r = await rpc<{ has_conflict: boolean }>(c, "submit_declaration", await engagementRequest(c, f.atherAudit), JSON.stringify(ENGAGEMENT_NO), null, null);
      return [r, await myConflicts(c)];
    });
    expect(res.has_conflict).toBe(true);
    expect(rows.some((r) => r.client === "Ather Energy Ltd" && r.source === "holding")).toBe(true);
  });
});

describe("R7 trigger answers", () => {
  it("an engagement answer of Yes opens an answer conflict on that engagement", async () => {
    const rows = await as("Omkar Dhole", async (c) => {
      await submitAnnual(c);
      await rpc(c, "submit_declaration", await engagementRequest(c, f.atherAudit),
        JSON.stringify({ ...ENGAGEMENT_NO, "4.1": "yes", "4.1.a": "My brother supplies batteries to Ather Energy." }), null, null);
      return myConflicts(c);
    });
    expect(rows).toEqual([{ source: "answer", isin: null, status: "pending_review", client: "Ather Energy Ltd", engagement_id: f.atherAudit, has_q: true }]);
  });

  it("an annual answer of Yes needs the client concerned, and opens a conflict on it", async () => {
    await expect(as("Omkar Dhole", (c) => submitAnnual(c, { "7.1": "yes", "7.1.a": "Diwali hamper worth Rs 20,000." })))
      .rejects.toThrow(/Choose the client that question 7.1 concerns/);
    const rows = await as("Omkar Dhole", async (c) => {
      await submitAnnual(c, { "7.1": "yes", "7.1.a": "Diwali hamper worth Rs 20,000.", "7.1.client": f.clients["Kalyani Agro Foods Pvt Ltd"] });
      return myConflicts(c);
    });
    expect(rows).toEqual([{ source: "answer", isin: null, status: "pending_review", client: "Kalyani Agro Foods Pvt Ltd", engagement_id: null, has_q: true }]);
  });
});

describe("R32 required answers, undertaking and affirmation", () => {
  it("the affirmation must be ticked", async () => {
    await expect(as("Kavya Iyer", (c) => submitAnnual(c, { "10.2": false }))).rejects.toThrow(/Tick the undertaking and the affirmation/);
  });
  it("the undertaking must be ticked", async () => {
    await expect(as("Kavya Iyer", (c) => submitAnnual(c, { "10.1": null }))).rejects.toThrow(/Tick the undertaking and the affirmation/);
  });
  it("every question must be answered", async () => {
    await expect(as("Kavya Iyer", (c) => submitAnnual(c, { "4.2": null }))).rejects.toThrow(/Answer question 4.2/);
  });
  it("a Yes needs details", async () => {
    await expect(as("Kavya Iyer", (c) => submitAnnual(c, { "6.1": "yes", "6.1.client": f.clients["Pavana Textiles Ltd"] })))
      .rejects.toThrow(/Give details for question 6.1/);
  });
});

describe("R33 evidence", () => {
  it("stores a SHA-256, the IP address and the questionnaire version; the declaration is then immutable", async () => {
    const row = await as("Kavya Iyer", async (c) => {
      const r = await submitAnnual(c);
      return (await c.query("select sha256, host(ip_address) as ip, version_id is not null as v from public.declarations where id = $1", [r.declaration_id])).rows[0];
    });
    expect(row.sha256).toMatch(/^[0-9a-f]{64}$/);
    expect(row).toMatchObject({ ip: "10.1.2.3", v: true });
    await expect(as("Kavya Iyer", async (c) => {
      const r = await submitAnnual(c);
      await c.query("set local role postgres");
      await c.query("update public.declarations set has_conflict = true where id = $1", [r.declaration_id]);
    })).rejects.toThrow(/cannot be changed/);
  });

  it("a submitted annual declaration cannot simply be submitted again", async () => {
    await expect(as("Kavya Iyer", async (c) => {
      await submitAnnual(c);
      await submitAnnual(c);
    })).rejects.toThrow(/already submitted/);
  });
});

describe("R8 re-check after changes", () => {
  it("a new holding after clearance flags the engagement for re-check and tells the Engagement Partner", async () => {
    const [before, after, mails] = await as("Kavya Iyer", async (c) => {
      await submitAnnual(c);
      await rpc(c, "submit_declaration", await engagementRequest(c, f.atherAudit), JSON.stringify(ENGAGEMENT_NO), null, null);
      const st = async () => (await c.query("select private.member_status($1, $2) as s", [f.ids["Kavya Iyer"], f.atherAudit])).rows[0].s;
      const b = await st();
      await addHolding(c, "INE0PV101018");
      const a = await st();
      await c.query("set local role postgres");
      const m = (await c.query("select to_addresses from public.email_log where template = 'recheck_required'")).rows;
      return [b, a, m];
    });
    expect(before).toBe("cleared");
    expect(after).toBe("recheck");
    expect(mails).toEqual([{ to_addresses: ["anjali.gokhale@test.example"] }]);
  });

  it("the engagement list counts the re-check apart from conflicts, and the declaration shows it as its status now", async () => {
    const [row, now] = await as("Kavya Iyer", async (c) => {
      await submitAnnual(c);
      const d = await rpc<{ declaration_id: string }>(c, "submit_declaration", await engagementRequest(c, f.atherAudit), JSON.stringify(ENGAGEMENT_NO), null, null);
      await addHolding(c, "INE0PV101018");
      const o = (await c.query("select conflicts, rechecks from public.engagement_overview() where id = $1", [f.atherAudit])).rows[0];
      const v = (await c.query("select public.certificate_view($1) as v", [d.declaration_id])).rows[0].v;
      return [o, { then: v.status_then, now: v.status_now }];
    });
    expect(row.rechecks).toBe(1);
    expect(row.conflicts).toBeGreaterThanOrEqual(row.rechecks);
    expect(now).toEqual({ then: "cleared", now: "recheck" });
  });

  it("re-submitting the engagement declaration clears the re-check", async () => {
    const st = await as("Kavya Iyer", async (c) => {
      await submitAnnual(c);
      const req = await engagementRequest(c, f.atherAudit);
      await rpc(c, "submit_declaration", req, JSON.stringify(ENGAGEMENT_NO), null, null);
      await addHolding(c, "INE0PV101018");
      await rpc(c, "submit_declaration", req, JSON.stringify(ENGAGEMENT_NO), null, null);
      return (await c.query("select private.member_status($1, $2) as s", [f.ids["Kavya Iyer"], f.atherAudit])).rows[0].s;
    });
    expect(st).toBe("cleared");
  });

  it("updating the annual declaration (a change declaration) also flags a re-check", async () => {
    const st = await as("Kavya Iyer", async (c) => {
      await submitAnnual(c);
      await rpc(c, "submit_declaration", await engagementRequest(c, f.atherAudit), JSON.stringify(ENGAGEMENT_NO), null, null);
      const change = await rpc<string>(c, "start_change_declaration");
      await rpc(c, "submit_declaration", change, JSON.stringify(ANNUAL_NO), null, null);
      return (await c.query("select private.member_status($1, $2) as s", [f.ids["Kavya Iyer"], f.atherAudit])).rows[0].s;
    });
    expect(st).toBe("recheck");
  });
});

describe("R9 conflict notifications", () => {
  it("emails the person, the Engagement Partner, the Admin and the Risk Partner", async () => {
    const to = await as("Kavya Iyer", async (c) => {
      await submitAnnual(c);
      await rpc(c, "submit_declaration", await engagementRequest(c, f.atherAudit),
        JSON.stringify({ ...ENGAGEMENT_NO, "3.3": "yes", "3.3.a": "Interview with Ather's finance team next week." }), null, null);
      await c.query("set local role postgres");
      return (await c.query("select to_addresses from public.email_log where template = 'conflict_detected'")).rows[0].to_addresses as string[];
    });
    expect(new Set(to)).toEqual(new Set(["kavya.iyer@test.example", "anjali.gokhale@test.example", "neha.joshi@test.example", "meera.kulkarni@test.example"]));
  });
});
