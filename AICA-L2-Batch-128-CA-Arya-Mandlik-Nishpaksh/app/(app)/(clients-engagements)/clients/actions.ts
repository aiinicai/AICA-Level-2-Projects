"use server";

import { revalidatePath } from "next/cache";
import { createClient } from "@/lib/supabase/server";
import { requirePerson } from "@/lib/session";
import { ruleMessage } from "@/lib/data/directory";

export interface Duplicate { id: string; name: string; status: string; is_listed: boolean; client_partner: string | null; matched_on: string }

/** R23 live check while typing: clients that clash on PAN, CIN or normalised name. */
export async function checkDuplicates(name: string, cin: string, pan: string, excludeId: string | null): Promise<Duplicate[]> {
  await requirePerson();
  const supabase = await createClient();
  const { data } = await supabase.rpc("find_client_duplicates", { p_name: name, p_cin: cin, p_pan: pan, p_exclude: excludeId });
  return (data ?? []) as Duplicate[];
}

export interface IsinHit { isin: string; company_name: string; symbol: string | null }

/** ISIN picker: search the ISIN master by company name, symbol or ISIN. */
export async function searchIsins(q: string): Promise<IsinHit[]> {
  await requirePerson();
  const s = q.trim().replace(/[%,()]/g, " ");
  if (s.length < 2) return [];
  const supabase = await createClient();
  const { data } = await supabase.from("isin_master").select("isin, company_name, symbol")
    .or(`company_name.ilike.%${s}%,symbol.ilike.%${s}%,isin.ilike.%${s}%`).order("company_name").limit(12);
  return (data ?? []) as IsinHit[];
}

export interface ClientPayload {
  id?: string;
  kind: "client" | "prospect";
  name: string; cin: string; pan: string;
  is_listed: boolean; is_pie: boolean;
  status?: "active" | "inactive";
  group_id?: string | null; new_group_name?: string | null; group_relation?: string | null;
  client_partner_id?: string | null;
  isins: string[];
  proposed_services?: string[];
  /** Prospects: the other partners who brought it (the creating partner is always included). */
  prospect_partners?: string[];
}

export async function saveClientAction(p: ClientPayload): Promise<{ ok: true; id: string } | { ok: false; error: string }> {
  await requirePerson();
  const supabase = await createClient();
  const { data, error } = await supabase.rpc("save_client", { p });
  if (error) return { ok: false, error: ruleMessage(error) };
  revalidatePath("/clients");
  revalidatePath("/prospects");
  return { ok: true, id: data as string };
}

export interface ClientDeleteCheck {
  name: string; prospect: boolean; engagements: string | null; engagement_count: number;
  declarations: number; conflicts: number; group_left: number;
}

/** What deleting this client would remove (Admin only). */
export async function clientDeleteCheckAction(id: string): Promise<{ ok: true; data: ClientDeleteCheck } | { ok: false; error: string }> {
  await requirePerson();
  const supabase = await createClient();
  const { data, error } = await supabase.rpc("client_delete_check", { p_client: id });
  if (error) return { ok: false, error: ruleMessage(error) };
  return { ok: true, data: data as ClientDeleteCheck };
}

/** Delete a client (or prospect) and everything that belongs only to it (Admin only; the name must be typed). */
export async function deleteClientAction(id: string, confirm: string): Promise<{ ok: true; data: string } | { ok: false; error: string }> {
  await requirePerson();
  const supabase = await createClient();
  const { data, error } = await supabase.rpc("delete_client", { p_client: id, p_confirm: confirm });
  if (error) return { ok: false, error: ruleMessage(error) };
  // Engagements, dashboards, declarations and conflicts all show clients: refresh every page.
  revalidatePath("/", "layout");
  return { ok: true, data: `${data as string} was deleted.` };
}
