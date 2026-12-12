import { createFileRoute } from "@tanstack/react-router";

function redirectToAdmin(status: "connected" | "error") {
  return new Response(null, { status: 302, headers: { Location: `/admin?google=${status}` } });
}

export const Route = createFileRoute("/api/public/google-calendar/callback")({
  server: { handlers: { GET: async ({ request }) => {
    const url = new URL(request.url);
    const code = url.searchParams.get("code");
    const state = url.searchParams.get("state");
    if (!code || !state) return redirectToAdmin("error");
    const { supabaseAdmin } = await import("@/integrations/supabase/client.server");
    const { data: oauthState } = await supabaseAdmin.from("calendar_oauth_states").select("state,expires_at").eq("state", state).maybeSingle();
    if (!oauthState || new Date(oauthState.expires_at) < new Date()) return redirectToAdmin("error");
    await supabaseAdmin.from("calendar_oauth_states").delete().eq("state", state);
    const response = await fetch("https://oauth2.googleapis.com/token", {
      method: "POST", redirect: "manual", headers: { "Content-Type": "application/x-www-form-urlencoded" },
      body: new URLSearchParams({ code, client_id: process.env["GOOGLE_CLIENT_ID"] || "", client_secret: process.env["GOOGLE_CLIENT_SECRET"] || "", redirect_uri: `${url.origin}/api/public/google-calendar/callback`, grant_type: "authorization_code" }),
    });
    if (!response.ok) return redirectToAdmin("error");
    const tokens = await response.json() as { refresh_token?: string; access_token?: string };
    let refreshToken = tokens.refresh_token;
    if (!refreshToken) {
      const { data: existing } = await supabaseAdmin.from("google_calendar_tokens").select("refresh_token").eq("id", 1).maybeSingle();
      refreshToken = existing?.refresh_token;
    }
    if (!refreshToken) return redirectToAdmin("error");
    let accountEmail: string | null = null;
    if (tokens.access_token) {
      const userResponse = await fetch("https://openidconnect.googleapis.com/v1/userinfo", { headers: { Authorization: `Bearer ${tokens.access_token}` }, redirect: "manual" });
      if (userResponse.ok) accountEmail = ((await userResponse.json()) as { email?: string }).email || null;
    }
    const { error } = await supabaseAdmin.from("google_calendar_tokens").upsert({ id: 1, refresh_token: refreshToken, account_email: accountEmail, updated_at: new Date().toISOString() });
    if (error) return redirectToAdmin("error");
    return redirectToAdmin("connected");
  } } },
});
