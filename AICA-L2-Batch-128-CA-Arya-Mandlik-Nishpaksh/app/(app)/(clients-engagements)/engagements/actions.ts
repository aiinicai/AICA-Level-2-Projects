"use server";

import { revalidatePath } from "next/cache";
import { createClient } from "@/lib/supabase/server";
import { requirePerson } from "@/lib/session";
import { ruleMessage } from "@/lib/data/directory";
import type { Section144Hit } from "@/lib/data/engagements";

type Result<T = null> = { ok: true; data: T } | { ok: false; error: string };

async function call<T>(fn: string, args: Record<string, unknown>, revalidate?: string): Promise<Result<T>> {
  await requirePerson();
  const supabase = await createClient();
  const { data, error } = await supabase.rpc(fn, args);
  if (error) return { ok: false, error: ruleMessage(error) };
  revalidatePath("/engagements");
  if (revalidate) revalidatePath(revalidate);
  return { ok: true, data: data as T };
}

/** R21 preview for the wizard: engagements that block this type for this client and period. */
export async function section144Check(clientId: string, typeId: number, period: string): Promise<Section144Hit[]> {
  await requirePerson();
  const supabase = await createClient();
  const { data } = await supabase.rpc("section144_conflicts", { p_client: clientId, p_type: typeId, p_period: period });
  return (data ?? []) as Section144Hit[];
}

export interface Candidate {
  user_id: string; full_name: string; designation: string | null; firm_role: string; is_eqcr_eligible: boolean;
  annual_status: string; block_reason: string | null;
}

/** R17: everyone who could join a team for this client, with the reason any are greyed out. */
export async function teamCandidates(clientId: string): Promise<Candidate[]> {
  await requirePerson();
  const supabase = await createClient();
  const { data } = await supabase.rpc("team_candidates", { p_client: clientId });
  return (data ?? []) as Candidate[];
}

export interface NewEngagement {
  client_id: string; type_id: number; period: string; title: string; engagement_partner_id: string;
  partner_start_year: number | null; team: { user_id: string; role: string }[]; eqcr_id: string | null; override_reason: string | null;
}

export async function createEngagementAction(p: NewEngagement) {
  return call<string>("create_engagement", { p });
}

export async function addMembersAction(engagementId: string, code: string, members: { user_id: string; role: string }[], override: string | null) {
  return call<number>("add_engagement_members", { p_engagement: engagementId, p_members: members, p_override: override }, `/engagements/${code}`);
}

export async function removeMemberAction(engagementId: string, code: string, userId: string) {
  return call("remove_engagement_member", { p_engagement: engagementId, p_user: userId }, `/engagements/${code}`);
}

export async function setEqcrAction(engagementId: string, code: string, userId: string, override: string | null) {
  return call("set_engagement_eqcr", { p_engagement: engagementId, p_user: userId, p_override: override }, `/engagements/${code}`);
}

export async function sendRequestsAction(engagementId: string, code: string) {
  return call<number>("send_engagement_requests", { p_engagement: engagementId }, `/engagements/${code}`);
}

export async function remindAction(engagementId: string, code: string, userId: string | null) {
  return call<number>("remind_engagement", { p_engagement: engagementId, p_user: userId }, `/engagements/${code}`);
}

export async function respondAction(engagementId: string, code: string, accept: boolean, reason: string | null) {
  return call("respond_to_engagement", { p_engagement: engagementId, p_accept: accept, p_reason: reason }, `/engagements/${code}`);
}

export async function activateAction(engagementId: string, code: string) {
  return call("activate_engagement", { p_engagement: engagementId }, `/engagements/${code}`);
}

export async function rollForwardAction(engagementId: string, code: string) {
  return call<{ code: string; skipped: { name: string; reason: string }[] }>("roll_forward_engagement", { p_engagement: engagementId }, `/engagements/${code}`);
}

export interface EngagementDeleteCheck {
  code: string; members: number; requests: number; declarations: number; conflicts: number; overrides: number; rolled_into: string | null;
}

/** What deleting this engagement would remove (Admin only). */
export async function engagementDeleteCheckAction(engagementId: string): Promise<Result<EngagementDeleteCheck>> {
  await requirePerson();
  const supabase = await createClient();
  const { data, error } = await supabase.rpc("engagement_delete_check", { p_engagement: engagementId });
  if (error) return { ok: false, error: ruleMessage(error) };
  return { ok: true, data: data as EngagementDeleteCheck };
}

/** Delete an engagement and everything that belongs only to it (Admin only; the code must be typed). */
export async function deleteEngagementAction(engagementId: string, confirm: string) {
  const r = await call<string>("delete_engagement", { p_engagement: engagementId, p_confirm: confirm });
  // Clients, dashboards, declarations and conflicts all show engagements: refresh every page.
  if (r.ok) revalidatePath("/", "layout");
  return r;
}
