package com.ghabga.app.ui

import com.ghabga.app.i18n.L10n
import com.ghabga.app.i18n.tr
import com.ghabga.app.i18n.trn
import com.ghabga.app.data.Account
import com.ghabga.app.data.Bill
import com.ghabga.app.data.Txn
import com.ghabga.app.model.Direction
import com.ghabga.app.model.Money
import com.ghabga.app.model.TxnKind
import com.ghabga.app.util.Time
import java.time.LocalDate
import java.time.temporal.ChronoUnit

/** A credit card's billing cycle, and how the last statement compares with what Ghabga tracked from SMS. */
data class CycleInfo(
    val start: LocalDate,
    val statementDate: LocalDate,
    val nextDue: LocalDate?,
    val spentThisCycle: Long,
    val daysLeft: Int,
    val lastStart: LocalDate,
    val lastEnd: LocalDate,
    val lastTracked: Long,
    val lastStatement: Bill?,
    val insights: List<String>,
)

object CardCycle {
    private fun dayIn(month: LocalDate, day: Int) = month.withDayOfMonth(day.coerceAtMost(month.lengthOfMonth()))

    /** Net card usage in a period: spends minus refunds (payments to the card are excluded). */
    private fun usage(txns: List<Txn>, from: LocalDate, to: LocalDate): Long {
        val a = Time.startOf(from); val b = Time.endOf(to)
        return txns.filter { it.timestamp in a..b }.sumOf { t ->
            when {
                t.direction == Direction.DEBIT -> t.amountPaise
                t.kind == TxnKind.REFUND -> -t.amountPaise
                else -> 0L
            }
        }
    }

    fun compute(a: Account, txns: List<Txn>, bills: List<Bill>, today: LocalDate = LocalDate.now()): CycleInfo? {
        val sd = a.statementDay ?: return null
        val thisMonth = dayIn(today, sd)
        val lastStatement = if (today.isAfter(thisMonth)) thisMonth else dayIn(today.minusMonths(1), sd)
        val nextStatement = dayIn(lastStatement.plusMonths(1), sd)
        val prevStatement = dayIn(lastStatement.minusMonths(1), sd)
        val start = lastStatement.plusDays(1)
        val spent = usage(txns, start, today)
        val lastTracked = usage(txns, prevStatement.plusDays(1), lastStatement)
        val dueDay = a.dueDay
        val nextDue = dueDay?.let { d -> dayIn(nextStatement.plusMonths(if (d <= sd) 1 else 0), d) }
        val statementBill = bills.filter { it.amountPaise != null }.minByOrNull { b ->
            kotlin.math.abs(ChronoUnit.DAYS.between(lastStatement, b.dueDate?.let { Time.date(it) } ?: lastStatement.plusDays(20)) - 20)
        }?.takeIf { b -> b.dueDate == null || Time.date(b.dueDate) in lastStatement.minusDays(3)..lastStatement.plusDays(35) }

        val tips = mutableListOf<String>()
        val daysLeft = ChronoUnit.DAYS.between(today, nextStatement).toInt()
        tips += trn(daysLeft, "{0} day left in this cycle · {1} used so far. It will be billed on {2}.", "{0} days left in this cycle · {1} used so far. It will be billed on {2}.", Money.format(spent, decimals = false), Time.fmt("d MMM").format(nextStatement))
        statementBill?.amountPaise?.let { stmt ->
            val diff = stmt - lastTracked
            val tolerance = maxOf(50_00L, stmt / 100)
            tips += when {
                kotlin.math.abs(diff) <= tolerance -> tr("Your last statement ({0}) matches the SMS Ghabga tracked for that cycle.", Money.format(stmt, decimals = false))
                diff > 0 -> tr("Last statement is {0} more than the spends tracked from SMS ({1}). That's usually interest, late fees, GST, forex markup, EMI instalments or a spend without an SMS — worth checking the statement.", Money.format(diff, decimals = false), Money.format(lastTracked, decimals = false))
                else -> tr("Last statement is {0} less than tracked spends — a refund may have posted, or some spends fall in the next cycle.", Money.format(-diff, decimals = false))
            }
            if (!statementBill.paid && statementBill.dueDate != null) {
                val d = Time.daysUntil(statementBill.dueDate)
                tips += if (d >= 0) trn((d).toInt(), "Pay {1} within {0} day to avoid interest (often 36–42% a year).", "Pay {1} within {0} days to avoid interest (often 36–42% a year).", Money.format(stmt, decimals = false))
                    else tr("The last statement looks overdue. Pay at least the minimum due to avoid late fees.")
            }
        }
        if (dueDay != null) {
            val longest = ChronoUnit.DAYS.between(start, dayIn(nextStatement.plusMonths(if (dueDay <= sd) 1 else 0), dueDay))
            tips += tr("Best day to swipe: the {0} — purchases right after the statement get the longest interest-free period (about {1} days).", ordinal(start.dayOfMonth), longest)
        }
        a.creditLimitPaise?.takeIf { it > 0 }?.let { lim ->
            val used = -(a.balancePaise ?: 0)
            val pct = (used * 100 / lim).toInt()
            if (pct >= 30) tips += tr("Using {0}% of your limit. Keeping it under 30% helps your credit score.", pct)
        }
        return CycleInfo(start, nextStatement, nextDue, spent, daysLeft, prevStatement.plusDays(1), lastStatement, lastTracked, statementBill, tips)
    }

    private fun ordinal(n: Int) = if (L10n.locale.language != "en") n.toString() else n.toString() + when { n in 11..13 -> "th"; n % 10 == 1 -> "st"; n % 10 == 2 -> "nd"; n % 10 == 3 -> "rd"; else -> "th" }
}
