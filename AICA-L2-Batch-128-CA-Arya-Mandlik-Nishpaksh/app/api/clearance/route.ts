import { createClient } from "@supabase/supabase-js";
import { type NextRequest } from "next/server";
import { supabasePublishableKey, supabaseUrl } from "@/lib/supabase/env";

/**
 * Clearance API (R36). The audit tool asks whether a person may open an engagement's workspace:
 *
 *   GET /api/clearance?user=aditya.sathe@sahyadriledger.example&engagement=ENG-0142
 *   Header: x-api-key: nsk_live_…
 *
 * Answer: { ok, user, engagement, cleared, status: cleared | cleared_by_override | blocked, reasons[], checked_at }.
 * The key is checked, and every call logged, inside the database (clearance_check); this route holds no secret.
 */
export const dynamic = "force-dynamic";

async function check(key: string | null, user: string | null, engagement: string | null) {
  if (!key) return Response.json({ ok: false, error: "missing_api_key" }, { status: 401 });
  if (!user || !engagement) {
    return Response.json({ ok: false, error: "missing_parameters", message: "Give user (email) and engagement (code, e.g. ENG-0142)." }, { status: 400 });
  }
  const supabase = createClient(supabaseUrl(), supabasePublishableKey(), { auth: { persistSession: false, autoRefreshToken: false } });
  const { data, error } = await supabase.rpc("clearance_check", { p_key: key, p_user: user, p_engagement: engagement });
  if (error || !data) return Response.json({ ok: false, error: "server_error" }, { status: 500 });
  const res = data as { ok: boolean; error?: string };
  const status = res.ok ? 200 : res.error === "invalid_api_key" ? 401 : 404;
  return Response.json(res, { status, headers: { "Cache-Control": "no-store" } });
}

export async function GET(req: NextRequest) {
  const q = req.nextUrl.searchParams;
  return check(req.headers.get("x-api-key"), q.get("user"), q.get("engagement"));
}

export async function POST(req: NextRequest) {
  const body = (await req.json().catch(() => ({}))) as { user?: string; engagement?: string };
  return check(req.headers.get("x-api-key"), body.user ?? null, body.engagement ?? null);
}
