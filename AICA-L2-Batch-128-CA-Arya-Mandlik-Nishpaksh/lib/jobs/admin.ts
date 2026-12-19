import "server-only";
import { createClient } from "@/lib/supabase/server";
import { requirePerson } from "@/lib/session";
import { runJob, sendOutbox, type JobName, type JobResult, type OutboxResult } from "./run";

/**
 * The Admin's "Run now" buttons and actions that should email at once (launch campaign, add a
 * person, send a reminder). They run as the signed-in Admin; the database checks that.
 */
export async function runNowAsAdmin(job: JobName, opts: { force?: boolean } = {}): Promise<{ run: JobResult; outbox: OutboxResult | null }> {
  const person = await requirePerson();
  if (person.firm_role !== "admin") throw new Error("Only the Admin runs jobs.");
  const sb = await createClient();
  const run = job === "email_outbox"
    ? await (async () => {
        const out = await sendOutbox(sb, null, { batches: 2 });
        const { data } = await sb.rpc("job_begin", { p_key: null, p_job: "email_outbox" });
        await sb.rpc("job_end", { p_key: null, p_run: data, p_ok: !out.failed, p_result: out });
        return { job, ok: !out.failed, result: { ...out } } as JobResult;
      })()
    : await runJob(sb, null, job, opts);
  const outbox = job === "email_outbox" ? null : await flushOutbox();
  return { run, outbox };
}

/** Send whatever is queued right away (Admin only; for everyone else the scheduler sends within a minute). */
export async function flushOutbox(): Promise<OutboxResult | null> {
  const person = await requirePerson();
  if (person.firm_role !== "admin") return null;
  try {
    return await sendOutbox(await createClient(), null, { batches: 2 });
  } catch {
    return null; // the scheduler will pick it up
  }
}

/** One line for a toast. */
export function outboxLine(o: OutboxResult | null): string {
  if (!o) return "";
  const parts: string[] = [];
  if (o.sent) parts.push(`${o.sent} email${o.sent === 1 ? "" : "s"} sent`);
  if (o.skipped) parts.push(`${o.skipped} to demo addresses kept in the log`);
  if (o.failed) parts.push(`${o.failed} failed (see Email Log)`);
  return parts.join(", ");
}
