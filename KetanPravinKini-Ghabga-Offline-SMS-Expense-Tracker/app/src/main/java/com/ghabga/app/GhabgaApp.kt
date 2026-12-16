package com.ghabga.app

import android.app.Application
import com.ghabga.app.data.Repository
import com.ghabga.app.notify.Notifier
import com.ghabga.app.notify.ReminderWorker
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.launch

class GhabgaApp : Application() {
    val appScope = CoroutineScope(SupervisorJob() + Dispatchers.IO)

    override fun onCreate() {
        super.onCreate()
        Notifier.createChannels(this)
        // WorkManager may be unavailable in some test environments; reminders are best-effort.
        runCatching { ReminderWorker.schedule(this) }
        runCatching { com.ghabga.app.notify.TripReminders.rescheduleAll(this) }
        appScope.launch { Repository.get(this@GhabgaApp).ensureSeeded() }
    }
}
