package com.ghabga.app.statement

import com.ghabga.app.data.Txn
import com.ghabga.app.model.Direction
import java.time.Instant
import java.time.LocalDate
import java.time.ZoneId
import java.time.temporal.ChronoUnit
import kotlin.math.abs

/** A credit that undoes an earlier debit (refund, reversal, EMI conversion). [debit] is null when the debit is outside the file. */
data class ReversalPair(val credit: StatementLine, val debit: StatementLine?)

/** Something Ghabga recorded for this account during the statement period that the bank did not. */
data class Unbilled(val txn: Txn, val likelyDuplicateOf: Txn?)

data class Reconciliation(
    val lines: List<StatementLine>,
    val matched: List<Pair<StatementLine, Txn>>,
    val missing: List<StatementLine>,
    val charges: List<StatementLine>,
    val emis: List<StatementLine>,
    val interest: List<StatementLine>,
    val reversals: List<ReversalPair>,
    val unbilled: List<Unbilled>,
) {
    val totalDebit get() = lines.filter { it.direction == Direction.DEBIT }.sumOf { it.amountPaise }
    val totalCredit get() = lines.filter { it.direction == Direction.CREDIT }.sumOf { it.amountPaise }
    val chargesTotal get() = charges.sumOf { it.amountPaise }
    val emiTotal get() = emis.sumOf { it.amountPaise }
    val missingTotal get() = missing.sumOf { it.amountPaise }
    val reversedTotal get() = reversals.sumOf { it.credit.amountPaise }
    val matchedShare: Int get() = if (lines.isEmpty()) 0 else matched.size * 100 / lines.size
}

/**
 * Lines up a statement with what Ghabga already has for one account. Pure function: no I/O, easy to test.
 *
 * A statement line matches a transaction with the same direction and amount (foreign-currency spends within 3%, since
 * the SMS shows an estimate) dated within [dayTolerance] days — card statements post a day or two after the swipe.
 * Each transaction matches at most one line.
 */
object Reconciler {

    fun reconcile(lines: List<StatementLine>, txns: List<Txn>, zone: ZoneId = ZoneId.systemDefault(), dayTolerance: Long = 4): Reconciliation {
        fun day(t: Txn): LocalDate = Instant.ofEpochMilli(t.timestamp).atZone(zone).toLocalDate()
        val free = txns.toMutableList()
        val matched = ArrayList<Pair<StatementLine, Txn>>()
        val unmatched = ArrayList<StatementLine>()
        for (l in lines.sortedBy { it.date }) {
            val best = free.filter { t ->
                t.direction == l.direction && amountsMatch(l.amountPaise, t) && abs(ChronoUnit.DAYS.between(day(t), l.date)) <= dayTolerance
            }.minByOrNull { t -> abs(ChronoUnit.DAYS.between(day(t), l.date)) * 1_000_000 + abs(t.amountPaise - l.amountPaise) }
            if (best != null) { free.remove(best); matched += l to best } else unmatched += l
        }

        // Reversals: a credit that names itself a refund/reversal, or simply equals an earlier debit with a similar description.
        val reversals = ArrayList<ReversalPair>()
        val usedDebits = HashSet<StatementLine>()
        for (c in lines.filter { it.direction == Direction.CREDIT }) {
            val named = c.kind == LineKind.REVERSAL
            val debit = lines.filter { d ->
                d.direction == Direction.DEBIT && d !in usedDebits && d.amountPaise == c.amountPaise &&
                    !d.date.isAfter(c.date) && ChronoUnit.DAYS.between(d.date, c.date) <= 45 && (named || similar(d.description, c.description))
            }.maxByOrNull { it.date }
            if (named || debit != null) { debit?.let { usedDebits += it }; reversals += ReversalPair(c, debit) }
        }

        // In Ghabga but not on the statement. If an identical amount *was* matched within a few days, this one is probably a duplicate SMS.
        val from = lines.minOfOrNull { it.date } ?: LocalDate.MIN
        val to = lines.maxOfOrNull { it.date } ?: LocalDate.MAX
        val unbilled = free.filter { t -> !day(t).isBefore(from) && !day(t).isAfter(to) }.map { t ->
            val twin = matched.map { it.second }.firstOrNull { m ->
                m.direction == t.direction && m.amountPaise == t.amountPaise && abs(ChronoUnit.DAYS.between(day(m), day(t))) <= 3
            } ?: free.firstOrNull { o -> o.id != t.id && o.id < t.id && o.direction == t.direction && o.amountPaise == t.amountPaise && abs(ChronoUnit.DAYS.between(day(o), day(t))) <= 3 }
            Unbilled(t, twin)
        }

        return Reconciliation(
            lines = lines,
            matched = matched,
            missing = unmatched,
            charges = lines.filter { it.kind == LineKind.CHARGE },
            emis = lines.filter { it.kind == LineKind.EMI },
            interest = lines.filter { it.kind == LineKind.INTEREST },
            reversals = reversals,
            unbilled = unbilled,
        )
    }

    private fun amountsMatch(paise: Long, t: Txn): Boolean =
        if (t.foreignCurrency != null) abs(t.amountPaise - paise) * 100 <= paise * 3 else t.amountPaise == paise

    /** "AMAZON PAY INDIA" vs "REFUND AMAZON PAY": share a meaningful word. */
    private fun similar(a: String, b: String): Boolean {
        val stop = setOf("upi", "pos", "neft", "imps", "rtgs", "ref", "txn", "refund", "reversal", "rev", "india", "the", "pvt", "ltd", "payment", "debit", "credit")
        fun words(s: String) = s.lowercase().split(Regex("[^a-z]+")).filter { it.length >= 4 && it !in stop }.toSet()
        return words(a).intersect(words(b)).isNotEmpty()
    }
}
