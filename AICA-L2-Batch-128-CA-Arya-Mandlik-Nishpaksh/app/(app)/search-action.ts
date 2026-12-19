"use server";

import { createClient } from "@/lib/supabase/server";
import { requirePerson } from "@/lib/session";
import { canOpen } from "@/lib/rules/navigation";
import { engagementHref, searchPattern, type SearchHit } from "@/lib/rules/search";

/**
 * Top-bar search across people, clients, prospects and engagements. Runs as the signed-in person,
 * so Row-Level Security limits the results to what they may see; links only go to pages in
 * their own menu.
 */
export async function searchAction(raw: string): Promise<SearchHit[]> {
  const person = await requirePerson();
  const pattern = searchPattern(raw);
  if (!pattern) return [];
  const supabase = await createClient();
  const canClients = canOpen(person, "/clients");
  const canEngagements = canOpen(person, "/engagements");
  const canProspects = canOpen(person, "/prospects");
  const canUsers = canOpen(person, "/users");

  type Eng = { code: string; title: string; clients: { name: string } | null };
  const engCols = "code, title, clients(name)";
  const [people, clients, byCode] = await Promise.all([
    canUsers
      ? supabase.from("profiles").select("full_name, email, designation").or(`full_name.ilike.${pattern},email.ilike.${pattern}`).order("full_name").limit(5)
      : Promise.resolve({ data: [] }),
    supabase.from("clients").select("id, name, status").ilike("name", pattern).order("name").limit(6),
    supabase.from("engagements").select(engCols).or(`code.ilike.${pattern},title.ilike.${pattern}`).order("code").limit(6),
  ]);
  // Engagements of the clients found, too ("ather" finds ENG-0142 Ather Energy Ltd).
  const clientIds = ((clients.data ?? []) as { id: string }[]).map((c) => c.id);
  const byClient = clientIds.length
    ? await supabase.from("engagements").select(engCols).in("client_id", clientIds).order("code").limit(6)
    : { data: [] };
  const engagements = [...((byCode.data ?? []) as unknown as Eng[]), ...((byClient.data ?? []) as unknown as Eng[])]
    .filter((e, i, all) => all.findIndex((x) => x.code === e.code) === i).slice(0, 6);

  const hits: SearchHit[] = [];
  for (const c of (clients.data ?? []) as { id: string; name: string; status: string }[]) {
    if (c.status === "prospect") { if (canProspects) hits.push({ kind: "prospect", label: c.name, sub: "Prospect", href: `/prospects/${c.id}` }); }
    else if (canClients) hits.push({ kind: "client", label: c.name, sub: c.status === "active" ? "Client" : "Client · inactive", href: `/clients/${c.id}` });
  }
  for (const e of engagements) {
    hits.push({ kind: "engagement", label: `${e.code} ${e.clients?.name ?? ""}`.trim(), sub: e.title, href: engagementHref(e.code, canEngagements) });
  }
  for (const p of (people.data ?? []) as { full_name: string; email: string; designation: string | null }[]) {
    hits.push({ kind: "person", label: p.full_name, sub: p.designation ?? p.email, href: `/users?q=${encodeURIComponent(p.full_name)}` });
  }
  return hits;
}
