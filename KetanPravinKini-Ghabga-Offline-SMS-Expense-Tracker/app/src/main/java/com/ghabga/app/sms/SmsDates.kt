package com.ghabga.app.sms

import java.time.LocalDate
import java.time.LocalDateTime
import java.time.LocalTime
import java.time.ZoneId

/** Parses the many date styles found in Indian bank / biller SMS. */
object SmsDates {

    private val months = mapOf(
        "jan" to 1, "feb" to 2, "mar" to 3, "apr" to 4, "may" to 5, "jun" to 6,
        "jul" to 7, "aug" to 8, "sep" to 9, "sept" to 9, "oct" to 10, "nov" to 11, "dec" to 12,
    )

    private const val MON = "(jan|feb|mar|apr|may|jun|jul|aug|sept|sep|oct|nov|dec)[a-z]*"

    /** Ordered from most to least specific. Each returns a LocalDate or null. */
    private val patterns: List<Pair<Regex, (MatchResult) -> LocalDate?>> = listOf(
        // 2026-12-10
        Regex("\\b(20\\d{2})-(\\d{1,2})-(\\d{1,2})\\b") to { m ->
            make(m.groupValues[1].toInt(), m.groupValues[2].toInt(), m.groupValues[3].toInt())
        },
        // 10-Dec-2026, 10 Dec 26, 10Dec26, 10-DEC-26, 10th Dec 2026
        Regex("\\b(\\d{1,2})(?:st|nd|rd|th)?[\\s\\-/.,]*$MON[\\s\\-/.,']*(\\d{2,4})\\b(?!:)", RegexOption.IGNORE_CASE) to { m ->
            make(year(m.groupValues[3]), months[m.groupValues[2].lowercase()] ?: 0, m.groupValues[1].toInt())
        },
        // Dec 10, 2026
        Regex("\\b$MON\\s+(\\d{1,2})(?:st|nd|rd|th)?,?\\s+(\\d{4})\\b", RegexOption.IGNORE_CASE) to { m ->
            make(m.groupValues[3].toInt(), months[m.groupValues[1].lowercase()] ?: 0, m.groupValues[2].toInt())
        },
        // 10/12/2026, 10-12-26, 10.12.2026 (Indian order: day first)
        Regex("\\b(\\d{1,2})[/\\-.](\\d{1,2})[/\\-.](\\d{2,4})\\b(?!:)") to { m ->
            make(year(m.groupValues[3]), m.groupValues[2].toInt(), m.groupValues[1].toInt())
        },
        // 10 Dec (no year) — resolved later relative to the reference date
        Regex("\\b(\\d{1,2})(?:st|nd|rd|th)?[\\s\\-]+$MON\\b", RegexOption.IGNORE_CASE) to { m ->
            make(0, months[m.groupValues[2].lowercase()] ?: 0, m.groupValues[1].toInt())
        },
    )

    private fun year(y: String): Int = if (y.length == 2) 2000 + y.toInt() else y.toInt()

    private fun make(y: Int, mo: Int, d: Int): LocalDate? = try {
        // year 0 is a sentinel for "no year given"
        LocalDate.of(if (y == 0) 2000 else y, mo, d).let { if (y == 0) it.withYear(1) else it }
    } catch (e: Exception) {
        null
    }

    /**
     * Find the first date in [text]. When the year is missing, picks the occurrence nearest
     * to (and preferably after) [reference] — due dates are normally in the future.
     */
    fun find(text: String, reference: LocalDate = LocalDate.now()): LocalDate? {
        var best: Pair<Int, LocalDate>? = null
        for ((rx, fn) in patterns) {
            val m = rx.find(text) ?: continue
            val d = fn(m) ?: continue
            if (best == null || m.range.first < best.first) best = m.range.first to d
        }
        val d = best?.second ?: return null
        if (d.year == 1) {
            var candidate = d.withYear(reference.year)
            if (candidate.isBefore(reference.minusMonths(2))) candidate = candidate.plusYears(1)
            return candidate
        }
        return d
    }

    private val timeRx = Regex("\\b(\\d{1,2}):(\\d{2})(?::\\d{2})?\\s*(am|pm|hrs)?\\b", RegexOption.IGNORE_CASE)

    fun findTime(text: String): LocalTime? {
        val m = timeRx.find(text) ?: return null
        var h = m.groupValues[1].toInt()
        val min = m.groupValues[2].toInt()
        when (m.groupValues[3].lowercase()) {
            "pm" -> if (h < 12) h += 12
            "am" -> if (h == 12) h = 0
        }
        return if (h in 0..23 && min in 0..59) LocalTime.of(h, min) else null
    }

    fun toMillis(date: LocalDate, time: LocalTime? = null, zone: ZoneId = ZoneId.systemDefault()): Long =
        LocalDateTime.of(date, time ?: LocalTime.of(9, 0)).atZone(zone).toInstant().toEpochMilli()

    /** Return the substring after [anchor] (regex) so we can find the date that follows "due on" etc. */
    fun findAfter(text: String, anchor: Regex, reference: LocalDate = LocalDate.now()): LocalDate? {
        val m = anchor.find(text) ?: return null
        return find(text.substring(m.range.last + 1).take(40), reference)
    }
}
