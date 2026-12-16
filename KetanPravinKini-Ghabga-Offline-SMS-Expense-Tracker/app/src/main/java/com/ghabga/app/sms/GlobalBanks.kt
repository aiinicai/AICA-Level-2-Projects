package com.ghabga.app.sms

import com.ghabga.app.model.AccountType

/**
 * Banks, card issuers and mobile-money wallets outside India: UAE & Gulf, Southeast Asia, UK & Europe, USA & Canada,
 * and Africa. Matched by SMS sender ID (exact or prefix of the alphanumeric sender) or by the name in the message.
 * Colours only drive the generic brand badge — no logos are bundled.
 */
object GlobalBanks {
    private val B = AccountType.BANK
    private val CC = AccountType.CREDIT_CARD
    private val W = AccountType.WALLET
    private val I = RegexOption.IGNORE_CASE

    class Entry(val inst: Institution, val country: String, val senders: List<String>, val body: Regex)

    private fun e(name: String, short: String, color: Long, country: String, senders: List<String>, body: String, type: AccountType = B, on: Long = 0xFFFFFFFF) =
        Entry(Institution(name, type, short, color, on), country, senders.map { it.uppercase() }, Regex(body, I))

    val entries: List<Entry> = listOf(
        // ---- UAE & Gulf --------------------------------------------------------------------------------
        e("Emirates NBD", "ENBD", 0xFF072B61, "AE", listOf("EMIRATESNBD", "ENBD"), "\\bemirates\\s*nbd\\b|\\benbd\\b"),
        e("Abu Dhabi Commercial Bank", "ADCB", 0xFFC8102E, "AE", listOf("ADCB", "ADCBALERT"), "\\badcb\\b"),
        e("First Abu Dhabi Bank", "FAB", 0xFF1E2A78, "AE", listOf("FAB", "FABBANK", "FABALERTS"), "\\bfirst\\s+abu\\s+dhabi\\b|\\bfab\\s+(?:card|account|a/c|credit|debit)"),
        e("Mashreq", "Mashreq", 0xFFF26522, "AE", listOf("MASHREQ", "MASHREQBANK"), "\\bmashreq\\b"),
        e("Dubai Islamic Bank", "DIB", 0xFF00663D, "AE", listOf("DIB", "DIBANK"), "\\bdubai\\s+islamic\\b"),
        e("Abu Dhabi Islamic Bank", "ADIB", 0xFF00539B, "AE", listOf("ADIB"), "\\badib\\b"),
        e("RAKBANK", "RAK", 0xFFE4002B, "AE", listOf("RAKBANK"), "\\brak\\s*bank\\b"),
        e("Commercial Bank of Dubai", "CBD", 0xFF003A70, "AE", listOf("CBD", "CBDBANK"), "\\bcommercial\\s+bank\\s+of\\s+dubai\\b"),
        e("Emirates Islamic", "EI", 0xFF00704A, "AE", listOf("EMIRATESIB", "EIBANK"), "\\bemirates\\s+islamic\\b"),
        e("Wio Bank", "Wio", 0xFF1F1F1F, "AE", listOf("WIO", "WIOBANK"), "\\bwio\\b"),
        e("Liv", "Liv", 0xFF6C2DC7, "AE", listOf("LIV"), "\\bliv\\.?\\s+(?:card|account)"),
        e("Al Rajhi Bank", "Al Rajhi", 0xFF003D7C, "SA", listOf("ALRAJHIBANK", "ALRAJHI"), "\\bal\\s*rajhi\\b|مصرف\\s*الراجحي|الراجحي"),
        e("Saudi National Bank", "SNB", 0xFF00804A, "SA", listOf("SNB", "SNBALAHLI", "ALAHLI"), "\\bsnb\\b|\\bal\\s*ahli\\b|البنك\\s+الأهلي"),
        e("Riyad Bank", "Riyad", 0xFF005BAA, "SA", listOf("RIYADBANK"), "\\briyad\\s+bank\\b|بنك\\s+الرياض"),
        e("SAB", "SAB", 0xFFDB0011, "SA", listOf("SAB", "SABB"), "\\bsabb?\\b\\s+(?:card|account|bank)"),
        e("Alinma Bank", "Alinma", 0xFF7A4E2D, "SA", listOf("ALINMA", "ALINMABANK"), "\\balinma\\b|مصرف\\s+الإنماء"),
        e("STC Bank", "stc", 0xFF4F008C, "SA", listOf("STCPAY", "STCBANK"), "\\bstc\\s*(?:pay|bank)\\b", W),
        e("Qatar National Bank", "QNB", 0xFF5E2750, "QA", listOf("QNB"), "\\bqnb\\b"),
        e("Commercial Bank of Qatar", "CBQ", 0xFFD7182A, "QA", listOf("CBQ"), "\\bcbq\\b"),
        e("Doha Bank", "Doha", 0xFF003B71, "QA", listOf("DOHABANK"), "\\bdoha\\s+bank\\b"),
        e("National Bank of Kuwait", "NBK", 0xFF002D72, "KW", listOf("NBK"), "\\bnbk\\b"),
        e("Kuwait Finance House", "KFH", 0xFF006A4E, "KW", listOf("KFH"), "\\bkfh\\b|kuwait\\s+finance\\s+house"),
        e("Bank Muscat", "Muscat", 0xFF00467F, "OM", listOf("BANKMUSCAT"), "\\bbank\\s*muscat\\b"),
        e("National Bank of Bahrain", "NBB", 0xFFE21E26, "BH", listOf("NBB"), "\\bnbb\\b"),
        e("Bank of Bahrain and Kuwait", "BBK", 0xFF0055A5, "BH", listOf("BBK"), "\\bbbk\\b"),

        // ---- Southeast Asia ------------------------------------------------------------------------------
        Entry(Institutions.DBS, "SG", listOf("DBS", "DBSBANK", "DBSSG"), Regex("\\bdbs\\b", I)),
        e("POSB", "POSB", 0xFF003478, "SG", listOf("POSB"), "\\bposb\\b"),
        e("OCBC", "OCBC", 0xFFE31B23, "SG", listOf("OCBC"), "\\bocbc\\b"),
        e("UOB", "UOB", 0xFF005EB8, "SG", listOf("UOB"), "\\buob\\b"),
        e("Maybank", "Maybank", 0xFFFFC72C, "MY", listOf("MAYBANK", "MAYBANK2U"), "\\bmaybank\\b|\\bm2u\\b", on = 0xFF1A1A1A),
        e("CIMB", "CIMB", 0xFF7A0019, "MY", listOf("CIMB", "CIMBBANK"), "\\bcimb\\b"),
        e("Public Bank", "PBB", 0xFFD71920, "MY", listOf("PUBLICBANK", "PBEBANK"), "\\bpublic\\s+bank\\b"),
        e("RHB", "RHB", 0xFF0067B1, "MY", listOf("RHB"), "\\brhb\\b"),
        e("Hong Leong Bank", "HLB", 0xFF00205B, "MY", listOf("HLB", "HONGLEONG"), "\\bhong\\s+leong\\b"),
        e("Touch 'n Go eWallet", "TNG", 0xFF005ABB, "MY", listOf("TNGDIGITAL", "TNGEWALLET"), "touch\\s*'?n\\s*go", W),
        e("BCA", "BCA", 0xFF0060AF, "ID", listOf("BCA", "KLIKBCA"), "\\bbca\\b"),
        e("Bank Mandiri", "Mandiri", 0xFF003D79, "ID", listOf("MANDIRI", "BANKMANDIRI"), "\\bmandiri\\b", on = 0xFFFFB700),
        e("BRI", "BRI", 0xFF00529C, "ID", listOf("BRI", "BANKBRI"), "\\bbank\\s+bri\\b"),
        e("BNI", "BNI", 0xFFF15A23, "ID", listOf("BNI", "BNI46"), "\\bbni\\b"),
        e("GoPay", "GoPay", 0xFF00AED6, "ID", listOf("GOPAY"), "\\bgopay\\b", W),
        e("OVO", "OVO", 0xFF4C3494, "ID", listOf("OVO"), "\\bovo\\b", W),
        e("DANA", "DANA", 0xFF118EEA, "ID", listOf("DANA"), "\\bdana\\b\\s+(?:balance|saldo|wallet)", W),
        e("BDO", "BDO", 0xFF0033A0, "PH", listOf("BDO"), "\\bbdo\\b"),
        e("BPI", "BPI", 0xFFB11116, "PH", listOf("BPI"), "\\bbpi\\b"),
        e("Metrobank", "Metro", 0xFF0047BB, "PH", listOf("METROBANK"), "\\bmetrobank\\b"),
        e("GCash", "GCash", 0xFF007DFE, "PH", listOf("GCASH"), "\\bgcash\\b", W),
        e("Maya", "Maya", 0xFF00B464, "PH", listOf("MAYA", "PAYMAYA"), "\\b(?:pay)?maya\\b", W),
        e("GrabPay", "Grab", 0xFF00B14F, "SEA", listOf("GRAB", "GRABPAY"), "\\bgrabpay\\b", W),
        e("Bangkok Bank", "BBL", 0xFF1E4598, "TH", listOf("BANGKOKBANK", "BBL"), "\\bbangkok\\s+bank\\b"),
        e("Kasikornbank", "KBank", 0xFF00A950, "TH", listOf("KBANK", "KASIKORN"), "\\bk\\s*bank\\b|kasikorn"),
        e("SCB", "SCB", 0xFF4E2E7F, "TH", listOf("SCB", "SCBEASY"), "\\bscb\\b"),
        e("Vietcombank", "VCB", 0xFF006B3F, "VN", listOf("VIETCOMBANK", "VCB"), "\\bvietcombank\\b|\\bvcb\\b"),
        e("Techcombank", "TCB", 0xFFED1C24, "VN", listOf("TECHCOMBANK"), "\\btechcombank\\b"),
        e("MoMo", "MoMo", 0xFFA50064, "VN", listOf("MOMO"), "\\bmomo\\s+(?:wallet|vi)", W),

        // ---- UK & Europe -----------------------------------------------------------------------------------
        e("Barclays", "Barclays", 0xFF00AEEF, "GB", listOf("BARCLAYS", "BARCLAYCARD"), "\\bbarclay(?:s|card)\\b"),
        e("Lloyds Bank", "Lloyds", 0xFF006A4D, "GB", listOf("LLOYDS", "LLOYDSBANK"), "\\blloyds\\b"),
        e("NatWest", "NatWest", 0xFF42145F, "GB", listOf("NATWEST"), "\\bnatwest\\b"),
        e("Santander", "Santander", 0xFFEC0000, "EU", listOf("SANTANDER"), "\\bsantander\\b"),
        e("Halifax", "Halifax", 0xFF005EB8, "GB", listOf("HALIFAX"), "\\bhalifax\\b"),
        e("Nationwide", "Nationwide", 0xFF1F2C5C, "GB", listOf("NATIONWIDE"), "\\bnationwide\\b"),
        e("Monzo", "Monzo", 0xFFFF4F40, "GB", listOf("MONZO"), "\\bmonzo\\b"),
        e("Starling Bank", "Starling", 0xFF6935D3, "GB", listOf("STARLING"), "\\bstarling\\b"),
        e("Revolut", "Revolut", 0xFF191C1F, "EU", listOf("REVOLUT"), "\\brevolut\\b"),
        e("Wise", "Wise", 0xFF9FE870, "EU", listOf("WISE"), "\\bwise\\s+(?:card|account|balance)", on = 0xFF163300),
        e("N26", "N26", 0xFF36A18B, "EU", listOf("N26"), "\\bn26\\b"),
        e("ING", "ING", 0xFFFF6200, "EU", listOf("ING", "INGBANK"), "\\bing\\s+(?:bank|card|account|karte|konto)"),
        e("BNP Paribas", "BNP", 0xFF00915A, "FR", listOf("BNPPARIBAS", "BNP"), "\\bbnp\\b"),
        e("Société Générale", "SG", 0xFFE60028, "FR", listOf("SOCGEN", "SG"), "soci[ée]t[ée]\\s+g[ée]n[ée]rale"),
        e("Crédit Agricole", "CA", 0xFF00785A, "FR", listOf("CREDITAGRICOLE", "CA"), "cr[ée]dit\\s+agricole"),
        e("Deutsche Bank", "DB", 0xFF0018A8, "DE", listOf("DEUTSCHEBANK"), "\\bdeutsche\\s+bank\\b"),
        e("Commerzbank", "CoBa", 0xFFFFCC00, "DE", listOf("COMMERZBANK"), "\\bcommerzbank\\b", on = 0xFF1A1A1A),
        e("Sparkasse", "Sparkasse", 0xFFFF0000, "DE", listOf("SPARKASSE"), "\\bsparkasse\\b"),
        e("BBVA", "BBVA", 0xFF004481, "ES", listOf("BBVA"), "\\bbbva\\b"),
        e("CaixaBank", "Caixa", 0xFF007EAE, "ES", listOf("CAIXABANK", "LACAIXA"), "\\bcaixa\\s*bank\\b"),
        e("Intesa Sanpaolo", "Intesa", 0xFF00824A, "IT", listOf("INTESA"), "\\bintesa\\b"),
        e("UniCredit", "UniCredit", 0xFFE2001A, "IT", listOf("UNICREDIT"), "\\bunicredit\\b"),
        e("ABN AMRO", "ABN", 0xFF00857A, "NL", listOf("ABNAMRO"), "\\babn\\s*amro\\b"),
        e("Rabobank", "Rabo", 0xFF000099, "NL", listOf("RABOBANK"), "\\brabobank\\b"),
        e("Millennium bcp", "BCP", 0xFFD1005D, "PT", listOf("MILLENNIUM"), "\\bmillennium\\b"),
        e("PayPal", "PayPal", 0xFF003087, "INTL", listOf("PAYPAL"), "\\bpaypal\\b", W),

        // ---- Latin America (Spanish & Portuguese) ------------------------------------------------------------
        e("Nubank", "Nu", 0xFF820AD1, "BR", listOf("NUBANK", "NU"), "\\bnubank\\b|\\bnu\\s+(?:pagamentos|conta)"),
        e("Itaú", "Itaú", 0xFFEC7000, "BR", listOf("ITAU"), "\\bita[úu]\\b", on = 0xFF003399),
        e("Bradesco", "Bradesco", 0xFFCC092F, "BR", listOf("BRADESCO"), "\\bbradesco\\b"),
        e("Banco do Brasil", "BB", 0xFFFCFC30, "BR", listOf("BANCODOBRASIL", "BB"), "\\bbanco\\s+do\\s+brasil\\b", on = 0xFF003DA5),
        e("Banco Inter", "Inter", 0xFFFF7A00, "BR", listOf("BANCOINTER", "INTER"), "\\bbanco\\s+inter\\b"),
        e("Mercado Pago", "MP", 0xFF00B1EA, "LATAM", listOf("MERCADOPAGO"), "\\bmercado\\s*pago\\b", W),
        e("Banorte", "Banorte", 0xFFEB0029, "MX", listOf("BANORTE"), "\\bbanorte\\b"),
        e("Citibanamex", "Banamex", 0xFF00539B, "MX", listOf("BANAMEX", "CITIBANAMEX"), "\\b(?:citi)?banamex\\b"),
        e("Bancolombia", "Bancol", 0xFFFDDA24, "CO", listOf("BANCOLOMBIA"), "\\bbancolombia\\b", on = 0xFF1A1A1A),
        e("Banco de Chile", "BChile", 0xFF002464, "CL", listOf("BANCOCHILE"), "\\bbanco\\s+de\\s+chile\\b"),

        // ---- USA & Canada ----------------------------------------------------------------------------------
        e("Chase", "Chase", 0xFF117ACA, "US", listOf("CHASE", "24273"), "\\bchase\\b"),
        e("Bank of America", "BofA", 0xFFE31837, "US", listOf("BANKOFAMERICA", "BOFA", "73981"), "\\bbank\\s+of\\s+america\\b|\\bbofa\\b"),
        e("Wells Fargo", "Wells", 0xFFD71E28, "US", listOf("WELLSFARGO", "93557"), "\\bwells\\s+fargo\\b", on = 0xFFFFCD41),
        e("Capital One", "Cap One", 0xFF004977, "US", listOf("CAPITALONE", "227898"), "\\bcapital\\s+one\\b"),
        e("Discover", "Discover", 0xFFFF6000, "US", listOf("DISCOVER"), "\\bdiscover\\s+(?:card|account)", CC),
        e("U.S. Bank", "US Bank", 0xFF0C2074, "US", listOf("USBANK"), "\\bu\\.?s\\.?\\s+bank\\b"),
        e("PNC Bank", "PNC", 0xFFEF7622, "US", listOf("PNC"), "\\bpnc\\b"),
        e("TD Bank", "TD", 0xFF34A853, "CA", listOf("TDBANK", "TD"), "\\btd\\s+(?:bank|canada|card|account)"),
        e("RBC Royal Bank", "RBC", 0xFF005DAA, "CA", listOf("RBC"), "\\brbc\\b"),
        e("Scotiabank", "Scotia", 0xFFEC111A, "CA", listOf("SCOTIABANK"), "\\bscotia\\s*bank\\b"),
        e("BMO", "BMO", 0xFF0079C1, "CA", listOf("BMO"), "\\bbmo\\b"),
        e("CIBC", "CIBC", 0xFFC41F3E, "CA", listOf("CIBC"), "\\bcibc\\b"),
        e("Venmo", "Venmo", 0xFF3D95CE, "US", listOf("VENMO"), "\\bvenmo\\b", W),
        e("Cash App", "Cash App", 0xFF00D632, "US", listOf("CASHAPP"), "\\bcash\\s*app\\b", W),
        e("Chime", "Chime", 0xFF1EC677, "US", listOf("CHIME"), "\\bchime\\b"),

        // ---- Africa ----------------------------------------------------------------------------------------
        e("M-PESA", "M-PESA", 0xFF4CAF50, "KE", listOf("MPESA", "SAFARICOM"), "\\bm-?pesa\\b", W),
        e("Airtel Money (Africa)", "Airtel", 0xFFE40000, "AF", listOf("AIRTELMONEY"), "\\bairtel\\s+money\\b", W),
        e("MTN MoMo", "MoMo", 0xFFFFCC00, "AF", listOf("MTNMOMO", "MOBILEMONEY", "MTN"), "\\bmtn\\s+(?:mobile\\s+money|momo)\\b|\\bmomo\\s+(?:balance|account|wallet)\\b", W, on = 0xFF1A1A1A),
        e("Equity Bank", "Equity", 0xFFA32A29, "KE", listOf("EQUITYBANK", "EQUITY"), "\\bequity\\s+bank\\b"),
        e("KCB Bank", "KCB", 0xFF00853F, "KE", listOf("KCB"), "\\bkcb\\b"),
        e("Co-operative Bank", "Co-op", 0xFF00A651, "KE", listOf("COOPBANK"), "\\bco-?op(?:erative)?\\s+bank\\b"),
        e("Absa", "Absa", 0xFFDC0032, "AF", listOf("ABSA"), "\\babsa\\b"),
        e("Standard Bank", "Standard", 0xFF0033A1, "AF", listOf("STANDARDBANK", "STANBIC"), "\\bstandard\\s+bank\\b|\\bstanbic\\b"),
        e("FNB", "FNB", 0xFF009FAA, "ZA", listOf("FNB"), "\\bfnb\\b"),
        e("Nedbank", "Nedbank", 0xFF006341, "ZA", listOf("NEDBANK"), "\\bnedbank\\b"),
        e("Capitec", "Capitec", 0xFF00467F, "ZA", listOf("CAPITEC"), "\\bcapitec\\b"),
        e("GTBank", "GTCO", 0xFFDD4F05, "NG", listOf("GTBANK", "GTCO"), "\\bgt\\s*bank\\b|\\bgtco\\b"),
        e("Access Bank", "Access", 0xFFF47920, "NG", listOf("ACCESSBANK", "ACCESS"), "\\baccess\\s+bank\\b"),
        e("Zenith Bank", "Zenith", 0xFFE30613, "NG", listOf("ZENITHBANK", "ZENITH"), "\\bzenith\\b"),
        e("First Bank of Nigeria", "FirstBank", 0xFF003B65, "NG", listOf("FIRSTBANK"), "\\bfirst\\s*bank\\b"),
        e("UBA", "UBA", 0xFFD71920, "NG", listOf("UBA"), "\\buba\\b"),
        e("Ecobank", "Ecobank", 0xFF005A8B, "AF", listOf("ECOBANK"), "\\becobank\\b"),
        e("OPay", "OPay", 0xFF1DCF9F, "NG", listOf("OPAY"), "\\bopay\\b", W),
        e("Moniepoint", "Monie", 0xFF0357EE, "NG", listOf("MONIEPOINT"), "\\bmoniepoint\\b"),
        e("Orange Money", "Orange", 0xFFFF7900, "AF", listOf("ORANGEMONEY", "ORANGE"), "\\borange\\s+money\\b", W),
        e("Wave", "Wave", 0xFF1DC4FF, "AF", listOf("WAVE"), "\\bwave\\s+(?:mobile|money|balance|solde)", W),
    )

    val institutions: List<Institution> = entries.map { it.inst }

    private fun senderKey(sender: String) = sender.uppercase().filter { it.isLetterOrDigit() }

    /**
     * Exact sender match, or a sender that starts with a long known ID ("ADCBALERT"). Prefix matching uses the header core
     * (Indian DLT prefixes like "AD-" removed) so "AD-CBSSBI" can never look like "ADCB".
     */
    fun bySender(sender: String): Institution? {
        val k = senderKey(sender)
        val core = Institutions.headerCore(sender)
        if (k.isEmpty()) return null
        return entries.firstOrNull { en -> en.senders.any { k == it || core == it } }?.inst
            ?: entries.firstOrNull { en -> en.senders.any { it.length >= 6 && core.startsWith(it) } }?.inst
    }

    fun byBody(body: String): Institution? = entries.firstOrNull { it.body.containsMatchIn(body) }?.inst
}
