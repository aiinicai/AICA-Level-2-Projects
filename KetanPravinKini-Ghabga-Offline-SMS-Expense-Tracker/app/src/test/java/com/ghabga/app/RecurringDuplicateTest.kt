package com.ghabga.app

import android.content.Context
import androidx.room.Room
import androidx.test.core.app.ApplicationProvider
import com.ghabga.app.data.GhabgaDatabase
import com.ghabga.app.data.Prefs
import com.ghabga.app.data.Repository
import com.ghabga.app.sms.SmsParser
import com.ghabga.app.sms.SmsResult
import kotlinx.coroutines.runBlocking
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config
import java.time.LocalDateTime
import java.time.ZoneId

/** Subscriptions (Netflix, Claude…) often arrive as two or three SMS for one charge; only the charge itself may count. */
@RunWith(RobolectricTestRunner::class)
@Config(sdk = [34], qualifiers = "en-rIN")
class RecurringDuplicateTest {

    private val zone = ZoneId.of("Asia/Kolkata")
    private fun at(day: Int, hour: Int, min: Int = 0) = LocalDateTime.of(2026, 12, day, hour, min).atZone(zone).toInstant().toEpochMilli()

    private lateinit var db: GhabgaDatabase
    private lateinit var repo: Repository

    @Before fun setUp() {
        val ctx = ApplicationProvider.getApplicationContext<Context>()
        db = Room.inMemoryDatabaseBuilder(ctx, GhabgaDatabase::class.java).allowMainThreadQueries().build()
        repo = Repository(ctx, db, Prefs(ctx))
        com.ghabga.app.model.Money.region = com.ghabga.app.model.Money.Region("INR", "en-IN", "auto")
    }

    @After fun tearDown() { db.close(); com.ghabga.app.model.Money.region = com.ghabga.app.model.Money.Region("INR", "en-IN", "auto") }

    private fun spends() = runBlocking { repo.txns.all() }

    // ---- parser: messages where nothing was charged ----

    @Test fun mandateRegistrationIsNotASpend() {
        val r = SmsParser.parse("AX-HDFCBK", "Your e-mandate for NETFLIX of max Rs.15,000.00 on HDFC Bank Card x4821 has been successfully registered. SiHub ID ABC123XYZ", at(1, 10), zone)
        assertTrue("got $r", r !is SmsResult.Txn)
    }

    @Test fun upiAutopaySetupIsNotASpend() {
        val r = SmsParser.parse("VM-ICICIB", "UPI AutoPay mandate of Rs 1999.00 for Anthropic created successfully on your ICICI Bank A/c XX1234. It will be executed as per schedule.", at(1, 10), zone)
        assertTrue("got $r", r !is SmsResult.Txn)
    }

    @Test fun preDebitNoticeIsNotASpend() {
        val r = SmsParser.parse("AX-HDFCBK", "Pre-debit notification: Rs.649.00 towards NETFLIX on your HDFC Bank Card x4821 on 10-12-2026. To opt-out visit hdfcbank.com/si", at(9, 10), zone)
        assertTrue("got $r", r !is SmsResult.Txn)
    }

    @Test fun mandateCancelledIsNotASpend() {
        val r = SmsParser.parse("AX-HDFCBK", "Standing Instruction for NETFLIX on HDFC Bank Card x4821 has been cancelled as requested.", at(9, 10), zone)
        assertTrue("got $r", r !is SmsResult.Txn)
    }

    // ---- ingest: two SMS for one charge ----

    @Test fun netflixSpendAndAutoPaySmsCountOnce() = runBlocking {
        repo.ingestSms("AX-HDFCBK", "Pre-debit notification: Rs.649.00 towards NETFLIX on your HDFC Bank Card x4821 on 10-12-2026. To opt-out visit hdfcbank.com/si", at(9, 9), false)
        repo.ingestSms("AX-HDFCBK", "Rs.649.00 spent on HDFC Bank Card x4821 at NETFLIX.COM on 2026-12-10:10:15:22. Avl Lmt: Rs.1,20,000.00. Not you? Call 18002586161", at(10, 10, 15), false)
        repo.ingestSms("AX-HDFCBK", "Dear Customer, Rs.649.00 has been debited from your HDFC Bank Credit Card x4821 towards NETFLIX for AutoPay (SI). SI Hub ID: ABC123XYZ", at(10, 10, 40), false)
        val netflix = spends().filter { it.amountPaise == 64900L }
        assertEquals("one Netflix charge, not ${netflix.size}", 1, netflix.size)
    }

    @Test fun autoPayFirstThenSpendAlertCountOnce() = runBlocking {
        repo.ingestSms("AX-HDFCBK", "Dear Customer, Rs.649.00 has been debited from your HDFC Bank Credit Card x4821 towards NETFLIX for AutoPay (SI). SI Hub ID: ABC123XYZ", at(10, 9, 0), false)
        repo.ingestSms("AX-HDFCBK", "Rs.649.00 spent on HDFC Bank Card x4821 at NETFLIX.COM on 2026-12-10:10:15:22. Avl Lmt: Rs.1,20,000.00. Not you? Call 18002586161", at(10, 10, 15), false)
        assertEquals(1, spends().count { it.amountPaise == 64900L })
    }

    @Test fun claudeForeignChargeAndRecurringDebitCountOnce() = runBlocking {
        repo.ingestSms("AX-HDFCBK", "Rs.1,712.30 spent on HDFC Bank Card x4821 at ANTHROPIC on 2026-12-10:08:01:10. Avl Lmt: Rs.1,18,000.00. Not you? Call 18002586161", at(10, 8, 1), false)
        repo.ingestSms("AX-HDFCBK", "Dear Customer, Rs.1,712.30 has been debited from your HDFC Bank Credit Card x4821 towards ANTHROPIC CLAUDE subscription (recurring payment).", at(10, 8, 30), false)
        assertEquals(1, spends().count { it.merchantKey?.contains("anthropic") == true || it.amountPaise == 171230L })
    }

    @Test fun nextMonthNetflixIsANewCharge() = runBlocking {
        repo.ingestSms("AX-HDFCBK", "Rs.649.00 spent on HDFC Bank Card x4821 at NETFLIX.COM on 2026-11-10:10:15:22. Avl Lmt: Rs.1,20,000.00.", LocalDateTime.of(2026, 11, 10, 10, 15).atZone(zone).toInstant().toEpochMilli(), false)
        repo.ingestSms("AX-HDFCBK", "Rs.649.00 spent on HDFC Bank Card x4821 at NETFLIX.COM on 2026-12-10:10:15:22. Avl Lmt: Rs.1,19,351.00.", at(10, 10, 15), false)
        assertEquals(2, spends().count { it.amountPaise == 64900L })
    }

    @Test fun twoGenuineCoffeesStayTwo() = runBlocking {
        repo.ingestSms("AX-HDFCBK", "Rs.150.00 spent on HDFC Bank Card x4821 at STARBUCKS on 2026-12-10:10:00:00. Avl Lmt: Rs.1,20,000.00.", at(10, 10, 0), false)
        repo.ingestSms("AX-HDFCBK", "Rs.150.00 spent on HDFC Bank Card x4821 at STARBUCKS on 2026-12-10:10:20:00. Avl Lmt: Rs.1,19,850.00.", at(10, 10, 20), false)
        assertEquals(2, spends().count { it.amountPaise == 15000L })
    }
}
