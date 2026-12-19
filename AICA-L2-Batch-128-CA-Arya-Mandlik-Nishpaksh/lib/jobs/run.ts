/**
 * The scheduled jobs (DEVELOPMENT_PLAN §3): reminders and escalations (R30), Microsoft 365
 * joiner/leaver sync (R28, R29), the quarterly prompt, the nightly holdings match and audit-log
 * check, and the email outbox (Microsoft Graph).
 *
 * The rules themselves run in the database. This file only carries data between the database
 * and Microsoft Graph and records each run in jobs_runs. It is used by:
 *   - /api/jobs/run, called by pg_cron with the job key (`key`), and
 *   - the Admin's "Run now" buttons, as the signed-in Admin (`key` = null).
 */
import type { SupabaseClient } from "@supabase/supabase-js";
import { GraphClient, GraphError, graphConfigFromEnv, type EntraUser } from "@/lib/graph";
import { planDelivery, renderEmail, type DemoHandling } from "@/lib/rules/email";

export const JOBS = ["reminders", "entra_sync", "quarterly_prompt", "holdings_match", "audit_check", "email_outbox"] as const;
export type JobName = (typeof JOBS)[number];
export const isJobName = (j: unknown): j is JobName => typeof j === "string" && (JOBS as readonly string[]).includes(j);

export interface JobDeps {
  /** Microsoft Graph client; built from the environment when not given (tests pass a mock). */
  graph?: Pick<GraphClient, "listUsers" | "sendMail"> | null;
}

export interface JobResult {
  job: JobName;
  ok: boolean;
  result: Record<string, unknown>;
}

function graphFrom(deps: JobDeps): Pick<GraphClient, "listUsers" | "sendMail"> | null {
  if (deps.graph !== undefined) return deps.graph;
  const { config } = graphConfigFromEnv();
  return config ? new GraphClient(config) : null;
}

const MISSING_GRAPH =
  "Microsoft 365 is not connected on this server: ENTRA_TENANT_ID, ENTRA_CLIENT_ID and ENTRA_CLIENT_SECRET must be set in Vercel.";

/** Run one job and record it in jobs_runs. Never throws for a job failure: the run is marked failed. */
export async function runJob(sb: SupabaseClient, key: string | null, job: JobName, opts: { force?: boolean } & JobDeps = {}): Promise<JobResult> {
  const { data: runId, error: beginErr } = await sb.rpc("job_begin", { p_key: key, p_job: job });
  if (beginErr) throw Object.assign(new Error(beginErr.message), { code: beginErr.code });

  let ok = true;
  let result: Record<string, unknown> = {};
  try {
    result = await work(sb, key, job, opts);
    if (typeof result.error === "string") ok = false;
  } catch (e) {
    ok = false;
    result = { error: e instanceof Error ? e.message : String(e) };
  }
  await sb.rpc("job_end", { p_key: key, p_run: runId, p_ok: ok, p_result: result });
  return { job, ok, result };
}

async function work(sb: SupabaseClient, key: string | null, job: JobName, opts: { force?: boolean } & JobDeps): Promise<Record<string, unknown>> {
  const call = async (fn: string, args: Record<string, unknown>) => {
    const { data, error } = await sb.rpc(fn, args);
    if (error) throw new Error(error.message);
    return (data ?? {}) as Record<string, unknown>;
  };
  switch (job) {
    case "reminders":
      return call("job_reminders", { p_key: key });
    case "quarterly_prompt":
      return call("job_quarterly_prompt", { p_key: key, p_force: !!opts.force });
    case "holdings_match":
      return call("job_match_holdings", { p_key: key });
    case "audit_check":
      return call("job_audit_check", { p_key: key });
    case "entra_sync": {
      const graph = graphFrom(opts);
      if (!graph) return { error: MISSING_GRAPH };
      const users: EntraUser[] = await graph.listUsers();
      return call("job_sync_entra", {
        p_key: key,
        p_users: users.map((u) => ({
          id: u.id, displayName: u.displayName, mail: u.mail, userPrincipalName: u.userPrincipalName,
          accountEnabled: u.accountEnabled, jobTitle: u.jobTitle, officeLocation: u.officeLocation,
        })),
      });
    }
    case "email_outbox":
      return { ...(await sendOutbox(sb, key, opts)) };
  }
}

interface ClaimedEmail {
  id: string;
  to: string[];
  cc: string[];
  subject: string;
  template: string;
  related_entity: string | null;
  related_id: string | null;
  body: string | null;
  names: Record<string, string>;
}

interface Claim {
  enabled: boolean;
  mailbox: string | null;
  firm: { name?: string; description?: string; city?: string };
  app_url: string | null;
  demo_addresses: DemoHandling;
  redirect_to: string | null;
  emails: ClaimedEmail[];
}

export interface OutboxResult {
  sent: number;
  failed: number;
  skipped: number;
  retry: number;
  error?: string;
}

/**
 * Send what is queued in email_log through Graph, from the compliance mailbox. At most
 * `batches` × 25 emails per call (Graph allows about 30 a minute per mailbox).
 */
export async function sendOutbox(sb: SupabaseClient, key: string | null, deps: JobDeps & { batches?: number } = {}): Promise<OutboxResult> {
  const out: OutboxResult = { sent: 0, failed: 0, skipped: 0, retry: 0 };
  const graph = graphFrom(deps);
  for (let b = 0; b < (deps.batches ?? 1); b++) {
    const { data, error } = await sb.rpc("email_claim", { p_key: key, p_limit: 25 });
    if (error) throw new Error(error.message);
    const claim = data as Claim;
    if (!claim.enabled || !claim.emails.length) break;
    const appUrl = claim.app_url || "https://nishpaksh-eight.vercel.app";

    for (const e of claim.emails) {
      const mark = (status: "sent" | "failed" | "skipped" | "queued", err: string | null, delivered: string[] | null, note: string | null) =>
        sb.rpc("email_mark", { p_key: key, p_id: e.id, p_status: status, p_error: err, p_delivered_to: delivered, p_note: note });

      const plan = planDelivery({ to: e.to, cc: e.cc }, {
        mailbox: claim.mailbox ?? "", demo: claim.demo_addresses, redirectTo: claim.redirect_to,
      });
      if (plan.action === "skip") {
        await mark("skipped", null, null, plan.note);
        out.skipped++;
        continue;
      }
      if (!claim.mailbox) {
        await mark("failed", "No compliance mailbox is set. Enter it in Settings → General → Firm details.", null, plan.note);
        out.failed++;
        out.error = "No compliance mailbox is set.";
        continue;
      }
      if (!graph) {
        await mark("failed", MISSING_GRAPH, null, plan.note);
        out.failed++;
        out.error = MISSING_GRAPH;
        continue;
      }
      const html = renderEmail({
        subject: e.subject, body: e.body ?? "", template: e.template, relatedEntity: e.related_entity, relatedId: e.related_id,
        to: e.to, names: e.names ?? {}, appUrl, firm: claim.firm ?? {},
        demoRecipients: claim.demo_addresses === "redirect" ? plan.demoRecipients : [],
      });
      try {
        await graph.sendMail({ from: claim.mailbox, to: plan.to, cc: plan.cc, bcc: plan.bcc, subject: e.subject, html });
        await mark("sent", null, [...plan.to, ...plan.cc, ...plan.bcc], plan.note);
        out.sent++;
      } catch (err) {
        const msg = err instanceof Error ? err.message : String(err);
        if (err instanceof GraphError && err.status === 429) {
          await mark("queued", msg, null, plan.note);
          out.retry++;
        } else {
          await mark("failed", msg, null, plan.note);
          out.failed++;
          out.error = msg;
        }
      }
    }
    if (claim.emails.length < 25) break;
  }
  return out;
}
