import "server-only";
import { createClient } from "@/lib/supabase/server";
import type { Answers, Question } from "@/lib/rules/questionnaire";
import type { RequestKind, RequestState } from "@/lib/rules/declarations";

export interface MyRequest {
  id: string; kind: RequestKind; fy: string; due_on: string | null; req_status: string; state: RequestState;
  engagement_id: string | null; engagement_code: string | null; engagement_title: string | null; engagement_status: string | null;
  client_name: string | null; version_no: number | null; submitted_at: string | null; declaration_id: string | null;
  declarations: number; created_at: string; has_draft: boolean; draft_answers: Answers | null;
}

/** The signed-in person's declaration requests (newest first), with their state. */
export async function loadMyRequests(): Promise<MyRequest[]> {
  const supabase = await createClient();
  const { data } = await supabase.rpc("my_requests");
  return (data ?? []) as MyRequest[];
}

/** Questions of a questionnaire version, with each follow-up's parent code. */
export async function loadQuestions(versionId: string): Promise<Question[]> {
  const supabase = await createClient();
  const { data } = await supabase.from("questions")
    .select("id, section_no, section_title, order_no, code, text, help_text, type, options, is_required, trigger_answer, parent_question_id, show_if_answer, code_of_ethics_ref, is_locked")
    .eq("version_id", versionId).order("section_no").order("order_no");
  const rows = (data ?? []) as (Omit<Question, "parent_code"> & { parent_question_id: string | null })[];
  const codeOf = new Map(rows.map((r) => [r.id, r.code]));
  return rows.map(({ parent_question_id, ...r }) => ({ ...r, parent_code: parent_question_id ? codeOf.get(parent_question_id) ?? null : null }));
}

export interface DeclarationView {
  declaration: { id: string; submitted_at: string; sha256: string; has_conflict: boolean; ip_address: string | null };
  request: { id: string; kind: RequestKind; fy: string };
  person: { id: string; name: string; designation: string | null; email: string };
  engagement: { code: string; title: string; client: string } | null;
  client: string | null;
  version: { version_no: number; title: string } | null;
  answers: { code: string; section_no: number; section: string; type: string; text: string; answer: unknown; comment: string | null; ref: string | null; trigger: string | null }[];
  holdings: { holder: string; isin: string; company_name: string; quantity: number; as_of: string }[] | null;
  holdings_count: number | null;
}

export async function loadDeclaration(id: string): Promise<DeclarationView | null> {
  const supabase = await createClient();
  const { data, error } = await supabase.rpc("declaration_view", { p_declaration: id });
  if (error || !data) return null;
  return data as DeclarationView;
}

/**
 * Where a submitted declaration stands today (certificate_status in the database): it can be
 * "No conflict declared" when submitted and still be "Re-check required" now, because the person
 * changed their holdings or annual answers afterwards (R8). Also the re-check reason, if any.
 */
export async function loadDeclarationStatusNow(id: string, requestId: string): Promise<{ status: string | null; recheckSince: string | null; recheckReason: string | null }> {
  const supabase = await createClient();
  const [{ data: cert }, { data: req }] = await Promise.all([
    supabase.rpc("certificate_view", { p_declaration: id }),
    supabase.from("declaration_requests").select("recheck_since, recheck_reason").eq("id", requestId).maybeSingle(),
  ]);
  return {
    status: (cert as { status_now?: string } | null)?.status_now ?? null,
    recheckSince: req?.recheck_since ?? null,
    recheckReason: req?.recheck_reason ?? null,
  };
}

/**
 * Answers of a submitted declaration in the form the questionnaire edits, including the
 * client each trigger answer concerned ("Client concerned: …" is kept as the answer's comment).
 */
export function answersOf(view: DeclarationView, clients: { id: string; name: string }[]): Answers {
  const out: Answers = {};
  for (const a of view.answers) {
    out[a.code] = a.answer;
    const name = a.comment?.startsWith("Client concerned: ") ? a.comment.slice("Client concerned: ".length) : null;
    const id = name ? clients.find((c) => c.name === name)?.id : undefined;
    if (id) out[`${a.code}.client`] = id;
  }
  return out;
}

export interface HoldingRow {
  id: string; holder: "self" | "spouse" | "dependant"; isin: string; company_name: string; quantity: number; as_of: string;
  status: "held" | "divested"; source: string; updated_at: string; sold_on: string | null; sold_quantity: number | null;
  proof_path: string | null; divestment_status: "submitted" | "verified" | null;
}

export async function loadMyHoldings(userId: string): Promise<HoldingRow[]> {
  const supabase = await createClient();
  const { data } = await supabase.from("holdings")
    .select("id, holder, isin, company_name, quantity, as_of, status, source, updated_at, sold_on, sold_quantity, proof_path, divestment_status")
    .eq("user_id", userId).order("status").order("company_name");
  return (data ?? []) as HoldingRow[];
}

export const HOLDER_LABEL: Record<string, string> = { self: "Self", spouse: "Spouse", dependant: "Dependant" };

/** "25", "1,250" (Indian grouping), decimals kept. */
export const fmtQty = (n: number | string) => Number(n).toLocaleString("en-IN", { maximumFractionDigits: 2 });

export interface HoldingFlag { clients: string[]; conflict: { id: string; status: string } | null }

/** Which holdings match an active audit client, and the conflict raised for each (screen S07 "Flag"). */
export async function holdingFlags(userId: string, isins: string[]): Promise<Map<string, HoldingFlag>> {
  const out = new Map<string, HoldingFlag>();
  if (isins.length === 0) return out;
  const supabase = await createClient();
  const [matches, conflicts] = await Promise.all([
    supabase.from("client_isins").select("isin, clients!inner(name, status)").in("isin", isins).eq("clients.status", "active"),
    supabase.from("conflicts").select("id, isin, status, opened_on").eq("user_id", userId).eq("source", "holding").in("isin", isins)
      .order("opened_on", { ascending: false }),
  ]);
  for (const m of (matches.data ?? []) as unknown as { isin: string; clients: { name: string } }[]) {
    const f = out.get(m.isin) ?? { clients: [], conflict: null };
    f.clients.push(m.clients.name);
    out.set(m.isin, f);
  }
  for (const k of (conflicts.data ?? []) as { id: string; isin: string; status: string }[]) {
    const f = out.get(k.isin);
    if (f && !f.conflict) f.conflict = { id: k.id, status: k.status };
  }
  return out;
}

export interface MyEngagement {
  id: string; code: string; title: string; period: string; status: string; client_name: string; engagement_role: string;
  ep_name: string; member_status: string; access: "granted" | "override" | "blocked" | "not_member";
}

export async function loadMyEngagements(): Promise<MyEngagement[]> {
  const supabase = await createClient();
  const { data } = await supabase.rpc("my_engagements");
  return (data ?? []) as MyEngagement[];
}

/** Progress of an unfinished request ("2 of 6 sections done") from its draft answers. */
export async function publishedQuestions(): Promise<Record<string, Question[]>> {
  const supabase = await createClient();
  const { data } = await supabase.from("questionnaire_versions")
    .select("id, status, questionnaires!inner(kind)").eq("status", "published");
  const out: Record<string, Question[]> = {};
  await Promise.all(((data ?? []) as unknown as { id: string; questionnaires: { kind: string } }[]).map(async (v) => {
    out[v.questionnaires.kind] = await loadQuestions(v.id);
  }));
  return out;
}
