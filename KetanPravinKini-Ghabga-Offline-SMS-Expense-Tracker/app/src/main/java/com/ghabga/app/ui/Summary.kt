package com.ghabga.app.ui

import com.ghabga.app.i18n.tr
import com.ghabga.app.data.Bill
import com.ghabga.app.data.Category
import com.ghabga.app.data.Membership
import com.ghabga.app.data.OrderNote
import com.ghabga.app.data.Txn
import com.ghabga.app.model.Money
import com.ghabga.app.util.Range
import com.ghabga.app.util.Time
import java.time.LocalDate
import java.time.temporal.IsoFields
import java.util.concurrent.TimeUnit

/** The quick summary shown from the Insights button and once a week: last 7 days at a glance plus tips. */
data class Summary(
    val range: Range,
    val spent: Long,
    val prevSpent: Long,
    val income: Long,
    val monthIncome: Long,
    val monthSpent: Long,
    val topCategories: List<Pair<Category, Long>>,
    val biggest: Txn?,
    val txnCount: Int,
    val foodOrders: Int,
    val foodSpend: Long,
    val upcomingBills: List<Bill>,
    val health: List<AccountHealth.Item>,
    val memberships: List<MembershipValue.Result>,
    val topMerchants: List<Pair<String, Long>>,
    val tips: List<Tip>,
) {
    val change: Int? get() = if (prevSpent > 0) (((spent - prevSpent) * 100) / prevSpent).toInt() else null
    val savingsRate: Int? get() = if (monthIncome > 0) (((monthIncome - monthSpent) * 100) / monthIncome).toInt() else null
    val dailyAvg: Long get() = spent / 7

    companion object {
        private val DAY = TimeUnit.DAYS.toMillis(1)

        fun weekKey(date: LocalDate = LocalDate.now()): String = "%d-W%02d".format(date.get(IsoFields.WEEK_BASED_YEAR), date.get(IsoFields.WEEK_OF_WEEK_BASED_YEAR))

        fun build(
            txns: List<Txn>, cats: Map<Long, Category>, bills: List<Bill>, orders: List<OrderNote>, health: List<AccountHealth.Item>,
            memberships: List<Membership>, overallBudget: Long?, now: Long = System.currentTimeMillis(),
        ): Summary {
            val today = Time.date(now)
            val range = Range(Time.startOf(today.minusDays(6)), Time.endOf(today))
            val prev = Range(range.from - 7 * DAY, range.from - 1)
            val t = Analytics.totals(txns, range)
            val p = Analytics.totals(txns, prev)
            val month = Analytics.totals(txns, Time.month())
            val inWeek = txns.filter { it.timestamp in range && Analytics.isSpend(it) }
            val food = inWeek.filter { cats[it.categoryId]?.key == "food" }
            val upcoming = bills.filter { !it.paid && it.dueDate != null && it.dueDate in now - DAY..now + 10 * DAY }.sortedBy { it.dueDate }
            val values = MembershipValue.evaluate(memberships, txns, orders, Range(now - 90 * DAY, now), now)
            val tips = ArrayList<Tip>()
            val change = if (p.spent > 0) ((t.spent - p.spent) * 100 / p.spent).toInt() else null
            if (change != null && change >= 25) tips += Tip(tr("Spending up {0}% this week ({1} more)", change, Money.format(t.spent - p.spent, decimals = false)),
                tr("Biggest this week: {0}. The week before it was {1}.", Analytics.drivers(inWeek), Analytics.drivers(txns.filter { it.timestamp in prev && Analytics.isSpend(it) }, 2)), Tip.Tone.WARN)
            if (change != null && change <= -15) tips += Tip(tr("Spending down {0}% this week ({1} less)", -change, Money.format(p.spent - t.spent, decimals = false)),
                tr("Moving that {0} to savings today keeps the win.", Money.format(p.spent - t.spent, decimals = false)), Tip.Tone.GOOD)
            upcoming.firstOrNull()?.let { b -> tips += Tip(tr("{0} due {1}", b.provider, Time.relativeDue(b.dueDate!!)), (b.amountPaise?.let { "${Money.format(it)} — " } ?: "") + tr("pay on time to avoid late fees and interest."), Tip.Tone.WARN) }
            health.firstOrNull()?.let { h -> tips += Tip("${h.title}: ${h.status.label}", h.advice, if (h.status.severity >= 4) Tip.Tone.BAD else Tip.Tone.WARN) }
            values.firstOrNull { it.verdict == MembershipValue.Verdict.NOT_WORTH }?.let { v ->
                tips += Tip(tr("{0} isn't paying off", v.name), tr("{0} orders in 3 months saved about {1} against {2} paid", v.orders, Money.format(v.benefit ?: 0, decimals = false), Money.format(v.cost, decimals = false)) +
                    (v.breakEvenOrders?.let { tr(" — you'd need {0} orders to break even.", it) } ?: "."), Tip.Tone.WARN)
            }
            values.firstOrNull { it.verdict == MembershipValue.Verdict.WORTH }?.let { v ->
                tips += Tip(tr("{0} is worth it", v.name), tr("Saved about {0} vs {1} paid in 3 months.", Money.format(v.benefit ?: 0, decimals = false), Money.format(v.cost, decimals = false)), Tip.Tone.GOOD)
            }
            if (food.size >= 5) {
                val avg = food.sumOf { it.amountPaise } / food.size
                tips += Tip(tr("{0} food spends this week: {1}", food.size, Money.format(food.sumOf { it.amountPaise }, decimals = false)),
                    tr("{0}. Avg {1} each; skipping 2 a week saves ≈{2} a month.", Analytics.drivers(food), Money.format(avg, decimals = false), Money.format(avg * 2 * 52 / 12, decimals = false)), Tip.Tone.INFO)
            }
            tips += Analytics.tips(txns, cats, overallBudget)
            return Summary(
                range, t.spent, p.spent, t.income, month.income, month.spent,
                Analytics.byCategory(txns, range, MoneyFlow.SPENDING, cats).take(3),
                inWeek.maxByOrNull { it.amountPaise }, txns.count { it.timestamp in range },
                food.size, food.sumOf { it.amountPaise }, upcoming, health, values,
                Analytics.byMerchant(txns, range, 8), tips.distinctBy { it.title }.take(6),
            )
        }
    }
}
