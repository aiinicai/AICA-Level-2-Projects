import "server-only";
import { createClient } from "@/lib/supabase/server";
import { rangeStart, type AuditEntry, type AuditFilter, type AuditLookups } from "@/lib/rules/audit";

const UUID = /^[0-9a-f-]{36}$/i;

/**
 * Audit entries matching the S27 filters, newest first (Admin and Risk Partner only, by RLS).
 * "Person", "Client" and "Engagement" find entries about that record: the record itself, or
 * a row that points to it (a request, a conflict, a team place…).
 */
export async function loadAudit(f: AuditFilter, limit: number, period?: { from: string; to: string }): Promise<{ entries: AuditEntry[]; more: boolean }> {
  const supabase = await createClient();
  let q = supabase.from("audit_log").select("id, at, actor_id, action, entity, entity_id, before, after, chain_no, row_hash")
    .order("id", { ascending: false }).limit(limit + 1);
  if (f.actor === "system") q = q.is("actor_id", null);
  else if (f.actor && UUID.test(f.actor)) q = q.eq("actor_id", f.actor);
  if (f.action && ["insert", "update", "delete", "load"].includes(f.action)) q = q.eq("action", f.action);
  if (f.entity && /^[a-z_]+$/.test(f.entity)) q = q.eq("entity", f.entity);
  const about = (id: string | undefined, col: string, entity: string) => {
    if (!id || !UUID.test(id)) return;
    q = q.or(`and(entity.eq.${entity},entity_id.eq.${id}),after->>${col}.eq.${id},before->>${col}.eq.${id}`);
  };
  about(f.person, "user_id", "profiles");
  about(f.client, "client_id", "clients");
  about(f.engagement, "engagement_id", "engagements");
  if (period) q = q.gte("at", `${period.from}T00:00:00+05:30`).lte("at", `${period.to}T23:59:59+05:30`);
  else { const from = rangeStart(f.range); if (from) q = q.gte("at", from); }
  const { data, error } = await q;
  if (error) throw new Error(error.message);
  const rows = (data ?? []) as AuditEntry[];
  return { entries: rows.slice(0, limit), more: rows.length > limit };
}

/** Names for the people, clients and engagements an entry may point to. */
export async function auditLookups(): Promise<AuditLookups & { peopleList: { id: string; name: string }[]; clientList: { id: string; name: string }[]; engagementList: { id: string; name: string }[] }> {
  const supabase = await createClient();
  const [{ data: p }, { data: c }, { data: g }] = await Promise.all([
    supabase.from("profiles").select("id, full_name").order("full_name"),
    supabase.from("clients").select("id, name").order("name"),
    supabase.from("engagements").select("id, code, clients(name)").order("code"),
  ]);
  const peopleList = (p ?? []).map((x) => ({ id: x.id as string, name: x.full_name as string }));
  const clientList = (c ?? []).map((x) => ({ id: x.id as string, name: x.name as string }));
  const engagementList = ((g ?? []) as unknown as { id: string; code: string; clients: { name: string } | null }[])
    .map((x) => ({ id: x.id, name: `${x.code}${x.clients ? ` · ${x.clients.name}` : ""}` }));
  return {
    people: new Map(peopleList.map((x) => [x.id, x.name])),
    clients: new Map(clientList.map((x) => [x.id, x.name])),
    engagements: new Map(engagementList.map((x) => [x.id, x.name.split(" · ")[0]])),
    peopleList, clientList, engagementList,
  };
}
