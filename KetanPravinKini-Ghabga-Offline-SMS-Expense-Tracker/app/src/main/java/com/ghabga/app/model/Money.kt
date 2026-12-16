package com.ghabga.app.model

import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import java.math.BigDecimal
import java.math.RoundingMode
import java.text.DecimalFormat
import java.text.DecimalFormatSymbols
import java.text.NumberFormat
import java.util.Currency
import java.util.Locale
import kotlin.math.abs

/**
 * Amounts are stored as Long minor units (1/100 of the currency — paise for ₹). How they are *shown* follows the
 * user's region settings ([Money.Region]): ISO 4217 currency and its standard symbol, the locale's decimal and
 * grouping separators, Indian (12,34,567) or Western (1,234,567) grouping, and short forms in the CLDR English
 * style — K · L · Cr (India) or K · M · B · T (international).
 */
object Money {

    enum class Compact { INDIAN, INTERNATIONAL }

    class Region(currencyCode: String = "", localeTag: String = "", compactPref: String = "auto") {
        val locale: Locale = localeTag.takeIf { it.isNotBlank() }?.let { Locale.forLanguageTag(it) } ?: Locale.getDefault()
        val currency: Currency = runCatching { Currency.getInstance(currencyCode.uppercase()) }.getOrNull()
            ?: runCatching { Currency.getInstance(locale) }.getOrNull()?.takeIf { it.currencyCode != "XXX" }
            ?: Currency.getInstance("INR")
        /** Lakh/crore grouping is used in South Asia. */
        val indianGrouping: Boolean = locale.country.uppercase() in SOUTH_ASIA
        val compact: Compact = when (compactPref) {
            "indian" -> Compact.INDIAN
            "intl" -> Compact.INTERNATIONAL
            else -> if (indianGrouping) Compact.INDIAN else Compact.INTERNATIONAL
        }
        private val dfs = DecimalFormatSymbols.getInstance(locale)
        val decimalSep: Char = dfs.decimalSeparator
        /** Narrow no-break spaces etc. normalised to a plain no-break space so text measures predictably. */
        val groupSep: Char = dfs.groupingSeparator.let { if (it.isWhitespace() || it == ' ') ' ' else it }
        /** The currency's standard symbol for this locale (CLDR): ₹, $, US$, €, £, AED, ¥ … */
        val symbol: String = currency.getSymbol(locale)
        /** 0 for ¥/₩, otherwise 2 (we store hundredths, so 3-decimal currencies show 2). */
        val fraction: Int = currency.defaultFractionDigits.coerceIn(0, 2)
        /** Where the symbol goes for this locale: "₹12" / "$12" vs "12 €". */
        val prefix: String
        val suffix: String
        init {
            val f = (NumberFormat.getCurrencyInstance(locale) as? DecimalFormat)?.apply { this.currency = this@Region.currency }
            val p = f?.positivePrefix ?: symbol
            val s = f?.positiveSuffix ?: ""
            // Some JDK/ICU versions return the ISO code in the pattern; always show the standard symbol.
            prefix = p.replace(currency.currencyCode, symbol).replace(' ', ' ')
            suffix = s.replace(currency.currencyCode, symbol).replace(' ', ' ')
        }
        val code: String get() = currency.currencyCode
    }

    private val SOUTH_ASIA = setOf("IN", "NP", "BD", "PK", "LK", "BT")

    /** Read by composables during composition, so changing it re-renders every amount on screen. */
    var region: Region by mutableStateOf(Region("INR", "en-IN", "auto"))

    /** Currency symbol on its own (labels, input prefixes). */
    val symbol: String get() = region.symbol

    /** Placeholder for amounts hidden by "Hide balances". */
    fun hidden(): String = region.let { r -> if (r.prefix.isNotBlank()) "${r.prefix.trim()} •••" else "••• ${r.suffix.trim()}" }

    /** "1,23,456.78" / "500" / "₹ 1,200.5" / "1.234,50 €" → minor units. Returns null when not a number. */
    fun parse(text: String?): Long? {
        if (text.isNullOrBlank()) return null
        val r = region
        var clean = text.replace(r.symbol, "").filter { it.isDigit() || it == '.' || it == ',' || it == '-' }
        if (clean.isEmpty() || clean == "-") return null
        val lastDot = clean.lastIndexOf('.'); val lastComma = clean.lastIndexOf(',')
        clean = when {
            lastDot >= 0 && lastComma >= 0 -> if (lastComma > lastDot) clean.replace(".", "").replace(',', '.') else clean.replace(",", "")
            // Only commas: a decimal comma in comma-decimal locales when it ends with 1–2 digits, otherwise grouping.
            lastComma >= 0 -> if (r.decimalSep == ',' && clean.count { it == ',' } == 1 && clean.length - lastComma - 1 in 1..2) clean.replace(',', '.') else clean.replace(",", "")
            else -> clean
        }
        return try {
            BigDecimal(clean).setScale(2, RoundingMode.HALF_UP).movePointRight(2).longValueExact()
        } catch (e: Exception) {
            null
        }
    }

    /** Full amount in the user's region: ₹12,34,567.89 · $1,234,567.89 · 1.234.567,89 € */
    fun format(paise: Long, withSymbol: Boolean = true, decimals: Boolean = true, r: Region = region): String {
        val body = number(paise, decimals && r.fraction > 0, r)
        val sign = if (paise < 0) "-" else ""
        return if (withSymbol) "$sign${r.prefix}$body${r.suffix}" else "$sign$body"
    }

    /** Short form for chart axes and tight spaces: ₹950 · ₹12.4K · ₹3.2L · ₹1.1Cr, or $12.4K · $3.2M · $1.1B */
    fun compact(paise: Long, r: Region = region): String {
        val v = abs(paise) / 100.0
        val sign = if (paise < 0) "-" else ""
        val s = when (r.compact) {
            Compact.INDIAN -> when {
                v >= 1e7 -> short(v / 1e7, r) + "Cr"
                v >= 1e5 -> short(v / 1e5, r) + "L"
                v >= 1e3 -> short(v / 1e3, r) + "K"
                else -> v.toLong().toString()
            }
            Compact.INTERNATIONAL -> when {
                v >= 1e12 -> short(v / 1e12, r) + "T"
                v >= 1e9 -> short(v / 1e9, r) + "B"
                v >= 1e6 -> short(v / 1e6, r) + "M"
                v >= 1e3 -> short(v / 1e3, r) + "K"
                else -> v.toLong().toString()
            }
        }
        return "$sign${r.prefix}$s${r.suffix}"
    }

    /** Whole-units part only, grouped — used for the big balance display (symbol drawn separately). */
    fun rupeesPart(paise: Long): String = group(abs(paise) / 100, region)

    fun paisePart(paise: Long): String = (abs(paise) % 100).toString().padStart(2, '0')

    /** Plain machine form for editable fields ("1234.5"). */
    fun toPlainString(paise: Long): String =
        BigDecimal.valueOf(paise).movePointLeft(2).stripTrailingZeros().toPlainString()

    private fun number(paise: Long, decimals: Boolean, r: Region): String {
        val p = abs(paise)
        val whole = group(if (decimals) p / 100 else (p + 50) / 100, r)
        return if (decimals) "$whole${r.decimalSep}${(p % 100).toString().padStart(2, '0')}" else whole
    }

    private fun short(v: Double, r: Region): String {
        val s = String.format(Locale.US, "%.1f", v)
        val t = if (s.endsWith(".0")) s.dropLast(2) else s
        return t.replace('.', r.decimalSep)
    }

    private fun group(n: Long, r: Region): String {
        val s = n.toString()
        if (s.length <= 3) return s
        val sep = r.groupSep
        if (!r.indianGrouping) return s.reversed().chunked(3).joinToString(sep.toString()).reversed()
        val last3 = s.takeLast(3)
        var rest = s.dropLast(3)
        val parts = ArrayList<String>()
        while (rest.length > 2) {
            parts.add(0, rest.takeLast(2))
            rest = rest.dropLast(2)
        }
        if (rest.isNotEmpty()) parts.add(0, rest)
        return parts.joinToString(sep.toString()) + sep + last3
    }
}
