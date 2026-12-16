package com.ghabga.app

import com.ghabga.app.model.Money
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

/** Regional display: ISO currency + CLDR symbol, locale separators, Indian vs Western grouping, K/L/Cr vs K/M/B/T. */
class MoneyRegionTest {
    private val nbsp = ' '
    @After fun reset() { Money.region = Money.Region("INR", "en-IN", "auto") }

    @Test fun indiaIsUnchanged() {
        Money.region = Money.Region("INR", "en-IN", "auto")
        assertEquals("₹12,34,567.89", Money.format(1_234_567_89))
        assertEquals("₹12,40,500", Money.format(12_40_500_00, decimals = false))
        assertEquals("₹3.2L", Money.compact(3_20_000_00))
        assertEquals("₹1.1Cr", Money.compact(1_10_00_000_00))
        assertEquals("₹12.4K", Money.compact(12_400_00))
        assertEquals("-₹950", Money.compact(-950_00))
    }

    @Test fun usUsesMillionsAndBillions() {
        Money.region = Money.Region("USD", "en-US", "auto")
        assertEquals("$1,234,567.89", Money.format(1_234_567_89))
        assertEquals("$1.2M", Money.compact(1_240_500_00))
        assertEquals("$3.2B", Money.compact(3_200_000_000_00))
        assertEquals("$1.5T", Money.compact(1_500_000_000_000_00))
        assertEquals("$12.4K", Money.compact(12_400_00))
    }

    @Test fun indianCurrencyWithInternationalShortForms() {
        Money.region = Money.Region("INR", "en-IN", "intl")
        assertEquals("₹1.2M", Money.compact(12_40_500_00))
        assertEquals("₹12,40,500", Money.format(12_40_500_00, decimals = false))
    }

    @Test fun germanyPutsEuroAfterWithCommaDecimal() {
        Money.region = Money.Region("EUR", "de-DE", "auto")
        assertEquals("1.234.567,89${nbsp}€", Money.format(1_234_567_89))
        assertEquals("1,2M${nbsp}€", Money.compact(1_240_500_00))
        // Typed amounts in German style parse back correctly.
        assertEquals(1_234_567_89L, Money.parse("1.234.567,89"))
        assertEquals(12_50L, Money.parse("12,5"))
    }

    @Test fun franceGroupsWithSpaces() {
        Money.region = Money.Region("EUR", "fr-FR", "auto")
        val s = Money.format(1_234_567_89)
        assertTrue(s, s.startsWith("1${nbsp}234${nbsp}567,89") && s.endsWith("€"))
    }

    @Test fun yenHasNoDecimals() {
        Money.region = Money.Region("JPY", "ja-JP", "auto")
        val s = Money.format(1_234_567_89)
        assertTrue(s, s.endsWith("1,234,568") && !s.contains("."))
    }

    @Test fun parseStillAcceptsIndianInput() {
        Money.region = Money.Region("INR", "en-IN", "auto")
        assertEquals(1_23_456_78L, Money.parse("₹ 1,23,456.78"))
        assertEquals(500_00L, Money.parse("500"))
        assertEquals(1_200_50L, Money.parse("1,200.5"))
    }
}
