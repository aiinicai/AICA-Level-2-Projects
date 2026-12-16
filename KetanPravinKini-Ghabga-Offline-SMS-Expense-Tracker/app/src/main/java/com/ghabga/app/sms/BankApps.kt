package com.ghabga.app.sms

import com.ghabga.app.model.Money

/**
 * Banking / wallet apps whose transaction notifications the user may allow Ghabga to read (off by default, allow-list only).
 * Outside India most banks push app notifications instead of SMS, so this is how spends get recorded there.
 * Nothing here touches the network; it only maps an app to the bank it belongs to and tidies the notification text.
 */
object BankApps {
    /** Apps whose name doesn't say which bank they are. Everything else is matched by its label ("HDFC Bank", "Monzo"…). */
    internal val known: Map<String, String> = mapOf(
        // India
        "com.snapwork.hdfc" to "HDFC Bank", "com.csam.icici.bank.imobile" to "ICICI Bank", "com.sbi.lotusintouch" to "SBI",
        "com.msf.kbank.mobile" to "Kotak", "com.axis.mobile" to "Axis Bank",
        // Southeast Asia
        "com.dbs.sg.dbsmbanking" to "DBS", "com.dbs.sg.posbmbanking" to "POSB",
        // UK & Europe
        "co.uk.getmondo" to "Monzo", "com.revolut.revolut" to "Revolut", "com.transferwise.android" to "Wise", "de.number26.android" to "N26",
        "com.starlingbank.android" to "Starling", "com.barclays.android.barclaysmobilebanking" to "Barclays", "com.rbs.mobile.android.natwest" to "NatWest",
        "com.paypal.android.p2pmobile" to "PayPal",
        // Americas
        "com.chase.sig.android" to "Chase", "com.infonow.bofa" to "Bank of America", "com.wf.wellsfargomobile" to "Wells Fargo",
        "com.konylabs.capitalone" to "Capital One", "com.venmo" to "Venmo", "com.squareup.cash" to "Cash App", "com.onedebit.chime" to "Chime",
        "com.nu.production" to "Nubank", "com.mercadopago.wallet" to "Mercado Pago",
        // Africa
        "com.safaricom.mpesa.lifestyle" to "M-PESA",
    )

    /** Phone wallets that show a notification per tap-to-pay: title = shop, text = amount and card. */
    private val tapToPay = setOf("com.google.android.apps.walletnfcrel", "com.samsung.android.spay", "com.samsung.android.samsungpay.gear")

    /** UPI / payment apps: the paying bank is named in the text, so they get no institution of their own. */
    private val viaBank = setOf("com.phonepe.app", "com.google.android.apps.nbu.paisa.user", "net.one97.paytm", "in.org.npci.upiapp", "com.dreamplug.androidapp")

    private val financeWords = Regex("(?<![a-z])(bank|banking|banco|banque|pay|wallet|money|card|cash|mpesa|m-pesa|finance|credit|upi|momo)(?![a-z])", RegexOption.IGNORE_CASE)

    /** Sender used when parsing app text; matches no bank's SMS sender ID. */
    const val PARSE_SENDER = "NOTIFY"

    fun isTapToPay(pkg: String) = pkg in tapToPay

    /** Shown at the top of the picker. Only a suggestion: nothing is read until the user ticks the app. */
    fun isSuggested(pkg: String, label: String): Boolean =
        pkg in known || pkg in tapToPay || pkg in viaBank || financeWords.containsMatchIn(label) || financeWords.containsMatchIn(pkg.replace('.', ' ')) ||
            (label.length >= 3 && Institutions.brand(label) != null)

    /** The bank / wallet an app belongs to, or null when the text itself has to say (UPI apps, unknown apps). */
    fun institutionFor(pkg: String, label: String): Institution? {
        if (pkg in viaBank || pkg in tapToPay) return null
        known[pkg]?.let { name -> return Institutions.brand(name) ?: Institution(name) }
        return label.trim().takeIf { it.length >= 3 }?.let { Institutions.brand(it) }
    }

    /** A sender-like tag so stored rows say where they came from (kept within the 40-character backup limit). */
    fun sender(pkg: String) = "app:" + pkg.take(36)

    private val maskedDigits = Regex("[\\u2022\\u25CF\\u2219\\u00B7*xX]{2,}\\s?(?=\\d{4}\\b)")

    /** Title and text as one message, with "•••• 1234" written the way bank SMS do ("XX1234"). */
    fun body(title: String?, text: String?): String {
        val t = title?.trim().orEmpty()
        val x = text?.trim().orEmpty()
        val joined = when {
            t.isEmpty() -> x
            x.isEmpty() -> t
            x.startsWith(t, ignoreCase = true) -> x
            else -> "$t. $x"
        }
        return joined.replace(maskedDigits, "XX")
    }

    /** Tap-to-pay → "Spent £3.20 at Pret A Manger with card XX1234" plus the card's last 4, or null if it isn't a payment. */
    fun tapToPayBody(title: String?, text: String?): Pair<String, String?>? {
        val shop = title?.trim()?.takeIf { it.isNotEmpty() } ?: return null
        val detail = body(null, text)
        if (Regex("(refund|declined|failed|not completed|couldn't|could not|added|ready to use|set up)", RegexOption.IGNORE_CASE).containsMatchIn(detail + " " + shop)) return null
        val amount = Currencies.findAll(Currencies.normaliseDigits(detail), Money.region.code).firstOrNull() ?: return null
        val last4 = Regex("XX(\\d{4})\\b").find(detail)?.groupValues?.get(1)
        val figure = Currencies.normaliseDigits(detail).substring(amount.range)
        return ("Spent $figure at $shop" + (last4?.let { " with card XX$it" } ?: "")) to last4
    }
}
