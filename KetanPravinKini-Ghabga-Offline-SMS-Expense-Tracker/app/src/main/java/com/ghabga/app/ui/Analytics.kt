package com.ghabga.app.ui

import com.ghabga.app.i18n.tr
import com.ghabga.app.data.Category
import com.ghabga.app.data.Txn
import com.ghabga.app.model.Direction
import com.ghabga.app.model.Money
import com.ghabga.app.model.TxnKind
import com.ghabga.app.util.Period
import com.ghabga.app.util.Range
import com.ghabga.app.util.Time
import java.time.DayOfWeek
import java.time.LocalDate
import java.time.YearMonth

enum class MoneyFlow(val label: String) { SPENDING(tr("Spending")), INCOME(tr("Income")), INVESTED(tr("Invested")), TRANSFERS(tr("Contra")) }

data class Totals(val spent: Long, val income: Long, val invested: Long, val transfers: Long, val refunds: Long) {
    val net: Long get() = income + refunds - spent - invested
}

data class Tip(val title: String, val detail: String, val tone: Tone) { enum class Tone { GOOD, WARN, BAD, INFO } }

object Analytics {

    fun isSpend(t: Txn) = t.direction == Direction.DEBIT && t.kind == TxnKind.EXPENSE && !t.excluded
    fun isIncome(t: Txn) = t.direction == Direction.CREDIT && t.kind == TxnKind.INCOME && !t.excluded

    fun matches(t: Txn, f: MoneyFlow) = when (f) {
        MoneyFlow.SPENDING -> isSpend(t)
        MoneyFlow.INCOME -> isIncome(t) || (t.kind == TxnKind.REFUND && !t.excluded)
        MoneyFlow.INVESTED -> t.kind == TxnKind.INVESTMENT && !t.excluded
        MoneyFlow.TRANSFERS -> t.kind == TxnKind.TRANSFER
    }

    fun inRange(txns: List<Txn>, r: Range) = txns.filter { it.timestamp in r }

    fun totals(txns: List<Txn>, r: Range): Totals {
        var s = 0L; var i = 0L; var inv = 0L; var tr = 0L; var rf = 0L
        for (t in txns) {
            if (t.timestamp !in r || t.excluded) continue
            when (t.kind) {
                TxnKind.EXPENSE -> if (t.direction == Direction.DEBIT) s += t.amountPaise else rf += t.amountPaise
                TxnKind.INCOME -> if (t.direction == Direction.CREDIT) i += t.amountPaise
                TxnKind.INVESTMENT -> inv += if (t.direction == Direction.DEBIT) t.amountPaise else -t.amountPaise
                TxnKind.TRANSFER -> if (t.direction == Direction.DEBIT) tr += t.amountPaise
                TxnKind.REFUND -> rf += t.amountPaise
            }
        }
        return Totals(s, i, inv, tr, rf)
    }

    fun byCategory(txns: List<Txn>, r: Range, f: MoneyFlow, cats: Map<Long, Category>): List<Pair<Category, Long>> =
        txns.filter { it.timestamp in r && matches(it, f) }
            .groupBy { it.categoryId }
            .mapNotNull { (id, list) -> cats[id]?.let { it to list.sumOf { t -> t.amountPaise } } }
            .sortedByDescending { it.second }

    fun byTag(txns: List<Txn>, r: Range): List<Pair<String, Long>> =
        txns.filter { it.timestamp in r && isSpend(it) }
            .flatMap { t -> t.tagList.map { it to t.amountPaise } }
            .groupBy({ it.first }, { it.second }).map { it.key to it.value.sum() }.sortedByDescending { it.second }

    fun byMerchant(txns: List<Txn>, r: Range, limit: Int = 5): List<Pair<String, Long>> =
        txns.filter { it.timestamp in r && isSpend(it) && it.merchant != null }
            .groupBy { it.merchant!! }.map { it.key to it.value.sumOf { t -> t.amountPaise } }
            .sortedByDescending { it.second }.take(limit)

    /** Last [count] periods, oldest first: label + total. */
    fun trend(txns: List<Txn>, p: Period, f: MoneyFlow, count: Int): List<Pair<String, Long>> =
        (count - 1 downTo 0).map { off ->
            val r = Time.period(p, off)
            val d = Time.date(r.from)
            val label = when (p) {
                Period.DAY -> d.format(Time.fmt("EEE")).take(3)
                Period.WEEK -> d.format(Time.fmt("d MMM"))
                Period.MONTH -> d.format(Time.fmt("MMM"))
                Period.YEAR -> d.year.toString()
            }
            label to txns.filter { it.timestamp in r && matches(it, f) }.sumOf { it.amountPaise }
        }

    /** Cumulative daily spend for the current month, for the budget pacing line. */
    fun dailyCumulative(txns: List<Txn>, ym: YearMonth = YearMonth.now()): List<Long> {
        val r = Time.month(ym)
        val daily = LongArray(ym.lengthOfMonth())
        txns.filter { it.timestamp in r && isSpend(it) }.forEach { daily[Time.date(it.timestamp).dayOfMonth - 1] += it.amountPaise }
        val today = if (YearMonth.now() == ym) LocalDate.now().dayOfMonth else ym.lengthOfMonth()
        var acc = 0L
        return (0 until today).map { acc += daily[it]; acc }
    }

    // ------------------------------------------------------------------ tips
    // Every tip says *what* (the merchants / items behind the number), *how much*, and *one concrete action* with its rupee effect.

    private fun rs(v: Long) = Money.format(v, decimals = false)

    /** "Swiggy ₹4,100 (11×), Amazon ₹2,000 (2×)" — the merchants behind a total. */
    fun drivers(list: List<Txn>, n: Int = 3): String = list.filter { it.merchant != null }
        .groupBy { it.merchantKey ?: it.merchant!!.lowercase() }
        .map { (_, v) -> Triple(v.maxBy { it.timestamp }.merchant!!, v.sumOf { it.amountPaise }, v.size) }
        .sortedByDescending { it.second }.take(n)
        .joinToString(", ") { (m, a, c) -> "$m ${rs(a)}" + if (c > 1) " (${c}×)" else "" }

    data class Subscription(
        val name: String, val last: Long, val previous: Long?, val charges: Int, val lastAt: Long,
        /** Monthly-equivalent cost. */ val monthly: Long, val group: String?, val nextAt: Long?,
        /** Expected renewal is >10 days overdue with no charge — probably cancelled. */ val stopped: Boolean = false,
    )

    private val subGroups = listOf(
        "video streaming" to Regex("netflix|prime\\s*video|hotstar|disney|sony\\s*liv|zee\\s*5|jiocinema|aha\\b|mx\\s*player|apple\\s*tv", RegexOption.IGNORE_CASE),
        "music" to Regex("spotify|youtube\\s*music|gaana|jiosaavn|saavn|wynk|apple\\s*music|amazon\\s*music", RegexOption.IGNORE_CASE),
        "cloud storage" to Regex("google\\s*one|google\\s*storage|icloud|dropbox|onedrive", RegexOption.IGNORE_CASE),
        "AI assistant" to Regex("openai|chatgpt|anthropic|claude|gemini|perplexity|copilot", RegexOption.IGNORE_CASE),
    )

    /** Recurring charges in the subscriptions category over the last ~4 months, one row per service. */
    fun subscriptions(txns: List<Txn>, cats: Map<Long, Category>, now: Long = System.currentTimeMillis()): List<Subscription> {
        val subId = cats.values.firstOrNull { it.key == "subscriptions" }?.id ?: return emptyList()
        val since = now - 125L * 86_400_000
        return txns.filter { it.timestamp >= since && isSpend(it) && it.categoryId == subId && it.merchant != null }
            .groupBy { it.merchantKey ?: it.merchant!!.lowercase() }
            .map { (_, v) ->
                val sorted = v.sortedBy { it.timestamp }
                val last = sorted.last()
                val gaps = sorted.zipWithNext { a, b -> (b.timestamp - a.timestamp) / 86_400_000 }
                val avgGap = if (gaps.isEmpty()) null else gaps.average()
                val monthlyFactor = when { avgGap == null -> 1.0; avgGap > 300 -> 1 / 12.0; avgGap > 75 -> 1 / 3.0; else -> 1.0 }
                val name = last.merchant!!
                val period = ((avgGap ?: 30.0) * 86_400_000).toLong()
                var next = last.timestamp + period
                val stopped = now - next > 10L * 86_400_000
                if (!stopped && next <= now) next += period
                Subscription(
                    name, last.amountPaise, sorted.dropLast(1).lastOrNull()?.amountPaise, sorted.size, last.timestamp,
                    (last.amountPaise * monthlyFactor).toLong(),
                    subGroups.firstOrNull { it.second.containsMatchIn(name) }?.first,
                    next, stopped,
                )
            }.sortedByDescending { it.monthly }
    }

    fun tips(txns: List<Txn>, cats: Map<Long, Category>, overallBudget: Long?, now: Long = System.currentTimeMillis()): List<Tip> {
        val out = ArrayList<Tip>()
        val today = Time.date(now)
        val ym = YearMonth.from(today)
        val thisM = Time.month(ym)
        val lastM = Time.month(ym.minusMonths(1))
        val dayOfMonth = today.dayOfMonth
        val daysInMonth = ym.lengthOfMonth()
        val daysLeft = daysInMonth - dayOfMonth
        val monthSpends = txns.filter { it.timestamp in thisM && isSpend(it) }
        val spent = monthSpends.sumOf { it.amountPaise }
        // Same point last month, for a fair comparison.
        val lastSamePoint = Range(lastM.from, minOf(lastM.to, lastM.from + (lastM.to - lastM.from) * dayOfMonth / daysInMonth))
        val lastSpends = txns.filter { it.timestamp in lastSamePoint && isSpend(it) }
        val lastSpent = lastSpends.sumOf { it.amountPaise }

        // ---- budget
        if (overallBudget != null && overallBudget > 0 && spent > 0) {
            val projected = if (dayOfMonth > 3) spent * daysInMonth / dayOfMonth else spent
            val left = overallBudget - spent
            when {
                spent > overallBudget -> out += Tip(tr("Over budget by {0}", rs(spent - overallBudget)),
                    tr("Most of it went to {0}. For the remaining {1} days, pausing these would stop it growing; next month, set a cap on the top one.", drivers(monthSpends), daysLeft), Tip.Tone.BAD)
                projected > overallBudget -> out += Tip(tr("Heading {0} over budget", rs(projected - overallBudget)),
                    tr("At this pace you'll spend ≈{0} vs your {1} budget. Keep it under {2} a day for the next {3} days. Biggest so far: {4}.", rs(projected), rs(overallBudget), rs(left / maxOf(1, daysLeft + 1)), daysLeft + 1, drivers(monthSpends, 2)), Tip.Tone.WARN)
                else -> out += Tip(tr("{0} of budget left, {1} days to go", rs(left), daysLeft),
                    tr("That's {0} a day. You're {1}% under budget so far.", rs(left / maxOf(1, daysLeft + 1)), 100 - (spent * 100 / overallBudget)), Tip.Tone.GOOD)
            }
        }

        // ---- month-on-month: which categories moved and why
        if (lastSpent > 0 && spent > 0) {
            val change = ((spent - lastSpent) * 100 / lastSpent).toInt()
            val curBy = monthSpends.groupBy { it.categoryId }
            val before = lastSpends.groupBy { it.categoryId }
            val moves = (curBy.keys + before.keys).mapNotNull { id ->
                val c = cats[id] ?: return@mapNotNull null
                val a = curBy[id].orEmpty(); val b = before[id].orEmpty()
                Triple(c, a, a.sumOf { it.amountPaise } - b.sumOf { it.amountPaise }) to b.size
            }
            if (change >= 15) {
                val up = moves.filter { it.first.third > 0 }.sortedByDescending { it.first.third }.take(2)
                val why = up.joinToString("; ") { (t, prevCount) ->
                    tr("{0} +{1} ({2} → {3} spends; top: {4})", t.first.label, rs(t.third), prevCount, t.second.size, drivers(t.second, 1))
                }
                out += Tip(tr("Spending up {0}% ({1} more) vs this point last month", change, rs(spent - lastSpent)), tr("Driven by {0}. Matching last month means trimming {1} a day for the rest of the month.", why, rs((spent - lastSpent) / maxOf(1, daysLeft + 1))), Tip.Tone.WARN)
            } else if (change <= -10) {
                val down = moves.filter { it.first.third < 0 }.sortedBy { it.first.third }.take(2)
                out += Tip(tr("Spending down {0}% ({1} less) vs this point last month", -change, rs(lastSpent - spent)),
                    tr("Mostly from {0}. Moving that {1} to savings now locks the gain in.", down.joinToString(tr(" and ")) { "${it.first.first.label} −${rs(-it.first.third)}" }, rs(lastSpent - spent)), Tip.Tone.GOOD)
            }
        }

        // ---- category caps, with what's behind them
        byCategory(txns, thisM, MoneyFlow.SPENDING, cats).forEach { (c, amt) ->
            val cap = c.monthlyBudgetPaise ?: return@forEach
            if (cap <= 0) return@forEach
            val list = monthSpends.filter { it.categoryId == c.id }
            if (amt > cap) out += Tip(tr("{0}: {1} over its {2} cap", c.label, rs(amt - cap), rs(cap)), tr("Spent at {0}.", drivers(list)), Tip.Tone.BAD)
            else if (amt * 100 / cap >= 80) out += Tip(tr("{0} at {1}% of cap with {2} days left", c.label, amt * 100 / cap, daysLeft),
                tr("{0} left (≈{1}/day). So far: {2}.", rs(cap - amt), rs((cap - amt) / maxOf(1, daysLeft + 1)), drivers(list)), Tip.Tone.WARN)
        }

        // ---- biggest category: who, how often, and what one change saves
        val cat = byCategory(txns, thisM, MoneyFlow.SPENDING, cats)
        if (cat.isNotEmpty() && spent > 0) {
            val (c, amt) = cat.first()
            val share = amt * 100 / spent
            val list = monthSpends.filter { it.categoryId == c.id }
            if (share >= 30 && list.size >= 3) {
                val avg = amt / list.size
                val perWeek = list.size * 7f / maxOf(1, dayOfMonth)
                out += Tip(tr("{0} is {1}% of your spending ({2})", c.label, share, rs(amt)),
                    tr("{0} spends, avg {1}: {2}. One fewer a week (you average {3}) saves ≈{4} a month.", list.size, rs(avg), drivers(list), "%.1f".format(perWeek), rs(avg * 13 / 3)), Tip.Tone.INFO)
            }
        }

        // ---- weekends
        val weekendList = monthSpends.filter { Time.date(it.timestamp).dayOfWeek in setOf(DayOfWeek.SATURDAY, DayOfWeek.SUNDAY) }
        val weekend = weekendList.sumOf { it.amountPaise }
        if (spent > 0 && weekend * 100 / spent >= 45 && monthSpends.size > 8) {
            val weekendDays = weekendList.map { Time.date(it.timestamp) }.distinct().size.coerceAtLeast(1)
            out += Tip(tr("Weekends: {0} ({1}% of the month)", rs(weekend), weekend * 100 / spent),
                tr("≈{0} per weekend day vs ≈{1} on weekdays. Mostly {2}.", rs(weekend / weekendDays), rs((spent - weekend) / maxOf(1, dayOfMonth - weekendDays)), drivers(weekendList)), Tip.Tone.INFO)
        }

        // ---- subscriptions: each service, price changes, overlaps
        val allSubs = subscriptions(txns, cats, now)
        allSubs.filter { it.stopped }.takeIf { it.isNotEmpty() }?.let { gone ->
            out += Tip(tr("No charge seen from {0}", gone.joinToString(", ") { it.name }),
                tr("Last paid {0}. If you cancelled, nothing to do; if not, check it isn't billing a card the app can't see.", gone.joinToString(", ") { tr("{0} {1} on {2}", it.name, rs(it.last), Time.short(it.lastAt)) }), Tip.Tone.INFO)
        }
        val subs = allSubs.filter { !it.stopped }
        if (subs.isNotEmpty()) {
            val monthly = subs.sumOf { it.monthly }
            out += Tip(tr("{0} subscriptions: {1}/month ({2} a year)", subs.size, rs(monthly), rs(monthly * 12)),
                subs.take(5).joinToString(", ") { s -> "${s.name} ${rs(s.last)}" + (s.nextAt?.let { n -> if (n > now) tr(" (next ≈{0})", Time.short(n)) else "" } ?: "") } +
                    (if (subs.size > 5) tr(" and {0} more", subs.size - 5) else "") + tr(". Cancel before the next date to avoid another charge."), Tip.Tone.INFO)
            subs.filter { it.previous != null && it.last > it.previous!! * 105 / 100 }.take(2).forEach { s ->
                out += Tip(tr("{0} went up {1}", s.name, rs(s.last - s.previous!!)), tr("From {0} to {1} on {2}: {3} more a year. Check for a cheaper plan or annual billing.", rs(s.previous), rs(s.last), Time.short(s.lastAt), rs((s.last - s.previous) * 12)), Tip.Tone.WARN)
            }
            subs.filter { it.group != null }.groupBy { it.group!! }.filter { it.value.size >= 2 }.forEach { (g, list) ->
                val cheapest = list.minBy { it.monthly }
                out += Tip(tr("You pay for {0} {1} services", list.size, tr(g)), tr("{0}. Keeping one and dropping {1} saves {2} a year.", list.joinToString(" + ") { tr("{0} {1}/mo", it.name, rs(it.monthly)) }, cheapest.name, rs(cheapest.monthly * 12)), Tip.Tone.WARN)
            }
        }

        // ---- savings rate, with the gap in rupees
        val t = totals(txns, lastM)
        if (t.income > 0) {
            val saved = t.income - t.spent - t.invested
            val rate = (saved * 100 / t.income).toInt()
            out += if (rate >= 20) Tip(tr("You kept {0} ({1}%) of last month's {2} income", rs(saved), rate, rs(t.income)), tr("Above the 20% rule of thumb") + (if (t.invested > 0) tr(", plus {0} invested.", rs(t.invested)) else tr(". Put it to work in an FD or SIP so it doesn't drift into spending.")), Tip.Tone.GOOD)
            else {
                val gap = t.income / 5 - saved
                Tip(tr("Last month you kept {0}% ({1}) of {2}", rate, rs(saved), rs(t.income)), tr("Reaching 20% needs {0} more a month: an auto-debit SIP of that amount the day after salary does it. Biggest spends last month: {1}.", rs(gap), drivers(txns.filter { it.timestamp in lastM && isSpend(it) })), Tip.Tone.WARN)
            }
        }
        return out
    }

    // ------------------------------------------------------------------ purchases → warranty locker

    private val applianceStores = Regex(
        "croma|reliance\\s*digital|vijay\\s*sales|samsung|\\blg\\b|sony|whirlpool|\\bifb\\b|bosch|xiaomi|mi\\s*store|apple|imagine|unicorn|oneplus|poorvika|sangeetha|great\\s*eastern|pai\\s*international|girias|bajaj\\s*electronics|ezone|electronics|appliance|panasonic|haier|godrej|voltas|daikin|lloyd",
        RegexOption.IGNORE_CASE,
    )

    /** Recent big spends at electronics/appliance stores that aren't in the warranty locker yet. */
    fun applianceCandidates(txns: List<Txn>, cats: Map<Long, Category>, linked: Set<Long>): List<Txn> {
        val since = System.currentTimeMillis() - 120L * 86_400_000
        val electronics = cats.values.firstOrNull { it.key == "electronics" }?.id
        return txns.filter { t ->
            t.timestamp >= since && t.direction == Direction.DEBIT && t.id !in linked && t.amountPaise >= 2_500_00 &&
                (t.categoryId == electronics || applianceStores.containsMatchIn(t.merchant ?: ""))
        }.sortedByDescending { it.timestamp }
    }

    // ------------------------------------------------------------------ food habits

    data class FoodHabits(
        val orders: Int,
        val spent: Long,
        val avgOrder: Long,
        val perWeek: Float,
        val lateNight: Int,
        val weekendShare: Int,
        val peakSlot: String,
        val slots: List<Pair<String, Int>>,
        val topPlaces: List<Pair<String, Long>>,
        val deliveryShare: Int,
        val insight: String,
    )

    private val deliveryApps = Regex("swiggy|zomato|eatsure|dunzo|magicpin|box8|faasos|zepto\\s*cafe|blinkit", RegexOption.IGNORE_CASE)

    /** Ordering & eating-out patterns from food spends (time of day, weekdays, places) over the last [days]. */
    fun foodHabits(txns: List<Txn>, cats: Map<Long, Category>, days: Int = 90, sinceOverride: Long? = null): FoodHabits? {
        val food = cats.values.firstOrNull { it.key == "food" }?.id ?: return null
        val since = sinceOverride ?: (System.currentTimeMillis() - days * 86_400_000L)
        val list = txns.filter { it.timestamp >= since && isSpend(it) && it.categoryId == food }
        if (list.size < 3) return null
        val slotNames = listOf(tr("Breakfast") to (5..10), tr("Lunch") to (11..15), tr("Snacks") to (16..18), tr("Dinner") to (19..22), tr("Late night") to (23..28))
        fun hourOf(t: Txn) = Time.dateTime(t.timestamp).hour.let { if (it < 5) it + 24 else it }
        val slots = slotNames.map { (n, r) -> n to list.count { hourOf(it) in r } }
        val late = list.count { hourOf(it) >= 23 }
        val weekend = list.count { Time.date(it.timestamp).dayOfWeek in setOf(DayOfWeek.FRIDAY, DayOfWeek.SATURDAY, DayOfWeek.SUNDAY) && (Time.date(it.timestamp).dayOfWeek != DayOfWeek.FRIDAY || hourOf(it) >= 18) }
        val spent = list.sumOf { it.amountPaise }
        val delivery = list.count { deliveryApps.containsMatchIn(it.merchant ?: "") }
        val top = list.groupBy { (it.merchant ?: tr("Other")).trim() }.map { (k, v) -> k to v.sumOf { it.amountPaise } }.sortedByDescending { it.second }.take(5)
        val peak = slots.maxByOrNull { it.second }?.first ?: tr("Dinner")
        val perWeek = list.size / (days / 7f)
        val avg = spent / list.size
        val insight = when {
            late * 100 / list.size >= 20 -> tr("{0}% of your food orders are after 11 pm. Late-night orders tend to cost more — keeping a quick snack at home helps.", late * 100 / list.size)
            delivery * 100 / list.size >= 60 -> tr("{0}% of food spends are on delivery apps. Delivery and platform fees add up — pickup or cooking twice a week could save about {1} a month.", delivery * 100 / list.size, Money.format(avg * 2 * 4 / 5, decimals = false))
            weekend * 100 / list.size >= 50 -> tr("Half your food spending happens on weekends. Planning one weekend meal at home is an easy win.")
            else -> tr("You order food about {0} times a week, mostly for {1}, averaging {2} an order.", "%.1f".format(perWeek), peak.lowercase(), Money.format(avg, decimals = false))
        }
        return FoodHabits(list.size, spent, avg, perWeek, late, weekend * 100 / list.size, peak, slots, top, delivery * 100 / list.size, insight)
    }

    // ------------------------------------------------------------------ monthly story

    data class Story(
        val label: String,
        val range: Range,
        val income: Long,
        val spent: Long,
        val invested: Long,
        val prevSpent: Long,
        val savingsRate: Int,
        val topCategories: List<Pair<Category, Long>>,
        val biggest: Txn?,
        val topMerchant: Pair<String, Long>?,
        val busiestDay: Pair<String, Long>?,
        val weekendShare: Int,
        val txnCount: Int,
        val trend: List<Pair<String, Long>>,
        val food: FoodHabits?,
    )

    /** Story for the cycle that ended just before [cycleStart] (cycle = cycleDay → next cycleDay). */
    fun story(txns: List<Txn>, cats: Map<Long, Category>, cycleDay: Int, today: LocalDate = LocalDate.now()): Story {
        val d = cycleDay.coerceIn(1, 28)
        val thisStart = if (today.dayOfMonth >= d) today.withDayOfMonth(d) else today.minusMonths(1).withDayOfMonth(d)
        val start = thisStart.minusMonths(1)
        val r = Range(Time.startOf(start), Time.startOf(thisStart) - 1)
        val prev = Range(Time.startOf(start.minusMonths(1)), Time.startOf(start) - 1)
        val tot = totals(txns, r)
        val list = txns.filter { it.timestamp in r && isSpend(it) }
        val label = if (d == 1) start.month.getDisplayName(java.time.format.TextStyle.FULL, com.ghabga.app.i18n.L10n.locale)
            else "${Time.fmt("d MMM").format(start)} – ${Time.fmt("d MMM").format(thisStart.minusDays(1))}"
        val busiest = list.groupBy { Time.date(it.timestamp).dayOfWeek }.map { (k, v) -> k.getDisplayName(java.time.format.TextStyle.FULL, com.ghabga.app.i18n.L10n.locale) to v.sumOf { it.amountPaise } }.maxByOrNull { it.second }
        val weekend = list.filter { Time.date(it.timestamp).dayOfWeek in setOf(DayOfWeek.SATURDAY, DayOfWeek.SUNDAY) }.sumOf { it.amountPaise }
        val trend = (5 downTo 0).map { k ->
            val s = start.minusMonths(k.toLong())
            val rr = Range(Time.startOf(s), Time.startOf(s.plusMonths(1)) - 1)
            s.month.getDisplayName(java.time.format.TextStyle.SHORT, com.ghabga.app.i18n.L10n.locale) to totals(txns, rr).spent
        }
        return Story(
            label, r, tot.income, tot.spent, tot.invested, totals(txns, prev).spent,
            if (tot.income > 0) ((tot.income - tot.spent) * 100 / tot.income).toInt() else 0,
            byCategory(txns, r, MoneyFlow.SPENDING, cats).take(5), list.maxByOrNull { it.amountPaise },
            byMerchant(txns, r, 1).firstOrNull(), busiest, if (tot.spent > 0) (weekend * 100 / tot.spent).toInt() else 0, list.size, trend,
            foodHabits(txns.filter { it.timestamp in r }, cats, 31, sinceOverride = r.from),
        )
    }

    fun storyKey(cycleDay: Int, today: LocalDate = LocalDate.now()): String {
        val d = cycleDay.coerceIn(1, 28)
        val s = if (today.dayOfMonth >= d) today.withDayOfMonth(d) else today.minusMonths(1).withDayOfMonth(d)
        return s.toString()
    }

    // ------------------------------------------------------------------ orders (from opt-in notifications)

    data class OrderHabits(
        val total: Int,
        val byKind: List<Pair<String, Int>>,
        val topDishes: List<Pair<String, Int>>,
        val topStores: List<Pair<String, Int>>,
        val recentItems: List<String>,
        val peakHour: Int?,
        val insight: String,
    )

    fun orderHabits(orders: List<com.ghabga.app.data.OrderNote>, days: Int = 90): OrderHabits? {
        val since = System.currentTimeMillis() - days * 86_400_000L
        val list = orders.filter { it.postedAt >= since }
        if (list.isEmpty()) return null
        val byKind = list.groupBy { it.kind }.map { (k, v) -> k to v.size }.sortedByDescending { it.second }
        val dishes = list.filter { it.kind == "FOOD" }.flatMap { o -> o.items?.let { com.ghabga.app.sms.OrderParser.dishes(it) } ?: emptyList() }
            .groupingBy { it.lowercase().replaceFirstChar { c -> c.uppercase() } }.eachCount().toList().sortedByDescending { it.second }.take(5)
        val stores = list.mapNotNull { it.store ?: it.appName }.groupingBy { it }.eachCount().toList().sortedByDescending { it.second }.take(5)
        val recent = list.filter { it.kind != "FOOD" }.mapNotNull { it.items }.distinct().take(4)
        val peak = list.groupingBy { Time.dateTime(it.postedAt).hour }.eachCount().maxByOrNull { it.value }?.key
        val food = byKind.firstOrNull { it.first == "FOOD" }?.second ?: 0
        val grocery = byKind.firstOrNull { it.first == "GROCERY" }?.second ?: 0
        val insight = when {
            dishes.isNotEmpty() && dishes.first().second >= 3 -> tr("{0} is your go-to — ordered {1} times in {2} days.", dishes.first().first, dishes.first().second, days)
            grocery >= 8 -> tr("{0} quick-commerce orders in {1} days. Combining them into one weekly basket saves delivery and handling fees.", grocery, days)
            food >= 10 -> tr("{0} food orders in {1} days — about {2} a week.", food, days, "%.1f".format(food / (days / 7f)))
            else -> tr("Ghabga is learning what you order. Insights get sharper with every order.")
        }
        return OrderHabits(list.size, byKind, dishes, stores, recent, peak, insight)
    }
}
