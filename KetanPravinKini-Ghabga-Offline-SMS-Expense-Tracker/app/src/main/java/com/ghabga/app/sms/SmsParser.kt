package com.ghabga.app.sms

import com.ghabga.app.model.AccountType
import com.ghabga.app.model.BillType
import com.ghabga.app.model.Channel
import com.ghabga.app.model.Direction
import com.ghabga.app.model.EventType
import com.ghabga.app.model.Money
import com.ghabga.app.model.TxnKind
import java.time.Instant
import java.time.LocalDate
import java.time.ZoneId

/** Result of parsing one SMS. Everything here is computed on-device. */
sealed interface SmsResult {
    data class Txn(
        val amountPaise: Long,
        val direction: Direction,
        val kind: TxnKind,
        val channel: Channel,
        val merchant: String?,
        val institution: String,
        val accountType: AccountType,
        val last4: String?,
        val balancePaise: Long?,
        val availableLimitPaise: Long?,
        val reference: String?,
        val categoryKey: String,
        /** ISO code when the spend was in another currency or abroad ("INTL" if only flagged as international). */
        val foreignCurrency: String? = null,
        val foreignAmount: Long? = null,
        /** Bank/card → wallet top-up: the wallet that received the money. */
        val walletTarget: String? = null,
        val network: String? = null,
    ) : SmsResult

    data class Bill(
        val type: BillType,
        val provider: String,
        val amountPaise: Long?,
        val minDuePaise: Long?,
        val dueDate: LocalDate?,
        val last4: String?,
    ) : SmsResult

    data class BillPaid(val type: BillType, val provider: String, val amountPaise: Long?) : SmsResult

    data class Event(
        val type: EventType,
        val title: String,
        val subtitle: String?,
        val reference: String?,
        val date: LocalDate?,
        val time: java.time.LocalTime?,
    ) : SmsResult

    /** A bank's service message about an account (dormant, re-KYC, minimum balance, general notice) — no money moved. */
    data class Notice(val kind: String, val institution: String, val last4: String?) : SmsResult

    data class Ignored(val reason: Reason) : SmsResult

    enum class Reason { PERSONAL, OTP, PROMOTIONAL, NOT_FINANCIAL, NO_AMOUNT, MERCHANT_NOTICE }
}

object SmsParser {

    private val I = RegexOption.IGNORE_CASE

    // ---------- shared fragments ----------
    /** A figure in any convention (1,23,456.78 · 1.234,56 · 1'234.50); read by [Currencies.parseNumber]. */
    private const val AMT = "([0-9](?:[0-9.,']*[0-9])?)"
    /** Home currency (the user's region setting). Amounts in other currencies are converted to it. */
    private val base: String get() = Money.region.code
    /** Optional currency marker before a figure: Rs. / INR / ₹ / AED / S$ / RM / Ksh / € / ر.س … */
    private const val CUR = "(?:[^0-9\\s]{1,4}\\.?\\s?)?"
    private val balanceRx = Regex(
        "(?:avl\\.?\\s*bal(?:ance)?|avbl\\.?\\s*bal|available\\s+bal(?:ance)?|a/c\\s+bal(?:ance)?|clear\\s+bal|net\\s+bal|\\bbal(?:ance)?|saldo|solde|kontostand|الرصيد|رصيد)\\s*(?:is|:|-|of|was|dispon[ií]vel|disponible|actual|atual)?\\s*$CUR[:.]?\\s*$AMT",
        I,
    )
    private val limitRx = Regex(
        "(?:avl\\.?\\s*(?:lmt|limit)|available\\s+(?:credit\\s+)?limit|avbl\\s+lmt|credit\\s+limit\\s+available|available\\s+credit|l[ií]mite\\s+dispon[ií]vel|cr[ée]dito\\s+dispon[ií]ble|verf[üu]gbarer\\s+rahmen|الحد\\s+المتاح)\\s*(?:is|:|-)?\\s*$CUR[:.]?\\s*$AMT",
        I,
    )

    private val otpRx = Regex(
        "\\b(otp|one[\\s-]?time\\s+pass(word|code)?|verification\\s+code|auth(entication)?\\s+code|security\\s+code|login\\s+code|cvv|c[óo]digo\\s+(?:de\\s+)?(?:verificaci[óo]n|seguran[çc]a|acceso|acesso)|code\\s+de\\s+(?:v[ée]rification|confirmation|s[ée]curit[ée])|kode\\s+(?:otp|verifikasi)|best[äa]tigungscode|\\btan\\b)\\b|رمز\\s+(?:التحقق|التفعيل)|كلمة\\s+المرور\\s+المؤقتة",
        I,
    )
    private val promoRx = Regex(
        "pre-?approved|\\boffer\\b|cashback\\s+up\\s*to|\\bwin\\b|apply\\s+now|limited\\s+period|eligible\\s+for|\\bloan\\s+of\\s+up\\s+to|click\\s+here\\s+to\\s+(get|avail|claim)|hurry|exclusive\\s+deal|\\bdiscount\\b|\\bsale\\b|upgrade\\s+now",
        I,
    )

    private val debitRx = Regex(
        "\\b(debited|debit(?:ed)?\\s+by|spent|paid|sent|withdrawn|withdrawal|purchase(?:d)?|deducted|charged|txn\\s+of|transaction\\s+of|payment\\s+of|used\\s+(?:for|at)|transferred\\s+to|dr\\b|has\\s+been\\s+debited|auto[- ]?debit(?:ed)?)",
        I,
    )
    private val creditRx = Regex(
        "\\b(credited|received|deposited|refund(?:ed)?|reversed|reversal|cashback\\s+of|added\\s+to\\s+your|cr\\b)",
        I,
    )
    /** Other languages and regions (Gulf, Latin America, Europe, Southeast Asia, Africa). Arabic has no \\b word boundaries. */
    private val debitIntlRx = Regex(
        "\\b(compra|cargo|retiro|consumo|pago\\s+(?:realizado|de)|debitad[oa]|pagamento|pix\\s+enviado|saque|transfer[êe]ncia\\s+enviada|paiement|d[ée]bit[ée]|retrait|pr[ée]l[èe]vement|achat|zahlung|abbuchung|belastung|kartenzahlung|lastschrift|abhebung|pembelian|pembayaran|debet|tarik\\s+tunai|transfer\\s+keluar|withdraw|debit\\s+alert|txn\\s*:\\s*debit|purchase\\s+at|you\\s+made\\s+an?\\s|transaction\\s+(?:was\\s+)?(?:made|approved))" +
            "|خصم|سحب|عملية\\s+شراء|شراء|مدين|تم\\s+الدفع",
        I,
    )
    private val creditIntlRx = Regex(
        "\\b(abono|dep[óo]sito|recibiste|transferencia\\s+recibida|acreditad[oa]|pix\\s+recebido|recebid[oa]|cr[ée]dit[ée]|virement\\s+re[çc]u|remboursement|gutschrift|zahlungseingang|erstattung|transfer\\s+masuk|dana\\s+masuk|diterima|you\\s+have\\s+received|credit\\s+alert|txn\\s*:\\s*credit|deposit(?:ed)?\\s+(?:of|to|into))" +
            "|إيداع|ايداع|دائن|تحويل\\s+وارد|استرداد|تم\\s+استلام",
        I,
    )
    private fun hasDebitWord(b: String) = debitRx.containsMatchIn(b) || debitIntlRx.containsMatchIn(b)
    private fun hasCreditWord(b: String) = creditRx.containsMatchIn(b) || creditIntlRx.containsMatchIn(b)

    /** "credited to VPA x@y" / "credited to beneficiary" are debits from the user's side. */
    private val creditToOtherRx = Regex("credited\\s+to\\s+(?:vpa|beneficiary|a/c\\s+of|payee|\\w+@)", I)

    private val investmentRx = Regex(
        "\\bsip\\b|mutual\\s+fund|\\bmf\\b|zerodha|groww|upstox|kuvera|\\bcoin\\b|\\bnps\\b|\\bppf\\b|fixed\\s+deposit|\\bfd\\b\\s*(?:no|a/c|booked|created)|recurring\\s+deposit|indmoney|smallcase|units\\s+allotted|iccl|clearing\\s+corp|kfin|\\bcams\\b|nsdl|cdsl|angel\\s+one|dhan\\b|paytm\\s+money|etmoney|sovereign\\s+gold|\\bsgb\\b",
        I,
    )
    private val ccPaymentRx = Regex(
        "(payment|paid|pymt).{0,80}(credit\\s*card|card\\s+(?:bill|account|a/c))|(credit\\s*card|card\\s+a/c).{0,60}(payment|pymt).{0,30}(received|credited|successful)|payment\\s+received\\s+(?:towards|for)\\s+(?:your\\s+)?(?:credit\\s+)?card",
        I,
    )
    private val selfTransferRx = Regex("self\\s+transfer|own\\s+account|to\\s+self\\b|sweep|linked\\s+fd", I)
    private val walletTopupRx = Regex("added\\s+to\\s+(?:your\\s+)?\\w*\\s*wallet|wallet\\s+top[\\s-]?up|loaded\\s+(?:to|in)\\s+(?:your\\s+)?wallet|money\\s+added", I)
    private val refundRx = Regex("refund|reversal|reversed|cashback|cash\\s+back|chargeback", I)
    /** Money that will move later ("will be auto-debited on…", "SmartPay Scheduled") — a reminder, not a transaction. */
    private val futureRx = Regex(
        "will\\s+be\\s+(?:auto[- ]?)?(?:debited|charged|deducted|presented)|will\\s+auto[- ]?debit|\\bscheduled\\s*:|is\\s+scheduled\\s+(?:for|on)|due\\s+for\\s+auto[- ]?debit",
        I,
    )
    /** Setting up, changing or cancelling an AutoPay / e-mandate / standing instruction: no money moved. */
    private val mandateSetupRx = Regex(
        "(?:e-?mandate|\\bmandate\\b|auto[\\s-]?pay|standing\\s+instruction|\\bsi\\b|recurring\\s+payment).{0,90}\\b(?:created|registered|registration|set\\s*up|setup|activated|approved|authori[sz]ed|modified|revoked|cancell?ed|paused|deactivated)\\b" +
            "|\\b(?:created|registered|set\\s*up|activated|revoked|cancell?ed)\\b.{0,40}(?:e-?mandate|\\bmandate\\b|auto[\\s-]?pay|standing\\s+instruction)",
        I,
    )
    /** RBI pre-debit notices sent a day or more before a recurring charge. */
    private val preDebitRx = Regex("pre[\\s-]?debit\\s+(?:notification|notice|intimation|alert)|upcoming\\s+(?:auto[\\s-]?)?debit|will\\s+be\\s+(?:processed|executed)|to\\s+opt[\\s-]?out", I)
    /** The message is about a recurring charge (AutoPay, e-mandate, SI, subscription) — banks often send two SMS for one such debit. */
    private val recurringRx = Regex("auto[\\s-]?pay|auto[\\s-]?debit|e-?mandate|\\bmandate\\b|standing\\s+instruction|\\bsi\\b|si[\\s-]?hub|recurring|subscription|renewal", I)
    fun isRecurring(body: String) = recurringRx.containsMatchIn(body)

    private val pastDebitRx = Regex("has\\s+been\\s+debited|\\bwas\\s+debited|\\bis\\s+debited|\\bdebited\\s+(?:from|with|by|for)|\\bspent\\b|successfully\\s+debited|\\bwithdrawn\\b", I)
    /** "… paid … from HDFC Bank Credit Card" — the card paid someone; not a payment *to* the card. */
    private val paidFromCardRx = Regex("(?:from|via|using|through)\\s+(?:your\\s+)?(?:[A-Za-z]+\\s+){0,3}credit\\s*card", I)
    private val reversedRx = Regex("(?:has\\s+been|is|was|been)\\s+(?:reversed|refunded)|\\breversal\\s+of\\b|\\brefund\\s+of\\b.{0,60}\\bcredited", I)
    /** The FASTag's own SMS (toll / parking / top-up). Bank SMS that merely mention a FASTag recharge carry an a/c or card number. */
    private val fastagRx = Regex("\\bfastag\\b", I)
    private val acctOrCardNoRx = Regex("(?:a/c|acct|account|card)\\s*(?:no\\.?)?\\s*[x*#.\\s]*\\d{3,}", I)
    /** Notices that repeat a credit the receiving bank reports itself (Income-tax refunds announced by SBI for any bank, SmartPay echoes). */
    private val echoNoticeRx = Regex(
        "\\b(?:it|income[\\s-]+tax)\\s+refund\\b.{0,60}\\b(?:ay|assessment\\s+year)\\b|for\\s+pan\\s+\\w+.{0,60}refund|smart\\s*pay\\s+customer.{0,60}successfully\\s+debited|\\bspaybbps\\b",
        I,
    )

    // ---------- account health notices ----------
    private val dormantRx = Regex(
        "\\b(?:dormant|inoperative|in-operative|unclaimed\\s+deposit)\\b|(?:account|a/c).{0,40}\\b(?:inactive|frozen|freezed)\\b|no\\s+(?:customer[\\s-]+induced\\s+)?transactions?\\s+(?:in|for)\\s+(?:the\\s+)?(?:last|past)",
        I,
    )
    private val kycRx = Regex("\\bre-?kyc\\b|\\bkyc\\b.{0,40}\\b(?:due|pending|update|updation|expir|overdue|incomplete|outdated)|update\\s+(?:your\\s+)?kyc|periodic\\s+(?:kyc\\s+)?updation", I)
    private val minBalRx = Regex("min(?:imum)?\\.?\\s+(?:avg\\.?\\s+|average\\s+|monthly\\s+)?bal(?:ance)?\\s+(?:not\\s+maintained|requirement|shortfall)|\\b(?:amb|mab|aqb)\\b.{0,30}(?:not\\s+maintained|shortfall|charges?)|non[\\s-]?maintenance", I)

    /** Bank/card side of loading a wallet. */
    private val walletLoadRx = Regex("add(?:ed)?[\\s-]+money|wallet\\s*(?:top[\\s-]?up|load|recharge)|load(?:ed)?\\s+(?:to|in|into)\\s+(?:your\\s+)?\\w*\\s*wallet|\\btop[\\s-]?up\\b.{0,20}wallet|wallet\\s+add|to\\s+(?:your\\s+)?\\w+\\s+wallet|pay\\s+balance\\s+(?:top|load|add)", I)

    // ---------- foreign spends ----------
    private val intlRx = Regex("international|outside\\s+india|foreign\\s+(?:currency|transaction)|cross[\\s-]?border|forex", I)
    private val networkRx = Regex("\\b(visa|master\\s*card|rupay|amex|american\\s+express|diners)\\b", I)

    // ---------- accounts ----------
    private val accountRx = listOf(
        Regex("(?:a/c|acct|account|ac)\\s*(?:no\\.?|number)?\\s*(?:ending(?:\\s+(?:with|in))?)?\\s*[:\\-]?\\s*[x*#.\\s]*([0-9]{3,6})\\b", I),
        Regex("card\\s*(?:no\\.?|number|ending(?:\\s+with|\\s+in)?|xx)?\\s*[:\\-]?\\s*[x*#.\\s]*([0-9]{4})\\b", I),
        Regex("[x*]{2,}\\s*([0-9]{3,6})\\b", I),
        Regex("(?:cuenta|conta|compte|konto|rekening|tarjeta|cart[ãa]o|carte|karte|kartu)\\s*(?:no\\.?|n[º°o]\\.?|nr\\.?|terminada\\s+en|final(?:\\s+de)?|se\\s+terminant\\s+par|endet\\s+auf|berakhiran)?\\s*[:\\-]?\\s*[x*#.\\s]*([0-9]{4})\\b", I),
        Regex("(?:حساب|بطاقة|البطاقة|الحساب)[^0-9]{0,15}([0-9]{3,6})"),
    )

    // ---------- merchants ----------
    private const val STOP = "(?=\\s+(?:on|dt|dated|via|using|ref|refno|txn|for|from|thru|through|at|upi|avl|avbl|bal|is|has|was|by|towards|info|-\\s)\\b|[.,;:(]|\\s*$)"
    private const val NAME = "([A-Za-z0-9&'._\\-*/ ]{2,40}?)"
    private val merchantRx = listOf(
        Regex("\\bvpa\\s+([\\w.\\-]+@[\\w]+)", I),
        Regex("\\b(?:at|@)\\s+$NAME$STOP", I),
        Regex("\\b(?:to|paid\\s+to|sent\\s+to|transferred\\s+to|trf\\s+to)\\s+(?:vpa\\s+)?$NAME$STOP", I),
        Regex("\\b(?:from|by)\\s+(?:vpa\\s+)?$NAME$STOP", I),
        Regex("\\btowards\\s+$NAME$STOP", I),
        Regex("\\binfo[:\\s-]+([A-Za-z0-9*/@._\\- ]{3,60})", I),
        // ICICI-style "... on 09-Dec-26 on AMAZON." — merchant after the date
        Regex("\\bon\\s+$NAME(?=\\s*[.,;]|\\s+(?:avl|avbl|bal|info|ref|if|not)\\b|\\s*$)", I),
    )
    private val notMerchant = Regex(
        "^(your|you|a/c|ac|acct|account|the|an\\s+a/c|int\\.?|interest|your\\s+a/c|card|xx|x+\\d*|\\d+|rs|inr|us|bank|beneficiary|self|mobile|upi|neft|imps|rtgs|net\\s*banking|atm|pos|cash|wallet|credit\\s+card|debit\\s+card)\\b",
        I,
    )
    private val refRx = Regex(
        "(?:upi\\s*ref(?:\\.|erence)?\\s*(?:no\\.?|number|id)?|ref(?:erence)?\\.?\\s*(?:no\\.?|number|id)?|txn\\s*(?:id|no\\.?)|transaction\\s+id|utr\\s*(?:no\\.?)?|rrn)\\s*[:\\-#]?\\s*([A-Za-z0-9]{6,22})",
        I,
    )

    // ---------- bills ----------
    private val ccStatementRx = Regex(
        "statement|total\\s+(?:amt|amount)?\\s*due|tot\\s+due|min(?:imum)?\\.?\\s+(?:amt|amount)?\\s*due|payment\\s+due",
        I,
    )
    private val dueAnchorRx = Regex(
        "due\\s+(?:date|on|by)|pay(?:ment)?\\s+(?:by|before)|payable\\s+(?:by|before|on)|due\\s*:|expir(?:es|y|ing)\\s+(?:on)?|valid\\s+till|last\\s+date|before",
        I,
    )
    private val totalDueRx = Regex("(?:total|tot|statement)\\.?\\s+(?:amt\\.?|amount|balance)?\\s*due\\s*(?:is|of|:|-)?\\s*$CUR[:.]?\\s*$AMT", I)
    private val minDueRx = Regex("min(?:imum)?\\.?\\s+(?:amt\\.?|amount|payment)?\\s*due\\s*(?:is|of|:|-)?\\s*$CUR[:.]?\\s*$AMT", I)

    private val billTypes: List<Triple<BillType, Regex, List<String>>> = listOf(
        Triple(BillType.ELECTRICITY, Regex("electricity|power|bescom|msedcl|mahadiscom|tata\\s+power|adani\\s+electricity|adani\\s*mumbai|torrent\\s+power|tneb|tangedco|bses|cesc|kseb|uppcl|pspcl|jvvnl|apspdcl|tsspdcl|\\bunits\\b.*consum", I),
            listOf("BESCOM", "MSEDCL", "Tata Power", "Adani Electricity", "AdaniMumbai", "Torrent Power", "TNEB", "BSES", "CESC", "KSEB", "UPPCL")),
        Triple(BillType.DTH, Regex("\\bdth\\b|tata\\s+play|tata\\s+sky|airtel\\s+digital\\s+tv|dish\\s*tv|\\bd2h\\b|sun\\s+direct|set\\s*top\\s*box", I),
            listOf("Tata Play", "Airtel Digital TV", "Dish TV", "d2h", "Sun Direct")),
        Triple(BillType.GAS, Regex("piped\\s+gas|\\bpng\\b|\\bigl\\b|indraprastha\\s+gas|\\bmgl\\b|mahanagar\\s+gas|gujarat\\s+gas|adani\\s+(?:total\\s+)?gas|gail\\s+gas|\\blpg\\b|gas\\s+bill", I),
            listOf("IGL", "Mahanagar Gas", "MGL", "Gujarat Gas", "Adani Total Gas", "GAIL Gas")),
        Triple(BillType.BROADBAND, Regex("broadband|fibernet|fiber|wi-?fi|act\\s+fibernet|jiofiber|airtel\\s+xstream|hathway|excitel|\\bftth\\b|internet\\s+bill", I),
            listOf("ACT Fibernet", "JioFiber", "Airtel Xstream", "Hathway", "Excitel")),
        Triple(BillType.MOBILE, Regex("postpaid|prepaid|recharge|mobile\\s+bill|\\bjio\\b|airtel|\\bvi\\b|vodafone|\\bbsnl\\b|data\\s+pack|validity", I),
            listOf("Jio", "Airtel", "Vi", "BSNL")),
        Triple(BillType.WATER, Regex("water\\s+(?:bill|charges|tax)|bwssb|jal\\s+board", I), listOf("BWSSB", "Jal Board")),
        Triple(BillType.INSURANCE, Regex("premium\\s+(?:due|of)|policy\\s+(?:no|number).{0,40}due|renewal\\s+premium", I), listOf("LIC", "HDFC Life", "ICICI Pru", "Star Health")),
        Triple(BillType.LOAN_EMI, Regex("\\bemi\\b.{0,40}(due|payable)|loan\\s+(?:a/c|account).{0,40}due", I), listOf("Bajaj Finserv", "Home Credit")),
    )
    private val billPaidRx = Regex("(payment|recharge|bill\\s+payment).{0,40}(received|successful|success|is\\s+done|completed)|thank\\s+you\\s+for\\s+(?:the\\s+)?payment", I)
    private val billWordRx = Regex("\\bbill\\b|\\bdue\\b|recharge|expir|renew|validity|payable", I)

    // ---------- events ----------
    private val eventTypes: List<Pair<EventType, Regex>> = listOf(
        EventType.TRAIN to Regex("irctc|\\bpnr\\b.{0,80}\\b(?:trn|train)\\b|\\btrn\\s*[:\\-]?\\s*\\d{5}|\\btrain\\s+(?:no\\.?\\s*)?\\d{5}", I),
        EventType.FLIGHT to Regex("indigo|air\\s*india|vistara|akasa|spicejet|airasia|\\bflight\\b|boarding\\s+pass|web\\s+check-?in", I),
        EventType.BUS to Regex("redbus|abhibus|bus\\s+ticket|\\bksrtc\\b|\\bmsrtc\\b|zingbus|intrcity", I),
        EventType.CAB to Regex("\\buber\\b|\\bola\\b|rapido|blusmart|namma\\s+yatri|\\bcab\\b|your\\s+ride|driver", I),
        EventType.MOVIE to Regex("bookmyshow|\\bpvr\\b|\\binox\\b|cinepolis|\\bmovie\\b|\\bscreen\\s*\\d|\\bshowtime|\\baudi\\b", I),
        EventType.HOTEL to Regex("\\bhotel\\b|\\boyo\\b|check-?in\\s+(?:on|date)|\\bstay\\b|airbnb|treebo|fabhotel", I),
        EventType.EVENT to Regex("\\bevent\\b|concert|insider|district\\s+by|\\bgig\\b|match\\s+ticket|venue", I),
    )
    private val bookingRx = Regex("booking\\s+(?:id|confirmed|is\\s+confirmed|ref)|\\bbooked\\b|\\bconfirmed\\b|\\bpnr\\b|e-?ticket|ticket(?:s)?\\s+(?:no|id|confirmed|booked)|your\\s+(?:ride|trip)|ride\\s+(?:is\\s+)?(?:confirmed|booked|scheduled)|is\\s+arriving|check-?in", I)

    // =====================================================================

    /** [hint]: the institution is already known (a banking app's own notification), so the sender ID isn't needed. */
    fun parse(sender: String, rawBody: String, receivedAt: Long = System.currentTimeMillis(), zone: ZoneId = ZoneId.systemDefault(), hint: Institution? = null): SmsResult {
        val body = Currencies.normaliseDigits(rawBody).replace(Regex("\\s+"), " ").trim()
        val today = Instant.ofEpochMilli(receivedAt).atZone(zone).toLocalDate()

        if (Institutions.isPersonalSender(sender)) return SmsResult.Ignored(SmsResult.Reason.PERSONAL)

        val hasDebit = hasDebitWord(body)
        val hasCredit = hasCreditWord(body)
        val strongVerb = hasDebit || hasCredit
        val accountRef = accountRx.any { it.containsMatchIn(body) }

        // Travel & events — checked before the OTP filter because ride confirmations carry a ride OTP.
        if (bookingRx.containsMatchIn(body) && !(accountRef && strongVerb && hasAmount(body) && (hint ?: Institutions.resolve(sender, "")) != null)) {
            parseEvent(body, today)?.let { return it }
        }

        if (otpRx.containsMatchIn(body) && !Regex("\\b(debited|credited|spent|withdrawn|deducted)\\b", I).containsMatchIn(body)) {
            return SmsResult.Ignored(SmsResult.Reason.OTP)
        }
        // Account-health notices are trusted only from a bank's own sender ID: "update your KYC" from anyone else is a classic scam.
        val bankFromHeader = (hint ?: Institutions.resolve(sender, ""))?.takeIf { it.defaultType == AccountType.BANK || it.defaultType == AccountType.CREDIT_CARD }
        if (bankFromHeader != null && !(strongVerb && hasAmount(body))) {
            val kind = when {
                dormantRx.containsMatchIn(body) -> "DORMANT"
                kycRx.containsMatchIn(body) -> "KYC"
                minBalRx.containsMatchIn(body) -> "MIN_BALANCE"
                else -> null
            }
            if (kind != null) return SmsResult.Notice(kind, bankFromHeader.name, findLast4(body))
        }

        if (promoRx.containsMatchIn(body) && !(accountRef && strongVerb)) {
            return SmsResult.Ignored(SmsResult.Reason.PROMOTIONAL)
        }

        if (echoNoticeRx.containsMatchIn(body)) return SmsResult.Ignored(SmsResult.Reason.MERCHANT_NOTICE)

        // AutoPay / mandate set-up and pre-debit notices: nothing has been charged yet.
        if (mandateSetupRx.containsMatchIn(body) && !pastDebitRx.containsMatchIn(body)) return SmsResult.Ignored(SmsResult.Reason.NOT_FINANCIAL)

        // Upcoming auto-debits are reminders: card dues and known billers become bills, the rest is ignored.
        if ((futureRx.containsMatchIn(body) || preDebitRx.containsMatchIn(body)) && !pastDebitRx.containsMatchIn(body)) {
            val inst = (hint ?: Institutions.resolve(sender, body))
            val due = SmsDates.find(body, today)
            val amt = firstAmount(body)
            if (Regex("o/s\\s+dues|outstanding|(?:card|cc)\\s+(?:bill|dues)|dues\\s+on\\s+(?:your\\s+)?\\w*\\s*card|total\\s+(?:amt|amount)\\s+due", I).containsMatchIn(body)) {
                return SmsResult.Bill(BillType.CREDIT_CARD, inst?.name ?: Institutions.headerCore(sender), amt, null, due, findCardLast4(body) ?: findLast4(body))
            }
            billTypes.firstOrNull { it.second.containsMatchIn(body) }?.let { bt ->
                val provider = bt.third.firstOrNull { body.contains(it, ignoreCase = true) } ?: bt.first.en
                return SmsResult.Bill(bt.first, provider, amt, null, due, null)
            }
            return SmsResult.Ignored(SmsResult.Reason.NOT_FINANCIAL)
        }

        // Credit card statement
        if (ccStatementRx.containsMatchIn(body) && Regex("card", I).containsMatchIn(body) && !Regex("\\b(spent|debited|received\\s+towards|payment\\s+received)\\b", I).containsMatchIn(body)) {
            val inst = (hint ?: Institutions.resolve(sender, body))
            val total = homeFigure(totalDueRx.find(body)) ?: firstAmount(body)
            val min = homeFigure(minDueRx.find(body))
            val due = SmsDates.findAfter(body, dueAnchorRx, today) ?: SmsDates.find(body, today)
            return SmsResult.Bill(BillType.CREDIT_CARD, inst?.name ?: Institutions.headerCore(sender), total, min, due, findLast4(body))
        }

        // Utility bills (due / paid)
        val billType = billTypes.firstOrNull { it.second.containsMatchIn(body) }
        if (billType != null && billWordRx.containsMatchIn(body)) {
            val provider = billType.third.firstOrNull { body.contains(it, ignoreCase = true) } ?: billType.first.en
            val isBankAlert = accountRef && hasDebit && (hint ?: Institutions.resolve(sender, "")) != null
            if (!isBankAlert) {
                if (billPaidRx.containsMatchIn(body)) return SmsResult.BillPaid(billType.first, provider, firstAmount(body))
                if (Regex("due|expir|payable|validity|pay\\s+(?:by|before)|generated|last\\s+date", I).containsMatchIn(body)) {
                    val due = SmsDates.findAfter(body, dueAnchorRx, today) ?: SmsDates.find(body, today)
                    return SmsResult.Bill(billType.first, provider, firstAmount(body), null, due, null)
                }
            }
        }

        // Transactions: a figure in the home currency wins; otherwise a foreign figure converted at the approximate rate.
        val moneyFigures = amounts(body)
        val inr = moneyFigures.firstOrNull { it.code == base && it.minor > 0 }?.minor
        val fx = moneyFigures.firstOrNull { it.code != base && it.minor > 0 }?.let { it.code to it.minor }
        // A bank's own non-money message about one of the user's accounts: evidence the account exists (used for inactivity).
        val serviceNotice = if (bankFromHeader != null && accountRef) SmsResult.Notice("SERVICE", bankFromHeader.name, findLast4(body)) else null
        val amount = inr ?: fx?.let { (code, v) -> Currencies.convert(v, code, base) } ?: return serviceNotice ?: SmsResult.Ignored(
            if (strongVerb) SmsResult.Reason.NO_AMOUNT else SmsResult.Reason.NOT_FINANCIAL,
        )
        if (!strongVerb) return serviceNotice ?: SmsResult.Ignored(SmsResult.Reason.NOT_FINANCIAL)

        val inst = (hint ?: Institutions.resolve(sender, body))
        // Order/ride/delivery updates from shops and apps repeat what the bank already told us — never an account.
        if (inst == null && (Institutions.isMerchantSender(sender) || !accountRef)) return SmsResult.Ignored(SmsResult.Reason.MERCHANT_NOTICE)

        val direction = resolveDirection(body)
        // A FASTag is a prepaid wallet run by the issuing bank ("Kotak FASTag").
        val fastag = fastagRx.containsMatchIn(body) && !acctOrCardNoRx.containsMatchIn(body)
        val accountType = if (fastag) AccountType.WALLET else resolveAccountType(body, inst)
        val channel = resolveChannel(body, accountType)
        var merchant = findMerchant(body, direction)
        if (inst == Institutions.AMAZONPAY && merchant != null && Regex("^a\\.in$", I).matches(merchant)) merchant = "Amazon"
        var kind = if (fastag) (if (direction == Direction.CREDIT) TxnKind.TRANSFER else TxnKind.EXPENSE) else resolveKind(body, direction, accountType, channel)
        var walletTarget: String? = null
        if (accountType != AccountType.WALLET && accountType != AccountType.MEAL_CARD && direction == Direction.DEBIT &&
            (walletLoadRx.containsMatchIn(body) || (merchant != null && walletLoadRx.containsMatchIn(merchant)))
        ) {
            kind = TxnKind.TRANSFER
            walletTarget = Institutions.walletIn((merchant ?: "") + " " + body)?.name
        }
        val category = Categorizer.guess(merchant, body, kind)
        val foreign = fx?.first ?: if (intlRx.containsMatchIn(body)) "INTL" else null

        return SmsResult.Txn(
            amountPaise = amount,
            direction = direction,
            kind = kind,
            channel = channel,
            merchant = merchant,
            institution = if (fastag) fastagName(inst) else inst?.name ?: prettyHeader(sender),
            accountType = accountType,
            last4 = when {
                fastag -> null // the vehicle number is not an account number; one tag account per issuer
                accountType == AccountType.DEBIT_CARD || accountType == AccountType.CREDIT_CARD -> findCardLast4(body) ?: findLast4(body)
                else -> findLast4(body)
            },
            balancePaise = homeFigure(balanceRx.find(body)),
            availableLimitPaise = homeFigure(limitRx.find(body)),
            reference = refRx.find(body)?.groupValues?.get(1),
            categoryKey = category,
            foreignCurrency = foreign,
            foreignAmount = fx?.second,
            walletTarget = walletTarget,
            network = networkRx.find(body)?.value?.let { normaliseNetwork(it) },
        )
    }

    private fun fastagName(inst: Institution?): String {
        val s = inst?.short ?: return "FASTag"
        val base = if (s == s.lowercase()) s.replaceFirstChar { it.uppercase() } else s
        return "$base FASTag"
    }

    private fun normaliseNetwork(s: String) = when {
        s.startsWith("visa", true) -> "Visa"
        s.startsWith("master", true) -> "Mastercard"
        s.startsWith("rupay", true) -> "RuPay"
        s.startsWith("diners", true) -> "Diners"
        else -> "Amex"
    }

    fun findCardLast4(body: String): String? =
        Regex("card\\s*(?:no\\.?|number|ending(?:\\s+with|\\s+in)?)?\\s*[:\\-]?\\s*[x*#.\\s]*([0-9]{4})\\b", I).find(body)?.groupValues?.get(1)

    // ---------------------------------------------------------------------

    private val skipBefore = Regex("(bal(?:ance)?|limit|lmt|avl|avbl|available|saldo|solde|kontostand|disponible|dispon[ií]vel|رصيد|الرصيد|المتاح)\\W{0,4}$", I)

    /** Money figures that are not balance/limit figures, in order. */
    private fun amounts(body: String): List<Currencies.Found> = Currencies.findAll(body, base).filter { f ->
        val before = body.substring(maxOf(0, f.range.first - 22), f.range.first)
        !skipBefore.containsMatchIn(before.trimEnd())
    }

    private fun hasAmount(body: String) = Currencies.findAll(body, base).isNotEmpty()

    /** Any money figure in any currency (used to surface missed messages). */
    fun hasAnyAmount(body: String) = Currencies.findAll(Currencies.normaliseDigits(body), base).isNotEmpty()

    /** A balance / limit / due figure matched by [m]: kept only if it's in the home currency (or has no currency marker). */
    private fun homeFigure(m: MatchResult?): Long? {
        m ?: return null
        val text = m.value
        val number = m.groupValues[1]
        val numberAt = text.lastIndexOf(number)
        val found = Currencies.findAll(text, base).lastOrNull { it.range.last >= numberAt }
        if (found != null) return if (found.code == base) found.minor else null
        return Currencies.parseNumber(number, base)
    }

    /** First home-currency amount that is not a balance/limit figure. */
    fun firstAmount(body: String): Long? = amounts(Currencies.normaliseDigits(body)).firstOrNull { it.code == base && it.minor > 0 }?.minor

    private fun resolveDirection(body: String): Direction {
        // "Txn of INR 60 at UBER has been reversed on your card" → money back
        if (reversedRx.containsMatchIn(body)) return Direction.CREDIT
        // "Thank you for your payment of INR X for Kotak Bank Credit Card No XX1234 received from your a/c" → the card was credited
        if (Regex("(payment|amount)\\s+of.{0,120}?credit\\s*card.{0,60}?\\b(received|credited)\\b", I).containsMatchIn(body) && !paidFromCardRx.containsMatchIn(body)) return Direction.CREDIT
        // "Payment of Rs X has been received towards your card" → money coming into that account
        if (Regex("(payment|amount)\\s+of.{0,40}(has\\s+been\\s+|is\\s+|was\\s+)?(received|credited)", I).containsMatchIn(body)) return Direction.CREDIT
        if (creditToOtherRx.containsMatchIn(body) && Regex("\\bfrom\\s+(?:your\\s+)?(?:a/c|ac|account)", I).containsMatchIn(body)) return Direction.DEBIT
        val d = minOf(debitRx.find(body)?.range?.first ?: Int.MAX_VALUE, debitIntlRx.find(body)?.range?.first ?: Int.MAX_VALUE)
        val c = minOf(creditRx.find(body)?.range?.first ?: Int.MAX_VALUE, creditIntlRx.find(body)?.range?.first ?: Int.MAX_VALUE)
        return if (c < d) Direction.CREDIT else Direction.DEBIT
    }

    private fun resolveAccountType(body: String, inst: Institution?): AccountType {
        if (inst?.defaultType == AccountType.MEAL_CARD || Regex("meal\\s+card|food\\s+card|pluxee|sodexo|zeta|ticket\\s+restaurant", I).containsMatchIn(body)) return AccountType.MEAL_CARD
        if (inst?.defaultType == AccountType.WALLET) return AccountType.WALLET
        // A bank / card SMS that merely mentions a wallet (e.g. "towards Paytm Wallet top up") is still the bank or card.
        val bankish = inst != null && inst.defaultType in setOf(AccountType.BANK, AccountType.CREDIT_CARD, AccountType.DEBIT_CARD)
        if (!bankish && Regex("\\bwallet\\b", I).containsMatchIn(body)) return AccountType.WALLET
        if (Regex("credit\\s*card|\\bcc\\b", I).containsMatchIn(body)) return AccountType.CREDIT_CARD
        if (Regex("debit\\s*card|\\bdc\\s+(?:no|x|\\d{4})", I).containsMatchIn(body)) return AccountType.DEBIT_CARD
        // "Withdrawn … from HDFC Bank Card x1312 … Bal Rs…": a card that shows an account balance is a debit card.
        if (Regex("\\bcard\\b", I).containsMatchIn(body) && balanceRx.containsMatchIn(body) && !limitRx.containsMatchIn(body) && inst?.defaultType != AccountType.CREDIT_CARD) return AccountType.DEBIT_CARD
        if (limitRx.containsMatchIn(body)) return AccountType.CREDIT_CARD
        if (inst?.defaultType == AccountType.CREDIT_CARD) return AccountType.CREDIT_CARD
        if (Regex("\\bcard\\b", I).containsMatchIn(body) && !Regex("a/c|acct|account", I).containsMatchIn(body)) return AccountType.CREDIT_CARD
        return AccountType.BANK
    }

    private fun resolveChannel(body: String, type: AccountType): Channel = when {
        type == AccountType.MEAL_CARD -> Channel.MEAL_CARD
        type == AccountType.WALLET -> Channel.WALLET
        Regex("\\bupi\\b|\\bvpa\\b|@(?:ybl|okaxis|oksbi|okhdfcbank|okicici|paytm|ibl|axl|upi|apl|ptyes|ptsbi)", I).containsMatchIn(body) -> Channel.UPI
        Regex("\\batm\\b|cash\\s+withdrawal|withdrawn", I).containsMatchIn(body) -> Channel.ATM
        Regex("\\bneft\\b|\\bimps\\b|\\brtgs\\b|net\\s*banking|\\bnetbanking\\b|\\bib\\b|fund\\s+transfer", I).containsMatchIn(body) -> Channel.NETBANKING
        Regex("\\bchq\\b|cheque", I).containsMatchIn(body) -> Channel.CHEQUE
        Regex("card|\\bpos\\b", I).containsMatchIn(body) -> Channel.CARD
        else -> Channel.OTHER
    }

    private fun resolveKind(body: String, dir: Direction, type: AccountType, channel: Channel): TxnKind {
        if (investmentRx.containsMatchIn(body)) return TxnKind.INVESTMENT
        if (ccPaymentRx.containsMatchIn(body) && !(dir == Direction.DEBIT && paidFromCardRx.containsMatchIn(body))) return TxnKind.TRANSFER
        if (selfTransferRx.containsMatchIn(body)) return TxnKind.TRANSFER
        if (walletTopupRx.containsMatchIn(body)) return TxnKind.TRANSFER
        if (channel == Channel.ATM && dir == Direction.DEBIT) return TxnKind.TRANSFER
        if (dir == Direction.CREDIT) {
            if (refundRx.containsMatchIn(body)) return TxnKind.REFUND
            // A credit to a credit card that isn't a refund is a bill payment → contra
            if (type == AccountType.CREDIT_CARD) return TxnKind.TRANSFER
            return TxnKind.INCOME
        }
        return TxnKind.EXPENSE
    }

    fun findLast4(body: String): String? {
        for (rx in accountRx) {
            val m = rx.find(body) ?: continue
            return m.groupValues[1].takeLast(4)
        }
        return null
    }

    fun findMerchant(body: String, dir: Direction): String? {
        Regex("bill\\s+paid\\s*:\\s*([A-Za-z][A-Za-z0-9&' ]{1,30}?)\\s+bill\\b", I).find(body)?.let { return titleCase(it.groupValues[1].trim()) }
        for ((i, rx) in merchantRx.withIndex()) {
            // "from X" is only a counter-party for credits; "to X" only for debits.
            if (i == 2 && dir == Direction.CREDIT) continue
            if (i == 3 && dir == Direction.DEBIT) continue
            for (m in rx.findAll(body)) {
                val raw = m.groupValues[1].trim()
                val cleaned = cleanMerchant(raw, isInfo = i == 5) ?: continue
                return cleaned
            }
        }
        return null
    }

    private fun cleanMerchant(raw: String, isInfo: Boolean): String? {
        var s = raw
        if (isInfo) {
            // "UPI/P2M/123456789/ZOMATO LTD" → "ZOMATO LTD"
            s = s.split('/', '*').map { it.trim() }.lastOrNull { seg -> seg.count { it.isLetter() } >= 3 && !Regex("^(upi|p2m|p2a|imps|neft|pos|ecom)$", I).matches(seg) } ?: return null
        }
        if (s.contains('@')) {
            // VPA → readable handle. Keep phone-number VPAs as-is so they stay unique.
            val handle = s.substringBefore('@')
            s = if (handle.all { it.isDigit() }) s else handle.replace('.', ' ').replace('_', ' ').replace('-', ' ')
        }
        s = s.replace(Regex("\\s+"), " ").trim().trimEnd('.', '-', ',', '/', '*').trim()
        // "09-Dec-26 on AMAZON" → "AMAZON"
        Regex("\\s+on\\s+", RegexOption.IGNORE_CASE).findAll(s).lastOrNull()?.let { s = s.substring(it.range.last + 1).trim() }
        if (s.length < 2) return null
        if (notMerchant.containsMatchIn(s)) return null
        if (s.all { it.isDigit() || it == ' ' }) return null
        if (Regex("^[xX*]+\\d+$").matches(s)) return null
        if (SmsDates.find(s) != null || Regex("\\d{1,2}[:/\\-]\\d{1,2}").containsMatchIn(s)) return null // a date, not a name
        return titleCase(s)
    }

    private fun titleCase(s: String): String =
        if (s.any { it.isLowerCase() } && s.any { it.isUpperCase() }) s
        else if (s.length <= 4 && s.all { it.isUpperCase() || it.isDigit() }) s // MGL, BEST, KFC
        else s.lowercase().split(' ').joinToString(" ") { w -> w.replaceFirstChar { it.uppercase() } }

    private fun prettyHeader(sender: String): String = Institutions.headerCore(sender).ifBlank { "Bank" }

    // ---------------------------------------------------------------------

    private fun parseEvent(body: String, today: LocalDate): SmsResult.Event? {
        val type = eventTypes.firstOrNull { it.second.containsMatchIn(body) }?.first ?: return null
        val date = SmsDates.findAfter(body, Regex("doj|date\\s+of\\s+journey|journey\\s+date|travel\\s+date|dep(?:arture)?|check-?in|show\\s+(?:date|time)|date|on", I), today)
            ?: SmsDates.find(body, today)
        val time = SmsDates.findTime(body)
        val ref = Regex("(?:pnr|booking\\s+id|booking\\s+ref|ref(?:erence)?\\s*(?:no|id)?|ticket\\s+(?:no|id)|confirmation\\s+(?:no|code))\\s*[:.\\-#]?\\s*([A-Z0-9]{5,14})", I)
            .find(body)?.groupValues?.get(1)
        // Never keep ride OTPs.
        val safe = body.replace(Regex("(otp|pin)\\s*(?:is|:)?\\s*\\d{3,8}", I), "$1 ••••")
        val (title, subtitle) = when (type) {
            EventType.TRAIN -> {
                val trn = Regex("(?:trn|train)\\s*(?:no\\.?)?\\s*[:\\-]?\\s*(\\d{5})", I).find(safe)?.groupValues?.get(1)
                val route = Regex("\\b([A-Z]{2,5})\\s*(?:-|to|→)\\s*([A-Z]{2,5})\\b").find(safe)
                val cls = Regex("\\b(1A|2A|3A|3E|SL|CC|EC|2S|FC)\\b").find(safe)?.value
                ("Train" + (trn?.let { " $it" } ?: "")) to listOfNotNull(route?.let { "${it.groupValues[1]} → ${it.groupValues[2]}" }, cls).joinToString(" · ").ifBlank { null }
            }
            EventType.FLIGHT -> {
                val airline = listOf("IndiGo", "Air India", "Vistara", "Akasa", "SpiceJet", "AirAsia").firstOrNull { safe.contains(it, true) } ?: "Flight"
                val fno = Regex("\\b(6E|AI|UK|QP|SG|I5|IX)[\\s-]?(\\d{2,4})\\b").find(safe)?.let { "${it.groupValues[1]} ${it.groupValues[2]}" }
                val route = Regex("\\b([A-Z]{3})\\s*(?:-|to|→)\\s*([A-Z]{3})\\b").find(safe)
                (airline + (fno?.let { " $it" } ?: "")) to route?.let { "${it.groupValues[1]} → ${it.groupValues[2]}" }
            }
            EventType.CAB -> {
                val brand = listOf("Uber", "Ola", "Rapido", "BluSmart", "Namma Yatri").firstOrNull { safe.contains(it, true) } ?: "Cab"
                val vehicle = Regex("\\b([A-Z]{2}\\s?\\d{1,2}\\s?[A-Z]{1,3}\\s?\\d{3,4})\\b").find(safe)?.value
                "$brand ride" to vehicle
            }
            EventType.MOVIE -> {
                val movie = Regex("(?:for|booked)\\s+([A-Z][A-Za-z0-9:' &\\-]{2,40}?)\\s+(?:on|at|\\(|,)", I).find(safe)?.groupValues?.get(1)
                val venue = listOf("PVR", "INOX", "Cinepolis", "Carnival").firstOrNull { safe.contains(it, true) }
                (movie ?: "Movie") to venue
            }
            EventType.BUS -> "Bus trip" to listOf("redBus", "AbhiBus", "KSRTC", "MSRTC", "IntrCity", "zingbus").firstOrNull { safe.contains(it, true) }
            EventType.HOTEL -> "Hotel stay" to listOf("OYO", "Airbnb", "Treebo", "FabHotels", "MakeMyTrip", "Goibibo").firstOrNull { safe.contains(it, true) }
            EventType.EVENT -> {
                val name = Regex("(?:for|to)\\s+([A-Z][A-Za-z0-9:' &\\-]{2,40}?)\\s+(?:on|at|\\(|,)").find(safe)?.groupValues?.get(1)
                (name ?: "Event") to listOf("District", "Insider", "BookMyShow").firstOrNull { safe.contains(it, true) }
            }
        }
        if (date == null && ref == null) return null
        return SmsResult.Event(type, title, subtitle, ref, date, time)
    }
}
