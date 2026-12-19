/**
 * A small demo firm for the Phase 2 rule tests (R17–R26): people with every role and
 * flag, engagement types, a client group (Indrayani Motors parent + Components
 * subsidiary), Ather Energy and Kalyani Agro, an active Statutory Audit of Indrayani
 * Motors for the current FY, Aditya's open conflict on Ather, and the prospect
 * questionnaire. Everything is written as the database owner.
 */
import type { Client } from "pg";
import { financialYearLabel } from "@/lib/rules/financial-year";
import { addPeople, createTestDb, type TestDb } from "./helpers";

export const FY = financialYearLabel(new Date());

export interface Firm {
  db: TestDb;
  ids: Record<string, string>;
  clients: Record<string, string>;
  types: Record<string, number>;
  motorsAudit: string;
}

export async function createFirm(): Promise<Firm> {
  const db = await createTestDb();
  const ids = await addPeople(db, [
    { name: "Neha Joshi", firm_role: "admin" },
    { name: "Vikram Deshpande", firm_role: "partner", is_managing_partner: true },
    { name: "Meera Kulkarni", firm_role: "partner", is_risk_partner: true },
    { name: "Rohit Bapat", firm_role: "partner", is_eqcr_eligible: true },
    { name: "Anjali Gokhale", firm_role: "partner" },
    { name: "Sunil Ketkar", firm_role: "partner", is_eqcr_eligible: true },
    { name: "Sameer Patwardhan", firm_role: "manager" },
    { name: "Aditya Sathe", firm_role: "staff" },
    { name: "Kavya Iyer", firm_role: "staff" },
    { name: "Omkar Dhole", firm_role: "staff" },
  ]);
  const o = db.owner;

  await o.query(`insert into public.settings (key, value) values
    ('financial_year', '{"start_month": 4}'), ('due_days', '{"new_joiner": 7, "engagement": 3, "prospect": 7}')`);

  const types: Record<string, number> = {};
  for (const [name, prohibited, audit] of [
    ["Statutory Audit", false, true], ["Limited Review", false, true], ["Tax Audit", false, false],
    ["Accounting Outsourcing", true, false], ["Internal Audit", true, false],
  ] as const) {
    const { rows } = await o.query(
      `insert into public.engagement_types (name, is_assurance, is_prohibited_nas_for_audit_clients, is_statutory_audit)
       values ($1, $2, $3, $4) returning id`, [name, audit, prohibited, audit]);
    types[name] = rows[0].id;
  }

  await o.query(`insert into public.isin_master (isin, company_name, symbol) values
    ('INE0LEZ01016', 'Ather Energy Limited', 'ATHERENERG'), ('INE0IM101013', 'Indrayani Motors Limited', 'INDRAYANI'),
    ('INE0PV101018', 'Pavana Textiles Limited', 'PAVANATEX')`);
  const { rows: g } = await o.query(`insert into public.client_groups (name) values ('Indrayani group') returning id`);

  const clients: Record<string, string> = {};
  const addClient = async (name: string, cin: string, pan: string, pie: boolean, group: string | null, rel: string | null) => {
    const { rows } = await o.query(
      `insert into public.clients (name, cin, pan, is_listed, is_pie, status, group_id, group_relation, created_by)
       values ($1, $2, $3, $4, $4, 'active', $5, $6, $7) returning id`,
      [name, cin, pan, pie, group, rel, ids["Neha Joshi"]]);
    clients[name] = rows[0].id;
  };
  await addClient("Ather Energy Ltd", "L40100KA2013PLC0XXXX1", "AAJCA0000A", true, null, null);
  await addClient("Indrayani Motors Ltd", "L34100MH1998PLC0XXXX2", "AAACI0000X", true, g[0].id, "parent");
  await addClient("Indrayani Components Pvt Ltd", "U34300MH2006PTC0XXXX3", "AABCI0000C", false, g[0].id, "subsidiary");
  await addClient("Kalyani Agro Foods Pvt Ltd", "U15100MH2010PTC0XXXX4", "AADCK0000F", false, null, null);
  await addClient("Pavana Textiles Ltd", "L17110MH1985PLC0XXXX5", "AAACP0000T", false, null, null);
  await o.query(`insert into public.client_isins values ($1, 'INE0LEZ01016'), ($2, 'INE0IM101013')`,
    [clients["Ather Energy Ltd"], clients["Indrayani Motors Ltd"]]);

  const { rows: e } = await o.query(
    `insert into public.engagements (client_id, type_id, period, title, engagement_partner_id, status, created_by)
     values ($1, $2, $3, 'Statutory Audit', $4, 'active', $4) returning id`,
    [clients["Indrayani Motors Ltd"], types["Statutory Audit"], FY, ids["Vikram Deshpande"]]);
  await o.query(`insert into public.engagement_members (engagement_id, user_id, engagement_role) values ($1, $2, 'engagement_partner')`,
    [e[0].id, ids["Vikram Deshpande"]]);

  // Aditya holds Ather Energy shares: open conflict on Ather.
  await o.query(`insert into public.conflicts (user_id, client_id, source, isin, status)
                 values ($1, $2, 'holding', 'INE0LEZ01016', 'pending_review')`, [ids["Aditya Sathe"], clients["Ather Energy Ltd"]]);

  // Prospect questionnaire v1 (published).
  await o.query(`insert into public.questionnaires (kind, title) values ('prospect', 'Prospect independence declaration')`);
  const { rows: v } = await o.query(`insert into public.questionnaire_versions (questionnaire_id, version_no, status)
    select id, 1, 'published' from public.questionnaires where kind = 'prospect' returning id`);
  await o.query(`insert into public.questions (version_id, section_no, section_title, order_no, code, text, type, trigger_answer, is_required, show_if_answer) values
    ($1, 1, 'Interests', 1, '1.1', 'Financial interest?', 'yes_no_na', 'yes', true, null),
    ($1, 1, 'Interests', 2, '1.2', 'Family relationship?', 'yes_no_na', 'yes', true, null),
    ($1, 1, 'Interests', 3, '1.2.a', 'Give details', 'long_text', null, true, 'yes'),
    ($1, 2, 'Undertaking', 4, '2.1', 'I undertake…', 'undertaking', null, true, null),
    ($1, 2, 'Undertaking', 5, '2.2', 'I affirm…', 'affirmation', null, true, null)`, [v[0].id]);
  await o.query(`update public.questions c set parent_question_id = p.id from public.questions p
                 where c.code = '1.2.a' and p.code = '1.2' and p.version_id = c.version_id`);

  return { db, ids, clients, types, motorsAudit: e[0].id };
}

/** Call a database function and return its single value. */
export async function rpc<T = unknown>(c: Client, fn: string, ...args: unknown[]): Promise<T> {
  const params = args.map((_, i) => `$${i + 1}`).join(", ");
  const { rows } = await c.query(`select public.${fn}(${params}) as v`, args);
  return rows[0].v as T;
}

export const NO_CONFLICT = { "1.1": "no", "1.2": "no", "2.1": true, "2.2": true };
export const FAMILY_CONFLICT = { "1.1": "no", "1.2": "yes", "1.2.a": "Brother-in-law is the CFO.", "2.1": true, "2.2": true };
