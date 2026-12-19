/**
 * Phase 5 rules, tested against the database.
 *
 * R31 Questionnaire changes: Admin drafts, Risk Partner approves before anything is published;
 *     a published version stays fixed; publishing can ask people to declare again.
 * R33 Certificates: every declaration gets a certificate ID; anyone can verify it by ID or
 *     SHA-256 fingerprint without signing in; the ID cannot be changed once given.
 * Plus: the audit log hash chain, report scoping, the export log and who may send reminders.
 */
import { afterAll, beforeAll, describe, expect, it } from "vitest";
import type { Client } from "pg";
import { rpc } from "../db/firm-fixture";
import { switchTo } from "../db/helpers";
import { createPhase3Firm, ENGAGEMENT_NO, engagementRequest, issueEngagementRequest, submitAnnual, type Phase3Firm } from "../db/phase3-fixture";
import { toDraft, toPayload, type StoredQuestion } from "@/lib/rules/questionnaire-admin";

let f: Phase3Firm;
beforeAll(async () => {
  f = await createPhase3Firm();
  for (const who of ["Omkar Dhole", "Kavya Iyer", "Sameer Patwardhan"]) await issueEngagementRequest(f, f.atherAudit, who);
}, 120_000);
afterAll(async () => { await f?.db.drop(); });

const as = <T>(who: string, fn: (c: Client) => Promise<T>) => f.db.as("authenticated", f.ids[who], fn);
const asOwner = async <T>(c: Client, fn: () => Promise<T>) => {
  await c.query("set local role postgres");
  try { return await fn(); } finally { await c.query("set local role authenticated"); }
};
/** Run a step that may be refused, without aborting the transaction; "ok" or the error message. */
const attempt = async (c: Client, fn: () => Promise<unknown>): Promise<string> => {
  await c.query("savepoint attempt");
  try { await fn(); await c.query("release savepoint attempt"); return "ok"; } catch (e) { await c.query("rollback to savepoint attempt"); return (e as Error).message; }
};
const Q_COLS = "id, section_no, section_title, order_no, code, text, help_text, type, options, is_required, trigger_answer, parent_question_id, show_if_answer, code_of_ethics_ref, is_locked, copied_from";
const questionsOf = (c: Client, version: string) =>
  asOwner(c, async () => (await c.query(`select ${Q_COLS} from public.questions where version_id = $1 order by section_no, order_no`, [version])).rows as StoredQuestion[]);

describe("R33 certificates", () => {
  it("each declaration gets a certificate ID when it is filed", async () => {
    const ids = await as("Omkar Dhole", async (c) => {
      const a = await submitAnnual(c);
      const e = await rpc<{ declaration_id: string }>(c, "submit_declaration", await engagementRequest(c, f.atherAudit), JSON.stringify(ENGAGEMENT_NO), null, null);
      return asOwner(c, async () => (await c.query("select id, certificate_id from public.declarations where id = any($1) order by submitted_at", [[a.declaration_id, e.declaration_id]])).rows);
    });
    expect(ids[0].certificate_id).toMatch(/^CERT-\d{4}-A-\d{4}$/);
    expect(ids[1].certificate_id).toMatch(/^CERT-\d{4}-E-\d{4}-\d{2}$/);
  });

  it("the public certificate check is gone, and anonymous callers cannot read a certificate", async () => {
    const out = await as("Omkar Dhole", async (c) => {
      const a = await submitAnnual(c);
      const cert = (await c.query("select certificate_id from public.my_certificates() where declaration_id = $1", [a.declaration_id])).rows[0];
      expect(cert.certificate_id).toMatch(/^CERT-/);
      const gone = (await asOwner(c, async () => (await c.query("select to_regprocedure('public.verify_certificate(text)') as f")).rows[0].f)) === null;
      await c.query("set local role anon");
      await c.query("select set_config('request.jwt.claims', '{\"role\":\"anon\"}', true)");
      const blocked = await c.query("select public.certificate_view($1)", [a.declaration_id]).then(() => false, () => true);
      return { gone, blocked };
    });
    expect(out.gone).toBe(true);
    expect(out.blocked).toBe(true);
  });

  it("the person sees their own certificate; an unrelated colleague cannot", async () => {
    const r = await as("Omkar Dhole", async (c) => {
      const a = await submitAnnual(c);
      const mine = (await c.query("select certificate_id, status from public.my_certificates()")).rows;
      const own = await rpc<{ certificate_id: string }>(c, "certificate_view", a.declaration_id);
      await switchTo(c, f.ids["Aditya Sathe"]);
      const other = await c.query("select public.certificate_view($1) as v", [a.declaration_id]).then((x) => x.rows[0].v, (e: Error) => e.message);
      return { mine, own, other };
    });
    expect(r.mine).toHaveLength(1);
    expect(r.mine[0].status).toBe("cleared");
    expect(r.own.certificate_id).toBe(r.mine[0].certificate_id);
    expect(r.other === null || typeof r.other === "string").toBe(true);
  });

  it("a certificate ID cannot be changed once given", async () => {
    await expect(as("Omkar Dhole", async (c) => {
      const a = await submitAnnual(c);
      await asOwner(c, () => c.query("update public.declarations set certificate_id = 'CERT-FAKE' where id = $1", [a.declaration_id]));
    })).rejects.toThrow();
  });
});

describe("R31 questionnaire changes", () => {
  it("only the Admin or the Risk Partner can start a draft; a second start returns the same draft", async () => {
    await expect(as("Aditya Sathe", (c) => rpc(c, "start_questionnaire_draft", "engagement"))).rejects.toThrow(/Only the Admin or the Risk Partner/);
    await expect(as("Anjali Gokhale", (c) => rpc(c, "start_questionnaire_draft", "engagement"))).rejects.toThrow(/Only the Admin or the Risk Partner/);
    const r = await as("Neha Joshi", async (c) => {
      const a = await rpc<string>(c, "start_questionnaire_draft", "engagement");
      const b = await rpc<string>(c, "start_questionnaire_draft", "engagement");
      const draft = await questionsOf(c, a);
      const pub = await asOwner(c, async () => (await c.query("select q.id from public.questions q join public.questionnaire_versions v on v.id = q.version_id join public.questionnaires n on n.id = v.questionnaire_id where n.kind = 'engagement' and v.status = 'published'")).rows);
      return { a, b, draft, pub };
    });
    expect(r.b).toBe(r.a);
    expect(r.draft).toHaveLength(r.pub.length);
    expect(r.draft.every((q) => q.copied_from)).toBe(true);
    // Follow-ups point to the copied parent, not the published one.
    const ids = new Set(r.draft.map((q) => q.id));
    expect(r.draft.filter((q) => q.parent_question_id).every((q) => ids.has(q.parent_question_id!))).toBe(true);
  });

  it("a published version's questions cannot be edited or deleted", async () => {
    await expect(as("Neha Joshi", (c) => asOwner(c, () => c.query(
      `update public.questions set text = 'Changed' where version_id = (select v.id from public.questionnaire_versions v
         join public.questionnaires n on n.id = v.questionnaire_id where n.kind = 'engagement' and v.status = 'published')`)))).rejects.toThrow();
    await expect(as("Neha Joshi", (c) => asOwner(c, () => c.query(
      `delete from public.questions where version_id = (select v.id from public.questionnaire_versions v
         join public.questionnaires n on n.id = v.questionnaire_id where n.kind = 'engagement' and v.status = 'published')`)))).rejects.toThrow();
  });

  /** As the Admin: draft engagement v2 with question 1 reworded and one question added, then submit it. */
  async function draftAndSubmit(c: Client, requires: boolean): Promise<string> {
    const v = await rpc<string>(c, "start_questionnaire_draft", "engagement");
    const sections = toDraft(await questionsOf(c, v));
    sections[0].questions[0].text += " (including close family)";
    sections[0].questions.push({ ...sections[0].questions[0], key: "new1", copied_from: null, text: "Is there anything else the Engagement Partner should know?", children: [] });
    await rpc(c, "save_questionnaire_draft", v, JSON.stringify(toPayload(sections)), requires, "Reworded 1.1 and added a catch-all question.");
    await rpc(c, "submit_questionnaire_version", v);
    return v;
  }

  it("the Admin saves and submits; the Risk Partner is emailed; only the Risk Partner can approve", async () => {
    const r = await as("Neha Joshi", async (c) => {
      const v = await draftAndSubmit(c, false);
      const status = await asOwner(c, async () => (await c.query("select status, change_note from public.questionnaire_versions where id = $1", [v])).rows[0]);
      const mails = await asOwner(c, async () => (await c.query("select to_addresses from public.email_log where template = 'questionnaire_approval'")).rows);
      const adminApprove = await attempt(c, () => rpc(c, "approve_questionnaire_version", v, "ok"));
      await switchTo(c, f.ids["Anjali Gokhale"]);
      const partnerApprove = await attempt(c, () => rpc(c, "approve_questionnaire_version", v, "ok"));
      const editAfterSubmit = await attempt(c, () => rpc(c, "save_questionnaire_draft", v, "[]", false, ""));
      return { status, mails, adminApprove, partnerApprove, editAfterSubmit };
    });
    expect(r.status).toEqual({ status: "pending_approval", change_note: "Reworded 1.1 and added a catch-all question." });
    expect(r.mails).toHaveLength(1);
    expect(r.adminApprove).toMatch(/Only the Risk Partner/);
    expect(r.partnerApprove).toMatch(/Only the Risk Partner/);
    expect(r.editAfterSubmit).not.toBe("ok");
  });

  it("the Risk Partner must give a reason to send a version back, and it returns to draft", async () => {
    const r = await as("Neha Joshi", async (c) => {
      const v = await draftAndSubmit(c, false);
      await switchTo(c, f.ids["Meera Kulkarni"]);
      const noReason = await attempt(c, () => rpc(c, "send_back_questionnaire_version", v, "no"));
      await rpc(c, "send_back_questionnaire_version", v, "Please keep the old wording of 1.1.");
      return { noReason, row: await asOwner(c, async () => (await c.query("select status, review_note from public.questionnaire_versions where id = $1", [v])).rows[0]) };
    });
    expect(r.noReason).toMatch(/Explain what needs to change/);
    expect(r.row).toEqual({ status: "draft", review_note: "Please keep the old wording of 1.1." });
  });

  it("approving publishes the new version, retires the old one and, if asked, requests re-declarations", async () => {
    const r = await as("Neha Joshi", async (c) => {
      const v = await draftAndSubmit(c, true);
      await switchTo(c, f.ids["Meera Kulkarni"]);
      const before = await asOwner(c, async () => Number((await c.query("select count(*) n from public.declaration_requests where kind = 'engagement'")).rows[0].n));
      const asked = await rpc<number>(c, "approve_questionnaire_version", v, "Agreed.");
      return asOwner(c, async () => ({
        asked, before,
        after: Number((await c.query("select count(*) n from public.declaration_requests where kind = 'engagement'")).rows[0].n),
        versions: (await c.query(`select v.version_no, v.status from public.questionnaire_versions v join public.questionnaires n on n.id = v.questionnaire_id
                                  where n.kind = 'engagement' order by v.version_no`)).rows,
        approvedBy: (await c.query("select approved_by from public.questionnaire_versions where id = $1", [v])).rows[0].approved_by,
        decided: (await c.query("select count(*) n from public.email_log where template = 'questionnaire_decision'")).rows[0].n,
      }));
    });
    expect(r.versions).toEqual([{ version_no: 1, status: "retired" }, { version_no: 2, status: "published" }]);
    expect(r.approvedBy).toBe(f.ids["Meera Kulkarni"]);
    expect(r.asked).toBeGreaterThan(0);
    expect(r.after).toBeGreaterThan(r.before);
    expect(Number(r.decided)).toBe(1);
  });

  it("the Risk Partner cannot approve a version they submitted themselves", async () => {
    const msg = await as("Meera Kulkarni", async (c) => {
      const v = await draftAndSubmit(c, false);
      return rpc(c, "approve_questionnaire_version", v, "").then(() => "approved", (e: Error) => e.message);
    });
    expect(msg).toMatch(/another Risk Partner/);
  });
});

describe("audit log hash chain", () => {
  it("every entry is chained, and the check passes for the Admin and the Risk Partner only", async () => {
    const r = await as("Neha Joshi", async (c) => {
      const ok = await rpc<{ ok: boolean; checked: number }>(c, "audit_chain_check");
      const unchained = await asOwner(c, async () => Number((await c.query("select count(*) n from public.audit_log where chain_no is null or row_hash is null")).rows[0].n));
      await switchTo(c, f.ids["Meera Kulkarni"]);
      const rp = await rpc<{ ok: boolean }>(c, "audit_chain_check");
      await switchTo(c, f.ids["Anjali Gokhale"]);
      const partner = await attempt(c, () => rpc(c, "audit_chain_check"));
      return { ok, unchained, rp, partner };
    });
    expect(r.ok.ok).toBe(true);
    expect(r.ok.checked).toBeGreaterThan(0);
    expect(r.unchained).toBe(0);
    expect(r.rp.ok).toBe(true);
    expect(r.partner).toMatch(/Only the Admin or the Risk Partner/);
  });

  it("an entry changed behind the system's back breaks the chain", async () => {
    const r = await as("Neha Joshi", async (c) => {
      const id = await asOwner(c, async () => {
        await c.query("alter table public.audit_log disable trigger audit_log_no_update_delete");
        const x = (await c.query("select id from public.audit_log order by chain_no limit 1 offset 3")).rows[0].id;
        await c.query(`update public.audit_log set after = '{"tampered": true}' where id = $1`, [x]);
        await c.query("alter table public.audit_log enable trigger audit_log_no_update_delete");
        return x;
      });
      return { id, check: await rpc<{ ok: boolean; broken_at: number }>(c, "audit_chain_check") };
    });
    expect(r.check.ok).toBe(false);
    expect(String(r.check.broken_at)).toBe(String(r.id));
  });
});

describe("reports", () => {
  it("the Admin sees the whole firm; a partner only engagements they lead; staff cannot run reports", async () => {
    const r = await as("Neha Joshi", async (c) => {
      const fy = (await c.query("select private.current_fy() fy")).rows[0].fy;
      const admin = await rpc<{ annual: unknown[]; engagements: unknown[] }>(c, "report_compliance", fy, null, null);
      await switchTo(c, f.ids["Anjali Gokhale"]);
      const lead = await rpc<{ annual: unknown[]; engagements: { code: string }[] }>(c, "report_compliance", fy, null, null);
      await switchTo(c, f.ids["Rohit Bapat"]);
      const other = await rpc<{ annual: unknown[]; engagements: unknown[] }>(c, "report_compliance", fy, null, null);
      const pack = await attempt(c, () => rpc(c, "engagement_pack", f.atherAudit));
      await switchTo(c, f.ids["Aditya Sathe"]);
      const staff = await attempt(c, () => rpc(c, "report_compliance", fy, null, null));
      return { admin, lead, other, pack, staff };
    });
    expect(r.admin.annual.length).toBeGreaterThanOrEqual(10);
    expect(r.admin.engagements.length).toBeGreaterThanOrEqual(r.lead.engagements.length);
    expect(r.lead.engagements).toHaveLength(4);
    expect(new Set(r.lead.engagements.map((e) => e.code)).size).toBe(1);
    expect(r.lead.annual).toHaveLength(4);
    expect(r.other.engagements).toHaveLength(0);
    expect(r.other.annual).toHaveLength(0);
    expect(r.pack).toMatch(/cannot report on this engagement/);
    expect(r.staff).toMatch(/Only the Admin and partners/);
  });

  it("the engagement pack lists the team, their declarations and certificate IDs", async () => {
    const pack = await as("Omkar Dhole", async (c) => {
      await submitAnnual(c);
      await rpc(c, "submit_declaration", await engagementRequest(c, f.atherAudit), JSON.stringify(ENGAGEMENT_NO), null, null);
      await switchTo(c, f.ids["Anjali Gokhale"]);
      return rpc<{ team: { name: string; certificate_id: string | null }[]; engagement: { engagement_partner: string } }>(c, "engagement_pack", f.atherAudit);
    });
    expect(pack.engagement.engagement_partner).toBe("Anjali Gokhale");
    expect(pack.team).toHaveLength(4);
    expect(pack.team.find((m) => m.name === "Omkar Dhole")?.certificate_id).toMatch(/^CERT-/);
  });

  it("every export is logged, staff cannot log exports, and the log cannot be edited", async () => {
    const r = await as("Neha Joshi", async (c) => {
      await rpc(c, "log_report_export", "compliance_register", JSON.stringify({ fy: "FY 2026-27" }), "FY 2026-27 · all partners");
      const rows = (await c.query("select report, summary, by_user from public.report_exports")).rows;
      const edit = await attempt(c, () => asOwner(c, () => c.query("update public.report_exports set summary = 'x'")));
      await switchTo(c, f.ids["Aditya Sathe"]);
      const staff = await attempt(c, () => rpc(c, "log_report_export", "compliance_register", "{}", "x"));
      return { rows, edit, staff };
    });
    expect(r.rows).toEqual([{ report: "compliance_register", summary: "FY 2026-27 · all partners", by_user: f.ids["Neha Joshi"] }]);
    expect(r.edit).not.toBe("ok");
    expect(r.staff).toMatch(/Only the Admin and partners/);
  });
});

describe("reminders from the dashboard", () => {
  it("a manager on the engagement can remind a team member; an unrelated person cannot", async () => {
    const r = await as("Sameer Patwardhan", async (c) => {
      const req = await asOwner(c, async () => (await c.query("select id from public.declaration_requests where user_id = $1 and engagement_id = $2", [f.ids["Kavya Iyer"], f.atherAudit])).rows[0].id);
      const sent = await rpc<boolean>(c, "remind_request", req);
      const again = await rpc<boolean>(c, "remind_request", req);
      await switchTo(c, f.ids["Rohit Bapat"]);
      const other = await attempt(c, () => rpc(c, "remind_request", req));
      return { sent, again, other };
    });
    expect(r.sent).toBe(true);
    expect(r.again).toBe(false);
    expect(r.other).toMatch(/only remind people on the teams you lead/);
  });
});
