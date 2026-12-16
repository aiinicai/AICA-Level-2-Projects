package com.ghabga.app.notify

import com.ghabga.app.i18n.lc
import com.ghabga.app.i18n.tr
import android.Manifest
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import androidx.core.app.NotificationCompat
import androidx.core.app.NotificationManagerCompat
import androidx.core.content.ContextCompat
import com.ghabga.app.MainActivity
import com.ghabga.app.R
import com.ghabga.app.data.Bill
import com.ghabga.app.data.Category
import com.ghabga.app.data.TripEvent
import com.ghabga.app.data.Txn
import com.ghabga.app.model.BillType
import com.ghabga.app.model.Money
import com.ghabga.app.util.Time

object Notifier {
    const val CH_SPEND = "spend"
    const val CH_BUDGET = "budget"
    const val CH_BILLS = "bills"
    const val CH_EVENTS = "events"
    const val CH_ALERTS = "alerts"
    const val CH_REPORT = "report"
    const val CH_WARRANTY = "warranty"
    const val EXTRA_ROUTE = "route"

    fun createChannels(context: Context) {
        val nm = context.getSystemService(NotificationManager::class.java)
        listOf(
            NotificationChannel(CH_SPEND, tr("New spends"), NotificationManager.IMPORTANCE_DEFAULT).apply { description = tr("Prompt to categorise a transaction right after it happens") },
            NotificationChannel(CH_BUDGET, tr("Budget warnings"), NotificationManager.IMPORTANCE_HIGH).apply { description = tr("When a budget or category cap is nearly used up or exceeded") },
            NotificationChannel(CH_BILLS, tr("Bills & card dues"), NotificationManager.IMPORTANCE_HIGH).apply { description = tr("Reminders before utility bills and credit card payments are due") },
            NotificationChannel(CH_EVENTS, tr("Trips & bookings"), NotificationManager.IMPORTANCE_DEFAULT).apply { description = tr("Upcoming travel and event bookings") },
            NotificationChannel(CH_ALERTS, tr("Big & foreign spends"), NotificationManager.IMPORTANCE_HIGH).apply { description = tr("A large spend or a spend in another currency / abroad") },
            NotificationChannel(CH_REPORT, tr("Monthly money story"), NotificationManager.IMPORTANCE_DEFAULT).apply { description = tr("Your income and spending story at the start of each cycle") },
            NotificationChannel(CH_WARRANTY, tr("Warranty reminders"), NotificationManager.IMPORTANCE_DEFAULT).apply { description = tr("Before an appliance's warranty runs out") },
        ).forEach(nm::createNotificationChannel)
    }

    private fun canPost(context: Context) =
        ContextCompat.checkSelfPermission(context, Manifest.permission.POST_NOTIFICATIONS) == PackageManager.PERMISSION_GRANTED ||
            android.os.Build.VERSION.SDK_INT < 33

    fun openIntent(context: Context, route: String, req: Int): PendingIntent {
        val i = Intent(context, MainActivity::class.java).apply {
            flags = Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_SINGLE_TOP
            putExtra(EXTRA_ROUTE, route)
        }
        return PendingIntent.getActivity(context, req, i, PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE)
    }

    private fun post(context: Context, id: Int, n: NotificationCompat.Builder) {
        if (!canPost(context)) return
        try { NotificationManagerCompat.from(context).notify(id, n.build()) } catch (_: SecurityException) { }
    }

    private fun base(context: Context, channel: String) = NotificationCompat.Builder(context, channel)
        .setSmallIcon(R.drawable.ic_notification)
        .setColor(0xFF1F5A43.toInt())
        .setAutoCancel(true)

    /** "₹450 at Swiggy → Food & Dining?" with one-tap confirm or change. */
    fun postSpend(context: Context, t: Txn, cat: Category?) {
        val id = (t.id % Int.MAX_VALUE).toInt()
        val confirm = PendingIntent.getBroadcast(
            context, id, Intent(context, NotificationActionReceiver::class.java).apply {
                action = NotificationActionReceiver.ACTION_CONFIRM
                putExtra(NotificationActionReceiver.EXTRA_TXN, t.id)
                putExtra(NotificationActionReceiver.EXTRA_NOTIF, id)
            },
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE,
        )
        val where = t.merchant?.let { " at $it" } ?: ""
        val n = base(context, CH_SPEND)
            .setContentTitle(tr("{0} spent{1}", Money.format(t.amountPaise), where))
            .setContentText(tr("Filed under {0}. Tap to change.", cat?.label ?: tr("Miscellaneous")))
            .setContentIntent(openIntent(context, "txn/${t.id}", id))
            .addAction(0, tr("Looks right"), confirm)
            .addAction(0, tr("Change"), openIntent(context, "txn/${t.id}", id + 1))
        post(context, 10_000 + id, n)
    }

    fun bigSpend(context: Context, t: Txn, cat: Category?) {
        val id = (t.id % Int.MAX_VALUE).toInt()
        val text = (t.merchant?.let { tr("At {0} · ", it) } ?: "") + (cat?.label ?: "") + tr(". Wasn't you? Contact your bank right away.")
        post(context, 50_000 + (id and 0xFFFF), base(context, CH_ALERTS)
            .setContentTitle(tr("Big spend: {0}", Money.format(t.amountPaise)))
            .setContentText(text).setStyle(NotificationCompat.BigTextStyle().bigText(text))
            .setContentIntent(openIntent(context, "txn/${t.id}", id)))
    }

    fun foreignSpend(context: Context, t: Txn) {
        val id = (t.id % Int.MAX_VALUE).toInt()
        val fx = if (t.foreignAmount != null && t.foreignCurrency != null && t.foreignCurrency != "INTL") "${t.foreignCurrency} ${Money.toPlainString(t.foreignAmount)} (≈ ${Money.format(t.amountPaise)})"
            else Money.format(t.amountPaise)
        val text = fx + (t.merchant?.let { tr(" at {0}", it) } ?: "") + tr(". If this wasn't you, block the card in your bank app.")
        post(context, 51_000 + (id and 0xFFFF), base(context, CH_ALERTS)
            .setContentTitle(tr("International / foreign currency spend"))
            .setContentText(text).setStyle(NotificationCompat.BigTextStyle().bigText(text))
            .setContentIntent(openIntent(context, "txn/${t.id}", id)))
    }

    fun story(context: Context, label: String) {
        post(context, 60_001, base(context, CH_REPORT).setContentTitle(tr("Your {0} money story is ready", label))
            .setContentText(tr("See how you earned, spent and saved — in 30 seconds."))
            .setContentIntent(openIntent(context, "story", 60_001)))
    }

    /** A bank says an account is dormant / needs re-KYC. Sent once per bank account per fortnight. */
    fun accountNotice(context: Context, kind: String, institution: String, last4: String?) {
        val book = context.getSharedPreferences("ghabga_work", Context.MODE_PRIVATE)
        val key = "notice_${kind}_${institution}_${last4.orEmpty()}"
        if (System.currentTimeMillis() - book.getLong(key, 0) < 14L * 24 * 3_600_000) return
        book.edit().putLong(key, System.currentTimeMillis()).apply()
        val acct = institution + (last4?.let { " ••$it" } ?: "")
        val (title, text) = if (kind == "DORMANT") tr("{0} may be dormant", acct) to tr("Your bank says this account is inoperative. Reactivate it with a small transaction or at the branch, or close it if unused.")
        else tr("{0}: re-KYC due", acct) to tr("Update KYC only via the bank's official app, net banking or branch. Never through SMS links or callers.")
        post(context, 80_000 + (key.hashCode() and 0x0FFF), base(context, CH_ALERTS).setContentTitle(title).setContentText(text)
            .setStyle(NotificationCompat.BigTextStyle().bigText(text))
            .setContentIntent(openIntent(context, "health", 80_000)))
    }

    /** Monthly: "2 bank accounts need attention". */
    fun health(context: Context, count: Int, first: String) {
        val text = "$first" + (if (count > 1) tr(" and {0} more", count - 1) else "") + tr(". See what to do.")
        post(context, 80_001, base(context, CH_REPORT).setContentTitle(if (count == 1) tr("A bank account needs attention") else tr("{0} bank accounts need attention", count))
            .setContentText(text).setStyle(NotificationCompat.BigTextStyle().bigText(text))
            .setContentIntent(openIntent(context, "health", 80_001)))
    }

    fun weekly(context: Context, line: String) {
        post(context, 60_002, base(context, CH_REPORT).setContentTitle(tr("Your week in money is ready"))
            .setContentText(line).setStyle(NotificationCompat.BigTextStyle().bigText(line))
            .setContentIntent(openIntent(context, "summary", 60_002)))
    }

    fun warranty(context: Context, id: Long, name: String, whenText: String) {
        post(context, 70_000 + (id % 10_000).toInt(), base(context, CH_WARRANTY).setContentTitle(tr("{0} warranty {1}", name, whenText))
            .setContentText(tr("Check it now, and book any service visit while it's still covered."))
            .setContentIntent(openIntent(context, "appliance/$id", id.toInt())))
    }

    fun budget(context: Context, id: Int, title: String, text: String) {
        post(context, 20_000 + (id and 0xFFFF), base(context, CH_BUDGET).setContentTitle(title).setContentText(text)
            .setStyle(NotificationCompat.BigTextStyle().bigText(text))
            .setContentIntent(openIntent(context, "budgets", id)))
    }

    fun bill(context: Context, b: Bill) {
        val what = if (b.type == BillType.CREDIT_CARD) tr("{0} card payment", b.provider) else tr("{0} {1} bill", b.provider, b.type.label.lc())
        val amt = b.amountPaise?.let { tr(" of {0}", Money.format(it)) } ?: ""
        val due = b.dueDate?.let { Time.relativeDue(it).replaceFirstChar { c -> c.lowercase() } } ?: tr("due soon")
        val text = tr("Your {0}{1} is {2}.", what, amt, due) + (b.minDuePaise?.let { tr(" Minimum due {0}.", Money.format(it)) } ?: "")
        post(context, 30_000 + (b.id % 10_000).toInt(), base(context, CH_BILLS).setContentTitle(what.replaceFirstChar { it.uppercase() })
            .setContentText(text).setStyle(NotificationCompat.BigTextStyle().bigText(text))
            .setContentIntent(openIntent(context, "bills", b.id.toInt())))
    }

    fun event(context: Context, e: TripEvent) {
        val whenText = e.eventTime?.let { Time.full(it) } ?: "soon"
        post(context, 40_000 + (e.id % 10_000).toInt(), base(context, CH_EVENTS).setContentTitle(tr("Upcoming: {0}", e.title))
            .setContentText(listOfNotNull(e.subtitle, whenText).joinToString(" · "))
            .setContentIntent(openIntent(context, "events", e.id.toInt())))
    }

    /** Trip reminder with the booking details and a one-tap "Copy PNR". */
    fun trip(context: Context, e: TripEvent, kind: TripReminders.Kind) {
        val id = 41_000 + (e.id % 9_000).toInt()
        val details = com.ghabga.app.sms.TripDetails.decode(e.details)
        val primary = com.ghabga.app.sms.TripDetails.primary(details, e.reference)
        val whenText = e.eventTime?.let { Time.full(it) } ?: ""
        val title = when (kind) {
            TripReminders.Kind.DAY_BEFORE -> tr("Tomorrow: {0}", e.title)
            TripReminders.Kind.HOURS_BEFORE -> tr("{0} soon: {1}", e.type.label, e.title)
            TripReminders.Kind.CHECKIN -> tr("Web check-in is open: {0}", e.title)
        }
        val lines = listOfNotNull(e.subtitle, whenText.ifBlank { null }) + details.take(5).map { "${it.first}: ${it.second}" }
        val text = lines.joinToString("\n")
        val n = base(context, CH_EVENTS).setContentTitle(title).setContentText(lines.take(2).joinToString(" · "))
            .setStyle(NotificationCompat.BigTextStyle().bigText(text))
            .setContentIntent(openIntent(context, "events", id))
        if (primary != null) {
            val copy = PendingIntent.getBroadcast(context, id, Intent(context, NotificationActionReceiver::class.java).apply {
                action = NotificationActionReceiver.ACTION_COPY
                putExtra(NotificationActionReceiver.EXTRA_LABEL, primary.first)
                putExtra(NotificationActionReceiver.EXTRA_VALUE, primary.second)
            }, PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE)
            n.addAction(0, tr("Copy {0}", primary.first), copy)
        }
        post(context, id, n)
    }

    fun cancel(context: Context, id: Int) = NotificationManagerCompat.from(context).cancel(id)
}
