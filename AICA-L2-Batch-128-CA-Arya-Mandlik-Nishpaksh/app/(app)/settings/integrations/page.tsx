import { ApiKeyCard } from "@/components/settings/ApiKeyCard";
import { EmailCard, SignInCard, SyncCard, type CardStatus } from "@/components/settings/IntegrationCards";
import { guardPage } from "@/lib/guard";
import { graphConfigFromEnv } from "@/lib/graph";
import { createClient } from "@/lib/supabase/server";
import { fmtDate } from "@/lib/data/directory";

const DATE = new Intl.DateTimeFormat("en-IN", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit", timeZone: "Asia/Kolkata" });

export default async function IntegrationsPage() {
  const { person } = await guardPage("/settings/integrations");
  const supabase = await createClient();
  const since = new Date(Date.now() - 30 * 86_400_000).toISOString();
  const [{ data: key }, { count }, { data: rows }, { data: sync }, { data: lastMail }] = await Promise.all([
    supabase.from("api_keys").select("last4, created_at").is("revoked_at", null).order("created_at", { ascending: false }).limit(1).maybeSingle(),
    supabase.from("api_calls").select("id", { count: "exact", head: true }).gte("at", since),
    supabase.from("settings").select("key, value").in("key", ["integrations", "email", "firm"]),
    supabase.from("jobs_runs").select("started_at, status").eq("job", "entra_sync").order("started_at", { ascending: false }).limit(1).maybeSingle(),
    supabase.from("email_log").select("status, error").in("status", ["sent", "failed"]).order("created_at", { ascending: false }).limit(1).maybeSingle(),
  ]);
  const s = Object.fromEntries((rows ?? []).map((r) => [r.key, r.value])) as Record<string, any>; // eslint-disable-line @typescript-eslint/no-explicit-any
  const integ = { microsoft_sign_in: true, email: true, entra_sync: true, ...(s.integrations ?? {}) };
  const graph = graphConfigFromEnv();
  const mailbox: string | null = s.firm?.mailbox || null;
  const tenant = process.env.ENTRA_TENANT_ID?.trim() || null;
  const off: CardStatus = { cls: "s-neutral", label: "Off" };
  const setup = (what: string): CardStatus => ({ cls: "s-pending", label: what, icon: "alert" });

  const signIn: CardStatus = !integ.microsoft_sign_in ? off : { cls: "s-cleared", label: "Connected", icon: "check-circle" };
  const email: CardStatus = !integ.email ? off
    : graph.config === null ? setup("Needs the Entra secret in Vercel")
    : !mailbox ? setup("Needs the compliance mailbox")
    : lastMail?.status === "failed" ? { cls: "s-conflict", label: "Last send failed", icon: "alert" }
    : { cls: "s-cleared", label: "Connected", icon: "check-circle" };
  const syncStatus: CardStatus = !integ.entra_sync ? off
    : graph.config === null ? setup("Needs the Entra secret in Vercel")
    : sync?.status === "failed" ? { cls: "s-conflict", label: "Last run failed", icon: "alert" }
    : { cls: "s-cleared", label: "Every 15 min", icon: "check-circle" };

  return (
    <div className="grid3">
      <SignInCard on={!!integ.microsoft_sign_in} tenant={tenant} status={signIn} />
      <EmailCard on={!!integ.email} mailbox={mailbox} status={email} demo={s.email?.demo_addresses === "redirect" ? "redirect" : "log_only"}
        redirectTo={s.email?.redirect_to ?? null} adminEmail={person.email} />
      <SyncCard on={!!integ.entra_sync} status={syncStatus} lastRun={sync ? DATE.format(new Date(sync.started_at)) : null} />
      <ApiKeyCard active={!!key} last4={key?.last4 ?? null} created={key ? fmtDate(key.created_at) : null} calls={count ?? 0} />
    </div>
  );
}
