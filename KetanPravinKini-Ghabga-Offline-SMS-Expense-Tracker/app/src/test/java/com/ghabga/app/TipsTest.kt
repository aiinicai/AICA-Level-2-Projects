package com.ghabga.app

import com.ghabga.app.data.Category
import com.ghabga.app.data.Txn
import com.ghabga.app.model.Channel
import com.ghabga.app.model.Direction
import com.ghabga.app.model.TxnKind
import com.ghabga.app.model.TxnSource
import com.ghabga.app.ui.Analytics
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.time.LocalDate
import java.time.ZoneId

/** Tips must name what, how much, and an action — never a bare total. */
class TipsTest {
    private val cats = mapOf(
        1L to Category(1, "subscriptions", "Subscriptions", "subs", 0),
        2L to Category(2, "food", "Food", "food", 0),
        3L to Category(3, "shopping", "Shopping", "shop", 0),
    )
    private val zone = ZoneId.systemDefault()
    private fun at(y: Int, m: Int, d: Int) = LocalDate.of(y, m, d).atTime(12, 0).atZone(zone).toInstant().toEpochMilli()
    private var id = 0L
    private fun txn(paise: Long, ts: Long, cat: Long, merchant: String) =
        Txn(id = ++id, accountId = 1, amountPaise = paise, direction = Direction.DEBIT, kind = TxnKind.EXPENSE, channel = Channel.OTHER,
            merchant = merchant, merchantKey = merchant.lowercase(), categoryId = cat, timestamp = ts, source = TxnSource.SMS)

    private val now = at(2026, 12, 14)

    private val subs = listOf(
        txn(49900, at(2026, 9, 10), 1, "Netflix"), txn(49900, at(2026, 10, 10), 1, "Netflix"), txn(64900, at(2026, 11, 10), 1, "Netflix"),
        txn(29900, at(2026, 10, 20), 1, "Hotstar"), txn(29900, at(2026, 11, 20), 1, "Hotstar"),
        txn(11900, at(2026, 11, 2), 1, "Spotify"), txn(11900, at(2026, 12, 2), 1, "Spotify"),
    )

    @Test fun subscriptionsAreListedPerServiceWithRenewal() {
        val s = Analytics.subscriptions(subs, cats, now)
        assertEquals(listOf("Netflix", "Hotstar", "Spotify"), s.map { it.name })
        val netflix = s.first()
        assertEquals(64900L, netflix.last); assertEquals(49900L, netflix.previous)
        assertEquals("video streaming", netflix.group)
        assertNotNull(netflix.nextAt); assertTrue(netflix.nextAt!! > now)

        val tips = Analytics.tips(subs, cats, null, now)
        val overview = tips.first { it.title.startsWith("3 subscriptions") }
        assertTrue(overview.detail, overview.detail.contains("Netflix") && overview.detail.contains("Spotify") && overview.detail.contains("next"))
        assertFalse(tips.any { it.detail.contains("no longer use") })
        // Price rise is called out with the yearly effect.
        val rise = tips.first { it.title.startsWith("Netflix went up") }
        assertTrue(rise.detail, rise.detail.contains("a year"))
        // Two video services → overlap tip naming the saving.
        val overlap = tips.first { it.title.contains("2 video streaming") }
        assertTrue(overlap.detail, overlap.detail.contains("Hotstar") && overlap.detail.contains("saves"))
    }

    @Test fun spendingRiseNamesTheCategoriesAndMerchants() {
        val list = ArrayList<Txn>()
        // Last month (same point: days 1-14): 2 food orders.
        list += txn(40000, at(2026, 11, 3), 2, "Swiggy"); list += txn(40000, at(2026, 11, 8), 2, "Zomato")
        // This month: lots of Swiggy + a big Amazon order.
        repeat(8) { list += txn(45000, at(2026, 12, 1 + it), 2, "Swiggy") }
        list += txn(500000, at(2026, 12, 5), 3, "Amazon")
        val tips = Analytics.tips(list, cats, null, now)
        val up = tips.first { it.title.startsWith("Spending up") }
        assertTrue(up.detail, up.detail.contains("Shopping") && up.detail.contains("Amazon"))
        assertTrue(up.detail, up.detail.contains("Food") && up.detail.contains("Swiggy"))
        assertTrue(up.detail, up.detail.contains("a day"))
    }
}
