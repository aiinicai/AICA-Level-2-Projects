package com.ghabga.app

import com.ghabga.app.model.AccountType
import com.ghabga.app.model.BillType
import com.ghabga.app.model.Channel
import com.ghabga.app.model.Direction
import com.ghabga.app.model.EventType
import com.ghabga.app.model.Money
import com.ghabga.app.model.TxnKind
import com.ghabga.app.sms.PatternLearner
import com.ghabga.app.sms.SmsParser
import com.ghabga.app.sms.SmsResult
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.time.LocalDate
import java.time.ZoneId

class SmsParserTest {

    private val zone = ZoneId.of("Asia/Kolkata")
    private val now = LocalDate.of(2026, 12, 11).atStartOfDay(zone).toInstant().toEpochMilli()

    private fun parse(sender: String, body: String) = SmsParser.parse(sender, body, now, zone)
    private fun txn(sender: String, body: String): SmsResult.Txn {
        val r = parse(sender, body)
        assertTrue("Expected Txn but got $r", r is SmsResult.Txn)
        return r as SmsResult.Txn
    }

    @Test fun hdfcUpiDebit() {
        val t = txn("VM-HDFCBK", "Sent Rs.450.00 From HDFC Bank A/C *4821 To SWIGGY On 10/12/26 Ref 634512345678 Not You? Call 18002586161/SMS BLOCK UPI to 7308080808")
        assertEquals(45000L, t.amountPaise)
        assertEquals(Direction.DEBIT, t.direction)
        assertEquals(TxnKind.EXPENSE, t.kind)
        assertEquals("HDFC Bank", t.institution)
        assertEquals("4821", t.last4)
        assertEquals("Swiggy", t.merchant)
        assertEquals("food", t.categoryKey)
        assertEquals(AccountType.BANK, t.accountType)
    }

    @Test fun iciciCreditCardSpend() {
        val t = txn("AX-ICICIT", "INR 2,349.00 spent using ICICI Bank Card XX9004 on 09-Dec-26 on AMAZON. Avl Limit: INR 1,12,651.00. If not you, call 1800 2662/SMS BLOCK 9004 to 9215676766")
        assertEquals(234900L, t.amountPaise)
        assertEquals(AccountType.CREDIT_CARD, t.accountType)
        assertEquals("9004", t.last4)
        assertEquals(11265100L, t.availableLimitPaise)
        assertEquals("shopping", t.categoryKey)
        assertEquals(Channel.CARD, t.channel)
        assertEquals("Amazon", t.merchant)
    }

    @Test fun sbiSalaryCredit() {
        val t = txn("JD-SBIINB", "Dear Customer, your A/c X5678 has been credited with INR 85,000.00 on 01-Dec-26 by NEFT from ACME TECHNOLOGIES PVT LTD SALARY. Avl Bal INR 1,02,340.55 -SBI")
        assertEquals(Direction.CREDIT, t.direction)
        assertEquals(TxnKind.INCOME, t.kind)
        assertEquals(8500000L, t.amountPaise)
        assertEquals(10234055L, t.balancePaise)
        assertEquals("salary", t.categoryKey)
        assertEquals("5678", t.last4)
    }

    @Test fun upiCreditFromVpa() {
        val t = txn("BZ-AXISBK", "Rs 1200.00 credited to A/c no. XX3311 on 08-12-26 by VPA rahul.sharma@okaxis (UPI Ref No 634298765432). -Axis Bank")
        assertEquals(Direction.CREDIT, t.direction)
        assertEquals(Channel.UPI, t.channel)
        assertEquals("Rahul Sharma", t.merchant)
    }

    @Test fun atmWithdrawalIsContra() {
        val t = txn("VM-KOTAKB", "Rs.5000 withdrawn at ATM from Kotak A/c XX7781 on 07-12-2026. Avl bal Rs.23,456.00")
        assertEquals(TxnKind.TRANSFER, t.kind)
        assertEquals(Channel.ATM, t.channel)
    }

    @Test fun creditCardPaymentIsContra() {
        val t = txn("AD-HDFCBK", "Payment of Rs 12,500.00 has been received towards your HDFC Bank Credit Card ending 1234 on 05-12-2026. Thank you.")
        assertEquals(TxnKind.TRANSFER, t.kind)
        assertEquals(AccountType.CREDIT_CARD, t.accountType)
    }

    @Test fun sipIsInvestment() {
        val t = txn("VK-HDFCBK", "Rs.5,000.00 debited from A/c XX4821 on 05-12-26 towards SIP - ZERODHA COIN. Avl bal Rs.40,120.00")
        assertEquals(TxnKind.INVESTMENT, t.kind)
        assertEquals("investment", t.categoryKey)
    }

    @Test fun mealCard() {
        val t = txn("VM-PLUXEE", "Rs. 320.00 spent at CAFE COFFEE DAY using your Pluxee Meal Card on 10-12-2026. Balance: Rs. 1,880.00")
        assertEquals(AccountType.MEAL_CARD, t.accountType)
        assertEquals(Channel.MEAL_CARD, t.channel)
        assertEquals("Cafe Coffee Day", t.merchant)
        assertEquals(188000L, t.balancePaise)
    }

    @Test fun refund() {
        val t = txn("AX-ICICIB", "Refund of INR 799.00 from MYNTRA has been credited to your ICICI Bank Credit Card XX9004 on 03-Dec-26.")
        assertEquals(Direction.CREDIT, t.direction)
        assertEquals(TxnKind.REFUND, t.kind)
    }

    @Test fun otpIgnored() {
        val r = parse("AD-HDFCBK", "OTP for txn of Rs 2,349.00 at AMAZON on card XX9004 is 482913. Valid for 5 mins. Do not share OTP with anyone.")
        assertEquals(SmsResult.Ignored(SmsResult.Reason.OTP), r)
    }

    @Test fun personalIgnored() {
        val r = parse("+919876543210", "Hey, sent you Rs 500 for dinner yesterday")
        assertEquals(SmsResult.Ignored(SmsResult.Reason.PERSONAL), r)
    }

    @Test fun promoIgnored() {
        val r = parse("VM-HDFCBK", "Congratulations! You are eligible for a pre-approved personal loan of up to Rs 5,00,000. Apply now: hdfc.bank/pl")
        assertTrue(r is SmsResult.Ignored)
    }

    @Test fun creditCardStatement() {
        val r = parse("AD-SBICRD", "Your SBI Card ending 7788 statement is generated. Total Amount Due: Rs.18,450.00, Min Amount Due: Rs.920.00. Payment Due Date: 28-Dec-2026.")
        assertTrue("got $r", r is SmsResult.Bill)
        r as SmsResult.Bill
        assertEquals(BillType.CREDIT_CARD, r.type)
        assertEquals(1845000L, r.amountPaise)
        assertEquals(92000L, r.minDuePaise)
        assertEquals(LocalDate.of(2026, 12, 28), r.dueDate)
        assertEquals("7788", r.last4)
    }

    @Test fun electricityBill() {
        val r = parse("VM-BESCOM", "Dear Consumer, your BESCOM electricity bill of Rs 1,284.00 for A/c 9988776655 is generated. Due date 20/12/2026. Pay via BESCOM Mithra.")
        assertTrue("got $r", r is SmsResult.Bill)
        r as SmsResult.Bill
        assertEquals(BillType.ELECTRICITY, r.type)
        assertEquals(128400L, r.amountPaise)
        assertEquals(LocalDate.of(2026, 12, 20), r.dueDate)
    }

    @Test fun mobileExpiry() {
        val r = parse("JM-JIOINF", "Your Jio plan expires on 15-Dec-2026. Recharge with Rs 299 to continue enjoying unlimited calls and data.")
        assertTrue("got $r", r is SmsResult.Bill)
        assertEquals(BillType.MOBILE, (r as SmsResult.Bill).type)
        assertEquals(LocalDate.of(2026, 12, 15), r.dueDate)
    }

    @Test fun trainTicket() {
        val r = parse("VM-IRCTCI", "PNR:4521367890,TRN:12608,DOJ:22-12-26,SL,SBC-MAS,Dep:06:20,ARJUN KUMAR,S4 32,Fare:455,SC:17.7+PG CHGS. Download Rail Connect")
        assertTrue("got $r", r is SmsResult.Event)
        r as SmsResult.Event
        assertEquals(EventType.TRAIN, r.type)
        assertEquals("4521367890", r.reference)
        assertEquals(LocalDate.of(2026, 12, 22), r.date)
        assertEquals("Train 12608", r.title)
        assertTrue(r.subtitle!!.contains("SBC → MAS"))
    }

    @Test fun cabRideOtpNotKept() {
        val r = parse("VM-OLACAB", "Your Ola ride is confirmed. Ramesh (KA01AB1234) will arrive in 4 mins. Ride OTP is 4821. Booking ID CRN98765432")
        assertTrue("got $r", r is SmsResult.Event)
        r as SmsResult.Event
        assertEquals(EventType.CAB, r.type)
        assertEquals("Ola ride", r.title)
    }

    @Test fun moneyFormat() {
        assertEquals("₹1,23,456.78", Money.format(12345678))
        assertEquals("₹500.00", Money.format(50000))
        assertEquals("₹1.2L", Money.compact(12000000))
        assertEquals(10050L, Money.parse("100.5"))
    }

    @Test fun learnedPattern() {
        val body = "Txn alert: INR 640.50 paid to BLUE TOKAI COFFEE via MyCoopBank card 2211 ref 99812"
        val learned = PatternLearner.learn(body, "640.50", "BLUE TOKAI COFFEE")
        assertNotNull(learned)
        val m = PatternLearner.match(learned!!.regex, "Txn alert: INR 1,210.00 paid to THIRD WAVE COFFEE via MyCoopBank card 2211 ref 10234")
        assertNotNull(m)
        assertEquals(121000L, m!!.amountPaise)
        assertEquals("THIRD WAVE COFFEE", m.merchant)
        assertNull(PatternLearner.match(learned.regex, "Completely different message Rs 100"))
    }
}
