import { db, logAudit } from '../db.ts';
import {
  computeInvoiceState,
  daysBetween,
  getMuscatDateParts,
  isWithinQuietHours,
  isWorkingDay,
} from './money.ts';
import { dispatchWhatsAppReminder } from './adapters.ts';

export interface SchedulerRunSummary {
  ran_at: string;
  muscat_date: string;
  promises_marked_broken: number;
  reminders_sent: number;
  reminders_skipped: number;
  details: Array<{ business_id: string; invoice_number: string; result: string }>;
}

export async function runBackgroundCollectionJobs(targetBusinessId?: string): Promise<SchedulerRunSummary> {
  const { isoDate, hhmm } = getMuscatDateParts();
  let promisesMarkedBroken = 0;
  let remindersSent = 0;
  let remindersSkipped = 0;
  const details: Array<{ business_id: string; invoice_number: string; result: string }> = [];

  const businesses = targetBusinessId
    ? (db.prepare(`SELECT * FROM businesses WHERE id = ?`).all(targetBusinessId) as any[])
    : (db.prepare(`SELECT * FROM businesses`).all() as any[]);

  for (const biz of businesses) {
    // 1. Detect overdue active promises and mark them broken
    const activePromises = db
      .prepare(
        `SELECT * FROM promises
         WHERE business_id = ? AND status = 'active' AND promised_date < ?`
      )
      .all(biz.id, isoDate) as any[];

    const policy = db
      .prepare(`SELECT * FROM reminder_policies WHERE business_id = ?`)
      .get(biz.id) as any;

    for (const prm of activePromises) {
      let stillUnpaid = true;
      if (prm.invoice_id) {
        const inv = db
          .prepare(`SELECT * FROM invoices WHERE id = ? AND business_id = ?`)
          .get(prm.invoice_id, biz.id) as any;
        if (inv) {
          const st = computeInvoiceState(inv, isoDate);
          if (st.outstanding_baisa <= 0) {
            db.prepare(`UPDATE promises SET status = 'kept', resolved_at = ? WHERE id = ?`).run(
              new Date().toISOString(),
              prm.id
            );
            stillUnpaid = false;
          }
        }
      }
      if (stillUnpaid) {
        db.prepare(`UPDATE promises SET status = 'broken', resolved_at = ? WHERE id = ?`).run(
          new Date().toISOString(),
          prm.id
        );
        promisesMarkedBroken++;
        logAudit({
          businessId: biz.id,
          actorName: 'Background Scheduler',
          action: 'promise_marked_broken',
          entityType: 'promise',
          entityId: prm.id,
          details: { promised_date: prm.promised_date, invoice_id: prm.invoice_id },
        });
        if (policy?.auto_resume_on_broken_promise && prm.invoice_id) {
          db.prepare(
            `UPDATE invoices SET reminders_paused = 0, pause_reason = '' WHERE id = ? AND business_id = ? AND has_open_dispute = 0`
          ).run(prm.invoice_id, biz.id);
        }
      }
    }

    // 2. Evaluate scheduled WhatsApp reminders
    if (!policy || !policy.enabled) continue;

    const weekends = JSON.parse(biz.weekend_days_json || '[5,6]');
    const holidays = JSON.parse(biz.holidays_json || '[]');
    if (
      isWithinQuietHours(hhmm, biz.quiet_hours_start, biz.quiet_hours_end) ||
      !isWorkingDay(isoDate, weekends, holidays)
    ) {
      continue;
    }

    const offsets: number[] = JSON.parse(policy.schedule_offsets_json || '[-3,0,3,7,14,30]');
    const openInvoices = db
      .prepare(`SELECT * FROM invoices WHERE business_id = ? AND reminders_paused = 0 AND has_open_dispute = 0`)
      .all(biz.id) as any[];

    for (const inv of openInvoices) {
      const state = computeInvoiceState(inv, isoDate);
      if (state.outstanding_baisa <= 0) continue;

      const deltaFromDue = daysBetween(inv.due_date, isoDate); // negative = before due, 0 = due today, positive = overdue
      if (!offsets.includes(deltaFromDue)) continue;

      const templateCode =
        deltaFromDue < 0
          ? 'pre_due_3d'
          : deltaFromDue === 0
          ? 'due_today'
          : deltaFromDue >= 14
          ? 'overdue_firm'
          : 'overdue_7d';

      const idemKey = `sched_${inv.id}_${isoDate}_${deltaFromDue}`;
      const alreadyExists = db
        .prepare(`SELECT id FROM whatsapp_messages WHERE business_id = ? AND idempotency_key = ?`)
        .get(biz.id, idemKey);
      if (alreadyExists) {
        remindersSkipped++;
        continue;
      }

      const res = await dispatchWhatsAppReminder({
        businessId: biz.id,
        invoiceId: inv.id,
        templateCode,
        triggeredBy: 'scheduler',
        idempotencyKey: idemKey,
        actorName: 'Background Scheduler',
      });

      if (res.ok) {
        remindersSent++;
        details.push({
          business_id: biz.id,
          invoice_number: inv.invoice_number,
          result: `Sent (${res.message?.status || 'simulated_sent'})`,
        });
      } else {
        remindersSkipped++;
        details.push({
          business_id: biz.id,
          invoice_number: inv.invoice_number,
          result: `Skipped: ${res.error}`,
        });
      }
    }
  }

  return {
    ran_at: new Date().toISOString(),
    muscat_date: isoDate,
    promises_marked_broken: promisesMarkedBroken,
    reminders_sent: remindersSent,
    reminders_skipped: remindersSkipped,
    details,
  };
}

let schedulerTimer: ReturnType<typeof setInterval> | null = null;

export function startBackgroundScheduler(): void {
  if (schedulerTimer) return;
  // Run once shortly after startup and then every 60 seconds while server runs
  setTimeout(() => {
    runBackgroundCollectionJobs().catch((err) => {
      console.error('Initial scheduler run failed:', err);
    });
  }, 5000);

  schedulerTimer = setInterval(() => {
    runBackgroundCollectionJobs().catch((err) => {
      console.error('Periodic scheduler run failed:', err);
    });
  }, 60000);
}
