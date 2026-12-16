package com.ghabga.app

import com.ghabga.app.data.Account
import com.ghabga.app.data.BankNotice
import com.ghabga.app.data.Category
import com.ghabga.app.data.Membership
import com.ghabga.app.data.Txn
import com.ghabga.app.model.AccountType
import com.ghabga.app.model.Channel
import com.ghabga.app.model.Direction
import com.ghabga.app.model.TxnKind
import com.ghabga.app.model.TxnSource
import com.ghabga.app.sms.OrderParser
import com.ghabga.app.sms.SmsParser
import com.ghabga.app.sms.SmsResult
import com.ghabga.app.ui.AccountHealth
import com.ghabga.app.ui.MembershipValue
import com.ghabga.app.util.Range
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class HealthValueTest {
    private val day = 86_400_000L
    private val now = 1_800_000_000_000L
    private val cats = mapOf(
        1L to Category(1, "interest", "Interest", "savings", 0), 2L to Category(2, "food", "Food", "food", 0),
        3L to Category(3, "fees", "Fees", "fees", 0), 4L to Category(4, "misc", "Misc", "misc", 0),
    )
    private fun txn(id: Long, acct: Long, paise: Long, ts: Long, cat: Long = 4, dir: Direction = Direction.DEBIT, kind: TxnKind = TxnKind.EXPENSE, merchant: String? = null) =
        Txn(id = id, accountId = acct, amountPaise = paise, direction = dir, kind = kind, channel = Channel.OTHER, merchant = merchant, merchantKey = null,
            categoryId = cat, timestamp = ts, source = TxnSource.SMS)

    // ---- parser: notices
    @Test fun dormantAndKycNoticesFromBankSenders() {
        val d = SmsParser.parse("JK-SARBNK-S", "Dear Customer, your A/c no. XX3456 has been classified as inoperative as there were no customer induced transactions in the last 2 years. Visit branch with KYC.")
        assertEquals(SmsResult.Notice("DORMANT", "Saraswat Bank", "3456"), d)
        val k = SmsParser.parse("VM-SBIBNK-S", "Dear Customer, KYC of your A/c XX1234 is due for periodic updation. Please visit your branch or use YONO to update.")
        assertEquals("KYC", (k as SmsResult.Notice).kind)
    }

    @Test fun kycScamFromUnknownSenderIsNotTrusted() {
        val r = SmsParser.parse("VK-ALERTS-S", "Dear customer your SBI account will be blocked today. Update KYC now at http://bit.ly/x")
        assertTrue(r !is SmsResult.Notice)
    }

    @Test fun minimumBalanceFeeDebitStaysATransaction() {
        val r = SmsParser.parse("VM-DBSBNK-S", "Your DBS Bank A/c ************5555 is debited with INR 528.21 on 14-07-2026 for Monthly Avg Bal non-maintenance fee. Current balance: INR 967.22")
        assertTrue(r.toString(), r is SmsResult.Txn)
    }

    @Test fun bankServiceMessageIsRecordedAsNotice() {
        val r = SmsParser.parse("VM-SARBNK-S", "Dear Customer, statement for your A/c XX3456 for Nov 2026 has been sent to your registered email. - Saraswat Co-op Bank")
        assertEquals("SERVICE", (r as SmsResult.Notice).kind)
    }

    // ---- account health
    @Test fun accountWithOnlyInterestIsInactive() {
        val sar = Account(id = 10, name = "Saraswat Bank ••3456", institution = "Saraswat Bank", type = AccountType.BANK, last4 = "3456", autoCreated = true)
        val hdfc = Account(id = 11, name = "HDFC Bank ••1111", institution = "HDFC Bank", type = AccountType.BANK, last4 = "1111", autoCreated = true)
        val txns = listOf(
            txn(1, 10, 6900, now - 40 * day, cat = 1, dir = Direction.CREDIT, kind = TxnKind.INCOME, merchant = "Int.Pd"),
            txn(2, 10, 6800, now - 130 * day, cat = 1, dir = Direction.CREDIT, kind = TxnKind.INCOME),
            txn(3, 11, 50000, now - 2 * day, cat = 2, merchant = "Swiggy"),
        )
        val items = AccountHealth.compute(listOf(sar, hdfc), txns, emptyList(), cats, now = now)
        assertEquals(1, items.size)
        assertEquals(AccountHealth.Status.INACTIVE, items[0].status)
        assertEquals(10L, items[0].accountId)
        assertNull(items[0].lastActiveAt)
    }

    @Test fun dormantNoticeAndDismissal() {
        val a = Account(id = 1, name = "Saraswat", institution = "Saraswat Bank", type = AccountType.BANK, last4 = "3456")
        val n = listOf(BankNotice(institution = "Saraswat Bank", last4 = "XX3456", kind = "DORMANT", postedAt = now - 5 * day, smsHash = "h1"),
            BankNotice(institution = "Saraswat Bank", last4 = "3456", kind = "KYC", postedAt = now - 3 * day, smsHash = "h2"))
        val items = AccountHealth.compute(listOf(a), emptyList(), n, cats, now = now)
        assertEquals(AccountHealth.Status.DORMANT, items.single().status)
        assertTrue(AccountHealth.Status.KYC in items.single().flags)
        assertTrue(AccountHealth.compute(listOf(a), emptyList(), n, cats, setOf(items.single().key), now).isEmpty())
    }

    @Test fun noticeOnlyBankShowsUp() {
        val n = listOf(BankNotice(institution = "Cosmos Bank", last4 = "7777", kind = "KYC", postedAt = now - day, smsHash = "h"))
        val items = AccountHealth.compute(emptyList(), emptyList(), n, cats, now = now)
        assertEquals("Cosmos Bank ••7777", items.single().title)
    }

    // ---- orders: savings, memberships, rides
    @Test fun ordersReadSavingsMembershipsAndRideTypes() {
        val o = OrderParser.parse("in.swiggy.android", "Order delivered", "Your order from Meghana Foods has been delivered. You saved ₹45 with Swiggy One!")!!
        assertEquals(4500L, o.savedPaise)
        val m = OrderParser.parse("com.application.zomato", "Welcome to Zomato Gold", "Your Zomato Gold membership is now active. Paid ₹300.")!!
        assertEquals("Membership", m.status); assertEquals("Zomato Gold", m.store); assertEquals(30000L, m.amountPaise)
        val r = OrderParser.parse("com.ubercab", "Thanks for riding with Uber", "Your Uber Black trip receipt: ₹1,240.00")!!
        assertEquals("RIDE", r.kind); assertEquals("Uber Black", r.store); assertEquals(124000L, r.amountPaise); assertEquals("Completed", r.status)
        assertNull(OrderParser.parse("com.ubercab", "Your ride OTP", "Share OTP 4821 with your driver"))
    }

    @Test fun membershipCostVersusBenefit() {
        val start = now - 80 * day
        val m = Membership(plan = "swiggy_one", name = "Swiggy One", pricePaise = 29900, startAt = start, months = 3)
        val few = listOf(txn(1, 1, 40000, start + 5 * day, merchant = "Swiggy"), txn(2, 1, 35000, start + 20 * day, merchant = "Swiggy"))
        val r = MembershipValue.evaluate(listOf(m), few, emptyList(), Range(now - 90 * day, now), now).single()
        assertEquals(2, r.orders)
        assertEquals(7000L, r.benefit)
        assertEquals(MembershipValue.Verdict.NOT_WORTH, r.verdict)
        assertEquals(kotlin.math.ceil(r.cost / 3500.0).toInt(), r.breakEvenOrders) // pro-rated cost / ₹35 per order
        val many = (1..15L).map { txn(it, 1, 30000, start + it * 4 * day, merchant = "Swiggy Instamart") }
        assertEquals(MembershipValue.Verdict.WORTH, MembershipValue.evaluate(listOf(m), many, emptyList(), Range(now - 90 * day, now), now).single().verdict)
    }

    @Test fun streamingIsDetectedFromBankSms() {
        val t = txn(5, 2, 64900, now - 10 * day, merchant = "Netflix")
        val found = MembershipValue.detect(emptyList(), listOf(t), emptyList())
        assertEquals("netflix", found.single().plan)
        val r = MembershipValue.evaluate(found, listOf(t), emptyList(), Range(now - 30 * day, now), now).single()
        assertEquals(MembershipValue.Verdict.UNMEASURED, r.verdict)
        assertNotNull(r.cost)
    }
}
