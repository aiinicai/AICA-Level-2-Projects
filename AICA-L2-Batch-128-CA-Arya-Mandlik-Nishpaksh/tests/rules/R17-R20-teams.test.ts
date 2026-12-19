/**
 * R17 conflicted people are greyed out of team pickers (Risk Partner override only)
 * R18 the EQCR cannot also be on the team
 * R19 a PIE engagement cannot be activated without a cleared EQCR
 * R20 adding a member issues a request (due in 3 days); removing cancels it and keeps history
 * plus: roll forward to the next year.
 */
import { afterAll, beforeAll, describe, expect, it } from "vitest";
import type { Client } from "pg";
import { createFirm, FY, rpc, type Firm } from "../db/firm-fixture";

let f: Firm;
beforeAll(async () => { f = await createFirm(); }, 120_000);
afterAll(async () => { await f?.db.drop(); });

const as = <T>(who: string, fn: (c: Client) => Promise<T>) => f.db.as("authenticated", f.ids[who], fn);

/** Creates a draft engagement as `who` and returns its id. */
async function newEngagement(c: Client, client: string, type = "Statutory Audit", extra: Record<string, unknown> = {}) {
  const code = await rpc<string>(c, "create_engagement", JSON.stringify({
    client_id: f.clients[client], type_id: f.types[type], period: FY,
    engagement_partner_id: f.ids["Anjali Gokhale"], ...extra,
  }));
  const { rows } = await c.query("select id from public.engagements where code = $1", [code]);
  return rows[0].id as string;
}

describe("R17 greyed-out members", () => {
  it("the team picker greys out Aditya for Ather Energy with the reason", async () => {
    const rows = await as("Anjali Gokhale", async (c) =>
      (await c.query("select * from public.team_candidates($1)", [f.clients["Ather Energy Ltd"]])).rows);
    const aditya = rows.find((r) => r.full_name === "Aditya Sathe");
    expect(aditya.block_reason).toBe("Open conflict on Ather Energy Ltd");
    expect(rows.find((r) => r.full_name === "Kavya Iyer").block_reason).toBeNull();
  });

  it("but not for an unrelated client", async () => {
    const rows = await as("Anjali Gokhale", async (c) =>
      (await c.query("select * from public.team_candidates($1)", [f.clients["Kalyani Agro Foods Pvt Ltd"]])).rows);
    expect(rows.find((r) => r.full_name === "Aditya Sathe").block_reason).toBeNull();
  });

  it("a conflict on one group company greys the person out for the whole group", async () => {
    await f.db.as("authenticated", f.ids["Anjali Gokhale"], async (c) => {
      await c.query("set local role postgres");
      await c.query(`insert into public.conflicts (user_id, client_id, source, isin, status)
                     values ($1, $2, 'holding', 'INE0IM101013', 'disqualified')`, [f.ids["Kavya Iyer"], f.clients["Indrayani Motors Ltd"]]);
      await c.query("set local role authenticated");
      const { rows } = await c.query("select * from public.team_candidates($1)", [f.clients["Indrayani Components Pvt Ltd"]]);
      expect(rows.find((r) => r.full_name === "Kavya Iyer").block_reason).toBe("Disqualified on Indrayani Motors Ltd");
    });
  });

  it("adding a greyed-out person is refused", async () => {
    await expect(as("Anjali Gokhale", async (c) => {
      const e = await newEngagement(c, "Ather Energy Ltd");
      await rpc(c, "add_engagement_members", e, JSON.stringify([{ user_id: f.ids["Aditya Sathe"], role: "senior" }]), null);
    })).rejects.toThrow(/Aditya Sathe cannot be added: Open conflict on Ather Energy Ltd\. Only the Risk Partner can override/);
  });

  it("a partner who is not the Risk Partner cannot override, even with a reason", async () => {
    await expect(as("Anjali Gokhale", async (c) => {
      const e = await newEngagement(c, "Ather Energy Ltd");
      await rpc(c, "add_engagement_members", e, JSON.stringify([{ user_id: f.ids["Aditya Sathe"], role: "senior" }]),
        "Holding is immaterial and will be sold this week");
    })).rejects.toThrow(/Only the Risk Partner can override/);
  });

  it("the Risk Partner can override with a reason of 20+ characters, and it is recorded", async () => {
    const overrides = await as("Meera Kulkarni", async (c) => {
      const e = await newEngagement(c, "Ather Energy Ltd");
      await rpc(c, "add_engagement_members", e, JSON.stringify([{ user_id: f.ids["Aditya Sathe"], role: "senior" }]),
        "Holding is immaterial and will be sold this week");
      return (await c.query("select kind, user_id, by_user from public.overrides where engagement_id = $1", [e])).rows;
    });
    expect(overrides).toEqual([{ kind: "team_picker", user_id: f.ids["Aditya Sathe"], by_user: f.ids["Meera Kulkarni"] }]);
  });

  it("the Risk Partner's override needs at least 20 characters", async () => {
    await expect(as("Meera Kulkarni", async (c) => {
      const e = await newEngagement(c, "Ather Energy Ltd");
      await rpc(c, "add_engagement_members", e, JSON.stringify([{ user_id: f.ids["Aditya Sathe"], role: "senior" }]), "ok");
    })).rejects.toThrow(/at least 20 characters/);
  });
});

describe("R18 EQCR is not on the team", () => {
  it("a team member cannot be made EQCR", async () => {
    await expect(as("Anjali Gokhale", async (c) => {
      const e = await newEngagement(c, "Ather Energy Ltd");
      await rpc(c, "add_engagement_members", e, JSON.stringify([{ user_id: f.ids["Sunil Ketkar"], role: "manager" }]), null);
      await rpc(c, "set_engagement_eqcr", e, f.ids["Sunil Ketkar"], null);
    })).rejects.toThrow(/on the engagement team and cannot also be its EQCR/);
  });

  it("the EQCR cannot be added to the team", async () => {
    await expect(as("Anjali Gokhale", async (c) => {
      const e = await newEngagement(c, "Ather Energy Ltd", "Statutory Audit", { eqcr_id: f.ids["Rohit Bapat"] });
      await rpc(c, "add_engagement_members", e, JSON.stringify([{ user_id: f.ids["Rohit Bapat"], role: "senior" }]), null);
    })).rejects.toThrow(/is the EQCR of this engagement and cannot also be a member of its team/);
  });

  it("only an EQCR-eligible partner can be EQCR, and never the Engagement Partner", async () => {
    await expect(as("Anjali Gokhale", (c) => newEngagement(c, "Ather Energy Ltd", "Statutory Audit", { eqcr_id: f.ids["Vikram Deshpande"] })))
      .rejects.toThrow(/EQCR-eligible/);
    await expect(as("Anjali Gokhale", (c) => newEngagement(c, "Ather Energy Ltd", "Statutory Audit", { eqcr_id: f.ids["Aditya Sathe"] })))
      .rejects.toThrow(/EQCR-eligible/);
  });

  it("changing the EQCR removes the old one and keeps history", async () => {
    const rows = await as("Anjali Gokhale", async (c) => {
      const e = await newEngagement(c, "Ather Energy Ltd", "Statutory Audit", { eqcr_id: f.ids["Rohit Bapat"] });
      await rpc(c, "set_engagement_eqcr", e, f.ids["Sunil Ketkar"], null);
      return (await c.query(`select user_id, removed_on is not null as removed from public.engagement_members
                              where engagement_id = $1 and engagement_role = 'eqcr' order by added_on, removed_on nulls last`, [e])).rows;
    });
    expect(rows).toEqual([{ user_id: f.ids["Rohit Bapat"], removed: true }, { user_id: f.ids["Sunil Ketkar"], removed: false }]);
  });
});

describe("R19 PIE engagements need a cleared EQCR", () => {
  it("a PIE engagement without an EQCR cannot be activated", async () => {
    await expect(as("Anjali Gokhale", async (c) => {
      const e = await newEngagement(c, "Ather Energy Ltd");
      await rpc(c, "activate_engagement", e);
    })).rejects.toThrow(/public interest entity: assign an EQCR/);
  });

  it("an EQCR who has not declared yet blocks activation", async () => {
    await expect(as("Anjali Gokhale", async (c) => {
      const e = await newEngagement(c, "Ather Energy Ltd", "Statutory Audit", { eqcr_id: f.ids["Rohit Bapat"] });
      await rpc(c, "activate_engagement", e);
    })).rejects.toThrow(/The EQCR \(Rohit Bapat\) is not cleared yet/);
  });

  it("once the EQCR is cleared the engagement activates", async () => {
    const status = await as("Anjali Gokhale", async (c) => {
      const e = await newEngagement(c, "Ather Energy Ltd", "Statutory Audit", { eqcr_id: f.ids["Rohit Bapat"] });
      await c.query("set local role postgres");
      await c.query(`update public.declaration_requests set status = 'submitted' where engagement_id = $1 and user_id = $2`,
        [e, f.ids["Rohit Bapat"]]);
      await c.query("set local role authenticated");
      await rpc(c, "activate_engagement", e);
      return (await c.query("select status from public.engagements where id = $1", [e])).rows[0].status;
    });
    expect(status).toBe("active");
  });

  it("a non-PIE engagement activates without an EQCR", async () => {
    const status = await as("Anjali Gokhale", async (c) => {
      const e = await newEngagement(c, "Kalyani Agro Foods Pvt Ltd", "Tax Audit");
      await rpc(c, "activate_engagement", e);
      return (await c.query("select status from public.engagements where id = $1", [e])).rows[0].status;
    });
    expect(status).toBe("active");
  });
});

describe("R20 requests follow team changes", () => {
  it("adding a member creates a pending engagement request due in 3 days, and emails them", async () => {
    const r = await as("Anjali Gokhale", async (c) => {
      const e = await newEngagement(c, "Kalyani Agro Foods Pvt Ltd", "Tax Audit");
      await rpc(c, "add_engagement_members", e, JSON.stringify([{ user_id: f.ids["Kavya Iyer"], role: "senior" }]), null);
      const req = (await c.query(`select status, due_on = current_date + 3 as due_ok from public.declaration_requests
                                  where engagement_id = $1 and user_id = $2 and kind = 'engagement'`, [e, f.ids["Kavya Iyer"]])).rows;
      await c.query("set local role postgres");
      const mails = (await c.query(`select count(*)::int as n from public.email_log where template = 'engagement_request'
                                    and related_id = $1 and to_addresses = array['kavya.iyer@test.example']`, [e])).rows[0].n;
      return { req, mails };
    });
    expect(r.req).toEqual([{ status: "pending", due_ok: true }]);
    expect(r.mails).toBe(1);
  });

  it("removing a member cancels their pending request and keeps the history", async () => {
    const r = await as("Anjali Gokhale", async (c) => {
      const e = await newEngagement(c, "Kalyani Agro Foods Pvt Ltd", "Tax Audit");
      await rpc(c, "add_engagement_members", e, JSON.stringify([{ user_id: f.ids["Kavya Iyer"], role: "senior" }]), null);
      await rpc(c, "remove_engagement_member", e, f.ids["Kavya Iyer"]);
      const member = (await c.query(`select removed_on is not null as removed from public.engagement_members
                                     where engagement_id = $1 and user_id = $2`, [e, f.ids["Kavya Iyer"]])).rows;
      const req = (await c.query(`select status from public.declaration_requests where engagement_id = $1 and user_id = $2`,
        [e, f.ids["Kavya Iyer"]])).rows;
      return { member, req };
    });
    expect(r.member).toEqual([{ removed: true }]);
    expect(r.req).toEqual([{ status: "cancelled" }]);
  });

  it("the Engagement Partner cannot be removed", async () => {
    await expect(as("Anjali Gokhale", async (c) => {
      const e = await newEngagement(c, "Kalyani Agro Foods Pvt Ltd", "Tax Audit");
      await rpc(c, "remove_engagement_member", e, f.ids["Anjali Gokhale"]);
    })).rejects.toThrow(/Engagement Partner cannot be removed/);
  });

  it("staff cannot change a team", async () => {
    await expect(as("Omkar Dhole", (c) =>
      rpc(c, "add_engagement_members", f.motorsAudit, JSON.stringify([{ user_id: f.ids["Kavya Iyer"] }]), null)))
      .rejects.toThrow(/cannot change this engagement's team/);
  });

  it("reminders go to pending people once a day at most", async () => {
    const counts = await as("Anjali Gokhale", async (c) => {
      const e = await newEngagement(c, "Kalyani Agro Foods Pvt Ltd", "Tax Audit");
      await rpc(c, "add_engagement_members", e, JSON.stringify([{ user_id: f.ids["Kavya Iyer"], role: "senior" }]), null);
      return [await rpc<number>(c, "remind_engagement", e, null), await rpc<number>(c, "remind_engagement", e, null)];
    });
    expect(counts).toEqual([2, 0]); // Anjali (EP) and Kavya; nobody twice in one day
  });
});

describe("Roll forward", () => {
  it("copies the engagement into next year with its team, leaving out greyed-out people", async () => {
    const r = await as("Meera Kulkarni", async (c) => {
      const e = await newEngagement(c, "Ather Energy Ltd", "Statutory Audit", { eqcr_id: f.ids["Rohit Bapat"] });
      await rpc(c, "add_engagement_members", e, JSON.stringify([
        { user_id: f.ids["Kavya Iyer"], role: "senior" }, { user_id: f.ids["Aditya Sathe"], role: "senior" }]),
        "Risk Partner accepted the safeguards for this year");
      const out = await rpc<{ code: string; skipped: { name: string; reason: string }[] }>(c, "roll_forward_engagement", e);
      const next = (await c.query(`select g.period, g.rolled_forward_from = $1 as linked,
          array(select p.full_name || ':' || m.engagement_role from public.engagement_members m join public.profiles p on p.id = m.user_id
                where m.engagement_id = g.id and m.removed_on is null order by p.full_name) as team
        from public.engagements g where g.code = $2`, [e, out.code])).rows[0];
      return { out, next };
    });
    expect(r.out.skipped).toEqual([{ name: "Aditya Sathe", reason: "Open conflict on Ather Energy Ltd" }]);
    expect(r.next.linked).toBe(true);
    expect(r.next.period).not.toBe(FY);
    expect(r.next.team).toEqual(["Anjali Gokhale:engagement_partner", "Kavya Iyer:senior", "Rohit Bapat:eqcr"]);
  });
});
