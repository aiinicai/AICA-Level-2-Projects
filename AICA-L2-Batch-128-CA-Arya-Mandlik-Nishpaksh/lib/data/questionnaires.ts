import "server-only";
import { createClient } from "@/lib/supabase/server";
import type { StoredQuestion } from "@/lib/rules/questionnaire-admin";

export interface VersionRow {
  id: string; questionnaire_id: string; version_no: number; status: string; published_on: string | null; created_at: string;
  requires_redeclaration: boolean; change_note: string | null; submitted_at: string | null; reviewed_at: string | null;
  review_note: string | null; drafted_by: string | null; submitted_by: string | null; reviewed_by: string | null; approved_by: string | null;
}

const Q_COLS = "id, section_no, section_title, order_no, code, text, help_text, type, options, is_required, trigger_answer, parent_question_id, show_if_answer, code_of_ethics_ref, is_locked, copied_from";

/** One version, its questionnaire, its questions, and the version it is compared with. */
export async function loadVersion(id: string) {
  const supabase = await createClient();
  const { data: v } = await supabase.from("questionnaire_versions")
    .select("id, questionnaire_id, version_no, status, published_on, created_at, requires_redeclaration, change_note, submitted_at, reviewed_at, review_note, drafted_by, submitted_by, reviewed_by, approved_by")
    .eq("id", id).maybeSingle();
  if (!v) return null;
  const version = v as VersionRow;
  const [{ data: qn }, { data: qs }, { data: siblings }] = await Promise.all([
    supabase.from("questionnaires").select("id, kind, title").eq("id", version.questionnaire_id).single(),
    supabase.from("questions").select(Q_COLS).eq("version_id", id).order("section_no").order("order_no"),
    supabase.from("questionnaire_versions").select("id, version_no, status, published_on").eq("questionnaire_id", version.questionnaire_id).order("version_no"),
  ]);
  const sibs = (siblings ?? []) as { id: string; version_no: number; status: string; published_on: string | null }[];
  // A draft or pending version is compared with the published one; a published or retired one with the version before it.
  const base = version.status === "draft" || version.status === "pending_approval"
    ? sibs.find((s) => s.status === "published") ?? null
    : [...sibs].reverse().find((s) => s.version_no < version.version_no) ?? null;
  const { data: baseQs } = base
    ? await supabase.from("questions").select(Q_COLS).eq("version_id", base.id).order("section_no").order("order_no")
    : { data: [] };
  const ids = [version.drafted_by, version.submitted_by, version.reviewed_by, version.approved_by].filter(Boolean) as string[];
  const { data: people } = ids.length ? await supabase.from("profiles").select("id, full_name").in("id", ids) : { data: [] };
  const name = (pid: string | null) => (people ?? []).find((p) => p.id === pid)?.full_name ?? null;
  return {
    version, questionnaire: qn as { id: string; kind: string; title: string },
    questions: (qs ?? []) as StoredQuestion[], base, baseQuestions: (baseQs ?? []) as StoredQuestion[], versions: sibs,
    names: { drafted: name(version.drafted_by), submitted: name(version.submitted_by), reviewed: name(version.reviewed_by) },
  };
}
