import type { Metadata } from "next";
import { AdminDashboard } from "@/components/dashboard/AdminDashboard";
import { PartnerDashboard, type ProspectCard } from "@/components/dashboard/PartnerDashboard";
import { guardPage } from "@/lib/guard";
import { createClient } from "@/lib/supabase/server";
import { loadConflicts } from "@/lib/data/conflicts";
import { engagementOverview } from "@/lib/data/engagements";
import { loadOverdue, loadPendingVersions, overridesThisMonth } from "@/lib/data/dashboard";
import { financialYearLabel } from "@/lib/rules/financial-year";
import { greeting } from "@/lib/rules/greeting";
import { firstName } from "@/lib/rules/roles";
import { getSettings } from "@/lib/session";
import type { NewJoinerRow } from "@/lib/rules/new-joiners";

export const metadata: Metadata = { title: "Dashboard" };

export default async function DashboardPage({ searchParams }: { searchParams: Promise<{ all?: string }> }) {
  const { person } = await guardPage("/dashboard");
  const q = await searchParams;
  const settings = await getSettings();
  const now = new Date();
  const fy = financialYearLabel(now, settings.fyStartMonth);
  const hello = `${greeting(now)}, ${firstName(person.full_name)}`;
  const supabase = await createClient();

  if (person.firm_role === "admin") {
    const [campaign, overdue, conflicts, engagements, joiners] = await Promise.all([
      supabase.rpc("campaign_overview"), loadOverdue(), loadConflicts(), engagementOverview(),
      supabase.rpc("new_joiner_tracker").then((r) => (r.data ?? []) as NewJoinerRow[]),
    ]);
    const c = (campaign.data ?? {}) as { people?: number; submitted?: number };
    return <AdminDashboard fy={fy} people={c.people ?? 0} annualSubmitted={c.submitted ?? 0} overdue={overdue}
      conflicts={conflicts} engagements={engagements} newJoiners={joiners} showAll={q.all === "1"} />;
  }

  const isRisk = person.firm_role === "partner" && person.is_risk_partner;
  type ProspectRow = ProspectCard & { is_owner: boolean; my_status: string | null };
  const [engagements, awaiting, all, overdue, prospectRows, pending, overrides] = await Promise.all([
    engagementOverview(),
    person.firm_role === "partner" ? loadConflicts("awaiting") : Promise.resolve([]),
    loadConflicts(),
    loadOverdue(),
    person.firm_role === "partner" ? supabase.rpc("prospect_overview").then((r) => (r.data ?? []) as ProspectRow[]) : Promise.resolve([] as ProspectRow[]),
    isRisk ? loadPendingVersions() : Promise.resolve([]),
    isRisk ? overridesThisMonth(now) : Promise.resolve(0),
  ]);
  const prospects = isRisk ? [] : prospectRows.filter((p) => p.is_owner);
  // R24: prospects still waiting for this partner's own independence declaration.
  const toDeclare = prospectRows.filter((p) => p.my_status === "pending").map((p) => ({ id: p.id, name: p.name }));

  const desc = isRisk ? `Your engagements, plus the firm-wide decisions that only the ${settings.riskPartnerLabel} can take.`
    : person.firm_role === "partner" ? "Readiness of your engagements and the decisions waiting on you."
      // Manager: not drawn in the designs; adapted from the Partner dashboard (agreed with Arya).
      : "Readiness of the engagements you manage and the declarations still outstanding.";

  return <PartnerDashboard person={person} title={hello} desc={desc}
    engagements={engagements} awaiting={awaiting} teamConflicts={all} overdue={overdue}
    prospects={prospects} pending={pending} overrides={overrides} toDeclare={toDeclare} />;
}
