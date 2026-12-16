package com.ghabga.app.statement

import com.ghabga.app.model.Direction
import java.time.LocalDate
import java.time.format.DateTimeFormatter
import java.time.format.DateTimeFormatterBuilder
import java.util.Locale

/** What a statement line is, beyond "a spend". Drives the insights on the statement screen. */
enum class LineKind { SPEND, INCOME, CHARGE, EMI, INTEREST, REVERSAL, PAYMENT }

/** One row of a bank or card statement. Amounts are positive; [direction] says which way the money went. */
data class StatementLine(
    val date: LocalDate,
    val description: String,
    val amountPaise: Long,
    val direction: Direction,
    val balancePaise: Long? = null,
    val reference: String? = null,
) {
    val kind: LineKind get() = StatementParser.classify(description, direction)
}

data class ParsedStatement(val lines: List<StatementLine>, val last4: String?, val isCard: Boolean) {
    val from: LocalDate? get() = lines.minOfOrNull { it.date }
    val to: LocalDate? get() = lines.maxOfOrNull { it.date }
}

/**
 * Turns a statement's table (CSV / Excel) or text (PDF) into [StatementLine]s. Works offline on the device and never
 * evaluates anything from the file: cells are only matched against fixed patterns, cleaned and length-capped.
 */
object StatementParser {

    const val MAX_LINES = 5000
    private const val MAX_DESC = 120
    private val I = RegexOption.IGNORE_CASE

    // ---------- classification ----------
    private val chargeRx = Regex(
        "\\b(?:fee|fees|charges?|chrgs?|chg|gst|igst|cgst|sgst|service\\s+tax|surcharge|mark[\\s-]?up|penal|penalty|late\\s+pay(?:ment)?|finance\\s+charges?|" +
            "interest\\s+(?:charged|on\\s+(?:purchases|cash|outstanding))|annual\\s+fee|joining\\s+fee|renewal\\s+fee|amb|min(?:imum)?\\s+bal|non[\\s-]?maint|" +
            "sms\\s+alert|cash\\s+advance|over\\s*limit|cheque\\s+return|chq\\s+ret|ecs\\s+ret(?:urn)?|bounce|dcc|cross\\s+currency|forex|consolidated\\s+charges|debit\\s+card\\s+(?:annual|amc)|amc)\\b",
        I,
    )
    private val emiRx = Regex("\\b(?:emi|e\\.m\\.i|instal+ment|instl|loan|principal|flexipay|smart\\s*emi|easy\\s*emi|emi\\s+conversion)\\b", I)
    private val reversalRx = Regex("\\b(?:refund|reversal|reversed|rev|chargeback|cashback|cash\\s*back|return(?:ed)?)\\b", I)
    private val interestCreditRx = Regex("\\b(?:int\\.?\\s*pd|interest\\s+(?:paid|credit(?:ed)?|capitali[sz]ed)|credit\\s+interest|int\\s+cr|sb\\s+interest|savings\\s+interest|interest\\s+on\\s+(?:sb|savings|fd|deposit))\\b|\\bdividend\\b", I)
    private val paymentRx = Regex("payment\\s+(?:received|recd|thank)|thank\\s+you\\s+for\\s+(?:your\\s+)?payment|\\bbbps\\b.{0,20}payment|autopay\\s+payment|card\\s+payment|neft.{0,30}card", I)

    fun classify(desc: String, dir: Direction): LineKind = when {
        dir == Direction.DEBIT && emiRx.containsMatchIn(desc) && !chargeRx.containsMatchIn(desc.replace(Regex("emi", I), "")) -> LineKind.EMI
        dir == Direction.DEBIT && chargeRx.containsMatchIn(desc) -> LineKind.CHARGE
        dir == Direction.CREDIT && interestCreditRx.containsMatchIn(desc) -> LineKind.INTEREST
        dir == Direction.CREDIT && (reversalRx.containsMatchIn(desc) || emiRx.containsMatchIn(desc)) -> LineKind.REVERSAL
        dir == Direction.CREDIT && paymentRx.containsMatchIn(desc) -> LineKind.PAYMENT
        dir == Direction.CREDIT -> LineKind.INCOME
        else -> LineKind.SPEND
    }

    // ---------- amounts ----------
    /** "1,23,456.78", "₹ 450.00 Cr", "(1,200.00)", "-35.10", "USD 20.00". Returns paise and a direction hint if the text carries one. */
    fun amount(raw: String?): Pair<Long, Direction?>? {
        if (raw == null) return null
        var s = raw.trim()
        if (s.isEmpty()) return null
        var dir: Direction? = null
        if (Regex("\\b(?:cr|credit)\\.?$", I).containsMatchIn(s)) dir = Direction.CREDIT
        else if (Regex("\\b(?:dr|debit)\\.?$", I).containsMatchIn(s)) dir = Direction.DEBIT
        val negative = s.startsWith("-") || s.endsWith("-") || (s.startsWith("(") && s.endsWith(")"))
        s = s.replace(Regex("[^0-9.,]"), "")
        if (s.isEmpty() || !s.any { it.isDigit() }) return null
        // European "1.234,56" vs. Indian/US "1,234.56".
        s = if (Regex("^\\d{1,3}(\\.\\d{3})+,\\d{1,2}$").matches(s) || Regex("^\\d+,\\d{1,2}$").matches(s)) s.replace(".", "").replace(',', '.') else s.replace(",", "")
        val v = s.toBigDecimalOrNull() ?: return null
        if (v.signum() == 0) return null
        val paise = v.movePointRight(2).setScale(0, java.math.RoundingMode.HALF_UP).toLong()
        if (paise <= 0 || paise > 100_000_000_000L) return null
        if (negative && dir == null) dir = Direction.DEBIT
        return paise to dir
    }

    // ---------- dates ----------
    private fun fmt(p: String): DateTimeFormatter = DateTimeFormatterBuilder().parseCaseInsensitive().appendPattern(p).toFormatter(Locale.ENGLISH)
    private val dateFormats = listOf(
        "d/M/uuuu", "d-M-uuuu", "d.M.uuuu", "uuuu-M-d", "uuuu/M/d", "d/M/uu", "d-M-uu", "d.M.uu",
        "d MMM uuuu", "d-MMM-uuuu", "d/MMM/uuuu", "d MMM uu", "d-MMM-uu", "d/MMM/uu", "d MMMM uuuu", "MMM d, uuuu", "MMM d uuuu", "d MMM, uuuu",
    ).map { fmt(it) }
    private val monthFirstFormats = listOf("M/d/uuuu", "M/d/uu", "M-d-uuuu").map { fmt(it) }

    /** Parses a statement date. [monthFirst] for US-style files. Excel serial numbers (45291) are understood too. */
    fun date(raw: String?, monthFirst: Boolean = false): LocalDate? {
        val s = raw?.trim()?.replace(Regex("\\s+"), " ")?.replace(Regex("(?i)(\\d)(st|nd|rd|th)\\b"), "$1")?.removeSuffix(".") ?: return null
        if (s.isEmpty() || s.length > 30) return null
        s.toDoubleOrNull()?.let { n -> if (n in 20000.0..80000.0) return LocalDate.of(1899, 12, 30).plusDays(n.toLong()) else return null }
        // Drop a trailing time ("12/03/2026 10:15:22", "2026-03-12T10:15").
        val d = s.replace(Regex("[ T]\\d{1,2}:\\d{2}(:\\d{2})?(\\s*[AaPp][Mm])?$"), "").trim()
        val order = if (monthFirst) monthFirstFormats + dateFormats else dateFormats
        for (f in order) {
            val parsed = runCatching { LocalDate.parse(d, f) }.getOrNull()
            if (parsed != null && parsed.year in 2000..2100) return parsed
        }
        return null
    }

    private fun clean(s: String): String = s.replace(Regex("[\\p{Cntrl}]"), " ").replace(Regex("\\s+"), " ").trim().take(MAX_DESC)

    // ---------- tables (CSV, Excel, HTML-in-.xls) ----------
    private val hDate = Regex("^(?:txn|transaction|tran|trans|posting|post|value|booking|book)?\\.?\\s*date\\b|^date$|^dt$", I)
    private val hDesc = Regex("narration|description|particulars|details|remarks|transaction\\s+(?:details|remarks|description)|merchant|payee|^txn\\s+desc", I)
    private val hDebit = Regex("withdrawal|^debit|debit\\s+amount|^dr\\b|dr\\.?\\s+amount|paid\\s+out|money\\s+out|^out$", I)
    private val hCredit = Regex("deposit|^credit|credit\\s+amount|^cr\\b|cr\\.?\\s+amount|paid\\s+in|money\\s+in|^in$", I)
    private val hAmount = Regex("^(?:transaction\\s+|txn\\s+|billing\\s+)?(?:amount|amt)(?:\\s*\\(.*\\))?$|amount\\s*\\(?(?:inr|rs|₹|usd|aed|eur|gbp)", I)
    private val hType = Regex("^(?:cr\\s*/\\s*dr|dr\\s*/\\s*cr|type|txn\\s+type|transaction\\s+type|debit\\s*/\\s*credit)$", I)
    private val hBalance = Regex("balance|closing", I)
    private val hRef = Regex("ref|chq|cheque|reference|utr", I)

    fun fromTable(rows: List<List<String>>, monthFirst: Boolean = false): ParsedStatement {
        val text = rows.take(40).joinToString(" ") { it.joinToString(" ") }
        val headerAt = rows.take(60).indexOfFirst { r ->
            val cells = r.map { it.trim() }
            cells.any { hDate.containsMatchIn(it) } && cells.any { hDebit.containsMatchIn(it) || hCredit.containsMatchIn(it) || hAmount.containsMatchIn(it) }
        }
        if (headerAt < 0) return fromText(rows.joinToString("\n") { it.joinToString("  ") }, monthFirst)
        val h = rows[headerAt].map { it.trim() }
        fun col(rx: Regex, exclude: Set<Int> = emptySet()) = h.indices.firstOrNull { it !in exclude && rx.containsMatchIn(h[it]) }
        // Prefer the transaction date over the value date.
        val cDate = h.indices.firstOrNull { hDate.containsMatchIn(h[it]) && !h[it].contains("value", true) } ?: col(hDate)!!
        val cDebit = col(hDebit)
        val cCredit = col(hCredit, setOfNotNull(cDebit))
        val cType = col(hType)
        val cAmount = if (cDebit == null || cCredit == null) col(hAmount, setOfNotNull(cDebit, cCredit, cType)) else null
        val cBalance = col(hBalance, setOfNotNull(cDebit, cCredit, cAmount))
        val cRef = col(hRef, setOfNotNull(cDate, cDebit, cCredit, cAmount, cBalance))
        val cDesc = col(hDesc) ?: h.indices.firstOrNull { it !in setOfNotNull(cDate, cDebit, cCredit, cAmount, cBalance, cRef, cType) && !hDate.containsMatchIn(h[it]) }

        val out = ArrayList<StatementLine>()
        var prevBal: Long? = null
        for (r in rows.drop(headerAt + 1)) {
            if (out.size >= MAX_LINES) break
            fun cell(i: Int?) = i?.let { r.getOrNull(it) }?.trim().orEmpty()
            val d = date(cell(cDate), monthFirst) ?: continue
            val desc = clean(cell(cDesc))
            if (Regex("^(?:opening|closing)\\s+balance|^total|^balance\\s+(?:b/f|c/f|brought|carried)", I).containsMatchIn(desc)) continue
            val bal = amount(cell(cBalance))?.let { (v, dir) -> if (dir == Direction.DEBIT) -v else v }
            val dr = amount(cell(cDebit)); val cr = amount(cell(cCredit))
            val (paise, dir) = when {
                dr != null && cr == null -> dr.first to Direction.DEBIT
                cr != null && dr == null -> cr.first to Direction.CREDIT
                dr != null && cr != null -> if (dr.first >= cr.first) dr.first to Direction.DEBIT else cr.first to Direction.CREDIT
                else -> {
                    val a = amount(cell(cAmount)) ?: continue
                    val t = cell(cType)
                    val d2 = when {
                        Regex("^c|credit", I).containsMatchIn(t) -> Direction.CREDIT
                        Regex("^d|debit", I).containsMatchIn(t) -> Direction.DEBIT
                        a.second != null -> a.second!!
                        bal != null && prevBal != null -> if (bal > prevBal) Direction.CREDIT else Direction.DEBIT
                        else -> Direction.DEBIT
                    }
                    a.first to d2
                }
            }
            if (bal != null) prevBal = bal
            out += StatementLine(d, desc.ifBlank { "—" }, paise, dir, bal, cell(cRef).take(40).ifBlank { null })
        }
        return ParsedStatement(out, last4(text), isCard(text))
    }

    // ---------- free text (PDF) ----------
    private val lineDateRx = Regex(
        "^\\s*(\\d{1,2}[/.\\-]\\d{1,2}[/.\\-]\\d{2,4}|\\d{4}-\\d{2}-\\d{2}|\\d{1,2}[\\s\\-/](?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*[\\s\\-/,]+\\d{2,4})\\b",
        I,
    )
    private val amountRx = Regex("(?<![\\d.,/])-?(?:₹|rs\\.?|inr)?\\s?\\d{1,3}(?:,\\d{2,3})*\\.\\d{2}(?:\\s?(?:cr|dr)\\b)?(?![\\d/])|(?<![\\d.,/])-?\\d+\\.\\d{2}(?:\\s?(?:cr|dr)\\b)?(?![\\d/])", I)
    private val skipRx = Regex("opening\\s+balance|closing\\s+balance|^\\s*total|previous\\s+balance|minimum\\s+(?:amount\\s+)?due|payment\\s+due\\s+date|statement\\s+(?:date|summary|period)|credit\\s+limit|available\\s+(?:credit|cash)", I)

    fun fromText(text: String, monthFirst: Boolean = false): ParsedStatement {
        val bankStyle = Regex("\\bbalance\\b", I).findAll(text).count() >= 2 && !isCard(text)
        val out = ArrayList<StatementLine>()
        var prevBal: Long? = null
        var extra = 0
        for (rawLine in text.lines()) {
            if (out.size >= MAX_LINES) break
            val line = rawLine.replace(' ', ' ').trim()
            if (line.isEmpty()) continue
            val dm = lineDateRx.find(line)
            if (dm == null) {
                // Narration that wrapped onto the next line.
                if (out.isNotEmpty() && extra < 2 && amountRx.find(line) == null && !skipRx.containsMatchIn(line) && line.length < 80) {
                    val last = out.removeAt(out.lastIndex)
                    out += last.copy(description = clean(last.description + " " + line)); extra++
                }
                continue
            }
            if (skipRx.containsMatchIn(line)) continue
            val d = date(dm.groupValues[1], monthFirst) ?: continue
            var rest = line.substring(dm.range.last + 1)
            // A second (value) date right after the first.
            lineDateRx.find(rest.trimStart())?.let { rest = rest.trimStart().substring(it.range.last + 1) }
            val amounts = amountRx.findAll(rest).toList()
            if (amounts.isEmpty()) continue
            val desc = clean(rest.substring(0, amounts.first().range.first).replace(Regex("\\s+(?:₹|rs\\.?|inr)\\s*$", I), ""))
            val parsed = amounts.mapNotNull { amount(it.value) }
            if (parsed.isEmpty()) continue
            val (amt, bal) = if (bankStyle && parsed.size >= 2) parsed[parsed.size - 2] to parsed.last() else parsed.first() to null
            val balSigned = bal?.let { (v, dir) -> if (dir == Direction.DEBIT) -v else v }
            val dir = amt.second ?: when {
                balSigned != null && prevBal != null -> if (balSigned > prevBal) Direction.CREDIT else Direction.DEBIT
                Regex("\\b(?:cr|credit)\\b", I).containsMatchIn(rest.substring(amounts.first().range.first)) -> Direction.CREDIT
                classify(desc, Direction.CREDIT).let { it == LineKind.PAYMENT || it == LineKind.REVERSAL || it == LineKind.INTEREST } -> Direction.CREDIT
                else -> Direction.DEBIT
            }
            if (balSigned != null) prevBal = balSigned
            out += StatementLine(d, desc.ifBlank { "—" }, amt.first, dir, balSigned, null)
            extra = 0
        }
        return ParsedStatement(out, last4(text), isCard(text))
    }

    private fun isCard(text: String) = Regex("credit\\s+card|card\\s+statement|minimum\\s+(?:amount\\s+)?due|total\\s+(?:amount\\s+)?due|credit\\s+limit", I).containsMatchIn(text)

    fun last4(text: String): String? {
        val rx = Regex("(?:card|a/c|acct|account)\\s*(?:no\\.?|number|ending(?:\\s+(?:with|in))?)?\\s*[:.\\-]?\\s*(?:[x*•#\\d]{2,}[\\s\\-]*){0,4}?[x*•#]{2,}[\\s\\-]*(\\d{4})\\b|(?:card|a/c|acct|account)\\s*(?:no\\.?|number)\\s*[:.\\-]?\\s*\\d{6,14}?(\\d{4})\\b", I)
        val m = rx.find(text) ?: return null
        return m.groupValues.drop(1).firstOrNull { it.isNotEmpty() }
    }
}
