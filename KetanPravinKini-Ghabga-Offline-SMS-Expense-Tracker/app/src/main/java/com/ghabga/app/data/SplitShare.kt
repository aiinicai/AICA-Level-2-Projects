package com.ghabga.app.data

import com.ghabga.app.model.Money
import com.ghabga.app.util.Time
import java.util.Base64

data class SplitShareInput(val name: String, val paise: Long, val phone: String? = null)

/**
 * Ghabga ↔ Ghabga split messages. There is no server: the code travels inside a normal WhatsApp/SMS message that the
 * user chooses to send, and the friend shares it back into Ghabga. Only the fields below are included.
 */
data class SplitMessage(
    val kind: Kind,
    val token: String,
    val from: String,
    val phone: String?,
    val title: String,
    val paise: Long,
    val date: Long,
) {
    enum class Kind { REQUEST, PAID }

    fun encode(): String {
        val raw = listOf(kind.name, token, from, phone ?: "", title, paise.toString(), date.toString()).joinToString(SEP) { it.replace(SEP, " ") }
        return PREFIX + Base64.getUrlEncoder().withoutPadding().encodeToString(raw.toByteArray(Charsets.UTF_8))
    }

    companion object {
        private const val PREFIX = "GHABGA-SPLIT:1:"
        private const val SEP = "\u001F"
        private val codeRx = Regex("GHABGA-SPLIT:1:([A-Za-z0-9_-]{8,1200})")

        /** Finds and validates a split code inside any shared text. Anything malformed is rejected. */
        fun find(text: String): SplitMessage? {
            val b64 = codeRx.find(text)?.groupValues?.get(1) ?: return null
            val raw = runCatching { String(Base64.getUrlDecoder().decode(b64), Charsets.UTF_8) }.getOrNull() ?: return null
            val p = raw.split(SEP)
            if (p.size != 7) return null
            val kind = runCatching { Kind.valueOf(p[0]) }.getOrNull() ?: return null
            val token = p[1].takeIf { Regex("^[A-Za-z0-9-]{6,40}$").matches(it) } ?: return null
            fun clean(s: String, max: Int) = s.filter { !it.isISOControl() }.trim().take(max)
            val paise = p[5].toLongOrNull()?.takeIf { it in 1..10_000_000_00L } ?: return null
            val date = p[6].toLongOrNull() ?: return null
            return SplitMessage(kind, token, clean(p[2], 60).ifBlank { "Friend" }, clean(p[3], 16).filter { it.isDigit() || it == '+' }.ifBlank { null },
                clean(p[4], 80).ifBlank { "Shared expense" }, paise, date)
        }

        fun requestText(friend: String, title: String, share: Long, date: Long, msg: SplitMessage) =
            "Hi ${friend.substringBefore(' ')}! Your share for \"$title\" (${Time.short(date)}) is ${Money.format(share)}.\n\n" +
                "Using Ghabga? Share this message to Ghabga to add it automatically:\n${msg.encode()}"

        fun paidText(to: String, title: String, share: Long, msg: SplitMessage) =
            "Hi ${to.substringBefore(' ')}, I've paid you ${Money.format(share)} for \"$title\".\n\nGhabga: ${msg.encode()}"
    }
}
