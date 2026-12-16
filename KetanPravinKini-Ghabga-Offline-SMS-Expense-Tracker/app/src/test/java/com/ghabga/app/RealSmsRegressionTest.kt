package com.ghabga.app

import com.ghabga.app.model.AccountType
import com.ghabga.app.model.BillType
import com.ghabga.app.model.Direction
import com.ghabga.app.model.TxnKind
import com.ghabga.app.sms.SmsParser
import com.ghabga.app.sms.SmsResult
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.time.LocalDate

/** Regression samples in real bank message formats. All amounts, IDs, numbers and places are dummies. */
class RealSmsRegressionTest {
    private fun txn(h: String, b: String) = SmsParser.parse(h, b) as SmsResult.Txn
    private fun ignored(h: String, b: String) = assertTrue(SmsParser.parse(h, b).toString(), SmsParser.parse(h, b) is SmsResult.Ignored)

    @Test fun cardPaymentCreditsTheCardNotTheBankAccount() {
        val t = txn("JM-KOTAKB-S", "Thank you for your payment of INR. 12500.00 for Kotak Bank Credit Card No XXXX1111 received from your Kotak Bank Account XXXX2222 on 11-Dec-2026.")
        assertEquals(Direction.CREDIT, t.direction); assertEquals(TxnKind.TRANSFER, t.kind)
        assertEquals(AccountType.CREDIT_CARD, t.accountType); assertEquals("1111", t.last4)
    }

    @Test fun reversalIsARefund() {
        val t = txn("JM-KOTAKB-S", "Txn of INR 60 at UBER INDIA SYSTEMS has been reversed on your Kotak Credit Card x1111 on 02-Nov-2026. Available Limit: INR 150000.00.")
        assertEquals(Direction.CREDIT, t.direction); assertEquals(TxnKind.REFUND, t.kind); assertEquals("1111", t.last4)
    }

    @Test fun smartPayBillPaidIsAnExpenseOnTheCard() {
        val t = txn("VD-HDFCBK-S", "Bill Paid: AdaniMumbai Bill 100000001 of Rs. 2450.00 paid on 30-Jun-2026 from HDFC Bank Credit Card xx3333 via SmartPay. Ref:HGALP0DE000000000001")
        assertEquals(Direction.DEBIT, t.direction); assertEquals(TxnKind.EXPENSE, t.kind)
        assertEquals("AdaniMumbai", t.merchant); assertEquals("electricity", t.categoryKey); assertEquals("3333", t.last4)
        // The echo of the same payment is dropped so it isn't counted twice.
        ignored("BP-HDFCBK-S", "Dear Smart Pay Customer,We have successfully debited your HDFC Bank Credit card ending 3333 to pay your SpayBBPS  10001 bill for the amount Rs 2450")
    }

    @Test fun scheduledAutoDebitsAreRemindersNotSpends() {
        val gas = SmsParser.parse("JM-HDFCBK-S", "SmartPay Scheduled: Rs. 950.00 for MGL Bill 200000000001 will auto-debit via HDFC Bank Credit Card xx3333 within 4 days by 18-Aug-2026") as SmsResult.Bill
        assertEquals(BillType.GAS, gas.type); assertEquals(LocalDate.of(2026, 8, 18), gas.dueDate)
        val card = SmsParser.parse("JD-KOTAKB-S", "REMINDER: INR 45,210.50 will be auto-debited on 12-11-26 from your Kotak Bank A/c towards o/s dues on Kotak Card x1111. Please keep Bank account funded.") as SmsResult.Bill
        assertEquals(BillType.CREDIT_CARD, card.type); assertEquals("1111", card.last4); assertEquals(4521050L, card.amountPaise)
        ignored("JX-KOTAKB-S", "Auto-Pay AB1CDE2FG3 of INR 499.00 to Zee Entertainment Enterprises Limited will be debited to Kotak Card x5555 on 07/11/2026. Edit Auto-Pay: https://kotak.bank.in/KOTAKB/msi")
    }

    @Test fun fastagIsItsOwnWallet() {
        val toll = txn("CP-KOTAKB-S", "Kotak FASTag:Rs.100.00 Toll paid at Khalapur for MH01AB1234 on 24-07-2026@17:25 .Bal.750.00.Visit https://fastag.kotak.bank.in for disputes.")
        val toll2 = txn("JD-KOTAKT-T", "Kotak FASTag: Rs.50 toll paid at Khed Shivapur on 20-11-2026 at 17:09 for VRN **1234. Bal. Rs.300.00. Visit https://kotk.in/KOTAKT/abc123 for disputes.")
        val topUp = txn("CP-KOTAKB-S", "Rs.500.00 added to your Kotak FASTag on 23-07-2026@17:38 via Txn ID 700000000001.Bal.850.00.Log on https://fastag.kotak.bank.in for details.")
        for (t in listOf(toll, toll2, topUp)) {
            assertEquals(AccountType.WALLET, t.accountType); assertEquals("Kotak FASTag", t.institution); assertNull(t.last4)
        }
        assertEquals("transport", toll.categoryKey); assertEquals(75000L, toll.balancePaise)
        assertEquals(Direction.CREDIT, topUp.direction); assertEquals(TxnKind.TRANSFER, topUp.kind)
    }

    @Test fun walletsAndSmallBanksAreRecognised() {
        val irctc = txn("AD-IRSMSa-S", "Rs.120.00 debited from your RWallet Account on Oct  3 2026  8:08AM . Available Balance Rs.380.00. Indian Railway")
        assertEquals("IRCTC eWallet", irctc.institution); assertEquals(AccountType.WALLET, irctc.accountType)
        val apay = txn("VA-QCAMZN-T", "Payment of Rs 250.00 using Apay balance is successful at A.in. Updated balance is Rs 150.00. If not u? Pls call 18001200163 - SMS via Pine Labs")
        assertEquals("Amazon Pay", apay.institution); assertEquals("Amazon", apay.merchant); assertEquals(15000L, apay.balancePaise)
        val sar = txn("JK-SARBNK-S", "Dear Customer, Your account no. ending with 123456 has been credited with INR 45.00 on 30-09-2026 16:14:08 towards Int.Pd:01-07-2026 to 30-09-2026. - Saraswat Co-op Bank Ltd.")
        assertEquals("Saraswat Bank", sar.institution); assertEquals("3456", sar.last4); assertNull(sar.merchant)
        assertEquals("DBS Bank", txn("VA-DBSBNK-S", "Dear Customer, Your account no ************5555 is debited with INR 300.00 on 14-07-2026. Current Balance is INR2000.00.").institution)
    }

    @Test fun cardWithAccountBalanceIsADebitCard() {
        val t = txn("AD-HDFCBK-S", "Withdrawn Rs.5000 From HDFC Bank Card x4444 At MAIN ROAD BRANCH ATM On 2026-08-23:10:47:35 Bal Rs.25000.00 Not You? Call 18002586161/SMS BLOCK DC  4444 to 7308080808")
        assertEquals(AccountType.DEBIT_CARD, t.accountType); assertEquals("4444", t.last4)
    }

    @Test fun noticesThatRepeatABankSmsAreIgnored() {
        ignored("VK-SBIBNK-S", "Dear Customer, For PAN XXXXXX000X, An IT Refund amount of Rs 1000 for AY-2026-27 has been credited to your account XXXXXX2222 on 2026-07-25. -SBI")
        ignored("CP-EASEBZ-S", "Dear Customer, Thank you for making a successful transaction. Your transaction with TXN ID: E00000000AAAA0 has been successfully processed. Your amount deducted is Rs. 1000.00 \n-Easebuzz")
        ignored("CP-ZOMATO-S", "Refund of Rs. 199.00 for your Zomato order from Sample Cafe has been successfully processed and shall reflect in your account by now. -ZOMATO")
        ignored("TX-SWIGGY-S", "Refund of Rs 199 has been initiated for Swiggy order 100000000000001. Updated balance should reflect in 4-7 days. https://r.swiggy.com/refunds")
        ignored("TX-TPFIBR-S", "Dear Customer,\nYour payment of Rs.4999.00 for your Tata Play Fiber account has been received on 06-17-2026 11:49.\nFor more details, visit: tpfiber-mapp.app.link/download-invoice or call 18001207777.")
        ignored("JD-ITDCPC-S", "Dear User,\nChallan payment of Rs. 10000 against PAN/TAN ABXXXXXX0C for Assessment Year 2026 has been successfully paid.  \ne-Filing, ITD.")
        ignored("VD-TALUXE-S", "CREDIT ALERT:\nRs.200* has been credited to your CLiQ Cash wallet. https://d.sfmsg.co/TALUXE/AbCdEf123\nTata CLiQ Luxury")
        ignored("VM-ViCARE-S", "Thank you for purchasing Sample Tune - active till 26-10-2026 23:03:19 on Vi no. 9800000000. Rs.249.00 received with Txn ID-vodafone_ct-PRE0000000000000001-1. To set a Callertunes visit Vi App https://vi.app.link/vict1")
        ignored("VM-blnkit-S", "We have initiated a refund of Rs.300.00 for the cancelled order ORD10000000001 back to your card after applying a cancellation fee of Rs 20.00. The refund amount should reflect in 4-7 business days. -blinkit")
    }
}
