package com.ghabga.app.util

import com.ghabga.app.i18n.tr
import java.time.DayOfWeek
import java.time.Instant
import java.time.LocalDate
import java.time.LocalDateTime
import java.time.YearMonth
import java.time.ZoneId
import java.time.format.DateTimeFormatter
import java.time.temporal.ChronoUnit
import java.time.temporal.TemporalAdjusters
import java.util.Locale

/** Inclusive millisecond range. */
data class Range(val from: Long, val to: Long) {
    operator fun contains(t: Long) = t in from..to
}

enum class Period(val label: String) { DAY(tr("Day")), WEEK(tr("Week")), MONTH(tr("Month")), YEAR(tr("Year")) }

object Time {
    val zone: ZoneId get() = ZoneId.systemDefault()

    fun date(ms: Long): LocalDate = Instant.ofEpochMilli(ms).atZone(zone).toLocalDate()
    fun dateTime(ms: Long): LocalDateTime = Instant.ofEpochMilli(ms).atZone(zone).toLocalDateTime()
    fun startOf(d: LocalDate): Long = d.atStartOfDay(zone).toInstant().toEpochMilli()
    fun endOf(d: LocalDate): Long = startOf(d.plusDays(1)) - 1

    fun month(ym: YearMonth = YearMonth.now()): Range = Range(startOf(ym.atDay(1)), endOf(ym.atEndOfMonth()))

    /** Period containing [anchor], shifted back by [offset] periods. */
    fun period(p: Period, offset: Int = 0, anchor: LocalDate = LocalDate.now()): Range = when (p) {
        Period.DAY -> anchor.minusDays(offset.toLong()).let { Range(startOf(it), endOf(it)) }
        Period.WEEK -> {
            val start = anchor.with(TemporalAdjusters.previousOrSame(DayOfWeek.MONDAY)).minusWeeks(offset.toLong())
            Range(startOf(start), endOf(start.plusDays(6)))
        }
        Period.MONTH -> month(YearMonth.from(anchor).minusMonths(offset.toLong()))
        Period.YEAR -> anchor.minusYears(offset.toLong()).let { Range(startOf(it.withDayOfYear(1)), endOf(it.withDayOfYear(it.lengthOfYear()))) }
    }

    fun periodLabel(p: Period, offset: Int): String {
        val r = period(p, offset)
        val d = date(r.from)
        return when (p) {
            Period.DAY -> when (offset) { 0 -> tr("Today"); 1 -> tr("Yesterday"); else -> d.format(fmt("EEE, d MMM")) }
            Period.WEEK -> if (offset == 0) tr("This week") else "${d.format(fmt("d MMM"))} – ${date(r.to).format(fmt("d MMM"))}"
            Period.MONTH -> if (offset == 0) tr("This month") else d.format(fmt("MMMM yyyy"))
            Period.YEAR -> d.year.toString()
        }
    }

    fun fmt(p: String): DateTimeFormatter = DateTimeFormatter.ofPattern(p, com.ghabga.app.i18n.L10n.locale)

    fun dayHeader(ms: Long): String {
        val d = date(ms)
        val today = LocalDate.now()
        return when (d) {
            today -> tr("Today")
            today.minusDays(1) -> tr("Yesterday")
            else -> if (d.year == today.year) d.format(fmt("EEEE, d MMM")) else d.format(fmt("d MMM yyyy"))
        }
    }

    fun short(ms: Long): String = date(ms).format(fmt("d MMM"))
    fun shortWithYear(ms: Long): String = date(ms).format(fmt("d MMM yyyy"))
    fun timeOf(ms: Long): String = dateTime(ms).format(fmt("h:mm a"))
    fun full(ms: Long): String = dateTime(ms).format(fmt("d MMM yyyy, h:mm a"))

    fun daysUntil(ms: Long): Long = ChronoUnit.DAYS.between(LocalDate.now(), date(ms))

    fun relativeDue(ms: Long): String {
        val d = daysUntil(ms)
        return when {
            d < -1 -> tr("Overdue by {0} days", -d)
            d == -1L -> tr("Was due yesterday")
            d == 0L -> tr("Due today")
            d == 1L -> tr("Due tomorrow")
            d < 7 -> tr("Due in {0} days", d)
            else -> tr("Due {0}", short(ms))
        }
    }

    fun yearMonthKey(ms: Long = System.currentTimeMillis()): String = YearMonth.from(date(ms)).toString()
}
