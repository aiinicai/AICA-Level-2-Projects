/**
 * Phase 4 rules, tested against the database (Microsoft Graph is not called: the sync gets
 * the user list Graph would return).
 *
 * R27 The annual campaign creates one annual request per active user for the FY (no duplicates).
 * R28 A newly detected Entra ID user gets a profile, a new-joiner request due in 7 days and a
 *     welcome email; the Admin gets an alert. First Microsoft sign-in links or creates the profile.
 * R29 A disabled (or deleted) Entra ID user becomes inactive, is removed from open engagements,
 *     and each affected Engagement Partner (and the Admin) is emailed.
 * R30 Reminders and escalations follow Settings and never send the same reminder twice on one day.
 * Plus: the job key, Users & Roles rules, Settings, the quarterly prompt and the email queue.
 */
import { afterAll, beforeAll, describe, expect, it } from "vitest";
import type { Client } from "pg";
import { createFirm, rpc, type Firm } from "../db/firm-fixture";

let f: Firm;
let KEY: string;
beforeAll(async () => {
  f = await createFirm();
  KEY = (await f.db.owner.query("select key from private.job_secret")).rows[0].key;
}, 120_000);
afterAll(async () => { await f?.db.drop(); });

const as = <T>(who: string, fn: (c: Client) => Promise<T>) => f.db.as("authenticated", f.ids[who], fn);
const scheduler = <T>(fn: (c: Client) => Promise<T>) => f.db.as("anon", null, fn);
const owner = async (c: Client) => { await c.query("set local role postgres"); };
const today = "(now() at time zone 'Asia/Kolkata')::date";

const mails = async (c: Client, template: string) => {
  await owner(c);
  const { rows } = await c.query("select to_addresses, subject, body_html, status from public.email_log where template = $1 order by created_at", [template]);
  return rows as { to_addresses: string[]; subject: string; body_html: string; status: string }[];
};
const graphUser = (id: string, name: string, email: string, enabled = true) =>
  ({ id, displayName: name, mail: email, userPrincipalName: email, accountEnabled: enabled, jobTitle: "Article", officeLocation: "Pune" });
const sync = (c: Client, users: unknown[]) => rpc<Record<string, unknown>>(c, "job_sync_entra", KEY, JSON.stringify(users));

describe("job key", () => {
  it("the scheduler runs jobs with the job key; a wrong key or a non-Admin without one is refused", async () => {
    await scheduler(async (c) => { expect(await rpc(c, "job_reminders", KEY)).toBeTruthy(); });
    await expect(scheduler((c) => rpc(c, "job_reminders", "nsk_job_wrong"))).rejects.toThrow(/scheduler or the Admin/);
    await expect(as("Aditya Sathe", (c) => rpc(c, "job_reminders", null))).rejects.toThrow(/scheduler or the Admin/);
    await expect(as("Rohit Bapat", (c) => rpc(c, "email_claim", null, 5))).rejects.toThrow(/scheduler or the Admin/);
  });

  it("the Admin can run a job without the key (Run now), and each run is recorded", async () => {
    const r = await as("Neha Joshi", async (c) => {
      const run = await rpc<string>(c, "job_begin", null, "reminders");
      await rpc(c, "job_end", null, run, true, JSON.stringify({ reminders: 0 }));
      await owner(c);
      return (await c.query("select status, started_by, by_user from public.jobs_runs where id = $1", [run])).rows[0];
    });
    expect(r).toEqual({ status: "ok", started_by: "manual", by_user: f.ids["Neha Joshi"] });
  });

  it("the job key is not readable by signed-in people or anonymous callers", async () => {
    await expect(as("Neha Joshi", (c) => c.query("select key from private.job_secret"))).rejects.toThrow(/permission denied/);
    await expect(scheduler((c) => c.query("select key from private.job_secret"))).rejects.toThrow(/permission denied/);
  });
});

describe("R27 annual campaign", () => {
  it("creates one request per active person and none twice", async () => {
    const r = await as("Neha Joshi", async (c) => {
      const first = await rpc<number>(c, "launch_annual_campaign", null);
      const second = await rpc<number>(c, "launch_annual_campaign", null);
      await owner(c);
      const dup = (await c.query(`select count(*)::int n from (select user_id from public.declaration_requests
        where kind in ('annual','new_joiner') and status <> 'cancelled' group by user_id, fy having count(*) > 1) d`)).rows[0].n;
      const active = (await c.query("select count(*)::int n from public.profiles where status = 'active'")).rows[0].n;
      return { first, second, dup, active, mail: (await mails(c, "annual_request")).length };
    });
    expect(r.first).toBe(r.active);
    expect(r.second).toBe(0);
    expect(r.dup).toBe(0);
    expect(r.mail).toBe(r.active);
  });

  it("emails are queued for Microsoft 365, not stubbed", async () => {
    const statuses = await as("Neha Joshi", async (c) => {
      await rpc(c, "launch_annual_campaign", null);
      return [...new Set((await mails(c, "annual_request")).map((m) => m.status))];
    });
    expect(statuses).toEqual(["queued"]);
  });

  it("only the Admin launches it", async () => {
    await expect(as("Meera Kulkarni", (c) => rpc(c, "launch_annual_campaign", null))).rejects.toThrow(/Only the Admin/);
  });
});

describe("R28 new joiners from Microsoft 365", () => {
  it("a new Entra ID user gets a profile, auth account, new-joiner request due in 7 days, welcome email and an Admin alert", async () => {
    const r = await scheduler(async (c) => {
      const res = await sync(c, [graphUser("oid-priya", "Priya Natu", "Priya.Natu@koshtest.com")]);
      await owner(c);
      const p = (await c.query(`select p.id, p.full_name, p.email, p.firm_role, p.auth_source, p.entra_object_id, p.status,
          u.raw_app_meta_data ->> 'provider' as provider, u.email_confirmed_at is not null as confirmed
        from public.profiles p join auth.users u on u.id = p.id where p.entra_object_id = 'oid-priya'`)).rows[0];
      const req = (await c.query(`select kind, status, due_on - ${today} as days from public.declaration_requests where user_id = $1`, [p.id])).rows;
      return { res, p, req, welcome: await mails(c, "new_joiner_request"), alert: await mails(c, "new_joiner_alert") };
    });
    expect(r.res.new_joiners).toEqual(["Priya Natu"]);
    expect(r.p).toMatchObject({ full_name: "Priya Natu", email: "priya.natu@koshtest.com", firm_role: "staff", auth_source: "entra", status: "active", provider: "azure", confirmed: true });
    expect(r.req).toEqual([{ kind: "new_joiner", status: "pending", days: 7 }]);
    expect(r.welcome).toHaveLength(1);
    expect(r.welcome[0].to_addresses).toEqual(["priya.natu@koshtest.com"]);
    expect(r.alert[0].to_addresses).toEqual(["neha.joshi@test.example"]);
  });

  it("running the sync again changes nothing and sends nothing", async () => {
    const r = await scheduler(async (c) => {
      const users = [graphUser("oid-priya", "Priya Natu", "priya.natu@koshtest.com")];
      await sync(c, users);
      const again = await sync(c, users);
      await owner(c);
      const n = (await c.query("select count(*)::int n from public.email_log where template like 'new_joiner%'")).rows[0].n;
      return { again, n };
    });
    expect(r.again.new_joiners).toEqual([]);
    expect(r.n).toBe(2);
  });

  it("a disabled account the firm never knew is ignored; guests are filtered before (by the app)", async () => {
    const r = await scheduler(async (c) => {
      const res = await sync(c, [graphUser("oid-old", "Old Account", "old@koshtest.com", false)]);
      await owner(c);
      return { res, n: (await c.query("select count(*)::int n from public.profiles where email = 'old@koshtest.com'")).rows[0].n };
    });
    expect(r.res.new_joiners).toEqual([]);
    expect(r.n).toBe(0);
  });

  it("an empty list from Microsoft 365 is refused rather than making everyone a leaver", async () => {
    await expect(scheduler((c) => sync(c, []))).rejects.toThrow(/returned no users/);
  });

  it("first Microsoft sign-in of someone not yet synced creates their profile as a new joiner", async () => {
    const id = "6b0c3c8e-0000-4000-8000-00000000aa01";
    const r = await f.db.as("authenticated", id, async (c) => {
      await owner(c);
      await c.query(`insert into auth.users (id, email, raw_app_meta_data, raw_user_meta_data) values ($1, 'kiran.rao@koshtest.com',
        '{"provider":"azure","providers":["azure"]}', '{"full_name":"Kiran Rao"}')`, [id]);
      await c.query("set local role authenticated");
      const first = await rpc<string>(c, "entra_sign_in");
      const second = await rpc<string>(c, "entra_sign_in");
      await owner(c);
      const p = (await c.query("select full_name, firm_role, auth_source from public.profiles where id = $1", [id])).rows[0];
      return { first, second, p, welcome: (await mails(c, "new_joiner_request")).length };
    });
    expect(r).toEqual({ first: "new", second: "ok", p: { full_name: "Kiran Rao", firm_role: "staff", auth_source: "entra" }, welcome: 1 });
  });

  it("someone the sync added signs in to the same profile; a password account is not treated as Microsoft", async () => {
    const r = await scheduler(async (c) => {
      await sync(c, [graphUser("oid-priya", "Priya Natu", "priya.natu@koshtest.com")]);
      await owner(c);
      const id = (await c.query("select id from public.profiles where entra_object_id = 'oid-priya'")).rows[0].id;
      await c.query("set local role authenticated");
      await c.query("select set_config('request.jwt.claims', $1, true)", [JSON.stringify({ sub: id, role: "authenticated" })]);
      const priya = await rpc<string>(c, "entra_sign_in");
      await c.query("select set_config('request.jwt.claims', $1, true)", [JSON.stringify({ sub: f.ids["Aditya Sathe"], role: "authenticated" })]);
      const aditya = await rpc<string>(c, "entra_sign_in");
      return { priya, aditya };
    });
    expect(r).toEqual({ priya: "ok", aditya: "not_microsoft" });
  });

  it("Microsoft sign-in can be switched off", async () => {
    const id = "6b0c3c8e-0000-4000-8000-00000000aa02";
    const r = await f.db.as("authenticated", id, async (c) => {
      await owner(c);
      await c.query(`insert into public.settings (key, value) values ('integrations', '{"microsoft_sign_in": false}')
                     on conflict (key) do update set value = excluded.value`);
      await c.query(`insert into auth.users (id, email, raw_app_meta_data) values ($1, 'z@koshtest.com', '{"providers":["azure"]}')`, [id]);
      await c.query("set local role authenticated");
      return rpc<string>(c, "entra_sign_in");
    });
    expect(r).toBe("disabled");
  });
});

describe("R29 leavers", () => {
  // Priya joins, is put on the Indrayani Motors audit, then her account is disabled.
  const setup = async (c: Client) => {
    await sync(c, [graphUser("oid-priya", "Priya Natu", "priya.natu@koshtest.com")]);
    await owner(c);
    const id = (await c.query("select id from public.profiles where entra_object_id = 'oid-priya'")).rows[0].id as string;
    await c.query(`insert into public.engagement_members (engagement_id, user_id, engagement_role) values ($1, $2, 'article')`, [f.motorsAudit, id]);
    await c.query(`insert into public.declaration_requests (kind, user_id, engagement_id, fy, due_on)
                   select 'engagement', $2, $1, period, ${today} + 3 from public.engagements where id = $1`, [f.motorsAudit, id]);
    await c.query("delete from public.email_log");
    await c.query("set local role anon");
    return id;
  };
  const state = async (c: Client, id: string) => {
    await owner(c);
    return {
      profile: (await c.query("select status, left_on is not null as left from public.profiles where id = $1", [id])).rows[0],
      member: (await c.query("select removed_on is not null as removed from public.engagement_members where user_id = $1", [id])).rows[0],
      pending: (await c.query("select count(*)::int n from public.declaration_requests where user_id = $1 and status = 'pending'", [id])).rows[0].n,
      mail: await mails(c, "leaver_removed"),
    };
  };

  it("a disabled account becomes inactive, leaves open engagements, pending requests are cancelled, the EP and Admin are emailed", async () => {
    const r = await scheduler(async (c) => {
      const id = await setup(c);
      const res = await sync(c, [graphUser("oid-priya", "Priya Natu", "priya.natu@koshtest.com", false)]);
      return { res, ...(await state(c, id)) };
    });
    expect(r.res.leavers).toEqual(["Priya Natu"]);
    expect(r.profile).toEqual({ status: "inactive", left: true });
    expect(r.member).toEqual({ removed: true });
    expect(r.pending).toBe(0);
    expect(r.mail).toHaveLength(1);
    expect(r.mail[0].to_addresses.sort()).toEqual(["neha.joshi@test.example", "vikram.deshpande@test.example"]);
  });

  it("an account deleted from Microsoft 365 (missing from the list) is a leaver too; demo people are never touched", async () => {
    const r = await scheduler(async (c) => {
      const id = await setup(c);
      const res = await sync(c, [graphUser("oid-other", "Someone Else", "someone@koshtest.com")]);
      const s = await state(c, id);
      const demoInactive = (await c.query("select count(*)::int n from public.profiles where auth_source = 'demo' and status = 'inactive'")).rows[0].n;
      return { res, s, demoInactive };
    });
    expect(r.res.leavers).toEqual(["Priya Natu"]);
    expect(r.s.profile.status).toBe("inactive");
    expect(r.demoInactive).toBe(0);
  });

  it("a leaver who comes back is active again with a new joiner declaration", async () => {
    const r = await scheduler(async (c) => {
      const id = await setup(c);
      await sync(c, [graphUser("oid-priya", "Priya Natu", "priya.natu@koshtest.com", false)]);
      await owner(c);
      await c.query("update public.declaration_requests set status = 'cancelled' where user_id = $1", [id]);
      await c.query("set local role anon");
      // Deleted and created again in Microsoft 365: a new object id, the same email.
      const res = await sync(c, [graphUser("oid-priya-2", "Priya Natu", "priya.natu@koshtest.com")]);
      await owner(c);
      return {
        res,
        p: (await c.query("select status, entra_object_id from public.profiles where id = $1", [id])).rows[0],
        req: (await c.query("select count(*)::int n from public.declaration_requests where user_id = $1 and kind = 'new_joiner' and status = 'pending'", [id])).rows[0].n,
      };
    });
    expect(r.res.rejoined).toEqual(["Priya Natu"]);
    expect(r.p).toEqual({ status: "active", entra_object_id: "oid-priya-2" });
    expect(r.req).toBe(1);
  });
});

describe("R30 reminders and escalations", () => {
  // One pending annual request per person, due `days` from today (negative = overdue).
  const due = async (c: Client, who: string, days: number, kind = "annual") => {
    await c.query(`insert into public.declaration_requests (kind, user_id, fy, due_on)
                   values ($1, $2, private.current_fy(), ${today} + $3::int) returning id`, [kind, f.ids[who], days]);
  };
  const run = (c: Client) => rpc<Record<string, number>>(c, "job_reminders", KEY);
  const sent = async (c: Client) => {
    await owner(c);
    const { rows } = await c.query(`select e.template, e.to_addresses, p.full_name from public.email_log e
      join public.declaration_requests r on r.id::text = e.related_id join public.profiles p on p.id = r.user_id order by p.full_name, e.template`);
    await c.query("set local role anon");
    return rows as { template: string; to_addresses: string[]; full_name: string }[];
  };

  it("follows the default schedule: 7 and 2 days before, on the due date, every 3 days after", async () => {
    const r = await scheduler(async (c) => {
      await owner(c);
      await due(c, "Aditya Sathe", 7);     // reminder
      await due(c, "Kavya Iyer", 5);       // nothing today
      await due(c, "Omkar Dhole", 2);      // reminder
      await due(c, "Sameer Patwardhan", 0); // due today
      await c.query("set local role anon");
      const res = await run(c);
      return { res, sent: await sent(c) };
    });
    expect(r.res).toEqual({ reminders: 3, escalated_to_engagement_partner: 0, escalated_to_risk_partner: 0 });
    expect(r.sent.map((s) => s.full_name)).toEqual(["Aditya Sathe", "Omkar Dhole", "Sameer Patwardhan"]);
    expect(r.sent.every((s) => s.template === "reminder")).toBe(true);
  });

  it("at +3 days escalates to the Engagement Partners of the person's engagements, once", async () => {
    const r = await scheduler(async (c) => {
      await owner(c);
      await c.query(`insert into public.engagement_members (engagement_id, user_id, engagement_role) values ($1, $2, 'senior')`, [f.motorsAudit, f.ids["Kavya Iyer"]]);
      await due(c, "Kavya Iyer", -3);
      await c.query("set local role anon");
      const first = await run(c);
      await owner(c);
      await c.query("update public.declaration_requests set last_reminded_on = null");
      await c.query("set local role anon");
      const second = await run(c); // same day count, level already 1: plain overdue reminder (3 % 3 = 0)
      return { first, second, sent: await sent(c) };
    });
    expect(r.first.escalated_to_engagement_partner).toBe(1);
    expect(r.second).toEqual({ reminders: 1, escalated_to_engagement_partner: 0, escalated_to_risk_partner: 0 });
    const esc = r.sent.find((s) => s.template === "escalation_engagement_partner")!;
    expect(esc.to_addresses.sort()).toEqual(["kavya.iyer@test.example", "vikram.deshpande@test.example"]);
  });

  it("at +10 days escalates to the Risk Partner and the Admin", async () => {
    const r = await scheduler(async (c) => {
      await owner(c);
      await due(c, "Omkar Dhole", -10);
      await c.query("update public.declaration_requests set escalation_level = 1");
      await c.query("set local role anon");
      return { res: await run(c), sent: await sent(c) };
    });
    expect(r.res.escalated_to_risk_partner).toBe(1);
    expect(r.sent[0].template).toBe("escalation_risk_partner");
    expect(r.sent[0].to_addresses.sort()).toEqual(["meera.kulkarni@test.example", "neha.joshi@test.example", "omkar.dhole@test.example"]);
  });

  it("an overdue request that missed both escalations gets the Risk Partner one, not two emails in a day", async () => {
    const r = await scheduler(async (c) => {
      await owner(c);
      await due(c, "Omkar Dhole", -12);
      await c.query("set local role anon");
      return { res: await run(c), sent: await sent(c) };
    });
    expect(r.res).toEqual({ reminders: 0, escalated_to_engagement_partner: 0, escalated_to_risk_partner: 1 });
    expect(r.sent).toHaveLength(1);
  });

  it("never sends the same reminder twice on one day", async () => {
    const r = await scheduler(async (c) => {
      await owner(c);
      await due(c, "Aditya Sathe", 7);
      await due(c, "Omkar Dhole", -3);
      await c.query("set local role anon");
      const first = await run(c);
      const second = await run(c);
      return { first, second, n: (await sent(c)).length };
    });
    expect(r.first.reminders + r.first.escalated_to_engagement_partner).toBe(2);
    expect(r.second).toEqual({ reminders: 0, escalated_to_engagement_partner: 0, escalated_to_risk_partner: 0 });
    expect(r.n).toBe(2);
  });

  it("follows Settings: switched-off steps send nothing", async () => {
    const r = await scheduler(async (c) => {
      await owner(c);
      await c.query(`insert into public.settings (key, value) values ('reminders', '{"at_issue": true, "days_before_due": [2],
        "on_due_date": false, "every_days_after_due": 0, "escalate_engagement_partner_after_days": null, "escalate_risk_partner_after_days": 10}')`);
      await due(c, "Aditya Sathe", 7);   // 7-day reminder switched off
      await due(c, "Kavya Iyer", 0);     // due-date reminder off
      await due(c, "Omkar Dhole", -3);   // EP escalation off, no after-due reminders
      await due(c, "Sameer Patwardhan", 2);
      await c.query("set local role anon");
      return { res: await run(c), sent: await sent(c) };
    });
    expect(r.res).toEqual({ reminders: 1, escalated_to_engagement_partner: 0, escalated_to_risk_partner: 0 });
    expect(r.sent.map((s) => s.full_name)).toEqual(["Sameer Patwardhan"]);
  });

  it("skips submitted requests, inactive people and self-started change declarations", async () => {
    const r = await scheduler(async (c) => {
      await owner(c);
      await due(c, "Aditya Sathe", 7, "change");
      await due(c, "Kavya Iyer", 7);
      await c.query("update public.declaration_requests set status = 'submitted' where user_id = $1", [f.ids["Kavya Iyer"]]);
      await due(c, "Omkar Dhole", 7);
      await c.query("update public.profiles set status = 'inactive' where id = $1", [f.ids["Omkar Dhole"]]);
      await c.query("set local role anon");
      return run(c);
    });
    expect(r.reminders).toBe(0);
  });

  it("the Admin's 'Send reminder' also respects once a day", async () => {
    const r = await as("Neha Joshi", async (c) => {
      await owner(c);
      const id = (await c.query(`insert into public.declaration_requests (kind, user_id, fy, due_on)
        values ('annual', $1, private.current_fy(), ${today} - 1) returning id`, [f.ids["Aditya Sathe"]])).rows[0].id;
      await c.query("set local role authenticated");
      return [await rpc<boolean>(c, "remind_request", id), await rpc<boolean>(c, "remind_request", id)];
    });
    expect(r).toEqual([true, false]);
  });
});

describe("Quarterly prompt", () => {
  it("goes to every active person once per quarter", async () => {
    const r = await as("Neha Joshi", async (c) => {
      const a = await rpc<{ sent: boolean; recipients: number }>(c, "job_quarterly_prompt", null, true);
      const b = await rpc<{ sent: boolean }>(c, "job_quarterly_prompt", null, true);
      return { a, b, mail: await mails(c, "quarterly_prompt") };
    });
    expect(r.a.sent).toBe(true);
    expect(r.a.recipients).toBe(10);
    expect(r.b.sent).toBe(false);
    expect(r.mail).toHaveLength(1);
  });
});

describe("Users & Roles", () => {
  it("only one Risk Partner and one Managing Partner; flags need the Partner role", async () => {
    await expect(as("Neha Joshi", (c) => rpc(c, "set_person_role", f.ids["Rohit Bapat"], "partner", true, false, true)))
      .rejects.toThrow(/Meera Kulkarni holds it/);
    await expect(as("Neha Joshi", (c) => rpc(c, "set_person_role", f.ids["Anjali Gokhale"], "partner", false, true, false)))
      .rejects.toThrow(/Vikram Deshpande holds it/);
    await expect(as("Neha Joshi", (c) => rpc(c, "set_person_role", f.ids["Sameer Patwardhan"], "manager", false, false, true)))
      .rejects.toThrow(/need the Partner role/);
  });

  it("the Admin promotes someone and the change is audited; nobody else can", async () => {
    const r = await as("Neha Joshi", async (c) => {
      await rpc(c, "set_person_role", f.ids["Sameer Patwardhan"], "partner", false, false, true);
      await owner(c);
      const p = (await c.query("select firm_role, is_eqcr_eligible from public.profiles where id = $1", [f.ids["Sameer Patwardhan"]])).rows[0];
      const audit = (await c.query("select count(*)::int n from public.audit_log where entity = 'profiles' and entity_id = $1::text and action = 'update'",
        [f.ids["Sameer Patwardhan"]])).rows[0].n;
      return { p, audit };
    });
    expect(r.p).toEqual({ firm_role: "partner", is_eqcr_eligible: true });
    expect(r.audit).toBeGreaterThan(0);
    await expect(as("Meera Kulkarni", (c) => rpc(c, "set_person_role", f.ids["Aditya Sathe"], "manager", false, false, false)))
      .rejects.toThrow(/Only the Admin/);
  });

  it("the firm keeps at least one Admin", async () => {
    await expect(as("Neha Joshi", (c) => rpc(c, "set_person_role", f.ids["Neha Joshi"], "staff", false, false, false)))
      .rejects.toThrow(/at least one active Admin/);
  });

  it("Add user creates a Microsoft 365 person with a new joiner declaration (no Admin alert: the Admin did it)", async () => {
    const r = await as("Neha Joshi", async (c) => {
      const id = await rpc<string>(c, "add_person", "Anil.Kale@koshtest.com", "Anil Kale", "Senior", "Pune", "staff");
      await owner(c);
      return {
        p: (await c.query("select email, auth_source from public.profiles where id = $1", [id])).rows[0],
        welcome: (await mails(c, "new_joiner_request")).length, alert: (await mails(c, "new_joiner_alert")).length,
      };
    });
    expect(r).toEqual({ p: { email: "anil.kale@koshtest.com", auth_source: "entra" }, welcome: 1, alert: 0 });
    await expect(as("Neha Joshi", (c) => rpc(c, "add_person", "aditya.sathe@test.example", "A S", "", "", "staff"))).rejects.toThrow(/already in Nishpaksh/);
  });
});

describe("Settings", () => {
  it("the Admin saves the reminder schedule and firm mailbox; bad values and other people are refused", async () => {
    const r = await as("Neha Joshi", async (c) => {
      await owner(c);
      await c.query(`insert into public.settings (key, value) values ('firm', '{"name": "Sahyadri Ledger & Co."}'), ('reminders', '{}')`);
      await c.query("set local role authenticated");
      await rpc(c, "save_settings", JSON.stringify({
        firm: { name: "Sahyadri Ledger & Co.", city: "Pune", mailbox: "Compliance@KoshTest.com", frn: "123456W" },
        reminders: { at_issue: true, days_before_due: [2, 7], on_due_date: true, every_days_after_due: 3,
          escalate_engagement_partner_after_days: null, escalate_risk_partner_after_days: 10 },
      }));
      await owner(c);
      return Object.fromEntries((await c.query("select key, value from public.settings where key in ('firm','reminders')")).rows.map((x) => [x.key, x.value]));
    });
    expect(r.firm.mailbox).toBe("compliance@koshtest.com");
    expect(r.reminders.days_before_due).toEqual([7, 2]);
    expect(r.reminders.escalate_engagement_partner_after_days).toBeNull();
    await expect(as("Neha Joshi", (c) => rpc(c, "save_settings", JSON.stringify({ firm: { name: "X", mailbox: "not-an-email" } }))))
      .rejects.toThrow(/must be an email address/);
    await expect(as("Rohit Bapat", (c) => rpc(c, "save_settings", JSON.stringify({ disclaimer: "x" })))).rejects.toThrow(/Only the Admin/);
  });

  it("with email switched off, emails are kept in the log as not sent", async () => {
    const r = await as("Neha Joshi", async (c) => {
      await owner(c);
      await c.query(`update public.settings set value = '{"email": false}' where key = 'integrations'`);
      await c.query("set local role authenticated");
      await rpc(c, "launch_annual_campaign", null);
      return [...new Set((await mails(c, "annual_request")).map((m) => m.status))];
    });
    expect(r).toEqual(["stubbed"]);
  });
});

describe("email queue", () => {
  it("claims queued emails once, with names, and marks them sent", async () => {
    const r = await as("Neha Joshi", async (c) => {
      await rpc(c, "queue_test_email", "arya@koshtest.com");
      const claim = await rpc<{ emails: { id: string; to: string[] }[] }>(c, "email_claim", null, 10);
      const again = await rpc<{ emails: unknown[] }>(c, "email_claim", null, 10);
      await rpc(c, "email_mark", null, claim.emails[0].id, "sent", null, ["arya@koshtest.com"], null);
      await owner(c);
      return { claim: claim.emails.length, again: again.emails.length, row: (await c.query("select status, sent_at is not null as at from public.email_log")).rows[0] };
    });
    expect(r).toEqual({ claim: 1, again: 0, row: { status: "sent", at: true } });
  });

  it("an email stuck in 'sending' for 10 minutes goes back to the queue; a failed one can be sent again", async () => {
    const r = await as("Neha Joshi", async (c) => {
      await rpc(c, "queue_test_email", "arya@koshtest.com");
      await owner(c);
      await c.query("update public.email_log set status = 'sending', claimed_at = now() - interval '11 minutes'");
      await c.query("set local role authenticated");
      const claim = await rpc<{ emails: { id: string }[] }>(c, "email_claim", null, 10);
      await rpc(c, "email_mark", null, claim.emails[0].id, "failed", "boom", null, null);
      await rpc(c, "email_retry", claim.emails[0].id);
      await owner(c);
      return { n: claim.emails.length, status: (await c.query("select status from public.email_log")).rows[0].status };
    });
    expect(r).toEqual({ n: 1, status: "queued" });
  });
});
