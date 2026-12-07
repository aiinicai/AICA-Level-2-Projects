// Supabase client factories.
// User-facing code (mcp, chat) MUST use createUserClient so every query runs as the caller
// and row-level security applies. createServiceClient is used only by send-notifications.
import { createClient, type SupabaseClient } from "npm:@supabase/supabase-js@2";

function env(name: string): string {
  const v = Deno.env.get(name);
  if (!v) throw new Error(`Missing env ${name}`);
  return v;
}

/** Per-request client carrying the caller's JWT (RLS applies). Never cache across requests. */
export function createUserClient(accessToken: string): SupabaseClient {
  return createClient(env("SUPABASE_URL"), env("SUPABASE_ANON_KEY"), {
    global: { headers: { Authorization: `Bearer ${accessToken}` } },
    auth: { persistSession: false, autoRefreshToken: false, detectSessionInUrl: false },
  });
}

/** Service-role client. ONLY for send-notifications (no user context, bypasses RLS). */
export function createServiceClient(): SupabaseClient {
  return createClient(env("SUPABASE_URL"), env("SUPABASE_SERVICE_ROLE_KEY"), {
    auth: { persistSession: false, autoRefreshToken: false, detectSessionInUrl: false },
  });
}

export interface AppUser {
  id: string;
  email: string;
  full_name: string | null;
  role: string;
  company_codes: string[] | null;
  plants: string[] | null;
  active: boolean;
}

export type AuthResult =
  | { ok: true; userId: string; client: SupabaseClient; me: AppUser | null }
  | { ok: false; status: 401 | 403; message: string };

/**
 * Verifies the JWT with Supabase Auth (works with legacy HS256 and new asymmetric signing keys)
 * and loads the app profile via rpc me(). Inactive / unknown app users get 403.
 */
export async function authenticate(accessToken: string | null): Promise<AuthResult> {
  if (!accessToken) return { ok: false, status: 401, message: "Missing Bearer token" };
  const client = createUserClient(accessToken);
  const { data, error } = await client.auth.getUser(accessToken);
  if (error || !data?.user) return { ok: false, status: 401, message: "Invalid or expired token" };
  const meRes = await client.rpc("me");
  const me = (meRes.data ?? null) as AppUser | null;
  if (meRes.error || !me) {
    return { ok: false, status: 403, message: "No MSME Compliance Hub profile for this user" };
  }
  if (!me.active) return { ok: false, status: 403, message: "User is not active in MSME Compliance Hub" };
  return { ok: true, userId: data.user.id, client, me };
}
