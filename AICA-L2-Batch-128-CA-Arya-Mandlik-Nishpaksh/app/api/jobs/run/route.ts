import { createClient } from "@supabase/supabase-js";
import { type NextRequest } from "next/server";
import { supabasePublishableKey, supabaseUrl } from "@/lib/supabase/env";
import { isJobName, runJob, sendOutbox, type JobResult } from "@/lib/jobs/run";

/**
 * Job runner, called by Supabase pg_cron (DEVELOPMENT_PLAN §3):
 *
 *   POST /api/jobs/run   x-job-key: nsk_job_…   {"jobs": ["entra_sync"]}
 *
 * The key is checked inside the database by every job function, so this route holds no
 * secret of its own. After the jobs, whatever email they queued is sent through Microsoft Graph.
 */
export const dynamic = "force-dynamic";
export const maxDuration = 60;

export async function POST(req: NextRequest) {
  const key = req.headers.get("x-job-key");
  if (!key) return Response.json({ ok: false, error: "missing_job_key" }, { status: 401 });
  const body = (await req.json().catch(() => ({}))) as { jobs?: unknown };
  const jobs = Array.isArray(body.jobs) ? body.jobs.filter(isJobName) : [];
  if (!jobs.length) return Response.json({ ok: false, error: "no_jobs" }, { status: 400 });

  const sb = createClient(supabaseUrl(), supabasePublishableKey(), { auth: { persistSession: false, autoRefreshToken: false } });
  const results: JobResult[] = [];
  try {
    for (const job of jobs.filter((j) => j !== "email_outbox")) results.push(await runJob(sb, key, job));
    // Send what the jobs (or anyone in the app) queued. Logged as a run only when it did something.
    const outbox = await sendOutbox(sb, key, { batches: 2 });
    if (outbox.sent + outbox.failed + outbox.skipped > 0) {
      const { data: run } = await sb.rpc("job_begin", { p_key: key, p_job: "email_outbox" });
      await sb.rpc("job_end", { p_key: key, p_run: run, p_ok: !outbox.failed, p_result: outbox });
    }
    results.push({ job: "email_outbox", ok: !outbox.failed, result: { ...outbox } });
  } catch (e) {
    const code = (e as { code?: string }).code;
    if (code === "42501") return Response.json({ ok: false, error: "invalid_job_key" }, { status: 401 });
    return Response.json({ ok: false, error: "server_error", message: e instanceof Error ? e.message : String(e) }, { status: 500 });
  }
  return Response.json({ ok: results.every((r) => r.ok), results }, { headers: { "Cache-Control": "no-store" } });
}
