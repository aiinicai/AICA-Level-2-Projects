package com.ghabga.app.sms

import android.Manifest
import android.content.Context
import android.content.pm.PackageManager
import android.provider.Telephony
import androidx.core.content.ContextCompat
import com.ghabga.app.data.IngestOutcome
import com.ghabga.app.data.Repository
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import java.util.concurrent.TimeUnit

data class InboxSms(val sender: String, val body: String, val timestamp: Long)

data class ScanResult(val scanned: Int, val transactions: Int, val bills: Int, val events: Int, val ignored: Int)

/** Reads the SMS inbox locally. Personal threads are skipped before their text is even parsed. */
object InboxScanner {

    fun hasPermission(context: Context) =
        ContextCompat.checkSelfPermission(context, Manifest.permission.READ_SMS) == PackageManager.PERMISSION_GRANTED

    suspend fun read(context: Context, days: Int, limit: Int = 5000): List<InboxSms> = withContext(Dispatchers.IO) {
        if (!hasPermission(context)) return@withContext emptyList()
        val since = System.currentTimeMillis() - TimeUnit.DAYS.toMillis(days.toLong())
        val out = ArrayList<InboxSms>()
        context.contentResolver.query(
            Telephony.Sms.Inbox.CONTENT_URI,
            arrayOf(Telephony.Sms.ADDRESS, Telephony.Sms.BODY, Telephony.Sms.DATE),
            "${Telephony.Sms.DATE} >= ?", arrayOf(since.toString()),
            "${Telephony.Sms.DATE} ASC",
        )?.use { c ->
            val a = c.getColumnIndexOrThrow(Telephony.Sms.ADDRESS)
            val b = c.getColumnIndexOrThrow(Telephony.Sms.BODY)
            val d = c.getColumnIndexOrThrow(Telephony.Sms.DATE)
            while (c.moveToNext() && out.size < limit) {
                val sender = c.getString(a) ?: continue
                if (Institutions.isPersonalSender(sender)) continue
                out.add(InboxSms(sender, c.getString(b) ?: "", c.getLong(d)))
            }
        }
        out
    }

    suspend fun scan(context: Context, days: Int, onProgress: (Int, Int) -> Unit = { _, _ -> }): ScanResult {
        val repo = Repository.get(context)
        val msgs = read(context, days)
        var t = 0; var b = 0; var e = 0; var ig = 0
        msgs.forEachIndexed { i, m ->
            when (repo.ingestSms(m.sender, m.body, m.timestamp, live = false)) {
                IngestOutcome.TRANSACTION -> t++
                IngestOutcome.BILL, IngestOutcome.BILL_PAID -> b++
                IngestOutcome.EVENT -> e++
                else -> ig++
            }
            if (i % 25 == 0) onProgress(i + 1, msgs.size)
        }
        onProgress(msgs.size, msgs.size)
        repo.prefs.update { it.copy(lastScanAt = System.currentTimeMillis()) }
        return ScanResult(msgs.size, t, b, e, ig)
    }

    /**
     * Messages from service senders that the parser skipped but that look like they might be money
     * related (they contain an amount). Shown in "Report a missed SMS".
     */
    suspend fun unrecognised(context: Context, days: Int = 60): List<InboxSms> = withContext(Dispatchers.Default) {
        read(context, days).filter { m ->
            val r = SmsParser.parse(m.sender, m.body, m.timestamp)
            r is SmsResult.Ignored && (r.reason == SmsResult.Reason.NOT_FINANCIAL || r.reason == SmsResult.Reason.NO_AMOUNT) &&
                (SmsParser.hasAnyAmount(m.body) || Regex("[0-9][0-9,]*\\.[0-9]{2}").containsMatchIn(m.body))
        }.sortedByDescending { it.timestamp }.take(200)
    }
}
