package com.ghabga.app.sms

import com.ghabga.app.model.Money

/**
 * Reads order-status notifications from supported food / grocery / shopping apps.
 * Anything that isn't clearly about an order (offers, OTPs, chats) is ignored. Pure Kotlin, unit-tested.
 */
object OrderParser {
    data class OrderApp(val pkg: String, val name: String, val kind: String)
    data class Parsed(val app: OrderApp, val kind: String, val store: String?, val items: String?, val amountPaise: Long?, val status: String, val savedPaise: Long? = null)

    val apps = listOf(
        OrderApp("in.swiggy.android", "Swiggy", "FOOD"),
        OrderApp("com.application.zomato", "Zomato", "FOOD"),
        OrderApp("com.done.faasos", "EatSure", "FOOD"),
        OrderApp("com.magicpin.local", "magicpin", "FOOD"),
        OrderApp("com.Dominos", "Domino's", "FOOD"),
        OrderApp("com.mcdonalds.mobileapp", "McDonald's", "FOOD"),
        OrderApp("com.grofers.customerapp", "Blinkit", "GROCERY"),
        OrderApp("com.zeptoconsumerapp", "Zepto", "GROCERY"),
        OrderApp("com.bigbasket.mobileapp", "BigBasket", "GROCERY"),
        OrderApp("com.jpl.jiomart", "JioMart", "GROCERY"),
        OrderApp("com.dunzo.user", "Dunzo", "GROCERY"),
        OrderApp("in.amazon.mShop.android.shopping", "Amazon", "SHOPPING"),
        OrderApp("com.flipkart.android", "Flipkart", "SHOPPING"),
        OrderApp("com.meesho.supply", "Meesho", "SHOPPING"),
        OrderApp("com.myntra.android", "Myntra", "SHOPPING"),
        OrderApp("com.ril.ajio", "AJIO", "SHOPPING"),
        OrderApp("com.fsn.nykaa", "Nykaa", "SHOPPING"),
        OrderApp("com.tatacliq", "Tata CLiQ", "SHOPPING"),
        OrderApp("com.snapdeal.main", "Snapdeal", "SHOPPING"),
        OrderApp("com.ubercab", "Uber", "RIDE"),
        OrderApp("com.olacabs.customer", "Ola", "RIDE"),
        OrderApp("com.rapido.passenger", "Rapido", "RIDE"),
    )
    private val byPkg = apps.associateBy { it.pkg }
    fun app(pkg: String): OrderApp? = byPkg[pkg]

    private val I = RegexOption.IGNORE_CASE
    private val secret = Regex("\\botp\\b|one[\\s-]?time\\s+pass|verification\\s+code|password|\\bpin\\b", I)
    private val orderWords = Regex("\\border(?:ed)?\\b|deliver(?:ed|y|ing)|arriv(?:ing|ed|es)|out\\s+for|on\\s+(?:the|its)\\s+way|shipped|dispatched|packed|picked\\s+up|placed|confirmed|preparing|being\\s+prepared|cancell?ed|refund|reached", I)
    private val promo = Regex("\\d+\\s*%\\s*off|\\bflat\\s+₹?\\d|\\bsale\\b|\\bdeal(?:s)?\\b|coupon|use\\s+code|offer\\s+ends|free\\s+delivery\\s+on|hurry|limited\\s+time|order\\s+now|craving", I)

    private val statuses = listOf(
        "Cancelled" to Regex("cancell?ed", I),
        "Refunded" to Regex("refund", I),
        "Delivered" to Regex("\\bdelivered\\b|has\\s+been\\s+delivered|was\\s+delivered|enjoy\\s+your", I),
        "Arriving" to Regex("out\\s+for\\s+delivery|on\\s+(?:the|its)\\s+way|arriving|reach(?:ing)?\\s+(?:you|soon)|nearby|picked\\s+up", I),
        "Shipped" to Regex("shipped|dispatched|in\\s+transit", I),
        "Preparing" to Regex("preparing|being\\s+prepared|packed|packing", I),
        "Placed" to Regex("placed|confirmed|received\\s+your\\s+order|order\\s+accepted", I),
    )

    private val amountRx = Regex("(?:₹|rs\\.?|inr)\\s*([\\d,]+(?:\\.\\d{1,2})?)", I)
    private val storeRx = listOf(
        Regex("(?:order|food)\\s+from\\s+([A-Z0-9][^.,!|\\n]{1,50}?)(?:\\s+(?:is|has|was|will|and)\\b|[.,!|]|$)", I),
        Regex("\\bfrom\\s+([A-Z][^.,!|\\n]{1,50}?)\\s+(?:is|has)\\s+(?:been\\s+)?(?:on|out|picked|prepar|deliver|accept|confirm)", I),
        Regex("([A-Z][A-Za-z0-9&' ]{2,40}?)\\s+(?:is|has\\s+started)\\s+preparing", I),
    )
    private val itemRx = listOf(
        Regex("(?:your\\s+)?(?:order|package|shipment)\\s+(?:of|for|containing)\\s+(.{3,90}?)(?:\\s+(?:has|is|was|will|worth|from)\\b|[.!|]|$)", I),
        Regex("^(?:delivered|shipped|arriving(?:\\s+today|\\s+tomorrow)?|out\\s+for\\s+delivery)\\s*[:\\-]\\s*(.{3,90}?)(?:[.!|]|$)", I),
        Regex("^(.{3,90}?)\\s+(?:has\\s+been|was|is)\\s+(?:delivered|shipped|dispatched|out\\s+for\\s+delivery)", I),
        Regex("\\b(\\d{1,2}\\s+items?)\\b", I),
    )
    private val genericItems = Regex("^(?:your\\s+)?(?:order|package|item|items|shipment|parcel)s?$|^\\d+\\s+items?$|^order\\s*#?\\s*\\w+$", I)

    private val savedRx = Regex("saved\\s+(?:you\\s+)?(?:₹|rs\\.?|inr)\\s*([\\d,]+(?:\\.\\d{1,2})?)|(?:₹|rs\\.?|inr)\\s*([\\d,]+(?:\\.\\d{1,2})?)\\s+saved|savings?\\s+of\\s+(?:₹|rs\\.?|inr)\\s*([\\d,]+)", I)
    /** Plan names that appear in "Welcome to Swiggy One" / "Your Zomato Gold membership is active" style notices. */
    private val membershipRx = Regex("(swiggy\\s+one(?:\\s+lite)?|zomato\\s+gold|uber\\s+one|prime\\s+membership|amazon\\s+prime|zepto\\s+pass|flipkart\\s+(?:vip|plus\\s+premium)|myntra\\s+insider|ola\\s+(?:select|money\\s+postpaid))", I)
    private val membershipWords = Regex("member(?:ship)?|subscri|activated|is\\s+(?:now\\s+)?active|welcome\\s+to|renew|purchased|joined", I)
    private val rideWords = Regex("\\bride\\b|\\btrip\\b|driver|captain|\\bdrop(?:ped)?\\b|arriv|on\\s+the\\s+way|receipt|fare|reached\\s+your\\s+destination|thanks\\s+for\\s+riding", I)
    private val rideTypeRx = Regex("\\b(uber\\s+(?:black|premier|go\\s+sedan|go|auto|moto|xl|xl\\s+plus|intercity|green|comfort|rentals|reserve)|ola\\s+(?:prime\\s+(?:sedan|plus|suv)|prime|mini|auto|bike|electric|rental)|rapido\\s+(?:bike|auto|cab\\s+(?:economy|premium)|cab))\\b", I)

    fun parse(pkg: String, title: String?, text: String?): Parsed? {
        val app = app(pkg) ?: return null
        val t = (title ?: "").replace(Regex("\\s+"), " ").trim().take(200)
        val b = (text ?: "").replace(Regex("\\s+"), " ").trim().take(600)
        val all = "$t. $b"
        if (secret.containsMatchIn(all)) return null
        val amountAll = amountRx.find(all)?.groupValues?.get(1)?.let { Money.parse(it) }?.takeIf { it in 100..50_00_000_00L }
        val saved = savedRx.find(all)?.groupValues?.drop(1)?.firstOrNull { it.isNotEmpty() }?.let { Money.parse(it) }?.takeIf { it > 0 }
        // Membership bought / renewed: recorded so cost vs benefit can be worked out.
        membershipRx.find(all)?.let { m ->
            if (membershipWords.containsMatchIn(all) && !promo.containsMatchIn(all.replace(m.value, ""))) {
                val plan = m.value.replace(Regex("\\s+"), " ").split(' ').joinToString(" ") { w -> w.replaceFirstChar { it.uppercase() } }
                return Parsed(app, app.kind, plan, null, amountAll?.takeIf { saved == null || it != saved }, "Membership", null)
            }
        }
        if (app.kind == "RIDE") {
            if (!rideWords.containsMatchIn(all) || promo.containsMatchIn(all)) return null
            val type = rideTypeRx.find(all)?.value?.replace(Regex("\\s+"), " ")?.split(' ')?.joinToString(" ") { w -> if (w.length <= 2) w.uppercase() else w.replaceFirstChar { it.uppercase() } }
            val status = when {
                Regex("cancell?ed", I).containsMatchIn(all) -> "Cancelled"
                Regex("receipt|thanks\\s+for\\s+riding|trip\\s+(?:has\\s+)?(?:ended|completed)|reached\\s+your\\s+destination|you\\s+paid|fare", I).containsMatchIn(all) -> "Completed"
                else -> "Booked"
            }
            return Parsed(app, "RIDE", type, null, amountAll, status, saved)
        }
        if (!orderWords.containsMatchIn(all)) return null
        if (promo.containsMatchIn(all) && !Regex("your\\s+order|order\\s*#|has\\s+been|is\\s+on", I).containsMatchIn(all)) return null

        val status = statuses.firstOrNull { it.second.containsMatchIn(all) }?.first ?: "Update"
        val store = if (app.kind == "SHOPPING") null else storeRx.firstNotNullOfOrNull { rx -> rx.find(all)?.groupValues?.get(1)?.let(::tidy) }
            ?.takeIf { !it.equals(app.name, true) && !Regex("^(?:your|the|us|swiggy|zomato|instamart|blinkit)\\b", I).containsMatchIn(it) }
        val items = (itemRx.firstNotNullOfOrNull { rx -> rx.find(b)?.groupValues?.get(1)?.let(::tidy) } ?: itemRx.take(3).firstNotNullOfOrNull { rx -> rx.find(t)?.groupValues?.get(1)?.let(::tidy) })
            ?.takeIf { !genericItems.matches(it) && !it.equals(store, true) && !orderWords.matches(it) }
        val amount = amountRx.find(all)?.groupValues?.get(1)?.let { Money.parse(it) }?.takeIf { it in 100..50_00_000_00L }
        val kind = when {
            pkg == "in.swiggy.android" && Regex("instamart", I).containsMatchIn(all) -> "GROCERY"
            pkg == "com.flipkart.android" && Regex("minutes", I).containsMatchIn(all) -> "GROCERY"
            pkg == "in.amazon.mShop.android.shopping" && Regex("amazon\\s+fresh", I).containsMatchIn(all) -> "GROCERY"
            else -> app.kind
        }
        return Parsed(app, kind, store, items, amount?.takeIf { it != saved }, status, saved)
    }

    private fun tidy(s: String) = s.replace(Regex("[\"“”]"), "").replace(Regex("\\s+"), " ").trim().trim('-', ':', ',', '.', '!').take(80)

    /** Splits "Paneer Tikka x1, Butter Naan x2 and 1 more" into dish names for "what you order most". */
    fun dishes(items: String): List<String> = items.split(Regex(",|\\band\\b|\\+|&", I))
        .map { it.replace(Regex("\\b(?:x\\s*\\d+|\\d+\\s*x|qty\\s*\\d+|\\d+\\s+more(?:\\s+items?)?|\\(.*?\\))", I), "").trim().trim('-', '.') }
        .filter { it.length in 3..40 && !genericItems.matches(it) && !it.first().isDigit() }
}
