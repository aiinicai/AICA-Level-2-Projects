import "server-only";
import { createClient } from "@/lib/supabase/server";
import { daysUntil } from "@/lib/rules/declarations";

/**
 * Data behind the dashboards (S03, S04). Row-Level Security decides what each person sees:
 * the Admin and Risk Partner see the whole firm; a partner or manager sees their own teams.
 */

export interface OverdueRow {
  id: string;
  kind: string;
  fy: string;
  due_on: string;
  last_reminded_on: string | null;
  escalation_level: number;
  user_id: string;
  name: string;
  designation: string | null;
  office: string | null;
  engagement_id: string | null;
  engagement_code: string | null;
  client_name: string | null;
  days: number;
}

/** Pending requests past their due date, oldest first, for active people the caller may see. */
export async function loadOverdue(): Promise<OverdueRow[]> {
  const supabase = await createClient();
  const today = new Date(Date.now() + 330 * 60_000).toISOString().slice(0, 10);
  const { data } = await supabase.from("declaration_requests")
    .select("id, kind, fy, due_on, last_reminded_on, escalation_level, user_id, engagement_id, client_id, profiles!declaration_requests_user_id_fkey(full_name, designation, office, status), engagements(code, clients(name)), clients(name)")
    .eq("status", "pending").lt("due_on", today).order("due_on").limit(500);
  type Raw = {
    id: string; kind: string; fy: string; due_on: string; last_reminded_on: string | null; escalation_level: number; user_id: string;
    engagement_id: string | null; client_id: string | null;
    profiles: { full_name: string; designation: string | null; office: string | null; status: string } | null;
    engagements: { code: string; clients: { name: string } | null } | null;
    clients: { name: string } | null;
  };
  return ((data ?? []) as unknown as Raw[])
    .filter((r) => r.profiles?.status === "active")
    .map((r) => ({
      id: r.id, kind: r.kind, fy: r.fy, due_on: r.due_on, last_reminded_on: r.last_reminded_on, escalation_level: r.escalation_level,
      user_id: r.user_id, name: r.profiles!.full_name, designation: r.profiles!.designation, office: r.profiles!.office,
      engagement_id: r.engagement_id, engagement_code: r.engagements?.code ?? null,
      client_name: r.engagements?.clients?.name ?? r.clients?.name ?? null, days: -daysUntil(r.due_on),
    }));
}

/** "Annual declaration", "Engagement declaration", … and the line under it on the dashboard. */
export function requestTitle(r: Pick<OverdueRow, "kind">): string {
  return { annual: "Annual declaration", new_joiner: "New joiner declaration", engagement: "Engagement declaration",
    change: "Declaration update", prospect: "Prospect declaration" }[r.kind] ?? "Declaration";
}

export function requestSub(r: Pick<OverdueRow, "kind" | "fy" | "engagement_code" | "client_name" | "escalation_level">): string {
  const base = r.kind === "engagement" ? `${r.engagement_code ?? ""} ${r.client_name ?? ""}`.trim()
    : r.kind === "prospect" ? `${r.client_name ?? ""} (prospect)` : r.fy;
  const esc = r.escalation_level >= 2 ? " · escalated to Risk Partner" : r.escalation_level === 1 ? " · escalated to Engagement Partner" : "";
  return base + esc;
}

export interface PendingVersion {
  id: string; version_no: number; kind: string; title: string; submitted_at: string | null; submitted_by: string | null;
  replaces: number | null;
}

/** Questionnaire versions awaiting the Risk Partner's approval. */
export async function loadPendingVersions(): Promise<PendingVersion[]> {
  const supabase = await createClient();
  const { data } = await supabase.from("questionnaire_versions")
    .select("id, version_no, submitted_at, submitted_by, questionnaire_id, questionnaires(kind, title), submitter:profiles!questionnaire_versions_submitted_by_fkey(full_name)")
    .eq("status", "pending_approval").order("submitted_at");
  const { data: pub } = await supabase.from("questionnaire_versions").select("questionnaire_id, version_no").eq("status", "published");
  const published = new Map((pub ?? []).map((v) => [v.questionnaire_id as string, v.version_no as number]));
  type Raw = { id: string; version_no: number; submitted_at: string | null; questionnaire_id: string;
    questionnaires: { kind: string; title: string } | null; submitter: { full_name: string } | null };
  return ((data ?? []) as unknown as Raw[]).map((v) => ({
    id: v.id, version_no: v.version_no, kind: v.questionnaires?.kind ?? "", title: v.questionnaires?.title ?? "Questionnaire",
    submitted_at: v.submitted_at, submitted_by: v.submitter?.full_name ?? null, replaces: published.get(v.questionnaire_id) ?? null,
  }));
}

/** Overrides recorded since the first of this month (Risk Partner and Admin only, by RLS). */
export async function overridesThisMonth(now = new Date()): Promise<number> {
  const supabase = await createClient();
  const ist = new Date(now.getTime() + 330 * 60_000);
  const first = `${ist.toISOString().slice(0, 8)}01T00:00:00+05:30`;
  const { count } = await supabase.from("overrides").select("id", { count: "exact", head: true }).gte("at", first);
  return count ?? 0;
}
