package com.ghabga.app.notify

import com.ghabga.app.i18n.lc
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import androidx.work.CoroutineWorker
import androidx.work.ExistingPeriodicWorkPolicy
import androidx.work.PeriodicWorkRequestBuilder
import androidx.work.WorkManager
import androidx.work.WorkerParameters
import com.ghabga.app.data.BackupManager
import com.ghabga.app.data.PassVault
import com.ghabga.app.data.Repository
import com.ghabga.app.ui.Analytics
import com.ghabga.app.util.Time
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.launch
import java.util.concurrent.TimeUnit

/**
 * Runs a few times a day: bill / card-due and trip reminders, the monthly story, warranty reminders,
 * weekly auto-backup and raw-SMS retention cleanup.
 */
class ReminderWorker(context: Context, params: WorkerParameters) : CoroutineWorker(context, params) {

    override suspend fun doWork(): Result {
        val repo = Repository.get(applicationContext)
        val s = repo.prefs.current
        val now = System.currentTimeMillis()
        val dayMs = TimeUnit.DAYS.toMillis(1)

        if (s.notifyBills) {
            val horizon = now + TimeUnit.DAYS.toMillis(s.billReminderDays.toLong())
            for (b in repo.bills.pendingDueBefore(horizon)) {
                val due = b.dueDate ?: continue
                if (due < now - 3 * dayMs) continue // long overdue: stop nagging
                if (b.lastRemindedAt != null && now - b.lastRemindedAt < dayMs - TimeUnit.HOURS.toMillis(2)) continue
                Notifier.bill(applicationContext, b)
                repo.bills.update(b.copy(lastRemindedAt = now))
            }
        }
        // Trip reminders are exact one-off jobs; re-arm them in case the device rebooted or settings changed.
        runCatching { TripReminders.rescheduleAll(applicationContext) }
        runCatching { monthlyStory(repo, s) }
        runCatching { warranties(repo, now, dayMs) }
        runCatching { autoBackup(repo, s, now, dayMs) }
        runCatching { weeklySummary(repo, s) }
        runCatching { monthlyHealth(repo, s) }
        repo.applyRetention()
        return Result.success()
    }

    /** "Your money story is ready", once per cycle, from the cycle's start day. */
    private suspend fun monthlyStory(repo: Repository, s: com.ghabga.app.data.Settings) {
        if (!s.monthlyStory) return
        val key = Analytics.storyKey(s.storyDay)
        val book = applicationContext.getSharedPreferences("ghabga_work", Context.MODE_PRIVATE)
        if (s.lastStoryKey == key || book.getString("storyNotified", "") == key) return
        val story = Analytics.story(repo.txns.all(), repo.categories.all().associateBy { it.id }, s.storyDay)
        if (story.txnCount == 0 && story.income == 0L) return
        Notifier.story(applicationContext, story.label)
        book.edit().putString("storyNotified", key).apply()
    }

    /** Monday 9 am onwards, once per week: "your week in money". */
    private suspend fun weeklySummary(repo: Repository, s: com.ghabga.app.data.Settings) {
        if (!s.weeklySummary) return
        val nowDt = java.time.LocalDateTime.now()
        if (nowDt.dayOfWeek == java.time.DayOfWeek.MONDAY && nowDt.hour < 9) return
        val week = com.ghabga.app.ui.Summary.weekKey()
        val book = applicationContext.getSharedPreferences("ghabga_work", Context.MODE_PRIVATE)
        if (s.lastSummaryWeek == week || book.getString("weeklyNotified", "") == week) return
        val txns = repo.txns.all()
        val range = com.ghabga.app.util.Range(System.currentTimeMillis() - 7 * TimeUnit.DAYS.toMillis(1), System.currentTimeMillis())
        val t = Analytics.totals(txns, range)
        if (txns.none { it.timestamp in range }) return
        Notifier.weekly(applicationContext, "You spent ${com.ghabga.app.model.Money.format(t.spent, decimals = false)} in the last 7 days. Tap for tiles and tips.")
        book.edit().putString("weeklyNotified", week).apply()
    }

    /** Once a month: dormant / re-KYC / inactive bank accounts. */
    private suspend fun monthlyHealth(repo: Repository, s: com.ghabga.app.data.Settings) {
        if (!s.healthAlerts) return
        val key = Time.yearMonthKey()
        val book = applicationContext.getSharedPreferences("ghabga_work", Context.MODE_PRIVATE)
        if (book.getString("healthNotified", "") == key) return
        val items = com.ghabga.app.ui.AccountHealth.compute(repo.accounts.all(), repo.txns.all(), repo.notices.all(),
            repo.categories.all().associateBy { it.id }, s.dismissedHealth).filter { it.status != com.ghabga.app.ui.AccountHealth.Status.QUIET }
        book.edit().putString("healthNotified", key).apply()
        if (items.isEmpty()) return
        Notifier.health(applicationContext, items.size, "${items.first().title}: ${items.first().status.label.lc()}")
    }

    /** 30 days before a warranty ends, and again when it ends. */
    private suspend fun warranties(repo: Repository, now: Long, dayMs: Long) {
        val fmt = java.time.format.DateTimeFormatter.ofPattern("d MMM yyyy")
        for (a in repo.appliances.all()) {
            if (a.warrantyMonths <= 0) continue
            val ends = a.warrantyEnds
            val warnFrom = ends - 30 * dayMs
            val last = a.remindedAt ?: 0L
            val text = when {
                now in warnFrom until ends && last < warnFrom -> "ends on " + Time.date(ends).format(fmt)
                now in ends until ends + 7 * dayMs && last < ends -> "has ended"
                else -> null
            } ?: continue
            Notifier.warranty(applicationContext, a.id, a.name, text)
            repo.appliances.update(a.copy(remindedAt = now))
        }
    }

    /** Weekly encrypted backup to the file the user picked (e.g. on Google Drive). */
    private suspend fun autoBackup(repo: Repository, s: com.ghabga.app.data.Settings, now: Long, dayMs: Long) {
        if (!s.autoBackup || s.backupUri == null || s.backupPassEnc == null) return
        // SIM binding: never send a backup while the bound SIM is missing.
        if (com.ghabga.app.security.SimBinding.check(applicationContext, repo.prefs)) return
        if (now - s.lastBackupAt < 7 * dayMs - TimeUnit.HOURS.toMillis(4)) return
        val pass = PassVault.open(s.backupPassEnc) ?: return
        try { BackupManager(applicationContext, repo).export(android.net.Uri.parse(s.backupUri), pass, s.backupPhotos) }
        finally { pass.fill(' ') }
    }

    companion object {
        fun schedule(context: Context) {
            val req = PeriodicWorkRequestBuilder<ReminderWorker>(8, TimeUnit.HOURS).build()
            WorkManager.getInstance(context).enqueueUniquePeriodicWork("ghabga-reminders", ExistingPeriodicWorkPolicy.KEEP, req)
        }
    }
}

/** Handles the "Looks right" action on a post-spend notification. */
class NotificationActionReceiver : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent) {
        if (intent.action == ACTION_COPY) {
            val label = intent.getStringExtra(EXTRA_LABEL) ?: return
            val value = intent.getStringExtra(EXTRA_VALUE) ?: return
            val cm = context.getSystemService(android.content.ClipboardManager::class.java)
            cm?.setPrimaryClip(android.content.ClipData.newPlainText(label, value))
            if (android.os.Build.VERSION.SDK_INT < 33) android.widget.Toast.makeText(context, "$label copied", android.widget.Toast.LENGTH_SHORT).show()
            return
        }
        if (intent.action != ACTION_CONFIRM) return
        val id = intent.getLongExtra(EXTRA_TXN, -1)
        val notif = intent.getIntExtra(EXTRA_NOTIF, 0)
        val pending = goAsync()
        scope.launch {
            try {
                if (id > 0) Repository.get(context).confirmCategory(id)
                Notifier.cancel(context, 10_000 + notif)
            } finally { pending.finish() }
        }
    }

    companion object {
        const val ACTION_CONFIRM = "com.ghabga.app.CONFIRM_CATEGORY"
        const val ACTION_COPY = "com.ghabga.app.COPY_TEXT"
        const val EXTRA_LABEL = "label"
        const val EXTRA_VALUE = "value"
        const val EXTRA_TXN = "txn"
        const val EXTRA_NOTIF = "notif"
        private val scope = CoroutineScope(SupervisorJob() + Dispatchers.IO)
    }
}
