package com.ghabga.app.sms

import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.provider.Telephony
import com.ghabga.app.data.Repository
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.launch

/** Receives new SMS and parses them on-device. Nothing is sent anywhere. */
class SmsReceiver : BroadcastReceiver() {

    override fun onReceive(context: Context, intent: Intent) {
        if (intent.action != Telephony.Sms.Intents.SMS_RECEIVED_ACTION) return
        val parts = Telephony.Sms.Intents.getMessagesFromIntent(intent) ?: return
        if (parts.isEmpty()) return
        // Multipart messages arrive as several PDUs from the same sender — join them.
        val grouped = parts.groupBy { it.displayOriginatingAddress ?: it.originatingAddress ?: "" }
        val pending = goAsync()
        scope.launch {
            try {
                val repo = Repository.get(context)
                for ((sender, msgs) in grouped) {
                    val body = msgs.joinToString("") { it.displayMessageBody ?: it.messageBody ?: "" }
                    val ts = msgs.first().timestampMillis.takeIf { it > 0 } ?: System.currentTimeMillis()
                    repo.ingestSms(sender, body, ts, live = true)
                }
            } finally {
                pending.finish()
            }
        }
    }

    companion object {
        private val scope = CoroutineScope(SupervisorJob() + Dispatchers.IO)
    }
}
