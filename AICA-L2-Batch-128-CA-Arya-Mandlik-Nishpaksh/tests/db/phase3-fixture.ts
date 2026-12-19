/**
 * Phase 3 test firm: the Phase 2 firm plus the real annual and engagement questionnaires
 * (scripts/seed/questionnaires.ts), and helpers to answer them.
 */
import type { Client } from "pg";
import { ANNUAL_V1, ENGAGEMENT_V1, type SeedQuestion } from "@/scripts/seed/questionnaires";
import { createFirm, rpc, type Firm } from "./firm-fixture";

async function addQuestionnaire(c: Client, kind: string, title: string, questions: SeedQuestion[]) {
  await c.query(`insert into public.questionnaires (kind, title) values ($1, $2) on conflict (kind) do nothing`, [kind, title]);
  const { rows } = await c.query(
    `insert into public.questionnaire_versions (questionnaire_id, version_no, status)
     select id, 1, 'published' from public.questionnaires where kind = $1 returning id`, [kind]);
  const ver = rows[0].id;
  for (const [i, x] of questions.entries()) {
    await c.query(
      `insert into public.questions (version_id, section_no, section_title, order_no, code, text, help_text, type, options,
         is_required, trigger_answer, show_if_answer, code_of_ethics_ref, is_locked)
       values ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12, $13, $14)`,
      [ver, x.section_no, x.section_title, i + 1, x.code, x.text, x.help_text ?? null, x.type,
        x.options ? JSON.stringify(x.options) : null, x.is_required ?? true, x.trigger_answer ?? null, x.show_if ?? null,
        x.ref ?? null, !!x.is_locked]);
  }
  await c.query(
    `update public.questions c set parent_question_id = p.id
     from public.questions p where c.version_id = $1 and p.version_id = $1
       and p.code = regexp_replace(c.code, '\\.[a-z]$', '') and c.code ~ '\\.[a-z]$'`, [ver]);
}

/** Every Yes/No question answered No, dates filled, undertaking and affirmation ticked. */
export function allNo(questions: SeedQuestion[], extra: Record<string, unknown> = {}): Record<string, unknown> {
  const a: Record<string, unknown> = {};
  for (const q of questions) {
    if (q.parent) continue;
    if (q.type === "yes_no_na") a[q.code] = "no";
    if (q.type === "date") a[q.code] = "2026-03-31";
    if (q.type === "undertaking" || q.type === "affirmation") a[q.code] = true;
  }
  return { ...a, ...extra };
}

export const ANNUAL_NO = allNo(ANNUAL_V1);
export const ENGAGEMENT_NO = allNo(ENGAGEMENT_V1);

export interface Phase3Firm extends Firm {
  /** Active Statutory Audit of Ather Energy (EP Anjali) with Omkar and Kavya on the team. */
  atherAudit: string;
}

export async function createPhase3Firm(): Promise<Phase3Firm> {
  const f = await createFirm();
  const o = f.db.owner;
  await addQuestionnaire(o, "annual", "Annual independence declaration", ANNUAL_V1);
  await addQuestionnaire(o, "engagement", "Engagement independence declaration", ENGAGEMENT_V1);
  await o.query(`update public.settings set value = '{"new_joiner": 7, "engagement": 3, "prospect": 7}' where key = 'due_days'`);
  const { rows } = await o.query(
    `insert into public.engagements (client_id, type_id, period, title, engagement_partner_id, status, created_by)
     values ($1, $2, $3, 'Statutory Audit', $4, 'active', $4) returning id`,
    [f.clients["Ather Energy Ltd"], f.types["Statutory Audit"], (await o.query("select private.current_fy() as fy")).rows[0].fy,
      f.ids["Anjali Gokhale"]]);
  const e = rows[0].id;
  for (const [who, role] of [["Anjali Gokhale", "engagement_partner"], ["Omkar Dhole", "senior"], ["Kavya Iyer", "senior"], ["Sameer Patwardhan", "manager"]]) {
    await o.query(`insert into public.engagement_members (engagement_id, user_id, engagement_role) values ($1, $2, $3)`, [e, f.ids[who], role]);
  }
  return { ...f, atherAudit: e };
}

/** As `who`: make sure an annual request exists, then submit it with all-No answers. */
export async function submitAnnual(c: Client, extra: Record<string, unknown> = {}): Promise<{ declaration_id: string; has_conflict: boolean }> {
  const id = await rpc<string>(c, "start_annual_declaration");
  return rpc(c, "submit_declaration", id, JSON.stringify({ ...ANNUAL_NO, ...extra }), null, "10.1.2.3");
}

/** As the signed-in person: their pending (or latest) engagement request for an engagement. */
export async function engagementRequest(c: Client, engagement: string): Promise<string> {
  const { rows } = await c.query(
    `select id from public.declaration_requests where engagement_id = $1 and user_id = auth.uid() and kind = 'engagement'
       and status <> 'cancelled' order by created_at desc limit 1`, [engagement]);
  return rows[0]?.id;
}

/** Owner-level: issue an engagement request for a member. */
export async function issueEngagementRequest(f: Firm, engagement: string, who: string): Promise<string> {
  const { rows } = await f.db.owner.query(
    `insert into public.declaration_requests (kind, user_id, engagement_id, client_id, fy, due_on)
     select 'engagement', $2, g.id, g.client_id, g.period, current_date + 3 from public.engagements g where g.id = $1 returning id`,
    [engagement, f.ids[who]]);
  return rows[0].id;
}
