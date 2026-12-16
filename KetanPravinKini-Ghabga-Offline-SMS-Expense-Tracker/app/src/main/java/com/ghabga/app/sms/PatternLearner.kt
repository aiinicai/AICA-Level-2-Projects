package com.ghabga.app.sms

import com.ghabga.app.model.Money
import java.util.regex.Pattern

/**
 * Learns a reusable template from an SMS the built-in parser missed.
 *
 * The user tells us which text is the amount (and optionally the merchant). We turn the SMS into a
 * regex where those spans become capture groups, every other run of digits becomes `\d+`
 * (dates, refs, balances change between messages) and whitespace is relaxed. Everything else must
 * match literally, so a template only fires on messages with the same wording from the same sender.
 */
object PatternLearner {

    data class Learned(val regex: String, val hasMerchant: Boolean)
    data class Match(val amountPaise: Long, val merchant: String?)

    fun learn(body: String, amountText: String, merchantText: String?): Learned? {
        val text = body.replace(Regex("\\s+"), " ").trim()
        val amtIdx = findAmountSpan(text, amountText) ?: return null
        val merchIdx = merchantText?.trim()?.takeIf { it.length >= 2 }?.let { m ->
            val i = text.indexOf(m, ignoreCase = true)
            if (i >= 0 && (i + m.length <= amtIdx.first || i > amtIdx.last)) i until i + m.length else null
        }

        val sb = StringBuilder("^")
        var i = 0
        val literal = StringBuilder()
        fun flush() {
            if (literal.isNotEmpty()) { sb.append(Pattern.quote(literal.toString())); literal.clear() }
        }
        while (i < text.length) {
            when {
                i == amtIdx.first -> { flush(); sb.append("(?<amt>[0-9][0-9,]*(?:\\.[0-9]{1,2})?)"); i = amtIdx.last + 1 }
                merchIdx != null && i == merchIdx.first -> { flush(); sb.append("(?<m>.+?)"); i = merchIdx.last + 1 }
                text[i].isDigit() -> {
                    flush()
                    while (i < text.length && text[i].isDigit()) i++
                    sb.append("\\d+")
                }
                text[i] == ' ' -> { flush(); sb.append("\\s+"); i++ }
                else -> { literal.append(text[i]); i++ }
            }
        }
        flush()
        sb.append("$")
        // Validate the template matches its own source.
        val learned = Learned(sb.toString(), merchIdx != null)
        return if (match(learned.regex, text) != null) learned else null
    }

    fun match(regex: String, body: String): Match? {
        val text = body.replace(Regex("\\s+"), " ").trim()
        return try {
            val m = Pattern.compile(regex, Pattern.CASE_INSENSITIVE).matcher(text)
            if (!m.matches()) return null
            val amt = Money.parse(m.group("amt")) ?: return null
            val merchant = if (regex.contains("(?<m>")) m.group("m")?.trim() else null
            Match(amt, merchant)
        } catch (e: Exception) {
            null
        }
    }

    private fun findAmountSpan(text: String, amountText: String): IntRange? {
        val target = Money.parse(amountText) ?: return null
        // Find the numeric token in the SMS whose value equals what the user typed.
        val rx = Regex("[0-9][0-9,]*(?:\\.[0-9]{1,2})?")
        for (m in rx.findAll(text)) {
            if (Money.parse(m.value) == target) return m.range
        }
        return null
    }
}
