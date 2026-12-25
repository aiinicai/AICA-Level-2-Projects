import { DEMO_PASSWORD, DEMO_PEOPLE } from "./demo-people";

let running: Promise<{ status: string }> | null = null;

export function ensureDemoData() {
  if (!running) running = doSeed().finally(() => { running = null; });
  return running;
}

async function doSeed(): Promise<{ status: string }> {
  const { supabaseAdmin: db } = await import("@/integrations/supabase/client.server");
  const { count } = await db.from("clients").select("id", { count: "exact", head: true }).eq("is_demo", true);
  if ((count ?? 0) > 0) return { status: "ready" };

  const { data: teams } = await db.from("teams").select("id, code");
  const teamId = new Map((teams ?? []).map((t) => [t.code, t.id]));

  const existing = new Map<string, string>();
  for (let page = 1; page < 10; page++) {
    const { data } = await db.auth.admin.listUsers({ page, perPage: 200 });
    (data?.users ?? []).forEach((u) => u.email && existing.set(u.email, u.id));
    if (!data || data.users.length < 200) break;
  }

  for (const person of DEMO_PEOPLE) {
    let id = existing.get(person.email);
    if (!id) {
      const { data, error } = await db.auth.admin.createUser({
        email: person.email, password: DEMO_PASSWORD, email_confirm: true,
        user_metadata: { full_name: person.full_name },
      });
      if (error || !data.user) {
        // A parallel run may have created it a moment ago: look it up instead of failing.
        const { data: list } = await db.auth.admin.listUsers({ page: 1, perPage: 500 });
        id = list?.users.find((u) => u.email === person.email)?.id;
        if (!id) { console.error("demo createUser failed", person.email, error); throw new Error(`Could not create demo user ${person.email}`); }
      } else id = data.user.id;
    }
    await db.from("profiles").upsert({
      id, email: person.email, full_name: person.full_name, designation: person.designation, level: person.level,
      team_id: teamId.get(person.team) ?? null, monthly_cost: person.monthly_cost, skills: person.skills,
      is_team_head: person.is_team_head, is_demo: true,
    });
    if (person.role !== "team_head") await db.from("user_roles").delete().eq("user_id", id).eq("role", "team_head");
    if (person.role !== "staff") {
      await db.from("user_roles").delete().eq("user_id", id).eq("role", "staff");
      await db.from("user_roles").upsert({ user_id: id, role: person.role }, { onConflict: "user_id,role" });
    }
  }

  const { data, error } = await db.rpc("seed_demo_data");
  if (error) { console.error("seed_demo_data failed", error); throw new Error("Demo data could not be created"); }
  return { status: String(data) };
}
