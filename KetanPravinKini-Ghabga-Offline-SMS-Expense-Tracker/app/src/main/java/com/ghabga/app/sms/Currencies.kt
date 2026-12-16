package com.ghabga.app.sms

import kotlin.math.roundToLong

/**
 * Finds money amounts in bank/wallet messages from anywhere: ISO codes (AED 250.00, 250.00 AED), local symbols
 * (₹ $ S$ RM Rp Ksh ₦ R$ € £ د.إ ر.س …), both decimal conventions (1,234.56 / 1.234,56), Indian grouping and
 * Arabic-Indic digits. Amounts are returned in hundredths of their own currency.
 */
object Currencies {

    data class Found(val code: String, val minor: Long, val range: IntRange)

    /** Currencies whose messages normally use a decimal comma (1.234,56). */
    private val commaDecimal = setOf("EUR", "BRL", "IDR", "ARS", "CLP", "COP", "TRY", "PLN", "CZK", "HUF", "SEK", "NOK", "DKK", "ZAR", "XOF", "XAF", "MAD", "VND", "UAH", "RON", "BGN", "PYG", "UYU")
    /** Three-decimal currencies (1.250 KWD = one dinar 250 fils). */
    private val threeDecimal = setOf("KWD", "BHD", "OMR", "JOD", "TND", "LYD", "IQD")
    private val dollarBases = setOf("USD", "SGD", "AUD", "CAD", "NZD", "HKD", "TWD", "MXN", "CLP", "COP", "ARS", "LRD", "NAD", "JMD", "TTD", "BSD", "FJD", "BND")
    private val rupeeBases = setOf("PKR", "LKR", "NPR", "MUR", "SCR")

    /** ISO 4217 codes recognised in text (most traded + every currency of the supported regions). */
    private val isoCodes = listOf(
        "INR", "USD", "EUR", "GBP", "AED", "SAR", "QAR", "KWD", "BHD", "OMR", "JOD", "EGP", "MAD", "TND", "ILS", "TRY",
        "SGD", "MYR", "IDR", "PHP", "THB", "VND", "HKD", "CNY", "JPY", "KRW", "TWD", "AUD", "NZD", "CAD", "CHF",
        "SEK", "NOK", "DKK", "PLN", "CZK", "HUF", "RON", "BGN", "UAH", "ZAR", "NGN", "KES", "GHS", "UGX", "TZS", "RWF",
        "ETB", "ZMW", "MWK", "BWP", "MUR", "XOF", "XAF", "BRL", "MXN", "ARS", "CLP", "COP", "PEN", "LKR", "NPR", "PKR",
        "BDT", "MMK", "KHR", "LAK", "BND", "FJD", "NAD", "SZL", "LSL", "AOA", "MZN", "SDG", "DZD", "LYD", "IQD", "YER",
    )

    /** Approximate units of INR per unit of each currency — only used when a message gives no home-currency figure (shown with "≈"). */
    val inrPer: Map<String, Double> = mapOf(
        "INR" to 1.0, "USD" to 84.5, "EUR" to 91.0, "GBP" to 107.0, "AED" to 23.0, "SGD" to 63.0, "AUD" to 55.0, "CAD" to 60.5,
        "JPY" to 0.56, "CHF" to 96.0, "THB" to 2.45, "MYR" to 19.0, "SAR" to 22.5, "QAR" to 23.2, "HKD" to 10.8, "NZD" to 50.0,
        "CNY" to 11.7, "LKR" to 0.29, "NPR" to 0.63, "IDR" to 0.0053, "OMR" to 219.0, "KWD" to 275.0, "BHD" to 224.0,
        "VND" to 0.0034, "ZAR" to 4.6, "TRY" to 2.5, "KRW" to 0.061, "JOD" to 119.0, "EGP" to 1.7, "MAD" to 8.6, "TND" to 27.0,
        "ILS" to 23.0, "PHP" to 1.48, "TWD" to 2.6, "SEK" to 8.0, "NOK" to 7.9, "DKK" to 12.2, "PLN" to 21.2, "CZK" to 3.7,
        "HUF" to 0.23, "RON" to 18.3, "BGN" to 46.5, "UAH" to 2.05, "NGN" to 0.055, "KES" to 0.65, "GHS" to 5.5, "UGX" to 0.023,
        "TZS" to 0.032, "RWF" to 0.063, "ETB" to 0.68, "ZMW" to 3.1, "MWK" to 0.049, "BWP" to 6.2, "MUR" to 1.85, "XOF" to 0.139,
        "XAF" to 0.139, "BRL" to 15.2, "MXN" to 4.6, "ARS" to 0.085, "CLP" to 0.089, "COP" to 0.02, "PEN" to 22.6, "PKR" to 0.30,
        "BDT" to 0.71, "MMK" to 0.04, "KHR" to 0.021, "LAK" to 0.0039, "BND" to 63.0, "FJD" to 37.5, "NAD" to 4.6, "SZL" to 4.6,
        "LSL" to 4.6, "AOA" to 0.092, "MZN" to 1.32, "SDG" to 0.14, "DZD" to 0.63, "LYD" to 17.4, "IQD" to 0.064, "YER" to 0.34,
    )

    /** Converts hundredths of [from] into hundredths of [to] at the approximate table rate; null if either is unknown. */
    fun convert(minor: Long, from: String, to: String): Long? {
        if (from == to) return minor
        val a = inrPer[from] ?: return null
        val b = inrPer[to] ?: return null
        return (minor * a / b).roundToLong().takeIf { it > 0 }
    }

    // ---- tokens --------------------------------------------------------------------------------------
    // Symbol tokens → code; "?" codes are resolved against the user's home currency (e.g. "$" is SGD in Singapore).
    private val symbolTokens: List<Pair<String, String>> = listOf(
        "US$" to "USD", "U\$S" to "USD", "S$" to "SGD", "SG$" to "SGD", "A$" to "AUD", "AU$" to "AUD", "C$" to "CAD", "CA$" to "CAD",
        "NZ$" to "NZD", "HK$" to "HKD", "NT$" to "TWD", "R$" to "BRL", "MX$" to "MXN", "GH₵" to "GHS", "GH¢" to "GHS", "E£" to "EGP",
        "₹" to "INR", "€" to "EUR", "£" to "GBP", "₩" to "KRW", "₱" to "PHP", "฿" to "THB", "₫" to "VND", "₦" to "NGN", "₵" to "GHS",
        "₺" to "TRY", "₪" to "ILS", "₴" to "UAH", "৳" to "BDT", "¥" to "?YEN", "$" to "?DOLLAR",
        "د.إ" to "AED", "ر.س" to "SAR", "ر.ق" to "QAR", "د.ك" to "KWD", "د.ب" to "BHD", "ر.ع" to "OMR", "ج.م" to "EGP", "د.م" to "MAD",
        "درهم" to "?DIRHAM", "ريال" to "?RIYAL", "دينار" to "?DINAR", "جنيه" to "EGP",
    )
    /** Word tokens (letters): need a non-letter on both sides. */
    private val wordTokens: List<Pair<String, String>> = listOf(
        "rupees" to "?RUPEE", "rs" to "?RUPEE", "dhs" to "AED", "dh" to "?DIRHAM", "sr" to "SAR", "qr" to "QAR", "kd" to "KWD",
        "bd" to "BHD", "ro" to "OMR", "ksh" to "KES", "kshs" to "KES", "ush" to "UGX", "tsh" to "TZS", "rm" to "MYR", "rp" to "IDR",
        "php" to "PHP", "cfa" to "XOF", "fcfa" to "XOF", "tl" to "TRY", "zł" to "PLN", "kr" to "?KRONA", "kč" to "CZK", "ft" to "HUF",
        "chf" to "CHF", "fr" to "CHF", "r" to "?RAND", "k" to "?KWACHA",
    )
    /** Short tokens that mean something else in ordinary text ("Sr. No", "Rm 4") — only trusted as the user's own currency. */
    private val homeOnly = setOf("sr", "qr", "kd", "bd", "ro", "dh", "fr", "ft", "tl", "kr", "rm", "rp", "r", "k", "php")
    /** ISO codes that are also ordinary words (TRY, PEN, CAD, MAD…) must be written in capitals; these are safe in any case. */
    private val caseFree = setOf("INR", "USD", "EUR", "GBP", "AED", "SAR", "QAR", "KWD", "BHD", "OMR", "SGD", "MYR", "IDR", "THB", "KES", "NGN",
        "GHS", "UGX", "TZS", "ZAR", "BRL", "MXN", "AUD", "NZD", "HKD", "CHF", "JPY", "CNY", "LKR", "NPR", "PKR", "BDT", "XOF", "XAF")

    private fun resolveToken(code: String, base: String): String? = when (code) {
        "?DOLLAR" -> if (base in dollarBases) base else "USD"
        "?YEN" -> if (base == "CNY") "CNY" else "JPY"
        "?RUPEE" -> if (base in rupeeBases) base else "INR"
        "?DIRHAM" -> if (base == "MAD") "MAD" else "AED"
        "?RIYAL" -> if (base in setOf("SAR", "QAR", "OMR", "YER")) base else "SAR"
        "?DINAR" -> if (base in setOf("KWD", "BHD", "JOD", "TND", "LYD", "IQD", "DZD")) base else "KWD"
        "?KRONA" -> if (base in setOf("SEK", "NOK", "DKK", "ISK")) base else "SEK"
        // Single letters are far too ambiguous unless they are the user's own currency.
        "?RAND" -> if (base == "ZAR") "ZAR" else null
        "?KWACHA" -> if (base == "ZMW" || base == "MWK") base else null
        else -> code
    }

    private const val NUM = "([0-9](?:[0-9.,']*[0-9])?)"
    private val tokenAlt: String = (symbolTokens.map { Regex.escape(it.first) } +
        isoCodes.map { if (it in caseFree) "(?<![A-Za-z])$it(?![A-Za-z])" else "(?<![A-Za-z])(?-i:$it)(?![A-Za-z])" } +
        wordTokens.map { "(?<![A-Za-z])${Regex.escape(it.first)}\\.?(?![A-Za-z])" })
        .sortedByDescending { it.length }.joinToString("|")
    private val prefixRx = Regex("($tokenAlt)\\s*[:.]?\\s*-?\\s*$NUM", RegexOption.IGNORE_CASE)
    /** Suffix form ("250.00 AED", "12,50 €") — only codes and symbols, and the number must stand on its own. */
    private val suffixRx = Regex(
        "(?<![A-Za-z0-9*#/:.,\\-])$NUM\\s?(" + (symbolTokens.map { Regex.escape(it.first) } + isoCodes.map { if (it in caseFree) it else "(?-i:$it)" } + listOf("FCFA", "CFA", "TL", "zł", "Kč", "kr", "Ft", "Dhs", "DH", "KSh", "Ksh", "USh", "TSh")).sortedByDescending { it.length }.joinToString("|") + ")(?![A-Za-z])",
        RegexOption.IGNORE_CASE,
    )

    private fun codeOf(token: String, base: String): String? {
        val t = token.trim().trimEnd('.')
        symbolTokens.firstOrNull { it.first.equals(t, true) }?.let { return resolveToken(it.second, base) }
        isoCodes.firstOrNull { it.equals(t, true) }?.let { return it }
        wordTokens.firstOrNull { it.first.equals(t, true) }?.let { w ->
            val c = resolveToken(w.second, base) ?: return null
            return if (w.first in homeOnly && c != base) null else c
        }
        return when (t.lowercase()) { "fcfa", "cfa" -> "XOF"; "tl" -> "TRY"; "zł" -> "PLN"; "kč" -> "CZK"; "ft" -> "HUF"; "dhs" -> "AED"; "dh" -> resolveToken("?DIRHAM", base)
            "kr" -> resolveToken("?KRONA", base); "ksh" -> "KES"; "ush" -> "UGX"; "tsh" -> "TZS"; else -> null }
    }

    /** Eastern Arabic / Persian digits and Arabic separators → ASCII, so one set of patterns reads every script. */
    fun normaliseDigits(s: String): String {
        if (s.none { it in '٠'..'٩' || it in '۰'..'۹' || it == '٫' || it == '٬' }) return s
        val sb = StringBuilder(s.length)
        for (c in s) sb.append(when (c) {
            in '٠'..'٩' -> '0' + (c - '٠')
            in '۰'..'۹' -> '0' + (c - '۰')
            '٫' -> '.'
            '٬' -> ','
            else -> c
        })
        return sb.toString()
    }

    /** "1,23,456.78" / "1.234,56" / "50.000" / "1'234.50" / "1.250" (KWD) → hundredths of [code]. */
    fun parseNumber(raw: String, code: String): Long? {
        var s = raw.replace("'", "")
        val dots = s.count { it == '.' }; val commas = s.count { it == ',' }
        val lastDot = s.lastIndexOf('.'); val lastComma = s.lastIndexOf(',')
        fun digitsAfter(i: Int) = s.length - i - 1
        s = when {
            dots > 0 && commas > 0 -> if (lastComma > lastDot) s.replace(".", "").replace(',', '.') else s.replace(",", "")
            commas > 0 -> if (code in commaDecimal && commas == 1 && digitsAfter(lastComma) in 1..2) s.replace(',', '.') else s.replace(",", "")
            dots > 1 -> s.replace(".", "")
            dots == 1 && digitsAfter(lastDot) == 3 && code !in threeDecimal && (code in commaDecimal || code in setOf("IDR", "VND", "KRW", "JPY", "UGX", "TZS", "RWF", "CLP", "PYG", "XOF", "XAF")) -> s.replace(".", "")
            else -> s
        }
        val v = s.toBigDecimalOrNull() ?: return null
        return v.movePointRight(2).setScale(0, java.math.RoundingMode.HALF_UP).toLong().takeIf { it >= 0 }
    }

    /** Every currency amount in [text], in order. [base] resolves ambiguous symbols ("$", "Rs", "kr"…). */
    fun findAll(text: String, base: String): List<Found> {
        val out = ArrayList<Found>()
        for (m in prefixRx.findAll(text)) {
            val code = codeOf(m.groupValues[1], base) ?: continue
            val v = parseNumber(m.groupValues[2], code) ?: continue
            out += Found(code, v, m.range)
        }
        for (m in suffixRx.findAll(text)) {
            if (out.any { it.range.first <= m.range.last && m.range.first <= it.range.last }) continue
            val code = codeOf(m.groupValues[2], base) ?: continue
            val v = parseNumber(m.groupValues[1], code) ?: continue
            out += Found(code, v, m.range)
        }
        return out.sortedBy { it.range.first }
    }
}
