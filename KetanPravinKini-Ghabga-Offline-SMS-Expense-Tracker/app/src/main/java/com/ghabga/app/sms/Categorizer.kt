package com.ghabga.app.sms

import com.ghabga.app.model.TxnKind

/**
 * Built-in keyword → category-key guesses. User choices (MerchantRule rows) always win over this;
 * this only supplies a first guess for merchants the user has never categorised.
 * Keys must match [com.ghabga.app.data.DefaultData] category keys.
 */
object Categorizer {

    private val rules: List<Pair<String, List<String>>> = listOf(
        "food" to listOf(
            "swiggy", "zomato", "eatsure", "dominos", "domino", "pizza", "pizzeria", "mcdonald", "mcdonalds", "kfc", "burger", "subway",
            "starbucks", "cafe", "café", "coffee", "chai", "tea", "restaurant", "restaurants", "resto", "restro", "hotel", "hotels", "haldiram", "barbeque",
            "dunkin", "baskin", "biryani", "kitchen", "dhaba", "bakery", "bakers", "bake", "canteen", "food court", "pub", "bar", "brewery",
            "brewing", "brewpub", "taproom", "bistro", "eatery", "eats", "diner", "mess", "sweets", "sweet", "mithai", "bhavan", "bhojanalaya",
            "juice", "foods", "food", "caterers", "catering", "tiffin", "idli", "dosa", "chaat", "momos", "shawarma", "ice cream", "creamery",
            "grill", "tandoor", "darshini", "udupi", "confectionery", "lounge", "tavern", "dining", "kebab", "rolls", "thali", "bites",
        ),
        "groceries" to listOf(
            "bigbasket", "blinkit", "grofers", "zepto", "instamart", "dmart", "d mart", "jiomart", "more retail",
            "reliance fresh", "spencer", "nature basket", "kirana", "supermarket", "grocer", "milkbasket", "country delight",
        ),
        "shopping" to listOf(
            "amazon", "flipkart", "myntra", "ajio", "meesho", "nykaa", "tata cliq", "snapdeal", "lifestyle",
            "shoppers stop", "westside", "pantaloons", "max fashion", "zara", "h&m", "uniqlo", "decathlon",
            "ikea", "pepperfry", "lenskart", "firstcry", "mall", "store", "mart",
        ),
        "electronics" to listOf(
            "croma", "reliance digital", "vijay sales", "samsung", "lg electronics", "sony", "whirlpool", "ifb", "bosch", "mi store",
            "xiaomi", "apple", "imagine", "unicorn", "oneplus", "dell", "hp world", "lenovo", "asus", "poorvika", "sangeetha", "great eastern",
            "pai international", "girias", "bajaj electronics", "ezone", "electronics", "appliances", "home appliances",
        ),
        "transport" to listOf(
            "uber", "ola", "olacabs", "rapido", "blusmart", "namma yatri", "metro", "dmrc", "bmrcl", "taxi", "cab",
            "fastag", "toll", "parking", "redbus", "abhibus", "ksrtc", "msrtc", "tsrtc",
        ),
        "fuel" to listOf("petrol", "diesel", "fuel", "fuels", "hpcl", "bpcl", "indian oil", "iocl", "shell", "nayara", "hp pay", "petroleum",
            "filling station", "service station", "petrol pump", "cng"),
        "travel" to listOf(
            "irctc", "indian railway", "rwallet", "makemytrip", "goibibo", "cleartrip", "yatra", "ixigo", "easemytrip", "indigo", "air india",
            "vistara", "akasa", "spicejet", "airasia", "oyo", "airbnb", "booking.com", "agoda", "treebo", "fabhotel",
        ),
        "entertainment" to listOf(
            "bookmyshow", "pvr", "inox", "cinepolis", "district", "paytm insider", "insider", "movie", "cinema",
            "gaming", "steam", "playstation", "xbox", "concert",
        ),
        "subscriptions" to listOf(
            "netflix", "spotify", "hotstar", "jiocinema", "jiohotstar", "prime video", "amazon prime", "youtube",
            "google play", "apple.com", "itunes", "sonyliv", "zee5", "gaana", "wynk", "audible", "chatgpt", "openai",
            "anthropic", "claude", "microsoft", "adobe", "linkedin", "subscription",
        ),
        "electricity" to listOf(
            "electricity", "power", "bescom", "msedcl", "mahadiscom", "tata power", "adani electricity", "adanimumbai", "adani mumbai", "best undertaking", "torrent power", "tneb", "tangedco",
            "bses", "cesc", "kseb", "uppcl", "pspcl", "jvvnl", "avvnl", "apspdcl", "tsspdcl", "mescom", "hescom", "gescom", "cesc mysore",
            "wbsedcl", "dhbvn", "uhbvn", "mpez", "mppkvvcl", "msebl", "noida power", "discom",
        ),
        "mobile_internet" to listOf(
            "airtel", "jio", "vodafone", "vodafone idea", "vi prepaid", "vi postpaid", "bsnl", "mtnl", "act fibernet", "hathway", "jiofiber",
            "airtel xstream", "excitel", "spectra", "tikona", "broadband", "fibernet", "wifi", "recharge", "postpaid", "prepaid",
        ),
        "dth" to listOf("tata play", "tata sky", "dish tv", "d2h", "sun direct", "airtel digital tv", "dth"),
        "gas_water" to listOf("igl", "mgl", "gujarat gas", "adani gas", "adani total gas", "gail gas", "piped gas", "lpg", "indane", "hp gas",
            "bharat gas", "water bill", "bwssb", "jal board", "water supply"),
        "bills" to listOf("bbps", "billdesk", "bill payment", "bill pay", "utility"),
        "rent" to listOf("rent", "nobroker", "nestaway", "housing.com", "landlord", "society maintenance", "maintenance"),
        "health" to listOf(
            "apollo", "pharmeasy", "netmeds", "1mg", "tata 1mg", "medplus", "pharmacy", "pharma", "chemist", "chemists", "druggist",
            "medicals", "hospital", "hospitals", "clinic", "diagnostic", "diagnostics", "practo", "medical", "dental", "labs", "pathology",
        ),
        "fitness" to listOf("cult", "cultfit", "gym", "fitness", "yoga", "healthifyme", "decathlon sports"),
        "education" to listOf("school", "college", "university", "udemy", "coursera", "byju", "unacademy", "tuition", "fees", "books"),
        "personal_care" to listOf("salon", "spa", "urban company", "urbanclap", "barber", "parlour", "lakme"),
        "insurance" to listOf("insurance", "lic", "policybazaar", "hdfc ergo", "icici lombard", "star health", "acko", "digit"),
        "emi" to listOf("emi", "loan", "bajaj finserv", "bajaj finance", "home credit", "nach", "ecs"),
        "gifts" to listOf("donation", "charity", "temple", "gift", "ferns n petals", "fnp", "igp", "giveindia"),
        "fees" to listOf("charges", "fee", "penalty", "late payment", "annual fee", "gst on", "interest charged"),
        "taxes" to listOf("income tax", "tds", "gst payment", "property tax", "challan"),
        "pets" to listOf("pet", "supertails", "heads up for tails", "vet"),
    )

    private val incomeRules: List<Pair<String, List<String>>> = listOf(
        "salary" to listOf("salary", "sal ", "payroll", "wages", "stipend"),
        "refund" to listOf("refund", "reversal", "reversed", "cashback", "cash back"),
        "interest" to listOf("interest", "int.pd", "int pd", "dividend"),
    )

    private val compiled = rules.map { (k, ws) -> k to ws.map(::wordRx) }
    private val compiledIncome = incomeRules.map { (k, ws) -> k to ws.map(::wordRx) }

    private fun wordRx(w: String) = Regex("(?<![a-z0-9])" + Regex.escape(w.trim()) + "(?![a-z0-9])")

    fun guess(merchant: String?, body: String, kind: TxnKind): String {
        val hay = listOfNotNull(merchant, body).joinToString(" ").lowercase()
        when (kind) {
            TxnKind.TRANSFER -> return "transfer"
            TxnKind.INVESTMENT -> return "investment"
            TxnKind.REFUND -> return "refund"
            TxnKind.INCOME -> {
                for ((key, rxs) in compiledIncome) if (rxs.any { it.containsMatchIn(hay) }) return key
                return "other_income"
            }
            TxnKind.EXPENSE -> Unit
        }
        // Prefer a hit on the merchant name; fall back to the full body.
        val m = (merchant ?: "").lowercase()
        if (m.isNotBlank()) for ((key, rxs) in compiled) if (rxs.any { it.containsMatchIn(m) }) return key
        for ((key, rxs) in compiled) if (rxs.any { it.containsMatchIn(hay) }) return key
        return "misc"
    }

    /** Lowercase alphanumeric key used to remember a user's category choice for a merchant. */
    fun merchantKey(merchant: String?): String? {
        val k = merchant?.lowercase()?.filter { it.isLetterOrDigit() }?.take(40)
        return if (k.isNullOrEmpty()) null else k
    }
}
