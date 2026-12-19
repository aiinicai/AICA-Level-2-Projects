import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { Questionnaire, type QuestionnaireProps } from "@/components/declarations/Questionnaire";
import { guardPage } from "@/lib/guard";
import { createClient } from "@/lib/supabase/server";
import { answersOf, loadDeclaration, loadMyHoldings, loadQuestions } from "@/lib/data/declarations";
import { FIRM_ROLE_LABEL } from "@/lib/rules/roles";
import { getSettings } from "@/lib/session";
import type { Answers } from "@/lib/rules/questionnaire";
import type { RequestKind } from "@/lib/rules/declarations";

export const metadata: Metadata = { title: "Declaration" };

interface Ctx {
  request: { id: string; kind: RequestKind; fy: string; due_on: string | null; status: string; recheck_since: string | null; recheck_reason: string | null };
  version: { id: string; version_no: number; title: string } | null;
  annual_submitted: boolean;
  annual_request: { id: string; status: string } | null;
  draft: Answers | null;
  last_answers: Answers | null;
  last_submitted_at: string | null;
  clarifications: QuestionnaireProps["clarifications"];
  held_count: number;
  engagement?: { id: string; code: string; title: string; period: string; type: string; ep_name: string; status: string };
  group?: { id: string; name: string; is_listed: boolean; is_pie: boolean; relation: string | null; is_client: boolean }[];
  group_matches?: number;
}

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

/** "FY 2026-27" → "FY 2026-27 (1 Apr 2026 – 31 Mar 2027)". */
function fyRange(fy: string, startMonth: number): string {
  const y = Number(fy.match(/\d{4}/)?.[0]);
  if (!y) return fy;
  const endMonth = ((startMonth + 10) % 12) + 1;
  const endYear = startMonth === 1 ? y : y + 1;
  const lastDay = new Date(Date.UTC(endYear, endMonth, 0)).getUTCDate();
  return `${fy} (1 ${MONTHS[startMonth - 1]} ${y} – ${lastDay} ${MONTHS[endMonth - 1]} ${endYear})`;
}

export default async function QuestionnairePage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const { person } = await guardPage("/my/declarations");
  const supabase = await createClient();
  const [{ data, error }, settings] = await Promise.all([supabase.rpc("request_context", { p_request: id }), getSettings()]);
  if (error || !data) notFound();
  const ctx = data as Ctx;
  if (!ctx.version || ctx.request.kind === "prospect") notFound();

  const annualKind = ctx.request.kind !== "engagement";
  const [questions, holdings, clients, lastDecl] = await Promise.all([
    loadQuestions(ctx.version.id),
    loadMyHoldings(person.id),
    annualKind
      ? supabase.from("clients").select("id, name").eq("status", "active").order("name").then((r) => (r.data ?? []) as { id: string; name: string }[])
      : Promise.resolve([]),
    // The answers to start from: this request's last submission, or for an update the last annual declaration.
    ctx.draft ? Promise.resolve(null) : (ctx.request.kind === "change"
      ? supabase.from("declarations").select("id, declaration_requests!inner(kind)").eq("user_id", person.id)
          .in("declaration_requests.kind", ["annual", "new_joiner", "change"])
      : supabase.from("declarations").select("id").eq("request_id", id)
    ).order("submitted_at", { ascending: false }).limit(1).maybeSingle().then((r) => r.data as { id: string } | null),
  ]);

  let initial: Answers = ctx.draft ?? {};
  if (!ctx.draft && lastDecl) {
    const view = await loadDeclaration(lastDecl.id);
    if (view) initial = answersOf(view, clients);
  }

  const props: QuestionnaireProps = {
    requestId: id,
    userId: person.id,
    kind: ctx.request.kind,
    fy: ctx.request.fy,
    dueOn: ctx.request.due_on,
    status: ctx.request.status,
    versionNo: ctx.version.version_no,
    questions,
    initial,
    lastSubmittedAt: ctx.last_submitted_at,
    clarifications: ctx.clarifications ?? [],
    recheckReason: ctx.request.recheck_since ? ctx.request.recheck_reason ?? "Your circumstances changed" : null,
    annualSubmitted: ctx.annual_submitted,
    annualRequestId: ctx.annual_request?.id ?? null,
    personal: annualKind ? {
      name: person.full_name, designation: person.designation ?? "—", office: person.office ?? "—", email: person.email,
      role: FIRM_ROLE_LABEL[person.firm_role], fy: fyRange(ctx.request.fy, settings.fyStartMonth),
    } : null,
    holdings: holdings.filter((h) => h.status === "held").map((h) => ({ holder: h.holder, company: h.company_name, isin: h.isin, quantity: h.quantity, as_of: h.as_of })),
    clients,
    engagement: ctx.engagement ? { code: ctx.engagement.code, title: ctx.engagement.title, ep: ctx.engagement.ep_name } : null,
    group: ctx.group ?? [],
    heldCount: ctx.held_count,
    groupMatches: ctx.group_matches ?? 0,
  };
  return <Questionnaire {...props} />;
}
