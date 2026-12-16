package com.ghabga.app.sms

import com.ghabga.app.model.EventType

/**
 * Pulls the copy-worthy bits out of a booking SMS — PNR, booking ID, train/flight number, seat, coach,
 * gate, boarding point, vehicle number… — depending on the kind of trip. Pure Kotlin, unit-tested.
 */
object TripDetails {
    private val I = RegexOption.IGNORE_CASE
    private const val KV = "\u001F"
    private const val ROW = "\u001E"

    private data class Rule(val label: String, val rx: Regex, val group: Int = 1, val types: Set<EventType>? = null)

    private val trainOnly = setOf(EventType.TRAIN)
    private val flightOnly = setOf(EventType.FLIGHT)
    private val road = setOf(EventType.BUS, EventType.CAB)
    private val show = setOf(EventType.MOVIE, EventType.EVENT)

    private val rules = listOf(
        Rule("PNR", Regex("\\bPNR(?:\\s*(?:no\\.?|number))?\\s*[:\\-]?\\s*([A-Z0-9]{5,10})\\b", I)),
        Rule("Booking ID", Regex("\\b(?:booking|order|confirmation|reservation|trip)\\s*(?:id|no\\.?|number|ref(?:erence)?|code)\\s*[:\\-#]?\\s*([A-Z0-9][A-Z0-9\\-]{4,24})\\b", I)),
        Rule("Ticket no.", Regex("\\bticket\\s*(?:no\\.?|number|id)\\s*[:\\-#]?\\s*([A-Z0-9\\-]{5,20})\\b", I)),
        // Train
        Rule("Train", Regex("\\b(?:TRN|train(?:\\s*no\\.?)?)\\s*[:\\-]?\\s*(\\d{5})\\b", I), types = trainOnly),
        Rule("Class", Regex("[,\\s](1A|2A|3A|3E|SL|CC|EC|2S|FC)[,\\s]"), types = trainOnly),
        Rule("Coach / berth", Regex("\\b((?:[ABSHMDCE]|HA|GN|CC|EC)\\d{1,2})[\\s,/-]+(\\d{1,3}(?:\\s*(?:LB|MB|UB|SL|SU|WS|AS))?)\\b"), types = trainOnly),
        Rule("Route", Regex("\\b([A-Z]{2,5})\\s*(?:-|to|→)\\s*([A-Z]{2,5})\\b"), types = trainOnly),
        // Flight
        Rule("Flight", Regex("\\b((?:6E|AI|UK|SG|QP|IX|I5|G8|EK|QR|EY|SQ|LH|BA|TG|MH|FZ|WY|GF)[\\s-]?\\d{2,4})\\b"), types = flightOnly),
        Rule("Route", Regex("\\b([A-Z]{3})\\s*(?:-|to|→|–)\\s*([A-Z]{3})\\b"), types = flightOnly),
        Rule("Seat", Regex("\\bseat(?:s|\\s*no\\.?)?\\s*[:\\-]?\\s*(\\d{1,2}[A-K](?:\\s*,\\s*\\d{1,2}[A-K])*)\\b", I), types = flightOnly),
        Rule("Terminal", Regex("\\b(?:terminal|T)\\s*[:\\-]?\\s*([1-5][A-D]?)\\b", I), types = flightOnly),
        Rule("Gate", Regex("\\bgate\\s*(?:no\\.?)?\\s*[:\\-]?\\s*([A-Z]?\\d{1,3}[A-Z]?)\\b", I), types = flightOnly + show),
        Rule("Boarding", Regex("\\bboarding\\s*(?:time)?\\s*[:\\-]?\\s*(\\d{1,2}[:.]\\d{2}\\s*(?:am|pm|hrs)?)", I), types = flightOnly + road),
        // Bus / cab
        Rule("Seat", Regex("\\bseat(?:s|\\s*no\\.?)?\\s*[:\\-]?\\s*([A-Z]?\\d{1,2}[A-Z]?(?:\\s*,\\s*[A-Z]?\\d{1,2}[A-Z]?)*)\\b", I), types = road),
        Rule("Boarding point", Regex("\\bboarding\\s*point\\s*[:\\-]?\\s*([^,.;\\n]{3,60})", I), types = road),
        Rule("Reporting", Regex("\\breporting\\s*time\\s*[:\\-]?\\s*(\\d{1,2}[:.]\\d{2}\\s*(?:am|pm|hrs)?)", I), types = road),
        Rule("Vehicle", Regex("\\b([A-Z]{2}\\s?\\d{1,2}\\s?[A-Z]{1,3}\\s?\\d{3,4})\\b"), types = road),
        Rule("Driver", Regex("\\b(?:driver|captain|chauffeur)\\s*(?:name)?\\s*[:\\-]?\\s*([A-Z][A-Za-z]+(?:\\s[A-Z][A-Za-z]+)?)", I), types = road),
        Rule("Contact", Regex("\\b(?:call|contact|ph(?:one)?|mob(?:ile)?)\\s*[:\\-]?\\s*(\\+?91[\\s-]?)?([6-9]\\d{9})\\b", I), group = 2, types = road + setOf(EventType.HOTEL)),
        // Movie / event
        Rule("Seats", Regex("\\bseats?\\s*(?:no\\.?)?\\s*[:\\-]?\\s*((?:[A-Z]{1,2}-?\\d{1,3})(?:\\s*,\\s*[A-Z]{1,2}-?\\d{1,3})*)\\b", I), types = show),
        Rule("Screen", Regex("\\b((?:screen|audi|audi?torium)\\s*-?\\s*\\d{1,2})\\b", I), types = show),
        Rule("Venue", Regex("\\b(?:venue|at)\\s*[:\\-]\\s*([^,.;\\n]{3,60})", I), types = show),
        // Stay
        Rule("Check-in", Regex("\\bcheck[\\s-]?in\\s*(?:date)?\\s*[:\\-]?\\s*([0-9]{1,2}[\\s/-][A-Za-z0-9]{2,3}[\\s/-][0-9]{2,4}(?:\\s*\\d{1,2}[:.]\\d{2}\\s*(?:am|pm)?)?)", I), types = setOf(EventType.HOTEL)),
        Rule("Check-out", Regex("\\bcheck[\\s-]?out\\s*(?:date)?\\s*[:\\-]?\\s*([0-9]{1,2}[\\s/-][A-Za-z0-9]{2,3}[\\s/-][0-9]{2,4})", I), types = setOf(EventType.HOTEL)),
        Rule("Guests", Regex("\\b(\\d{1,2})\\s*(?:guests?|adults?)\\b", I), types = setOf(EventType.HOTEL)),
        // Money
        Rule("Fare", Regex("\\b(?:fare|amount|total)\\s*[:\\-]?\\s*(?:rs\\.?|inr|₹)?\\s*([\\d,]+(?:\\.\\d{1,2})?)", I)),
    )

    fun extract(type: EventType, body: String): List<Pair<String, String>> {
        val text = body.replace(Regex("\\s+"), " ")
        val out = LinkedHashMap<String, String>()
        for (r in rules) {
            if (r.types != null && type !in r.types) continue
            if (out.containsKey(r.label)) continue
            val m = r.rx.find(text) ?: continue
            val v = when (r.label) {
                "Route" -> "${m.groupValues[1].uppercase()} → ${m.groupValues[2].uppercase()}"
                "Coach / berth" -> "${m.groupValues[1]} · ${m.groupValues[2]}"
                "Fare" -> "₹" + m.groupValues[1].trimEnd(',', '.')
                else -> m.groupValues.getOrNull(r.group)?.trim()
            } ?: continue
            if (v.isBlank()) continue
            // Avoid echoing the same code under two labels (e.g. PNR == booking ID).
            if (out.values.any { it.equals(v, ignoreCase = true) }) continue
            if (r.label == "Booking ID" && Regex("^\\d{1,4}$").matches(v)) continue
            out[r.label] = v.take(60)
        }
        return out.toList()
    }

    fun encode(list: List<Pair<String, String>>): String? =
        list.takeIf { it.isNotEmpty() }?.joinToString(ROW) { (k, v) -> k.replace(KV, " ").replace(ROW, " ") + KV + v.replace(KV, " ").replace(ROW, " ") }

    fun decode(s: String?): List<Pair<String, String>> =
        s?.split(ROW)?.mapNotNull { row -> row.split(KV).takeIf { it.size == 2 }?.let { it[0] to it[1] } } ?: emptyList()

    /** The single most useful code to copy for this trip. */
    fun primary(list: List<Pair<String, String>>, reference: String?): Pair<String, String>? =
        list.firstOrNull { it.first == "PNR" } ?: list.firstOrNull { it.first == "Booking ID" } ?: reference?.let { "Ref" to it }
}
