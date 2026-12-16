package com.ghabga.app

import com.ghabga.app.model.AccountType
import com.ghabga.app.model.Direction
import com.ghabga.app.model.Money
import com.ghabga.app.sms.Currencies
import com.ghabga.app.sms.SmsParser
import com.ghabga.app.sms.SmsResult
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * Bank / mobile-money messages from outside India (anonymised, realistic formats). The user's home currency is set
 * through Money.region, exactly as the Region & currency setting does in the app.
 */
class GlobalSmsTest {
    @After fun reset() { Money.region = Money.Region("INR", "en-IN", "auto") }
    private fun home(code: String, tag: String) { Money.region = Money.Region(code, tag, "auto") }
    private fun txn(sender: String, body: String): SmsResult.Txn {
        val r = SmsParser.parse(sender, body)
        assertTrue("expected a transaction, got $r", r is SmsResult.Txn)
        return r as SmsResult.Txn
    }

    // ---- number & currency reading -------------------------------------------------------------------
    @Test fun numbersInEveryConvention() {
        assertEquals(1_234_56L, Currencies.parseNumber("1.234,56", "EUR"))
        assertEquals(50_000_00L, Currencies.parseNumber("50.000", "IDR"))
        assertEquals(1_25L, Currencies.parseNumber("1.250", "KWD")) // 1 dinar 250 fils, kept to 2 places
        assertEquals(1_23_456_78L, Currencies.parseNumber("1,23,456.78", "INR"))
        assertEquals(1_234_50L, Currencies.parseNumber("1'234.50", "CHF"))
        assertEquals("85.00 ر.س", Currencies.normaliseDigits("٨٥٫٠٠ ر.س"))
    }

    @Test fun currencyTokensAndAmbiguity() {
        assertEquals("SGD", Currencies.findAll("Paid $12.50", "SGD").single().code) // "$" is the home dollar
        assertEquals("USD", Currencies.findAll("Paid $12.50", "INR").single().code)
        assertEquals("KES", Currencies.findAll("Ksh1,500.00 sent", "KES").single().code)
        assertEquals(12_50L, Currencies.findAll("12,50 €", "EUR").single().minor)
        // Ordinary words that are also currency codes, and "Sr. No" style abbreviations, are not money.
        assertTrue(Currencies.findAll("Please try 3 times, pen 2 and Sr. No 45", "INR").isEmpty())
    }

    // ---- regions -------------------------------------------------------------------------------------
    @Test fun uaeCreditCardPurchase() {
        home("AED", "en-AE")
        val t = txn("EmiratesNBD", "Purchase of AED 125.50 with Credit Card ending 4321 at CARREFOUR DUBAI on 12-Dec-2026. Available limit AED 18,450.00.")
        assertEquals(125_50L, t.amountPaise); assertEquals(Direction.DEBIT, t.direction)
        assertEquals(AccountType.CREDIT_CARD, t.accountType); assertEquals("4321", t.last4)
        assertEquals("Emirates NBD", t.institution); assertEquals(18_450_00L, t.availableLimitPaise)
        assertNull(t.foreignCurrency)
    }

    @Test fun saudiArabicPurchase() {
        home("SAR", "ar-SA")
        val t = txn("AlRajhiBank", "شراء عبر نقاط البيع بطاقة: 1234 مبلغ: ٨٥٫٠٠ ر.س لدى: STARBUCKS في: 12/12/26")
        assertEquals(85_00L, t.amountPaise); assertEquals(Direction.DEBIT, t.direction)
        assertEquals("1234", t.last4); assertEquals("Al Rajhi Bank", t.institution)
    }

    @Test fun kenyaMpesaSendAndReceive() {
        home("KES", "en-KE")
        val sent = txn("MPESA", "QLK1ABC2DE Confirmed. Ksh1,500.00 sent to JOHN DOE 0712345678 on 12/12/26 at 9:15 AM. New M-PESA balance is Ksh3,250.00. Transaction cost, Ksh33.00.")
        assertEquals(1_500_00L, sent.amountPaise); assertEquals(Direction.DEBIT, sent.direction)
        assertEquals(AccountType.WALLET, sent.accountType); assertEquals(3_250_00L, sent.balancePaise)
        val got = txn("MPESA", "QLK3XYZ9AB Confirmed. You have received Ksh500.00 from JANE ROE 0722000000 on 12/12/26 at 6:02 PM New M-PESA balance is Ksh3,750.00.")
        assertEquals(Direction.CREDIT, got.direction); assertEquals(500_00L, got.amountPaise)
    }

    @Test fun singaporeCardAlert() {
        home("SGD", "en-SG")
        val t = txn("DBS", "Card Transaction Alert: A transaction of SGD 45.80 was made with your DBS/POSB card ending 9876 on 12 Dec 18:20 SGT at GRAB*RIDE. If unauthorised, call 1800 111 1111.")
        assertEquals(45_80L, t.amountPaise); assertEquals("9876", t.last4)
    }

    @Test fun indonesiaRupiahWithDotGrouping() {
        home("IDR", "id-ID")
        val t = txn("BCA", "BCA: Transaksi Debet Rp 150.000,00 pada 12/12 di INDOMARET. Saldo Rp 2.350.000,00")
        assertEquals(150_000_00L, t.amountPaise); assertEquals(2_350_000_00L, t.balancePaise); assertEquals("BCA", t.institution)
    }

    @Test fun ukPaymentInPounds() {
        home("GBP", "en-GB")
        val t = txn("Barclays", "Barclays: A payment of £23.40 to TESCO STORES was made from your account ending 1234 on 12/12/26.")
        assertEquals(23_40L, t.amountPaise); assertEquals(Direction.DEBIT, t.direction); assertEquals("Tesco Stores", t.merchant)
    }

    @Test fun germanyAmountAfterNumber() {
        home("EUR", "de-DE")
        val t = txn("Sparkasse", "Sparkasse: Kartenzahlung 23,45 EUR bei REWE am 12.12.2026, Karte endet auf 5678. Kontostand: 1.234,56 EUR")
        assertEquals(23_45L, t.amountPaise); assertEquals(1_234_56L, t.balancePaise); assertEquals(Direction.DEBIT, t.direction)
    }

    @Test fun brazilPortuguese() {
        home("BRL", "pt-BR")
        val t = txn("NUBANK", "Nubank: Compra aprovada de R$ 89,90 em IFOOD em 12/12. Cartão final 4321.")
        assertEquals(89_90L, t.amountPaise); assertEquals("4321", t.last4); assertEquals("Nubank", t.institution)
    }

    @Test fun usShortCodeAlert() {
        home("USD", "en-US")
        val t = txn("24273", "Chase: You made a \$45.67 transaction with your card ending in 1234 at STARBUCKS on Dec 12.")
        assertEquals(45_67L, t.amountPaise); assertEquals("1234", t.last4); assertEquals("Chase", t.institution)
    }

    @Test fun nigeriaDebitAlert() {
        home("NGN", "en-NG")
        val t = txn("GTBank", "Acct: ****1234 Amt: NGN5,000.00 DR Desc: POS PURCHASE SHOPRITE Date: 12-Dec-2026 Avail Bal: NGN45,230.50")
        assertEquals(5_000_00L, t.amountPaise); assertEquals(Direction.DEBIT, t.direction)
        assertEquals("1234", t.last4); assertEquals(45_230_50L, t.balancePaise)
    }

    @Test fun travellerAbroadIsConvertedToHome() {
        // Indian user, Indian card used in Dubai: home stays INR, the AED figure is kept as the foreign amount.
        home("INR", "en-IN")
        val t = txn("VM-HDFCBK", "Spent AED 100.00 on HDFC Bank Card x1234 at DUBAI MALL on 2026-12-12:10:00:00")
        assertEquals(2_300_00L, t.amountPaise); assertEquals("AED", t.foreignCurrency); assertEquals(100_00L, t.foreignAmount)
    }

    @Test fun foreignOtpIgnored() {
        home("BRL", "pt-BR")
        val r = SmsParser.parse("NUBANK", "Seu código de segurança é 123456. Não compartilhe.")
        assertTrue(r is SmsResult.Ignored)
    }
}
