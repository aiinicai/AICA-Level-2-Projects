import "server-only";
import { createClient } from "@/lib/supabase/server";
import type { AnnualStatus, MemberStatus } from "@/lib/rules/engagements";

export interface EngagementOverview {
  id: string; code: string; client_id: string; client_name: string; is_pie: boolean; type_name: string; period: string;
  title: string; status: string; ep_status: string; engagement_partner: string; eqcr: string | null;
  team_size: number; cleared: number; safeguards: number; conflicts: number; clarifications: number; declared: number;
  /** Members whose clearance is "Re-check required" (also counted in conflicts). Missing before migration 13. */
  rechecks?: number;
}

export async function engagementOverview(): Promise<EngagementOverview[]> {
  const supabase = await createClient();
  const { data } = await supabase.rpc("engagement_overview");
  return (data ?? []) as EngagementOverview[];
}

export interface TeamMember {
  user_id: string; full_name: string; designation: string | null; firm_role: string; engagement_role: string;
  annual_status: AnnualStatus; engagement_status: MemberStatus; due_on: string | null; last_reminded_on: string | null;
}

export interface Section144Hit { engagement_id: string; code: string; client_name: string; type_name: string; period: string }

/** Section 144 position of a client's group in a period: which services are blocked, and why. */
export async function section144For(clientId: string, period: string) {
  const supabase = await createClient();
  const { data: types } = await supabase.from("engagement_types")
    .select("id, name, is_prohibited_nas_for_audit_clients, is_statutory_audit").order("sort_order");
  const t = (types ?? []) as { id: number; name: string; is_prohibited_nas_for_audit_clients: boolean; is_statutory_audit: boolean }[];
  const prohibited = t.find((x) => x.is_prohibited_nas_for_audit_clients);
  const audit = t.find((x) => x.is_statutory_audit);
  const [a, b] = await Promise.all([
    prohibited ? supabase.rpc("section144_conflicts", { p_client: clientId, p_type: prohibited.id, p_period: period }) : { data: [] },
    audit ? supabase.rpc("section144_conflicts", { p_client: clientId, p_type: audit.id, p_period: period }) : { data: [] },
  ]);
  return {
    /** Audits of the group that block prohibited services. */
    auditsBlocking: (a.data ?? []) as Section144Hit[],
    /** Prohibited services already provided, which block an audit. */
    servicesBlockingAudit: (b.data ?? []) as Section144Hit[],
    prohibitedTypes: t.filter((x) => x.is_prohibited_nas_for_audit_clients).map((x) => x.name),
  };
}
