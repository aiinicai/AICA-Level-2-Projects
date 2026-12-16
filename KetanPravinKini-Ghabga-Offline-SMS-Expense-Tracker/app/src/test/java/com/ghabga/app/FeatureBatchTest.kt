package com.ghabga.app

import com.ghabga.app.data.SplitMessage
import com.ghabga.app.model.AccountType
import com.ghabga.app.model.ApplianceType
import com.ghabga.app.model.Direction
import com.ghabga.app.model.TxnKind
import com.ghabga.app.sms.Categorizer
import com.ghabga.app.sms.SalaryDetector
import com.ghabga.app.sms.SmsParser
import com.ghabga.app.sms.SmsResult
import com.ghabga.app.util.InvoiceParser
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.time.LocalDate
import java.time.ZoneId
import java.util.Base64

class FeatureBatchTest {
    private val zone = ZoneId.of("Asia/Kolkata")
    private val now = LocalDate.of(2026, 12, 11).atStartOfDay(zone).toInstant().toEpochMilli()
    private fun parse(sender: String, body: String) = SmsParser.parse(sender, body, now, zone)
    private fun txn(sender: String, body: String): SmsResult.Txn {
        val r = parse(sender, body)
        assertTrue("Expected Txn but got $r", r is SmsResult.Txn)
        return r as SmsResult.Txn
    }

    // ------------------------------------------------ food delivery apps are not banks

    @Test fun swiggyOrderSmsIsNotABankTransaction() {
        val r = parse("VM-SWIGGY", "Your Swiggy order #1234567 of Rs.452.00 has been delivered. Enjoy your meal! Rate us at swig.gy/r")
        assertTrue("Got $r", r is SmsResult.Ignored)
    }

    @Test fun zomatoPaymentNoticeIgnored() {
        val r = parse("JM-ZOMATO", "Payment of Rs 389 received for your Zomato order 98765. Track at zoma.to/t")
        assertTrue("Got $r", r is SmsResult.Ignored)
    }

    @Test fun amazonOrderIgnored() {
        val r = parse("AX-AMAZON", "Your order of Samsung 43 inch TV worth Rs.32,990 has been shipped. Track: amzn.in/d/x")
        assertTrue("Got $r", r is SmsResult.Ignored)
    }

    // ------------------------------------------------ debit cards, wallets, foreign spends

    @Test fun debitCardSpendDetected() {
        val t = txn("VM-HDFCBK", "Rs.1,250.00 spent on HDFC Bank Debit Card xx7788 at RELIANCE DIGITAL on 2026-12-09. Avl bal: Rs.45,000.00. Not you? Call 18002586161")
        assertEquals(AccountType.DEBIT_CARD, t.accountType)
        assertEquals("7788", t.last4)
        assertEquals(Direction.DEBIT, t.direction)
    }

    @Test fun walletTopUpIsTransfer() {
        val t = txn("VM-HDFCBK", "Rs.2000.00 debited from A/c XX4821 on 08-12-26 towards Paytm Wallet top up. Ref 123456789. Avl Bal Rs.10,000.00")
        assertEquals(TxnKind.TRANSFER, t.kind)
        assertNotNull(t.walletTarget)
    }

    @Test fun phonePeUpiFromHdfcIsTheBank() {
        val t = txn("VM-PHONPE", "Rs 300 debited from HDFC Bank a/c XX4821 to Raju Tea Stall via UPI on PhonePe. UPI Ref 412345678901")
        assertEquals("HDFC Bank", t.institution)
        assertEquals(AccountType.BANK, t.accountType)
    }

    @Test fun foreignCurrencySpend() {
        val t = txn("AX-ICICIT", "USD 25.00 spent using ICICI Bank Card XX9004 on 09-Dec-26 on NETFLIX.COM. Avl Limit: INR 1,10,000.00")
        assertEquals("USD", t.foreignCurrency)
        assertEquals(2500L, t.foreignAmount)
        assertTrue("INR estimate should be set", t.amountPaise > 2500L)
        assertEquals(AccountType.CREDIT_CARD, t.accountType)
    }

    // ------------------------------------------------ merchant → category

    @Test fun sellerNamesMapToCategories() {
        assertEquals("food", Categorizer.guess("Hotel Sagar Ratna", "", TxnKind.EXPENSE))
        assertEquals("food", Categorizer.guess("Toit Brewpub", "", TxnKind.EXPENSE))
        assertEquals("food", Categorizer.guess("Udupi Restaurant", "", TxnKind.EXPENSE))
        assertEquals("electricity", Categorizer.guess("BESCOM", "", TxnKind.EXPENSE))
        assertEquals("electronics", Categorizer.guess("Croma", "", TxnKind.EXPENSE))
    }

    // ------------------------------------------------ salary

    @Test fun salaryEmployerFromNeft() {
        assertEquals("Acme Technologies", SalaryDetector.employer("Rs 85,000 credited to A/c XX5678 NEFT Cr-CITI0000001-ACME TECHNOLOGIES PVT LTD-SALARY", null))
    }

    // ------------------------------------------------ invoices

    @Test fun invoiceWashingMachine() {
        val text = """
            CROMA - Infiniti Retail Ltd
            Phoenix Marketcity, Whitefield, Bengaluru 560066
            Ph: 080-41234567
            GSTIN: 29AABCI1234A1Z5
            Tax Invoice No: CRM/BLR/2026/004512   Date: 05/12/2026
            LG 8 Kg 5 Star Front Load Washing Machine FHM1408BDL
            Serial No: 412KWXY0912
            Warranty: 2 years comprehensive, 10 years on motor
            LG Customer Care: 1800-180-9999
            Grand Total   Rs. 38,990.00
        """.trimIndent()
        val d = InvoiceParser.parse(text, LocalDate.of(2026, 12, 11))
        assertEquals(ApplianceType.WASHING_MACHINE, d.applianceType)
        assertEquals("Front load", d.variant)
        assertEquals("LG", d.brand)
        assertEquals(38_990_00L, d.totalPaise)
        assertEquals(24, d.warrantyMonths)
        assertEquals(LocalDate.of(2026, 12, 5), d.date)
        assertNotNull(d.customerCare)
        assertNotNull(d.storePhone)
    }

    @Test fun invoiceTvSize() {
        val d = InvoiceParser.parse("Reliance Digital\nSony Bravia 55 inch 4K LED TV KD-55X75L\nTotal Amount: 57,990\nWarranty 1 year", LocalDate.of(2026, 12, 11))
        assertEquals(ApplianceType.TV, d.applianceType)
        assertEquals("55 inch", d.variant)
        assertEquals(57_990_00L, d.totalPaise)
        assertEquals(12, d.warrantyMonths)
    }

    // ------------------------------------------------ split codes

    @Test fun splitCodeRoundTrip() {
        val m = SplitMessage(SplitMessage.Kind.REQUEST, "ab12cd34ef", "Asha", "+919800000000", "Goa dinner", 1_250_00, now)
        val shared = "Hi! Your share is ₹1,250.\n${m.encode()}\nthanks"
        assertEquals(m, SplitMessage.find(shared))
    }

    @Test fun splitCodeRejectsTampering() {
        val bad = "GHABGA-SPLIT:1:" + Base64.getUrlEncoder().withoutPadding().encodeToString("REQUEST\u001F'; DROP TABLE txns;--\u001FX\u001F\u001FT\u001F100\u001F1".toByteArray())
        assertNull(SplitMessage.find(bad))
        val huge = "GHABGA-SPLIT:1:" + Base64.getUrlEncoder().withoutPadding().encodeToString("REQUEST\u001Fabcdef12\u001FX\u001F\u001FT\u001F999999999999999\u001F1".toByteArray())
        assertNull(SplitMessage.find(huge))
        assertNull(SplitMessage.find("hello there"))
    }
}
