package com.ghabga.app.notify

import android.app.Notification
import android.content.ComponentName
import android.content.Context
import android.service.notification.NotificationListenerService
import android.service.notification.StatusBarNotification
import androidx.core.app.NotificationManagerCompat
import com.ghabga.app.data.Repository
import com.ghabga.app.sms.OrderParser
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.launch

/**
 * Optional, user-enabled. Android delivers every notification to a listener, so the first thing we do is drop anything that
 * isn't from an app the user allowed: supported food / grocery / shopping apps (order insights) or the banking / wallet apps
 * they ticked (bank-app alerts). Nothing else is read or kept, and everything stays on this phone.
 */
class OrderListener : NotificationListenerService() {
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.IO)

    override fun onNotificationPosted(sbn: StatusBarNotification?) {
        val n = sbn ?: return
        val pkg = n.packageName
        val repo = Repository.get(applicationContext)
        val s = repo.prefs.current
        val order = s.readOrders && OrderParser.app(pkg) != null
        val bank = s.readBankNotifs && pkg in s.bankApps
        if (!order && !bank) return                                    // not an allowed app → ignored immediately
        if (n.isOngoing && n.notification.category == Notification.CATEGORY_PROGRESS) return
        val ex = n.notification.extras ?: return
        val title = ex.getCharSequence(Notification.EXTRA_TITLE)?.toString()
        val text = (ex.getCharSequence(Notification.EXTRA_BIG_TEXT) ?: ex.getCharSequence(Notification.EXTRA_TEXT))?.toString()
        val at = n.postTime
        if (order) scope.launch { runCatching { repo.ingestOrderNotification(pkg, title, text, at) } }
        // A group summary repeats its children ("3 new transactions"): only the individual alerts are read.
        if (bank && n.notification.flags and Notification.FLAG_GROUP_SUMMARY == 0) {
            val label = runCatching { packageManager.getApplicationLabel(packageManager.getApplicationInfo(pkg, 0)).toString() }.getOrDefault("")
            scope.launch { runCatching { repo.ingestBankNotification(pkg, label, title, text, at) } }
        }
    }

    companion object {
        fun isEnabled(context: Context): Boolean = NotificationManagerCompat.getEnabledListenerPackages(context).contains(context.packageName)
        fun component(context: Context) = ComponentName(context, OrderListener::class.java)
    }
}
