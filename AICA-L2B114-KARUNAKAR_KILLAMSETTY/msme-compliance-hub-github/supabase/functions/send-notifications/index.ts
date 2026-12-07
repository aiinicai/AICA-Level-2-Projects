// Supabase Edge Function: sends pending EMAIL / TEAMS notifications and stamps sent_at.
// Called by pg_cron + pg_net (or any scheduler) with `Authorization: Bearer <service role key>`
// or the CRON_SECRET. This is the ONLY function that uses the service-role client.
import { createServiceClient } from "../_shared/supabase.ts";
import { createMailer, type Mailer } from "./mailer.ts";
import {
  chunk,
  emailContent,
  isAuthorizedCaller,
  type NotificationRow,
  resolveRecipients,
  teamsPayload,
  type UserRow,
} from "./lib.ts";

const BATCH = 50;
const env = (k: string) => Deno.env.get(k) ?? undefined;
const json = (status: number, body: unknown) =>
  new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });

Deno.serve(async (req) => {
  if (req.method !== "POST") return json(405, { error: "Use POST" });
  if (!isAuthorizedCaller(req.headers, env("SUPABASE_SERVICE_ROLE_KEY"), env("CRON_SECRET"))) {
    return json(401, { error: "unauthorized" });
  }

  const db = createServiceClient();
  const maxBatches = Math.max(1, parseInt(env("NOTIFY_MAX_BATCHES") ?? "10", 10) || 10);
  const baseUrl = env("APP_BASE_URL");
  const teamsUrl = env("TEAMS_WEBHOOK_URL");
  const teamsFormat = (env("TEAMS_CARD_FORMAT") ?? "adaptive") === "messagecard" ? "messagecard" : "adaptive";

  let mailer: Mailer | null = null;
  let mailerError: string | null = null;
  const getMailer = async () => {
    if (mailer || mailerError) return mailer;
    try {
      mailer = await createMailer(env);
    } catch (e) {
      mailerError = e instanceof Error ? e.message : String(e);
      console.error("mailer setup failed", mailerError);
    }
    return mailer;
  };

  const stats = { processed: 0, email_sent: 0, teams_sent: 0, skipped_no_recipient: 0, failed: 0, batches: 0 };
  const failures: Array<{ id: number; error: string }> = [];
  let lastId = 0;

  for (let b = 0; b < maxBatches; b++) {
    const { data, error } = await db
      .from("notification")
      .select("id,user_id,role,channel,subject,body,link,created_at")
      .is("sent_at", null)
      .in("channel", ["EMAIL", "TEAMS"])
      .gt("id", lastId) // failed rows stay unsent but are not re-read in this run
      .order("id", { ascending: true })
      .limit(BATCH);
    if (error) {
      console.error("notification read failed", error);
      return json(500, { error: "read_failed", message: error.message, stats });
    }
    const rows = (data ?? []) as NotificationRow[];
    if (!rows.length) break;
    stats.batches++;
    lastId = rows[rows.length - 1].id;

    // Resolve recipients for EMAIL rows in two queries.
    const userIds = [...new Set(rows.filter((r) => r.channel === "EMAIL" && r.user_id).map((r) => r.user_id!))];
    const roles = [...new Set(rows.filter((r) => r.channel === "EMAIL" && r.role).map((r) => r.role!))];
    const byId = new Map<string, UserRow>();
    const byRole = new Map<string, UserRow[]>();
    if (userIds.length) {
      const u = await db.from("app_user").select("id,email,role,active").in("id", userIds);
      if (u.error) return json(500, { error: "user_lookup_failed", message: u.error.message, stats });
      for (const r of (u.data ?? []) as UserRow[]) byId.set(r.id, r);
    }
    if (roles.length) {
      const u = await db.from("app_user").select("id,email,role,active").in("role", roles).eq("active", true);
      if (u.error) return json(500, { error: "user_lookup_failed", message: u.error.message, stats });
      for (const r of (u.data ?? []) as UserRow[]) byRole.set(r.role, [...(byRole.get(r.role) ?? []), r]);
    }

    const sentIds: number[] = [];
    for (const n of rows) {
      stats.processed++;
      try {
        if (n.channel === "EMAIL") {
          const to = resolveRecipients(n, byId, byRole);
          if (!to.length) {
            // Nothing deliverable (inactive user / empty role). Stamp it so it is not retried forever.
            stats.skipped_no_recipient++;
            sentIds.push(n.id);
            continue;
          }
          const m = await getMailer();
          if (!m) throw new Error(`mail not configured: ${mailerError}`);
          const c = emailContent(n, baseUrl);
          for (const part of chunk(to, 50)) await m.send({ to: part, ...c });
          stats.email_sent++;
          sentIds.push(n.id);
        } else if (n.channel === "TEAMS") {
          if (!teamsUrl) throw new Error("TEAMS_WEBHOOK_URL not set");
          const res = await fetch(teamsUrl, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(teamsPayload(n, baseUrl, teamsFormat)),
            signal: AbortSignal.timeout(15_000),
          });
          if (!res.ok) throw new Error(`Teams webhook HTTP ${res.status}`);
          await res.body?.cancel();
          stats.teams_sent++;
          sentIds.push(n.id);
        }
      } catch (e) {
        stats.failed++;
        const msg = e instanceof Error ? e.message : String(e);
        if (failures.length < 20) failures.push({ id: n.id, error: msg.slice(0, 200) });
        console.error(`notification ${n.id} failed`, msg);
      }
    }

    if (sentIds.length) {
      const upd = await db.from("notification").update({ sent_at: new Date().toISOString() }).in("id", sentIds);
      if (upd.error) {
        console.error("marking sent_at failed", upd.error);
        return json(500, { error: "mark_failed", message: upd.error.message, stats });
      }
    }
    if (rows.length < BATCH) break;
  }

  return json(200, { ok: true, stats, failures });
});
