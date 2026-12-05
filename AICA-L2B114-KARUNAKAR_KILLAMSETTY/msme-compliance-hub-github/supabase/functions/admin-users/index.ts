// Supabase Edge Function: Hub user administration with e-mail + password (no e-mails sent).
// POST { action: "create", email, full_name, role, company_codes?, plants?, units?, purch_groups?, active? }
//   → creates the sign-in account with a temporary password, sets the Hub profile, returns { temp_password }
// POST { action: "reset_password", email } → new temporary password, returns { temp_password }
// Caller must be an active ADMIN (checked with the caller's own JWT). The service-role client is used
// only for the Supabase Auth admin API and for the profile update after that check.
import { bearerToken, corsHeaders, json, preflight } from "../_shared/cors.ts";
import { authenticate, createServiceClient } from "../_shared/supabase.ts";

const ROLES = ["ADMIN", "APPROVER", "AP", "MDM", "PLANT", "VIEWER"];

function tempPassword(): string {
  // 14 chars from an unambiguous alphabet, at least one of each class
  const sets = ["ABCDEFGHJKLMNPQRSTUVWXYZ", "abcdefghijkmnpqrstuvwxyz", "23456789", "@#%+=?"];
  const all = sets.join("");
  const rnd = (n: number) => crypto.getRandomValues(new Uint32Array(1))[0] % n;
  const chars = sets.map((s) => s[rnd(s.length)]);
  while (chars.length < 14) chars.push(all[rnd(all.length)]);
  for (let i = chars.length - 1; i > 0; i--) {
    const j = rnd(i + 1);
    [chars[i], chars[j]] = [chars[j], chars[i]];
  }
  return chars.join("");
}

Deno.serve(async (req) => {
  const allowed = Deno.env.get("ALLOWED_ORIGINS") ?? "*";
  const cors = corsHeaders(req.headers.get("origin"), allowed);
  if (req.method === "OPTIONS") return preflight(req, allowed);
  if (req.method !== "POST") return json({ error: "Use POST" }, 405, cors);

  const auth = await authenticate(bearerToken(req));
  if (!auth.ok) return json({ error: auth.message }, auth.status, cors);
  if (auth.me?.role !== "ADMIN") return json({ error: "Only a Hub ADMIN can manage users" }, 403, cors);

  let body: Record<string, unknown>;
  try {
    body = await req.json();
  } catch {
    return json({ error: "Body must be JSON" }, 400, cors);
  }
  const email = String(body.email ?? "").trim().toLowerCase();
  if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(email)) return json({ error: "Enter a valid e-mail address" }, 400, cors);

  const svc = createServiceClient();
  const pwd = tempPassword();

  try {
    if (body.action === "create") {
      const role = String(body.role ?? "VIEWER").toUpperCase();
      if (!ROLES.includes(role)) return json({ error: `Unknown role ${role}` }, 400, cors);
      const fullName = String(body.full_name ?? "").trim() || null;

      const existing = await svc.from("app_user").select("id").eq("email", email).maybeSingle();
      const created = await svc.auth.admin.createUser({
        email, password: pwd, email_confirm: true, user_metadata: { full_name: fullName },
      });
      if (created.error) {
        const msg = /already|registered|exists/i.test(created.error.message)
          ? "This e-mail already has a sign-in account. Use Reset password instead."
          : created.error.message;
        return json({ error: msg }, 400, cors);
      }
      // the auth trigger has linked/created the profile; now apply the admin's settings
      const upd = await svc.from("app_user").update({
        full_name: fullName, role,
        company_codes: Array.isArray(body.company_codes) && body.company_codes.length ? body.company_codes : null,
        plants: Array.isArray(body.plants) && body.plants.length ? body.plants : null,
        units: Array.isArray(body.units) && body.units.length ? body.units : null,
        purch_groups: Array.isArray(body.purch_groups) && body.purch_groups.length
          ? [...new Set(body.purch_groups.map((g) => String(g).trim().toUpperCase()).filter(Boolean))] : null,
        active: body.active !== false, must_change_password: true, updated_at: new Date().toISOString(),
      }).eq("id", created.data.user!.id);
      if (upd.error) return json({ error: upd.error.message }, 500, cors);
      return json({ ok: true, email, temp_password: pwd, existed_profile: !!existing.data }, 200, cors);
    }

    if (body.action === "reset_password") {
      const prof = await svc.from("app_user").select("id").eq("email", email).maybeSingle();
      if (!prof.data) return json({ error: "No Hub user with this e-mail" }, 404, cors);
      const r = await svc.auth.admin.updateUserById(prof.data.id, { password: pwd, email_confirm: true });
      if (r.error) {
        return json({ error: /not found/i.test(r.error.message)
          ? "This user has no sign-in account yet. Use Create sign-in instead." : r.error.message }, 400, cors);
      }
      await svc.from("app_user").update({ must_change_password: true, updated_at: new Date().toISOString() }).eq("id", prof.data.id);
      return json({ ok: true, email, temp_password: pwd }, 200, cors);
    }

    return json({ error: "action must be create or reset_password" }, 400, cors);
  } catch (e) {
    return json({ error: e instanceof Error ? e.message : String(e) }, 500, cors);
  }
});
