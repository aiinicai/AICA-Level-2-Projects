package com.ghabga.app

import com.ghabga.app.model.AccountType
import com.ghabga.app.model.Direction
import com.ghabga.app.model.Money
import com.ghabga.app.sms.BankApps
import com.ghabga.app.sms.Institutions
import com.ghabga.app.sms.SmsParser
import com.ghabga.app.sms.SmsResult
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/** Banking-app notifications → transactions (Phase 2: notification reading outside India). */
class BankAppsTest {
    private val india = Money.region

    @After fun reset() { Money.region = india }

    private fun inRegion(code: String, locale: String) { Money.region = Money.Region(code, locale, "auto") }

    private fun parse(pkg: String, label: String, title: String?, text: String?): SmsResult {
        var body = BankApps.body(title, text)
        var hint = BankApps.institutionFor(pkg, label)
        if (BankApps.isTapToPay(pkg)) {
            body = BankApps.tapToPayBody(title, text)?.first ?: return SmsResult.Ignored(SmsResult.Reason.PROMOTIONAL)
            hint = com.ghabga.app.sms.Institution(label, AccountType.CREDIT_CARD)
        }
        return SmsParser.parse(BankApps.PARSE_SENDER, body, hint = hint)
    }

    @Test fun everyKnownAppMapsToARealInstitution() {
        BankApps.known.forEach { (pkg, name) ->
            assertNotNull("$pkg → $name", Institutions.brand(name))
            assertNotNull(pkg, BankApps.institutionFor(pkg, ""))
        }
    }

    @Test fun labelsFindTheirBank() {
        assertEquals("HDFC Bank", BankApps.institutionFor("x.y", "HDFC Bank")?.name)
        assertNotNull(BankApps.institutionFor("x.y", "Emirates NBD"))
        assertNull(BankApps.institutionFor("com.whatsapp", "WhatsApp"))
        assertNull("UPI apps name the paying bank in the text", BankApps.institutionFor("com.phonepe.app", "PhonePe"))
    }

    @Test fun suggestionsAreBankLikeOnly() {
        assertTrue(BankApps.isSuggested("com.revolut.revolut", "Revolut"))
        assertTrue(BankApps.isSuggested("com.example.mybank", "My Bank"))
        assertTrue(BankApps.isSuggested("com.google.android.apps.walletnfcrel", "Google Wallet"))
        assertTrue(!BankApps.isSuggested("com.whatsapp", "WhatsApp"))
        assertTrue(!BankApps.isSuggested("com.instagram.android", "Instagram"))
    }

    @Test fun maskedCardNumbersAreNormalised() {
        assertEquals("Tesco. £12.40 with Visa XX1234", BankApps.body("Tesco", "£12.40 with Visa •••• 1234"))
        assertEquals("Paid ₹200", BankApps.body("Paid ₹200", "Paid ₹200"))
    }

    @Test fun ukStarlingSpend() {
        inRegion("GBP", "en-GB")
        val r = parse("com.starlingbank.android", "Starling", null, "You spent £8.20 at Pret A Manger") as SmsResult.Txn
        assertEquals(8_20L, r.amountPaise)
        assertEquals(Direction.DEBIT, r.direction)
        assertTrue(r.institution.contains("Starling", true))
    }

    @Test fun usChaseSpend() {
        inRegion("USD", "en-US")
        val r = parse("com.chase.sig.android", "Chase", "Chase", "You made a \$45.00 transaction with AMAZON.COM on your card ending in 4321") as SmsResult.Txn
        assertEquals(45_00L, r.amountPaise)
        assertEquals(Direction.DEBIT, r.direction)
        assertEquals("4321", r.last4)
    }

    @Test fun uaeAppPurchase() {
        inRegion("AED", "en-AE")
        val r = parse("com.example.enbd", "Emirates NBD", "Card purchase", "Purchase of AED 120.00 at CARREFOUR with your card ending 1234") as SmsResult.Txn
        assertEquals(120_00L, r.amountPaise)
        assertEquals("1234", r.last4)
    }

    @Test fun incomingTransferIsCredit() {
        inRegion("GBP", "en-GB")
        val r = parse("co.uk.getmondo", "Monzo", "Money in", "You received £250.00 from Alex Smith") as SmsResult.Txn
        assertEquals(Direction.CREDIT, r.direction)
        assertEquals(250_00L, r.amountPaise)
    }

    @Test fun googleWalletTapToPay() {
        inRegion("GBP", "en-GB")
        val tp = BankApps.tapToPayBody("Pret A Manger", "£3.20 with Visa ••1234")!!
        assertEquals("1234", tp.second)
        val r = parse("com.google.android.apps.walletnfcrel", "Google Wallet", "Pret A Manger", "£3.20 with Visa ••1234") as SmsResult.Txn
        assertEquals(3_20L, r.amountPaise)
        assertEquals(Direction.DEBIT, r.direction)
        assertEquals("1234", r.last4)
        assertNull("a card added to the wallet is not a spend", BankApps.tapToPayBody("Visa ••1234", "Card added and ready to use"))
    }

    @Test fun upiAppUsesTheBankInTheText() {
        val r = parse("com.phonepe.app", "PhonePe", "Payment successful", "Paid ₹200 to Ramesh from HDFC Bank a/c XX4321") as SmsResult.Txn
        assertEquals(200_00L, r.amountPaise)
        assertEquals("HDFC Bank", r.institution)
    }

    @Test fun otpsAndOffersAreIgnored() {
        inRegion("GBP", "en-GB")
        assertTrue(parse("com.revolut.revolut", "Revolut", "Security code", "Your code is 482913. Don't share it with anyone.") !is SmsResult.Txn)
        assertTrue(parse("com.revolut.revolut", "Revolut", "New offer", "Get 10% cashback this weekend! Tap to learn more.") !is SmsResult.Txn)
    }
}
