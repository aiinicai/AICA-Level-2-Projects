import "server-only";
import { createClient } from "@/lib/supabase/server";
import { rangeStart } from "@/lib/rules/audit";

export type EmailFilter = { template?: string; status?: string; q?: string; limit?: string; person?: string; range?: string; client?: string; engagement?: string };

const UUID = /^[0-9a-f-]{36}$/i;
const COLS = "id, created_at, sent_at, to_addresses, cc_addresses, subject, template, related_entity, related_id, body_html, status, error, delivered_to, delivery_note";

/**
 * Email log rows for the S26 filters (Admin only, by RLS). "Client" and "Engagement" find the
 * emails about that record and about the requests and conflicts that belong to it.
 */
export async function loadEmails(f: EmailFilter, limit: number) {
  const supabase = await createClient();
  let q = supabase.from("email_log").select(COLS).order("created_at", { ascending: false }).limit(limit + 1);
  if (f.template && f.template !== "all") q = q.eq("template", f.template);
  if (f.status === "failed") q = q.eq("status", "failed");
  else if (f.status === "sent") q = q.eq("status", "sent");
  else if (f.status === "queued") q = q.in("status", ["queued", "sending"]);
  else if (f.status === "not_sent") q = q.in("status", ["skipped", "stubbed"]);
  const s = (f.q ?? "").trim().replace(/[%,(){}"]/g, " ").trim();
  if (s) q = q.ilike("subject", `%${s}%`);
  if (f.person && UUID.test(f.person)) {
    const { data: p } = await supabase.from("profiles").select("email").eq("id", f.person).maybeSingle();
    const email = (p?.email as string | undefined)?.toLowerCase().replace(/[{}",]/g, "");
    q = email ? q.or(`to_addresses.cs.{${email}},cc_addresses.cs.{${email}}`) : q.eq("id", "00000000-0000-0000-0000-000000000000");
  }
  const from = rangeStart(f.range ?? "all");
  if (from) q = q.gte("created_at", from);
  const scope = async (col: "engagement_id" | "client_id", id: string, entity: "engagement" | "client") => {
    const [{ data: reqs }, { data: confs }, { data: engs }] = await Promise.all([
      supabase.from("declaration_requests").select("id").eq(col, id).limit(500),
      supabase.from("conflicts").select("id").eq(col, id).limit(500),
      entity === "client" ? supabase.from("engagements").select("id").eq("client_id", id) : Promise.resolve({ data: [] as { id: string }[] }),
    ]);
    const list = (rows: { id: string }[] | null) => (rows ?? []).map((r) => r.id).join(",");
    const parts = [`and(related_entity.eq.${entity},related_id.eq.${id})`];
    if (reqs?.length) parts.push(`and(related_entity.eq.declaration_request,related_id.in.(${list(reqs)}))`);
    if (confs?.length) parts.push(`and(related_entity.eq.conflict,related_id.in.(${list(confs)}))`);
    if (engs?.length) parts.push(`and(related_entity.eq.engagement,related_id.in.(${list(engs)}))`);
    q = q.or(parts.join(","));
  };
  if (f.engagement && UUID.test(f.engagement)) await scope("engagement_id", f.engagement, "engagement");
  if (f.client && UUID.test(f.client)) await scope("client_id", f.client, "client");
  const { data, error } = await q;
  if (error) throw new Error(error.message);
  const rows = data ?? [];
  return { rows: rows.slice(0, limit), more: rows.length > limit };
}
