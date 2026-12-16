package com.ghabga.app.sms

import com.ghabga.app.model.AccountType

/**
 * A bank, card issuer, wallet or meal-card provider.
 * [short] and the colours drive the brand badge shown on cards and accounts (no trademark logos are bundled).
 */
data class Institution(
    val name: String,
    val defaultType: AccountType = AccountType.BANK,
    val short: String = name,
    val color: Long = 0xFF1F5A43,
    val onColor: Long = 0xFFFFFFFF,
)

/**
 * Maps DLT sender headers (e.g. "VM-HDFCBK", "JD-ICICIT-S") and body keywords to institutions.
 * Matching is done on the alphanumeric core of the header.
 */
object Institutions {
    private val B = AccountType.BANK
    private val CC = AccountType.CREDIT_CARD
    private val W = AccountType.WALLET
    private val M = AccountType.MEAL_CARD

    // ---- directory -------------------------------------------------------------------------
    val HDFC = Institution("HDFC Bank", B, "HDFC", 0xFF004C8F)
    val ICICI = Institution("ICICI Bank", B, "ICICI", 0xFFB02A30, 0xFFFFFFFF)
    val SBI = Institution("State Bank of India", B, "SBI", 0xFF22409A)
    val SBICARD = Institution("SBI Card", CC, "SBI Card", 0xFF0E4C92)
    val AXIS = Institution("Axis Bank", B, "AXIS", 0xFF97144D)
    val KOTAK = Institution("Kotak Mahindra Bank", B, "kotak", 0xFFED1C24)
    val PNB = Institution("Punjab National Bank", B, "PNB", 0xFFA20A3A, 0xFFFFD200)
    val BOB = Institution("Bank of Baroda", B, "BOB", 0xFFF26522)
    val CANARA = Institution("Canara Bank", B, "Canara", 0xFF0091D5, 0xFFFFD200)
    val UNION = Institution("Union Bank of India", B, "Union", 0xFFD71920)
    val YES = Institution("Yes Bank", B, "YES", 0xFF00518F)
    val IDFC = Institution("IDFC FIRST Bank", B, "IDFC FIRST", 0xFF9C1D26)
    val INDUS = Institution("IndusInd Bank", B, "IndusInd", 0xFF8B1D41)
    val FEDERAL = Institution("Federal Bank", B, "Federal", 0xFF0F4C81, 0xFFFFC20E)
    val RBL = Institution("RBL Bank", B, "RBL", 0xFF21409A)
    val AU = Institution("AU Small Finance Bank", B, "AU", 0xFFF37021)
    val IOB = Institution("Indian Overseas Bank", B, "IOB", 0xFF0066B3)
    val INDIAN = Institution("Indian Bank", B, "Indian Bank", 0xFF00529B, 0xFFFFD200)
    val CENTRAL = Institution("Central Bank of India", B, "Central", 0xFFD71920)
    val BOI = Institution("Bank of India", B, "BOI", 0xFFF58220)
    val BOM = Institution("Bank of Maharashtra", B, "BoM", 0xFF00539F)
    val UCO = Institution("UCO Bank", B, "UCO", 0xFF00529C)
    val PSB = Institution("Punjab & Sind Bank", B, "P&S", 0xFF0A6E3E)
    val IDBI = Institution("IDBI Bank", B, "IDBI", 0xFF00836C, 0xFFFFC20E)
    val SC = Institution("Standard Chartered", B, "SC", 0xFF0473EA)
    val CITI = Institution("Citibank", B, "citi", 0xFF056DAE)
    val HSBC = Institution("HSBC", B, "HSBC", 0xFFDB0011)
    val DBS = Institution("DBS Bank", B, "DBS", 0xFFE31837)
    val BANDHAN = Institution("Bandhan Bank", B, "Bandhan", 0xFFE21F26)
    val SIB = Institution("South Indian Bank", B, "SIB", 0xFF8B1C1F)
    val KVB = Institution("Karur Vysya Bank", B, "KVB", 0xFF00703C)
    val KBL = Institution("Karnataka Bank", B, "KBL", 0xFFA8232C)
    val CUB = Institution("City Union Bank", B, "CUB", 0xFF00539B)
    val TMB = Institution("Tamilnad Mercantile Bank", B, "TMB", 0xFF1B4C8C)
    val JK = Institution("J&K Bank", B, "J&K", 0xFF007A3D)
    val DCB = Institution("DCB Bank", B, "DCB", 0xFF0A3D7A)
    val CSB = Institution("CSB Bank", B, "CSB", 0xFF00843D)
    val EQUITAS = Institution("Equitas Small Finance Bank", B, "Equitas", 0xFFF26522)
    val UJJIVAN = Institution("Ujjivan Small Finance Bank", B, "Ujjivan", 0xFF0F4C81)
    val SARASWAT = Institution("Saraswat Bank", B, "Saraswat", 0xFF00529B)
    val COSMOS = Institution("Cosmos Bank", B, "Cosmos", 0xFF003B7A)
    val DHAN = Institution("Dhanlaxmi Bank", B, "Dhanlaxmi", 0xFF8B1D41)
    val PAYTMB = Institution("Paytm Payments Bank", B, "Paytm Bank", 0xFF00BAF2, 0xFF002E6E)
    val AIRTELB = Institution("Airtel Payments Bank", B, "airtel", 0xFFE40000)
    val JIOB = Institution("Jio Payments Bank", B, "Jio", 0xFF0F3CC9)
    val IPPB = Institution("India Post Payments Bank", B, "IPPB", 0xFFDA1F26)
    val FINO = Institution("Fino Payments Bank", B, "Fino", 0xFF6C2D91)
    val AMEX = Institution("American Express", CC, "AMEX", 0xFF2E77BC)
    val ONECARD = Institution("OneCard", CC, "OneCard", 0xFF111111, 0xFFE5E5E5)
    val SLICE = Institution("slice", CC, "slice", 0xFF5C2D91)
    val UNI = Institution("Uni Cards", CC, "uni", 0xFF111111, 0xFFF6C744)
    val SCAPIA = Institution("Scapia", CC, "Scapia", 0xFF2B1B5A)
    val JUPITER = Institution("Jupiter", B, "Jupiter", 0xFFFF7A3D)
    val FI = Institution("Fi Money", B, "Fi", 0xFF00B899)
    val PAYTMW = Institution("Paytm Wallet", W, "Paytm", 0xFF00BAF2, 0xFF002E6E)
    val IRCTCW = Institution("IRCTC eWallet", W, "IRCTC", 0xFF1B3A73)
    val AMAZONPAY = Institution("Amazon Pay", W, "amazon pay", 0xFF232F3E, 0xFFFF9900)
    val PHONEPE = Institution("PhonePe Wallet", W, "PhonePe", 0xFF5F259F)
    val MOBIKWIK = Institution("MobiKwik", W, "MobiKwik", 0xFF2F80ED)
    val FREECHARGE = Institution("Freecharge", W, "Freecharge", 0xFFF26C21)
    val OLAMONEY = Institution("Ola Money", W, "Ola Money", 0xFF1C1C1C, 0xFFCDDC39)
    val PAYZAPP = Institution("PayZapp", W, "PayZapp", 0xFF004C8F)
    val JIOMONEY = Institution("JioMoney", W, "JioMoney", 0xFF0F3CC9)
    val AIRTELMONEY = Institution("Airtel Money", W, "airtel money", 0xFFE40000)
    val SWIGGYMONEY = Institution("Swiggy Money", W, "Swiggy Money", 0xFFFC8019)
    val PLUXEE = Institution("Pluxee (Sodexo)", M, "Pluxee", 0xFF221C46, 0xFF00EB5E)
    val ZETA = Institution("Zeta Meal Card", M, "Zeta", 0xFF5A2D82)
    val EDENRED = Institution("Edenred Meal Card", M, "Edenred", 0xFFE30613)

    val all: List<Institution> by lazy { indian + GlobalBanks.institutions }
    /** Short names as whole words, for fuzzy brand lookup ("ing" must not match "Banking"). */
    private val shortWord: List<Pair<Regex, Institution>> by lazy {
        all.filter { it.short.length >= 3 }.map { Regex("(?<![a-z0-9])" + Regex.escape(it.short.lowercase()) + "(?![a-z0-9])") to it }
    }
    private val indian: List<Institution> = listOf(
        HDFC, ICICI, SBI, SBICARD, AXIS, KOTAK, PNB, BOB, CANARA, UNION, YES, IDFC, INDUS, FEDERAL, RBL, AU, IOB, INDIAN,
        CENTRAL, BOI, BOM, UCO, PSB, IDBI, SC, CITI, HSBC, DBS, BANDHAN, SIB, KVB, KBL, CUB, TMB, JK, DCB, CSB, EQUITAS,
        UJJIVAN, SARASWAT, COSMOS, DHAN, PAYTMB, AIRTELB, JIOB, IPPB, FINO, AMEX, ONECARD, SLICE, UNI, SCAPIA, JUPITER, FI,
        PAYTMW, AMAZONPAY, IRCTCW, PHONEPE, MOBIKWIK, FREECHARGE, OLAMONEY, PAYZAPP, JIOMONEY, AIRTELMONEY, SWIGGYMONEY, PLUXEE, ZETA, EDENRED,
    )
    private val byName by lazy { all.associateBy { it.name.lowercase() } }

    /** Brand for an account's institution name (exact, then fuzzy). */
    fun brand(name: String): Institution? {
        val n = name.lowercase().trim()
        byName[n]?.let { return it }
        return shortWord.firstOrNull { it.first.containsMatchIn(n) }?.second
            ?: all.firstOrNull { it.name.lowercase().startsWith(n) && n.length >= 3 }
    }

    // ---- sender headers (order matters: more specific first) ---------------------------------
    private val byHeader: List<Pair<String, Institution>> = listOf(
        "SBICRD" to SBICARD, "SBMSMS" to SBICARD, "SBICARD" to SBICARD,
        "HDFC" to HDFC, "PAYZAP" to PAYZAPP,
        "ICICI" to ICICI,
        "SBI" to SBI, "CBSSBI" to SBI,
        "AXIS" to AXIS,
        "KOTAK" to KOTAK, "KMBL" to KOTAK,
        "PNB" to PNB,
        "BOB" to BOB, "BARODA" to BOB,
        "CANBNK" to CANARA, "CANARA" to CANARA,
        "UNIONB" to UNION, "UBOI" to UNION, "UBIN" to UNION,
        "YESB" to YES,
        "IDFC" to IDFC,
        "INDUS" to INDUS,
        "FEDBNK" to FEDERAL, "FEDERAL" to FEDERAL, "FEDFIB" to FEDERAL,
        "RBL" to RBL,
        "AUBANK" to AU, "AUSFB" to AU,
        "IOBCHN" to IOB, "IOBNET" to IOB, "IOBSMS" to IOB,
        "INDBNK" to INDIAN, "INDIANB" to INDIAN,
        "CENTBK" to CENTRAL, "CBOI" to CENTRAL,
        "BOIIND" to BOI, "BOISMS" to BOI,
        "MAHABK" to BOM, "MAHB" to BOM,
        "UCOBNK" to UCO, "UCOBANK" to UCO,
        "PSBANK" to PSB,
        "IDBI" to IDBI,
        "SCBANK" to SC, "STANC" to SC,
        "CITI" to CITI,
        "HSBC" to HSBC,
        "DBSBNK" to DBS, "DIGIBK" to DBS,
        "BANDHN" to BANDHAN, "BDNSMS" to BANDHAN,
        "SIBSMS" to SIB, "SIBANK" to SIB,
        "KVBANK" to KVB, "KVBSMS" to KVB,
        "KBLBNK" to KBL, "KTKBNK" to KBL,
        "CUBANK" to CUB, "CUBSMS" to CUB,
        "TMBANK" to TMB, "TMBSMS" to TMB,
        "JKBANK" to JK, "JKBSMS" to JK,
        "DCBBNK" to DCB, "DCBANK" to DCB,
        "CSBANK" to CSB, "CSBSMS" to CSB,
        "EQUTAS" to EQUITAS, "EQUITS" to EQUITAS,
        "UJJIVN" to UJJIVAN,
        "SARASW" to SARASWAT, "SRSWTB" to SARASWAT, "SARBNK" to SARASWAT, "SARSWT" to SARASWAT,
        "COSMOS" to COSMOS,
        "DHANBK" to DHAN,
        "PAYTMB" to PAYTMB, "PYTMBK" to PAYTMB,
        "AIRBNK" to AIRTELB, "AIRTLB" to AIRTELB,
        "JIOPBK" to JIOB,
        "IPPBMB" to IPPB, "IPBMSG" to IPPB,
        "FINOBK" to FINO,
        "AMEX" to AMEX,
        "ONECRD" to ONECARD, "ONECARD" to ONECARD,
        "SLICE" to SLICE,
        "UNICRD" to UNI, "UNICARDS" to UNI,
        "SCAPIA" to SCAPIA,
        "JUPITR" to JUPITER,
        "FIMONY" to FI, "FIBANK" to FI,
        "PAYTM" to PAYTMW,
        "AMAZON" to AMAZONPAY, "AMZPAY" to AMAZONPAY, "IRSMSA" to IRCTCW,
        "PHONPE" to PHONEPE, "PHONEPE" to PHONEPE,
        "MOBIKW" to MOBIKWIK,
        "FRECHG" to FREECHARGE, "FCHRGE" to FREECHARGE,
        "OLAMNY" to OLAMONEY,
        "JIOMNY" to JIOMONEY,
        "SODEXO" to PLUXEE, "PLUXEE" to PLUXEE,
        "ZETA" to ZETA,
        "EDENRD" to EDENRED,
    )

    private val I = RegexOption.IGNORE_CASE

    private val byBody: List<Pair<Regex, Institution>> = listOf(
        Regex("\\bsbi\\s+card\\b", I) to SBICARD,
        Regex("\\bhdfc\\b", I) to HDFC,
        Regex("\\bicici\\b", I) to ICICI,
        Regex("\\bsbi\\b|state\\s+bank", I) to SBI,
        Regex("\\baxis\\b", I) to AXIS,
        Regex("\\bkotak\\b", I) to KOTAK,
        Regex("\\bidfc\\b", I) to IDFC,
        Regex("\\byes\\s+bank\\b", I) to YES,
        Regex("\\bindusind\\b", I) to INDUS,
        Regex("\\bfederal\\s+bank\\b", I) to FEDERAL,
        Regex("\\bpnb\\b|punjab\\s+national", I) to PNB,
        Regex("\\bbank\\s+of\\s+baroda\\b|\\bbob\\b", I) to BOB,
        Regex("\\bcanara\\b", I) to CANARA,
        Regex("\\bunion\\s+bank\\b", I) to UNION,
        Regex("\\brbl\\b", I) to RBL,
        Regex("\\bau\\s+(?:small\\s+finance\\s+)?bank\\b", I) to AU,
        Regex("\\bbank\\s+of\\s+india\\b", I) to BOI,
        Regex("\\bindian\\s+bank\\b", I) to INDIAN,
        Regex("\\bidbi\\b", I) to IDBI,
        Regex("saraswat\\s+(?:co-?op(?:erative)?\\s+)?bank", I) to SARASWAT,
        Regex("\\bdbs\\s+bank\\b|\\bdbs\\s+(?:a/c|account)", I) to DBS,
        Regex("\\bamex\\b|american\\s+express", I) to AMEX,
        Regex("\\bonecard\\b", I) to ONECARD,
        Regex("\\bpluxee\\b|\\bsodexo\\b", I) to PLUXEE,
        Regex("\\bzeta\\b", I) to ZETA,
        Regex("paytm\\s+(?:wallet|balance)", I) to PAYTMW,
        Regex("amazon\\s+pay\\s+(?:balance|wallet)|\\bapay\\s+balance", I) to AMAZONPAY,
        Regex("\\brwallet\\b|irctc\\s*e-?wallet", I) to IRCTCW,
        Regex("phonepe\\s+wallet", I) to PHONEPE,
        Regex("mobikwik", I) to MOBIKWIK,
        Regex("freecharge\\s+(?:wallet|balance)", I) to FREECHARGE,
        Regex("ola\\s+money", I) to OLAMONEY,
        Regex("swiggy\\s+money", I) to SWIGGYMONEY,
        Regex("payzapp", I) to PAYZAPP,
        Regex("jio\\s*money", I) to JIOMONEY,
        Regex("airtel\\s+money", I) to AIRTELMONEY,
    )

    /** Words that mean a wallet SMS is about the wallet itself (not a UPI payment from a bank account). */
    private val walletWords = Regex("wallet|\\bbalance\\b|money\\s+added|added\\s+(?:to|in)|top[\\s-]?up|loaded|\\bload\\b|pay\\s+balance|postpaid", I)
    private val bankAccountRef = Regex("(?:a/c|acct|account|bank)\\s*(?:no\\.?)?\\s*[x*#.\\s]*\\d{3,6}", I)

    /**
     * Shopping, food and travel brands. Their SMS (order placed, delivered, ride receipt) duplicate the bank's own
     * debit SMS, so they never create accounts or transactions.
     */
    private val merchantHeaders = listOf(
        "SWIGGY", "SWIGY", "ZOMATO", "ZOMATU", "BLINKT", "BLINKIT", "BLNKIT", "ZEPTO", "ZEPTON", "BBASKT", "BIGBSK", "BBDAIL", "INSTMT",
        "FLPKRT", "FLIPKT", "FKRT", "MYNTRA", "AJIO", "MEESHO", "NYKAA", "TATACQ", "CROMA", "RELDIG", "JIOMRT", "DMART", "AMZNIN", "AMAZON",
        "UBER", "OLACAB", "OLA", "RAPIDO", "IRCTC", "MMTRIP", "GOIBIB", "CLRTRP", "IXIGO", "BMSHOW", "BKMYSH", "PVRCIN", "INOXMV",
        "DOMINO", "MCDNLD", "KFCIND", "EATSUR", "URBNCO", "URBANC", "LENSKT", "FIRSTC", "DECATH", "IKEA", "PEPFRY", "PHARMY", "NETMED", "TATA1MG",
        "APOLLO", "CULTFT", "DUNZO", "BLUSMT", "REDBUS", "ABHIBS", "SPICEJ", "INDIGO", "AIRIND", "VISTAR", "AKASA",
        // Payment gateways, telcos, tax portal and shopping wallets: receipts that repeat a bank/card SMS.
        "EASEBZ", "RZRPAY", "RAZORP", "PAYUIN", "PAYUBZ", "CASHFR", "CCAVEN", "BILDSK", "JUSPAY", "PINELB", "VICARE", "VIINFO", "ITDCPC", "ITDEFL",
        "TPFIBR", "TATAPL", "TALUXE", "TATACL", "CLIQ",
    )

    /** "VM-HDFCBK-S" → "HDFCBK". Returns uppercase alphanumeric core. */
    fun headerCore(sender: String): String {
        val parts = sender.uppercase().split('-', '_', ' ').filter { it.isNotBlank() }
        val core = parts.filter { it.length >= 4 }.maxByOrNull { it.length } ?: parts.lastOrNull() ?: sender
        return core.filter { it.isLetterOrDigit() }
    }

    fun isMerchantSender(sender: String): Boolean {
        val core = headerCore(sender)
        if (byHeader.any { core.contains(it.first) && it.second.defaultType != W }) return false
        return merchantHeaders.any { core.contains(it) }
    }

    fun resolve(sender: String, body: String): Institution? {
        val core = headerCore(sender)
        val fromHeader = byHeader.firstOrNull { core.contains(it.first) }?.second
        val fromBody = byBody.firstOrNull { it.first.containsMatchIn(body) }?.second
        if (fromHeader != null && fromHeader.defaultType == W) {
            // Wallet apps also send UPI receipts ("Paid ₹200 from HDFC a/c XX12") and shopping updates.
            if (fromBody != null && fromBody.defaultType != W && bankAccountRef.containsMatchIn(body)) return fromBody
            if (body.isEmpty() || walletWords.containsMatchIn(body)) return fromHeader
            return fromBody
        }
        if (fromHeader != null) return fromHeader
        // Outside India: banks and mobile-money services by their own sender ID, then by name in the message.
        GlobalBanks.bySender(sender)?.let { return it }
        if (merchantHeaders.any { core.contains(it) }) return fromBody?.takeIf { bankAccountRef.containsMatchIn(body) || it.defaultType == W }
        return fromBody ?: if (body.isNotEmpty()) GlobalBanks.byBody(body) else null
    }

    /** Wallet named in a bank/card SMS as the destination of a top-up ("Add money to Paytm wallet"). */
    fun walletIn(text: String): Institution? = listOf(
        Regex("paytm", I) to PAYTMW, Regex("amazon\\s*pay", I) to AMAZONPAY, Regex("phonepe", I) to PHONEPE,
        Regex("mobikwik", I) to MOBIKWIK, Regex("freecharge", I) to FREECHARGE, Regex("ola\\s*money", I) to OLAMONEY,
        Regex("payzapp", I) to PAYZAPP, Regex("jio\\s*money", I) to JIOMONEY, Regex("airtel\\s*money", I) to AIRTELMONEY,
        Regex("swiggy\\s*money", I) to SWIGGYMONEY,
    ).firstOrNull { it.first.containsMatchIn(text) }?.second

    /**
     * Personal senders are plain phone numbers. Transactional/service senders use DLT headers
     * like "AX-HDFCBK" or short alphanumeric codes.
     */
    fun isPersonalSender(sender: String): Boolean {
        val s = sender.replace(" ", "").replace("-", "")
        return Regex("^\\+?\\d{10,13}$").matches(s)
    }
}
