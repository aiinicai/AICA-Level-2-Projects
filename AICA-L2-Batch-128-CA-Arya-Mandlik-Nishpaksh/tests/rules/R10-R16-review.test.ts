/**
 * R10 nobody reviews their own conflict
 * R11 partner conflicts go to the Risk Partner; the Risk Partner's own go to the Managing Partner
 * R12 managers can ask for clarification and recommend, but not approve or disqualify
 * R13 approve with safeguards needs at least one safeguard and a justification
 * R14 clarification reopens the declaration with answers; resubmitting returns it to the reviewer
 * R15 divestment proof → verification → holding divested, conflict Resolved – divested
 * R16 every disposition is appended to the history, which can never be edited
 */
import { afterAll, beforeAll, describe, expect, it } from "vitest";
import type { Client } from "pg";
import { rpc } from "../db/firm-fixture";
import { switchTo } from "../db/helpers";
import { createPhase3Firm, ENGAGEMENT_NO, engagementRequest, issueEngagementRequest, submitAnnual, type Phase3Firm } from "../db/phase3-fixture";

let f: Phase3Firm;
beforeAll(async () => {
  f = await createPhase3Firm();
  for (const who of ["Omkar Dhole", "Kavya Iyer", "Sameer Patwardhan"]) await issueEngagementRequest(f, f.atherAudit, who);
}, 120_000);
afterAll(async () => { await f?.db.drop(); });

const as = <T>(who: string, fn: (c: Client) => Promise<T>) => f.db.as("authenticated", f.ids[who], fn);
const SAFEGUARDS = JSON.stringify(["Recusal from specific audit area: Revenue and receivables", "Divestment within 30 days"]);
const WHY = "Holding is small; recused from revenue and must sell within 30 days.";

/** Omkar answers Yes on the Ather engagement declaration; returns the conflict id. Then continues as `next`. */
async function omkarConflict(c: Client, next: string): Promise<string> {
  await submitAnnual(c);
  await rpc(c, "submit_declaration", await engagementRequest(c, f.atherAudit),
    JSON.stringify({ ...ENGAGEMENT_NO, "3.1": "yes", "3.1.a": "My cousin works in the accounts team of Ather Energy." }), null, null);
  const id = (await c.query("select id from public.conflicts where user_id = auth.uid()")).rows[0].id;
  await switchTo(c, f.ids[next]);
  return id;
}
const status = async (c: Client, id: string) => {
  await c.query("set local role postgres");
  const s = (await c.query("select status from public.conflicts where id = $1", [id])).rows[0].status;
  await c.query("set local role authenticated");
  return s;
};

describe("R10 / R11 who decides", () => {
  it("the Engagement Partner can approve a staff conflict with safeguards (R13)", async () => {
    const s = await as("Omkar Dhole", async (c) => {
      const id = await omkarConflict(c, "Anjali Gokhale");
      await rpc(c, "conflict_approve", id, SAFEGUARDS, WHY);
      return status(c, id);
    });
    expect(s).toBe("approved_with_safeguards");
  });

  it("a partner with no link to the engagement cannot decide it", async () => {
    await expect(as("Omkar Dhole", async (c) => {
      const id = await omkarConflict(c, "Rohit Bapat");
      await rpc(c, "conflict_approve", id, SAFEGUARDS, WHY);
    })).rejects.toThrow(/Only the Engagement Partner or the Risk Partner/);
  });

  it("nobody can review their own conflict (R10)", async () => {
    await expect(as("Anjali Gokhale", async (c) => {
      await submitAnnual(c);
      await issueEngagementRequestInTx(c, "Anjali Gokhale");
      await rpc(c, "submit_declaration", await engagementRequest(c, f.atherAudit),
        JSON.stringify({ ...ENGAGEMENT_NO, "2.1": "yes", "2.1.a": "Car loan from Ather's finance arm." }), null, null);
      const id = (await c.query("select id from public.conflicts where user_id = auth.uid()")).rows[0].id;
      await rpc(c, "conflict_approve", id, SAFEGUARDS, WHY);
    })).rejects.toThrow(/cannot review your own conflict/);
  });

  it("a partner's conflict goes to the Risk Partner, not the Engagement Partner (R11)", async () => {
    const [byEp, byRp] = await as("Anjali Gokhale", async (c) => {
      await submitAnnual(c);
      await issueEngagementRequestInTx(c, "Anjali Gokhale");
      await rpc(c, "submit_declaration", await engagementRequest(c, f.atherAudit),
        JSON.stringify({ ...ENGAGEMENT_NO, "2.1": "yes", "2.1.a": "Car loan from Ather's finance arm." }), null, null);
      const id = (await c.query("select id from public.conflicts where user_id = auth.uid()")).rows[0].id;
      await switchTo(c, f.ids["Vikram Deshpande"]);
      const ep = (await c.query("select private.can_decide_conflict($1) as d", [id])).rows[0].d;
      await switchTo(c, f.ids["Meera Kulkarni"]);
      const rp = (await c.query("select private.can_decide_conflict($1) as d", [id])).rows[0].d;
      return [ep, rp];
    });
    expect(byEp).toBe(false);
    expect(byRp).toBe(true);
  });

  it("the Risk Partner's own conflict goes to the Managing Partner (R11)", async () => {
    const [rp, mp] = await as("Meera Kulkarni", async (c) => {
      await c.query("set local role postgres");
      const { rows } = await c.query(`insert into public.conflicts (user_id, client_id, source, isin, status)
        values ($1, $2, 'holding', 'INE0IM101013', 'pending_review') returning id`, [f.ids["Meera Kulkarni"], f.clients["Indrayani Motors Ltd"]]);
      await c.query("set local role authenticated");
      const a = (await c.query("select private.can_decide_conflict($1) as d", [rows[0].id])).rows[0].d;
      await switchTo(c, f.ids["Vikram Deshpande"]);
      const b = (await c.query("select private.can_decide_conflict($1) as d", [rows[0].id])).rows[0].d;
      return [a, b];
    });
    expect(rp).toBe(false);
    expect(mp).toBe(true);
  });
});

/** Inside a transaction: add the person to the Ather team with a request (as the owner). */
async function issueEngagementRequestInTx(c: Client, who: string) {
  await c.query("set local role postgres");
  await c.query(`insert into public.declaration_requests (kind, user_id, engagement_id, client_id, fy, due_on)
    select 'engagement', $2, g.id, g.client_id, g.period, current_date + 3 from public.engagements g where g.id = $1`, [f.atherAudit, f.ids[who]]);
  await c.query("set local role authenticated");
}

describe("R12 managers", () => {
  it("a manager on the engagement can recommend and request clarification", async () => {
    const [s, actions] = await as("Omkar Dhole", async (c) => {
      const id = await omkarConflict(c, "Sameer Patwardhan");
      await rpc(c, "conflict_recommend", id, "Recommend recusal from revenue testing.");
      await rpc(c, "conflict_request_clarification", id, "Which team does your cousin work in?");
      const a = (await c.query("select action from public.conflict_events where conflict_id = $1 order by at, id", [id])).rows.map((r) => r.action);
      return [await status(c, id), a];
    });
    expect(s).toBe("clarification_requested");
    expect(actions).toEqual(["opened", "notified", "recommendation", "clarification_requested"]);
  });

  it("but cannot approve or disqualify", async () => {
    await expect(as("Omkar Dhole", async (c) => {
      const id = await omkarConflict(c, "Sameer Patwardhan");
      await rpc(c, "conflict_approve", id, SAFEGUARDS, WHY);
    })).rejects.toThrow(/Managers can request clarification and add a recommendation, but cannot decide/);
    await expect(as("Omkar Dhole", async (c) => {
      const id = await omkarConflict(c, "Sameer Patwardhan");
      await rpc(c, "conflict_disqualify", id, "Relationship is too close for a PIE audit.");
    })).rejects.toThrow(/cannot decide/);
  });
});

describe("R13 safeguards", () => {
  it("needs at least one safeguard", async () => {
    await expect(as("Omkar Dhole", async (c) => {
      const id = await omkarConflict(c, "Anjali Gokhale");
      await rpc(c, "conflict_approve", id, "[]", WHY);
    })).rejects.toThrow(/at least one safeguard/);
  });
  it("needs a written justification", async () => {
    await expect(as("Omkar Dhole", async (c) => {
      const id = await omkarConflict(c, "Anjali Gokhale");
      await rpc(c, "conflict_approve", id, SAFEGUARDS, "ok");
    })).rejects.toThrow(/justification/);
  });
  it("approval clears the person for the engagement (R3)", async () => {
    const st = await as("Omkar Dhole", async (c) => {
      const id = await omkarConflict(c, "Anjali Gokhale");
      await rpc(c, "conflict_approve", id, SAFEGUARDS, WHY);
      return (await c.query("select private.member_status($1, $2) as s", [f.ids["Omkar Dhole"], f.atherAudit])).rows[0].s;
    });
    expect(st).toBe("safeguards");
  });
});

describe("R14 clarification round trip", () => {
  it("reopens the declaration with answers; resubmitting with a reply returns it to the reviewer", async () => {
    const res = await as("Omkar Dhole", async (c) => {
      const id = await omkarConflict(c, "Anjali Gokhale");
      await rpc(c, "conflict_request_clarification", id, "Does your cousin prepare Ather's financial statements?");
      await switchTo(c, f.ids["Omkar Dhole"]);
      const req = await engagementRequest(c, f.atherAudit);
      const context = await rpc<{ clarifications: { question_code: string }[]; last_answers: Record<string, string> }>(c, "request_context", req);
      await rpc(c, "submit_declaration", req, JSON.stringify({ ...ENGAGEMENT_NO, "3.1": "yes", "3.1.a": "Accounts payable clerk." }),
        "No. My cousin is an accounts payable clerk and does not prepare the financial statements.", null);
      const s = await status(c, id);
      const ev = (await c.query("select action, notes from public.conflict_events where conflict_id = $1 order by at desc, id desc limit 1", [id])).rows[0];
      const n = (await c.query("select count(*)::int as n from public.conflicts where user_id = $1", [f.ids["Omkar Dhole"]])).rows[0].n;
      return { context, s, ev, n };
    });
    expect(res.context.clarifications.map((x) => x.question_code)).toEqual(["3.1"]);
    expect(res.context.last_answers["3.1"]).toBe("yes");
    expect(res.s).toBe("pending_review");
    expect(res.ev.action).toBe("resubmitted");
    expect(res.n).toBe(1);
  });

  it("resubmitting without a reply is refused", async () => {
    await expect(as("Omkar Dhole", async (c) => {
      const id = await omkarConflict(c, "Anjali Gokhale");
      await rpc(c, "conflict_request_clarification", id, "Does your cousin prepare Ather's financial statements?");
      await switchTo(c, f.ids["Omkar Dhole"]);
      await rpc(c, "submit_declaration", await engagementRequest(c, f.atherAudit), JSON.stringify({ ...ENGAGEMENT_NO, "3.1": "yes", "3.1.a": "x" }), null, null);
    })).rejects.toThrow(/Reply to the reviewer/);
  });
});

describe("R15 divestment", () => {
  async function flagged(c: Client) {
    const h = await rpc<{ id: string }>(c, "save_holding", JSON.stringify({ holder: "self", isin: "INE0LEZ01016", quantity: 150, as_of: "2026-04-01" }));
    const id = (await c.query("select id from public.conflicts where user_id = auth.uid() and source = 'holding'")).rows[0].id;
    return { holding: h.id, conflict: id };
  }

  it("proof → verification by the Engagement Partner → divested and resolved", async () => {
    const r = await as("Omkar Dhole", async (c) => {
      const { holding, conflict } = await flagged(c);
      const sent = await rpc<string>(c, "submit_divestment", holding, "2026-05-11", 150, `${f.ids["Omkar Dhole"]}/contract_note.pdf`);
      await switchTo(c, f.ids["Anjali Gokhale"]);
      const verified = await rpc<string>(c, "conflict_verify_divestment", conflict);
      await c.query("set local role postgres");
      const h = (await c.query("select status from public.holdings where id = $1", [holding])).rows[0].status;
      const k = (await c.query("select status from public.conflicts where id = $1", [conflict])).rows[0].status;
      return { sent, verified, h, k };
    });
    expect(r).toEqual({ sent: "verification", verified: "resolved", h: "divested", k: "resolved_divested" });
  });

  it("proof must be uploaded, and only into the person's own folder", async () => {
    await expect(as("Omkar Dhole", async (c) => {
      const { holding } = await flagged(c);
      await rpc(c, "submit_divestment", holding, "2026-05-11", 150, `${f.ids["Kavya Iyer"]}/someone_else.pdf`);
    })).rejects.toThrow(/Upload the contract note/);
  });

  it("the person cannot verify their own divestment", async () => {
    await expect(as("Omkar Dhole", async (c) => {
      const { holding, conflict } = await flagged(c);
      await rpc(c, "submit_divestment", holding, "2026-05-11", 150, `${f.ids["Omkar Dhole"]}/contract_note.pdf`);
      await rpc(c, "conflict_verify_divestment", conflict);
    })).rejects.toThrow(/cannot review your own conflict/);
  });

  it("a part sale keeps the conflict open", async () => {
    const r = await as("Omkar Dhole", async (c) => {
      const { holding, conflict } = await flagged(c);
      await rpc(c, "submit_divestment", holding, "2026-05-11", 100, `${f.ids["Omkar Dhole"]}/contract_note.pdf`);
      await switchTo(c, f.ids["Meera Kulkarni"]);
      const v = await rpc<string>(c, "conflict_verify_divestment", conflict);
      const q = (await c.query("select quantity::int as q from public.holdings where id = $1", [holding])).rows[0].q;
      return { v, q, s: await status(c, conflict) };
    });
    expect(r).toEqual({ v: "partial", q: 50, s: "pending_review" });
  });
});

describe("R16 append-only history", () => {
  it("records every disposition and refuses edits or deletes", async () => {
    await expect(as("Omkar Dhole", async (c) => {
      const id = await omkarConflict(c, "Anjali Gokhale");
      await rpc(c, "conflict_disqualify", id, "The relationship is too close for this PIE audit.");
      await c.query("set local role postgres");
      await c.query("update public.conflict_events set notes = 'changed' where conflict_id = $1", [id]);
    })).rejects.toThrow(/append-only/);
  });

  it("disqualification removes the person from the team and greys them out", async () => {
    const r = await as("Omkar Dhole", async (c) => {
      const id = await omkarConflict(c, "Anjali Gokhale");
      const n = await rpc<number>(c, "conflict_disqualify", id, "The relationship is too close for this PIE audit.");
      const onTeam = (await c.query("select count(*)::int as n from public.engagement_members where engagement_id = $1 and user_id = $2 and removed_on is null",
        [f.atherAudit, f.ids["Omkar Dhole"]])).rows[0].n;
      const cand = (await c.query("select block_reason from public.team_candidates($1) where user_id = $2", [f.clients["Ather Energy Ltd"], f.ids["Omkar Dhole"]])).rows[0];
      return { n, onTeam, reason: cand.block_reason };
    });
    expect(r).toEqual({ n: 1, onTeam: 0, reason: "Disqualified on Ather Energy Ltd" });
  });
});
