// ============================================================
// DRISHTI — Edge Function: create-user
//
// Lets a Super Admin or Admin create a Drishti login from inside the app,
// without anyone touching the Supabase dashboard and without the firm ever
// being capped at a number of users.
//
// Why a server-side function at all: creating an auth user needs the service
// role key. Law 5 — that key never goes near the browser. It lives only here,
// where Supabase injects it as an environment variable.
//
// Guards, mirroring the database's own rules:
//   * the caller must be signed in, active, and super_admin or admin
//   * an Admin cannot create an Admin or a Super Admin — only Rajev can
//
// Deploy once: Supabase dashboard -> Edge Functions -> Deploy a new function
// -> name it exactly  create-user  -> paste this file -> Deploy.
// ============================================================
import { createClient } from "https://esm.sh/@supabase/supabase-js@2.45.4";

const CORS = {
  "Access-Control-Allow-Origin": "*",
  "Access-Control-Allow-Headers": "authorization, x-client-info, apikey, content-type",
  "Access-Control-Allow-Methods": "POST, OPTIONS",
};

const reply = (status: number, body: unknown) =>
  new Response(JSON.stringify(body), {
    status,
    headers: { ...CORS, "Content-Type": "application/json" },
  });

Deno.serve(async (req) => {
  if (req.method === "OPTIONS") return new Response("ok", { headers: CORS });
  if (req.method !== "POST") return reply(405, { error: "POST only" });

  const SUPABASE_URL = Deno.env.get("SUPABASE_URL")!;
  const ANON_KEY     = Deno.env.get("SUPABASE_ANON_KEY")!;
  const SERVICE_KEY  = Deno.env.get("SUPABASE_SERVICE_ROLE_KEY")!;

  // --- who is asking? ---
  const authHeader = req.headers.get("Authorization") ?? "";
  if (!authHeader) return reply(401, { error: "Not signed in" });

  const caller = createClient(SUPABASE_URL, ANON_KEY, {
    global: { headers: { Authorization: authHeader } },
  });
  const { data: { user }, error: whoErr } = await caller.auth.getUser();
  if (whoErr || !user) return reply(401, { error: "Not signed in" });

  const admin = createClient(SUPABASE_URL, SERVICE_KEY, {
    auth: { persistSession: false, autoRefreshToken: false },
  });

  const { data: me } = await admin.schema("adm").from("users")
    .select("role,is_active").eq("id", user.id).maybeSingle();

  if (!me || !me.is_active || !["super_admin", "admin"].includes(me.role))
    return reply(403, { error: "Only a Super Admin or Admin can add users" });

  // --- what are we creating? ---
  let body: Record<string, string>;
  try { body = await req.json(); } catch { return reply(400, { error: "Bad request body" }); }

  const email      = (body.email ?? "").trim().toLowerCase();
  const fullName   = (body.full_name ?? "").trim();
  const role       = (body.role ?? "pending").trim();
  const branchCode = (body.branch_code ?? "").trim() || null;
  const password   = body.password ?? "";

  if (!email || !email.includes("@")) return reply(400, { error: "A valid email is required" });
  if (!fullName)                      return reply(400, { error: "Full name is required" });
  if (password.length < 8)            return reply(400, { error: "Temporary password must be at least 8 characters" });

  const ALLOWED = ["pending","super_admin","admin","process_coordinator","crm",
                   "partner","manager","staff","external"];
  if (!ALLOWED.includes(role)) return reply(400, { error: "Unknown role" });

  // the same rule the database guard trigger enforces
  if (me.role === "admin" && ["admin", "super_admin"].includes(role))
    return reply(403, { error: "Only the Super Admin can grant Admin rights" });

  // --- create the login ---
  const { data: created, error: createErr } = await admin.auth.admin.createUser({
    email,
    password,
    email_confirm: true,                 // no SMTP dependency onboarding 50 people
    user_metadata: { full_name: fullName },
  });
  if (createErr) return reply(400, { error: createErr.message });

  // the on_auth_user_created trigger has already made the adm.users row as
  // 'pending'; set the real name, role and branch on it now.
  const { error: profileErr } = await admin.schema("adm").from("users")
    .update({ full_name: fullName, role, branch_code: branchCode })
    .eq("id", created.user!.id);

  if (profileErr) return reply(207, {
    ok: true, id: created.user!.id, email,
    warning: "Login created, but the profile did not save: " + profileErr.message,
  });

  return reply(200, { ok: true, id: created.user!.id, email, role });
});
