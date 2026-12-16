package com.ghabga.app.notify

import android.content.Context
import androidx.work.CoroutineWorker
import androidx.work.Data
import androidx.work.ExistingWorkPolicy
import androidx.work.OneTimeWorkRequestBuilder
import androidx.work.WorkManager
import androidx.work.WorkerParameters
import com.ghabga.app.data.Repository
import com.ghabga.app.data.TripEvent
import com.ghabga.app.model.EventType
import java.util.concurrent.TimeUnit
import kotlinx.coroutines.launch

/**
 * Per-trip reminders at the right moment: the evening before, N hours before departure,
 * and web check-in for flights. Each is a one-off WorkManager job, rescheduled whenever trips change.
 */
object TripReminders {
    enum class Kind { DAY_BEFORE, HOURS_BEFORE, CHECKIN }

    private const val HOUR = 3_600_000L

    fun rescheduleAll(context: Context) {
        val repo = Repository.get(context)
        scope.launch {
            val now = System.currentTimeMillis()
            repo.events.all().forEach { e -> schedule(context, e, now) }
        }
    }

    private val scope = kotlinx.coroutines.CoroutineScope(kotlinx.coroutines.SupervisorJob() + kotlinx.coroutines.Dispatchers.IO)

    fun schedule(context: Context, e: TripEvent, now: Long = System.currentTimeMillis()) {
        val wm = WorkManager.getInstance(context)
        val s = Repository.get(context).prefs.current
        val t = e.eventTime
        Kind.entries.forEach { k ->
            val name = "trip-${e.id}-${k.name}"
            val at = when {
                t == null || e.dismissed || e.remindMuted || !s.notifyEvents -> null
                k == Kind.DAY_BEFORE -> java.time.Instant.ofEpochMilli(t).atZone(java.time.ZoneId.systemDefault()).toLocalDate().minusDays(1)
                    .atTime(19, 0).atZone(java.time.ZoneId.systemDefault()).toInstant().toEpochMilli().coerceAtMost(t - 6 * HOUR)
                k == Kind.HOURS_BEFORE -> if (s.tripHoursBefore > 0 && e.type != EventType.HOTEL) t - s.tripHoursBefore * HOUR else null
                k == Kind.CHECKIN -> if (s.tripCheckin && e.type == EventType.FLIGHT) t - 24 * HOUR else null
                else -> null
            }
            if (at == null || at <= now) { wm.cancelUniqueWork(name); return@forEach }
            val req = OneTimeWorkRequestBuilder<TripReminderWorker>()
                .setInitialDelay(at - now, TimeUnit.MILLISECONDS)
                .setInputData(Data.Builder().putLong("id", e.id).putString("kind", k.name).build())
                .build()
            wm.enqueueUniqueWork(name, ExistingWorkPolicy.REPLACE, req)
        }
    }
}

class TripReminderWorker(context: Context, params: WorkerParameters) : CoroutineWorker(context, params) {
    override suspend fun doWork(): Result {
        val repo = Repository.get(applicationContext)
        val e = repo.events.get(inputData.getLong("id", 0)) ?: return Result.success()
        val kind = runCatching { TripReminders.Kind.valueOf(inputData.getString("kind") ?: "") }.getOrNull() ?: return Result.success()
        val t = e.eventTime ?: return Result.success()
        if (e.dismissed || e.remindMuted || !repo.prefs.current.notifyEvents || t < System.currentTimeMillis()) return Result.success()
        Notifier.trip(applicationContext, e, kind)
        repo.events.update(e.copy(remindedAt = System.currentTimeMillis()))
        return Result.success()
    }
}
