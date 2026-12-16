package com.ghabga.app.ui

import com.ghabga.app.i18n.tr
import com.ghabga.app.data.Membership
import com.ghabga.app.data.OrderNote
import com.ghabga.app.data.Txn
import com.ghabga.app.model.Direction
import com.ghabga.app.util.Range
import java.util.concurrent.TimeUnit
import kotlin.math.ceil

/** Known memberships and how their benefit is estimated. Every estimate is labelled and the per-order value is editable. */
object MembershipPlans {
    enum class Model { PER_ORDER, PERCENT, NONE }

    data class Plan(
        val key: String,
        val name: String,
        val purchase: Regex,
        /** Matches the merchant on spends that count as using the membership. */
        val usage: Regex?,
        val packages: Set<String>,
        val model: Model,
        /** PER_ORDER: paise saved per order; PERCENT: % back on spend. */
        val defaultBenefit: Long,
        val basis: String,
        val monthly: Boolean = false,
    )

    private val I = RegexOption.IGNORE_CASE
    val all = listOf(
        Plan("swiggy_one", "Swiggy One", Regex("swiggy\\s*one", I), Regex("swiggy|instamart", I), setOf("in.swiggy.android"), Model.PER_ORDER, 3500,
            "Free delivery on most orders, ≈₹35 saved per order (assumed)"),
        Plan("zomato_gold", "Zomato Gold", Regex("zomato\\s*gold", I), Regex("zomato", I), setOf("com.application.zomato"), Model.PER_ORDER, 3500,
            "Free delivery and Gold discounts, ≈₹35 saved per order (assumed)"),
        Plan("uber_one", "Uber One", Regex("uber\\s*one", I), Regex("\\buber\\b", I), setOf("com.ubercab"), Model.PERCENT, 10,
            "≈10% back on rides as Uber credits (assumed)", monthly = true),
        Plan("amazon_prime", "Amazon Prime", Regex("amazon\\s*prime|prime\\s*membership|amzn\\s*prime|prime\\s*video|primevideo", I), Regex("amazon|amzn", I),
            setOf("in.amazon.mShop.android.shopping"), Model.PER_ORDER, 4000, "Free / faster delivery, ≈₹40 per order (assumed). Prime Video & Music not counted"),
        Plan("flipkart_vip", "Flipkart VIP", Regex("flipkart\\s*(?:vip|plus\\s*premium)", I), Regex("flipkart", I), setOf("com.flipkart.android"), Model.PER_ORDER, 4000,
            "Free delivery and VIP prices, ≈₹40 per order (assumed)"),
        Plan("zepto_pass", "Zepto Pass", Regex("zepto\\s*pass", I), Regex("zepto", I), setOf("com.zeptoconsumerapp"), Model.PER_ORDER, 3000,
            "Free delivery, ≈₹30 per order (assumed)"),
        Plan("netflix", "Netflix", Regex("netflix", I), null, emptySet(), Model.NONE, 0, "Streaming: value depends on how much you watch", monthly = true),
        Plan("hotstar", "JioHotstar", Regex("hotstar|disney\\s*\\+|jiocinema", I), null, emptySet(), Model.NONE, 0, "Streaming: value depends on how much you watch", monthly = true),
        Plan("youtube", "YouTube Premium", Regex("youtube\\s*premium|google\\s*\\*?\\s*youtube|youtubepremium", I), null, emptySet(), Model.NONE, 0, "Ad-free videos & music", monthly = true),
        Plan("spotify", "Spotify", Regex("spotify", I), null, emptySet(), Model.NONE, 0, "Music streaming", monthly = true),
        Plan("sonyliv", "SonyLIV", Regex("sony\\s*liv", I), null, emptySet(), Model.NONE, 0, "Streaming", monthly = true),
        Plan("zee5", "ZEE5", Regex("\\bzee\\s*5\\b", I), null, emptySet(), Model.NONE, 0, "Streaming", monthly = true),
        Plan("google_one", "Google One", Regex("google\\s*one|google\\s*storage", I), null, emptySet(), Model.NONE, 0, "Cloud storage", monthly = true),
        Plan("apple", "Apple subscriptions", Regex("apple\\.com/bill|itunes", I), null, emptySet(), Model.NONE, 0, "iCloud / Apple services", monthly = true),
        Plan("other", "Other membership", Regex("(?!)"), null, emptySet(), Model.NONE, 0, "Custom"),
    )
    private val byKey = all.associateBy { it.key }
    fun get(key: String): Plan = byKey[key] ?: byKey.getValue("other")
    fun match(text: String): Plan? = all.firstOrNull { it.key != "other" && it.purchase.containsMatchIn(text) }

    /** Months a payment probably covers when the user hasn't said: monthly plans 1; otherwise by price. */
    fun guessMonths(plan: Plan, pricePaise: Long): Int = when {
        plan.monthly -> if (pricePaise >= 1_000_00) 12 else 1
        pricePaise >= 999_00 -> 12
        pricePaise >= 250_00 -> 3
        else -> 1
    }
}

object MembershipValue {
    enum class Verdict(val label: String) { WORTH(tr("Worth it")), BREAK_EVEN(tr("Break-even")), NOT_WORTH(tr("Not worth it")), UNMEASURED(tr("Usage unknown")) }

    data class Result(
        val plan: MembershipPlans.Plan,
        val name: String,
        /** Price paid for the memberships that overlap the period. */
        val paid: Long,
        /** Share of the price that falls inside the period (pro-rated by days). */
        val cost: Long,
        val orders: Int,
        val usageSpend: Long,
        val benefit: Long?,
        /** true when the benefit comes from "you saved ₹X" in the apps' own notifications. */
        val stated: Boolean,
        val verdict: Verdict,
        val breakEvenOrders: Int?,
        val perOrder: Long?,
        val memberships: List<Membership>,
        val activeUntil: Long,
    ) {
        val net: Long? get() = benefit?.let { it - cost }
    }

    data class AppUsage(val name: String, val orders: Int, val spend: Long) { val avg: Long get() = if (orders == 0) 0 else spend / orders }

    data class Rides(val rides: Int, val spend: Long, val premiumRides: Int, val premiumSpend: Long, val potentialSaving: Long, val byType: List<Pair<String, Long>>)

    private val DAY = TimeUnit.DAYS.toMillis(1)

    /** Saved memberships plus ones spotted in bank SMS and app notifications (not hidden, not already saved). */
    fun detect(saved: List<Membership>, txns: List<Txn>, orders: List<OrderNote>): List<Membership> {
        val out = saved.filter { !it.hidden }.toMutableList()
        val knownTxn = saved.mapNotNull { it.txnId }.toSet()
        for (t in txns) {
            if (t.direction != Direction.DEBIT || t.id in knownTxn || t.excluded) continue
            val plan = MembershipPlans.match(listOfNotNull(t.merchant, t.note).joinToString(" ")) ?: continue
            out += Membership(plan = plan.key, name = plan.name, pricePaise = t.amountPaise, startAt = t.timestamp,
                months = MembershipPlans.guessMonths(plan, t.amountPaise), txnId = t.id)
        }
        for (o in orders) {
            if (o.status != "Membership") continue
            val plan = MembershipPlans.match(o.store ?: "") ?: continue
            val price = o.amountPaise ?: continue
            // Already counted from the bank SMS for the same payment?
            if (out.any { it.plan == plan.key && kotlin.math.abs(it.startAt - o.postedAt) < 2 * DAY }) continue
            out += Membership(plan = plan.key, name = plan.name, pricePaise = price, startAt = o.postedAt, months = MembershipPlans.guessMonths(plan, price), txnId = o.txnId)
        }
        return out
    }

    fun endOf(m: Membership): Long = java.time.Instant.ofEpochMilli(m.startAt).atZone(java.time.ZoneId.systemDefault()).plusMonths(m.months.toLong()).toInstant().toEpochMilli()

    fun evaluate(memberships: List<Membership>, txns: List<Txn>, orders: List<OrderNote>, range: Range, now: Long = System.currentTimeMillis()): List<Result> {
        val purchaseTxns = memberships.mapNotNull { it.txnId }.toSet()
        return memberships.groupBy { it.plan to (if (it.plan == "other") it.name else "") }.mapNotNull { (key, list) ->
            val plan = MembershipPlans.get(key.first)
            var paid = 0L; var cost = 0.0; var orderCount = 0; var spend = 0L; var stated = 0L; var until = 0L
            val windows = ArrayList<Pair<Long, Long>>()
            for (m in list) {
                val end = endOf(m)
                val from = maxOf(m.startAt, range.from); val to = minOf(end, range.to, now)
                if (to <= from) continue
                paid += m.pricePaise
                cost += m.pricePaise.toDouble() * (to - from) / (end - m.startAt).coerceAtLeast(DAY)
                windows += from to to
                until = maxOf(until, end)
            }
            if (windows.isEmpty()) return@mapNotNull null
            fun inside(ts: Long) = windows.any { ts in it.first..it.second }
            if (plan.usage != null) {
                for (t in txns) {
                    if (t.direction != Direction.DEBIT || t.excluded || t.id in purchaseTxns || !inside(t.timestamp)) continue
                    if (plan.usage.containsMatchIn(t.merchant ?: "") && !plan.purchase.containsMatchIn(t.merchant ?: "")) { orderCount++; spend += t.amountPaise }
                }
                for (o in orders) {
                    if (o.app !in plan.packages || o.status == "Membership" || o.status == "Cancelled" || !inside(o.postedAt)) continue
                    o.savedPaise?.let { stated += it }
                    if (o.txnId == null) { orderCount++; spend += o.amountPaise ?: 0 }
                }
            }
            val perOrder = list.firstNotNullOfOrNull { it.benefitPerOrderPaise } ?: plan.defaultBenefit
            val estimated = when (plan.model) {
                MembershipPlans.Model.PER_ORDER -> orderCount * perOrder
                MembershipPlans.Model.PERCENT -> spend * perOrder / 100
                MembershipPlans.Model.NONE -> null
            }
            val benefit = if (stated > 0) stated else estimated
            val c = cost.toLong()
            val verdict = when {
                benefit == null -> Verdict.UNMEASURED
                c == 0L -> Verdict.WORTH
                benefit >= c * 1.15 -> Verdict.WORTH
                benefit >= c * 0.85 -> Verdict.BREAK_EVEN
                else -> Verdict.NOT_WORTH
            }
            val breakEven = when (plan.model) {
                MembershipPlans.Model.PER_ORDER -> if (perOrder > 0) ceil(c.toDouble() / perOrder).toInt() else null
                else -> null
            }
            Result(plan, list.first().name, paid, c, orderCount, spend, benefit, stated > 0, verdict, breakEven,
                if (plan.model == MembershipPlans.Model.PER_ORDER) perOrder else null, list, until)
        }.sortedByDescending { it.cost }
    }

    private val appRx = listOf(
        "Swiggy" to Regex("swiggy|instamart", RegexOption.IGNORE_CASE), "Zomato" to Regex("zomato", RegexOption.IGNORE_CASE),
        "Uber" to Regex("\\buber\\b", RegexOption.IGNORE_CASE), "Ola" to Regex("\\bola\\b|olacabs|ani\\s+technologies", RegexOption.IGNORE_CASE),
        "Rapido" to Regex("rapido|roppen", RegexOption.IGNORE_CASE), "Blinkit" to Regex("blinkit|grofers", RegexOption.IGNORE_CASE),
        "Zepto" to Regex("zepto|kiranakart", RegexOption.IGNORE_CASE), "Amazon" to Regex("amazon|amzn", RegexOption.IGNORE_CASE),
        "Flipkart" to Regex("flipkart", RegexOption.IGNORE_CASE),
    )

    /** How often and how much the user spends on the big delivery / ride apps in the period. */
    fun appUsage(txns: List<Txn>, range: Range): List<AppUsage> = appRx.mapNotNull { (name, rx) ->
        val list = txns.filter { it.direction == Direction.DEBIT && !it.excluded && it.timestamp in range && rx.containsMatchIn(it.merchant ?: "") &&
            MembershipPlans.match(it.merchant ?: "") == null }
        if (list.isEmpty()) null else AppUsage(name, list.size, list.sumOf { it.amountPaise })
    }.sortedByDescending { it.spend }

    /** Typical premium-over-economy fare multiplier → share you'd save by riding the standard option. */
    private val premium = listOf(
        Regex("black|reserve", RegexOption.IGNORE_CASE) to 0.45, Regex("premier|prime\\s+sedan|prime\\s+plus|comfort", RegexOption.IGNORE_CASE) to 0.2,
        Regex("\\bxl\\b|suv", RegexOption.IGNORE_CASE) to 0.3,
    )

    fun rides(orders: List<OrderNote>, range: Range): Rides? {
        val list = orders.filter { it.kind == "RIDE" && it.status != "Cancelled" && it.postedAt in range }
        if (list.isEmpty()) return null
        var premiumRides = 0; var premiumSpend = 0L; var saving = 0.0
        for (o in list) {
            val type = o.store ?: continue
            val f = premium.firstOrNull { it.first.containsMatchIn(type) }?.second ?: continue
            premiumRides++; premiumSpend += o.amountPaise ?: 0; saving += (o.amountPaise ?: 0) * f
        }
        val byType = list.groupBy { it.store ?: it.appName }.map { (k, v) -> k to v.sumOf { it.amountPaise ?: 0 } }.sortedByDescending { it.second }
        return Rides(list.size, list.sumOf { it.amountPaise ?: 0 }, premiumRides, premiumSpend, saving.toLong(), byType)
    }
}
