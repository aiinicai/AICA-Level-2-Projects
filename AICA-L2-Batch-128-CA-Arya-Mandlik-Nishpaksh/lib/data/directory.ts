import "server-only";
import { createClient } from "@/lib/supabase/server";

export interface ClientRow {
  id: string;
  name: string;
  cin: string | null;
  pan: string | null;
  is_listed: boolean;
  is_pie: boolean;
  status: "prospect" | "active" | "inactive";
  group_id: string | null;
  group_relation: "parent" | "subsidiary" | "associate" | null;
  client_partner_id: string | null;
  proposed_services: string[] | null;
  created_by: string | null;
  created_at: string;
  converted_on: string | null;
}

export interface PersonLite {
  id: string;
  full_name: string;
  firm_role: string;
  designation: string | null;
  is_risk_partner: boolean;
  is_managing_partner: boolean;
  is_eqcr_eligible: boolean;
  status: string;
}

const CLIENT_COLS = "id, name, cin, pan, is_listed, is_pie, status, group_id, group_relation, client_partner_id, proposed_services, created_by, created_at, converted_on";

/** Clients (RLS decides which), groups, ISINs and people, joined for the screens. */
export async function loadDirectory() {
  const supabase = await createClient();
  const [clients, groups, people, isins] = await Promise.all([
    supabase.from("clients").select(CLIENT_COLS).order("name"),
    supabase.from("client_groups").select("id, name").order("name"),
    supabase.from("profiles").select("id, full_name, firm_role, designation, is_risk_partner, is_managing_partner, is_eqcr_eligible, status").order("full_name"),
    supabase.from("client_isins").select("client_id, isin"),
  ]);
  const clientRows = (clients.data ?? []) as ClientRow[];
  const groupRows = (groups.data ?? []) as { id: string; name: string }[];
  const peopleRows = (people.data ?? []) as PersonLite[];
  const personName = new Map(peopleRows.map((p) => [p.id, p.full_name]));
  const groupName = new Map(groupRows.map((g) => [g.id, g.name]));
  const isinsOf = new Map<string, string[]>();
  for (const r of (isins.data ?? []) as { client_id: string; isin: string }[]) {
    isinsOf.set(r.client_id, [...(isinsOf.get(r.client_id) ?? []), r.isin]);
  }
  return { clients: clientRows, groups: groupRows, people: peopleRows, personName, groupName, isinsOf };
}

/** "Parent", "Subsidiary of Indrayani Motors Ltd", "Associate of …", or "—". */
export function groupLabel(c: ClientRow, all: ClientRow[]): string {
  if (!c.group_id || !c.group_relation) return "—";
  if (c.group_relation === "parent") return "Parent";
  const parent = all.find((x) => x.group_id === c.group_id && x.group_relation === "parent");
  const rel = c.group_relation === "subsidiary" ? "Subsidiary" : "Associate";
  return parent ? `${rel} of ${parent.name}` : rel;
}

export const DATE_FMT = new Intl.DateTimeFormat("en-GB", { day: "numeric", month: "short", year: "numeric", timeZone: "Asia/Kolkata" });
export const fmtDate = (d: string | null | undefined) => (d ? DATE_FMT.format(new Date(d)) : "—");

/** Short, plain message from a database error raised by a rule. */
export function ruleMessage(e: { message?: string } | null | undefined): string {
  const m = (e?.message ?? "Something went wrong. Please try again.").replace(/^DUPLICATE: /, "");
  return m;
}

export type ClientFilter = { q?: string; status?: string; listed?: string; pie?: string; partner?: string; group?: string };

export function applyClientFilters(rows: ClientRow[], q: ClientFilter): ClientRow[] {
  const s = (q.q ?? "").trim().toLowerCase();
  return rows.filter((c) =>
    (!s || [c.name, c.cin, c.pan].some((v) => (v ?? "").toLowerCase().includes(s))) &&
    (!q.status || q.status === "all" || c.status === q.status) &&
    (!q.listed || q.listed === "all" || c.is_listed === (q.listed === "y")) &&
    (!q.pie || q.pie === "all" || c.is_pie === (q.pie === "y")) &&
    (!q.partner || q.partner === "all" || c.client_partner_id === q.partner) &&
    (!q.group || q.group === "all" || c.group_id === q.group));
}

