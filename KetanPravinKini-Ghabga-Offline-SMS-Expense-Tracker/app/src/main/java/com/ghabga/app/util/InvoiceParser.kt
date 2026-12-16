package com.ghabga.app.util

import com.ghabga.app.model.ApplianceType
import com.ghabga.app.model.Money
import com.ghabga.app.sms.SmsDates
import java.time.LocalDate

/** Everything Ghabga could read from an invoice photo. All fields are suggestions the user can edit. */
data class InvoiceData(
    val merchant: String? = null,
    val totalPaise: Long? = null,
    val date: LocalDate? = null,
    val gstin: String? = null,
    val storePhone: String? = null,
    val customerCare: String? = null,
    val invoiceNo: String? = null,
    val brand: String? = null,
    val model: String? = null,
    val serial: String? = null,
    val applianceType: ApplianceType? = null,
    val variant: String? = null,
    val warrantyMonths: Int? = null,
    val extraWarranty: String? = null,
    val address: String? = null,
)

/** Turns OCR text from a shop invoice into structured fields. Pure Kotlin so it is unit-tested on the JVM. */
object InvoiceParser {
    private val I = RegexOption.IGNORE_CASE
    private val amountRx = Regex("(?:₹|rs\\.?|inr)?\\s*([0-9]{1,3}(?:,[0-9]{2,3})+(?:\\.[0-9]{1,2})?|[0-9]+\\.[0-9]{2}|[0-9]{3,8})(?![0-9])", I)
    private val totalKeys = listOf(
        "grand total", "net amount payable", "amount payable", "net payable", "net amount", "invoice total", "total amount", "bill amount",
        "total payable", "amount due", "total",
    )
    private val notTotal = Regex("sub\\s*-?\\s*total|total\\s+(?:qty|quantity|items?|tax|gst|cgst|sgst|igst|discount|savings|mrp)|taxable", I)
    private val headerNoise = Regex("tax\\s+invoice|invoice|receipt|cash\\s+memo|bill\\s+of\\s+supply|original|duplicate|triplicate|copy|gstin|phone|ph\\b|mob|tel|www\\.|@|date", I)
    private val gstinRx = Regex("\\b\\d{2}[A-Z]{5}\\d{4}[A-Z][1-9A-Z]Z[0-9A-Z]\\b")
    private val tollFreeRx = Regex("\\b(1800|1860)[\\s-]?(\\d{3})[\\s-]?(\\d{3,4})\\b")
    private val mobileRx = Regex("(?<!\\d)(?:\\+?91[\\s-]?)?([6-9]\\d{4})[\\s-]?(\\d{5})(?!\\d)")
    private val landlineRx = Regex("(?<!\\d)(0\\d{2,4})[\\s-](\\d{6,8})(?!\\d)")
    private val invoiceNoRx = Regex("(?:invoice|inv|bill|receipt)\\s*(?:no|number|#)\\.?\\s*[:\\-]?\\s*([A-Z0-9][A-Z0-9/\\-]{2,24})", I)
    private val modelRx = Regex("model\\s*(?:no|number|name)?\\.?\\s*[:\\-]?\\s*([A-Z0-9][A-Z0-9\\-/.]{3,25})", I)
    private val serialRx = Regex("(?:serial|s/n|sl\\.?\\s*no|sr\\.?\\s*no|imei)\\s*(?:no|number)?\\.?\\s*[:\\-]?\\s*([A-Z0-9]{6,20})", I)
    private val warrantyRx = listOf(
        Regex("(\\d{1,2})\\s*(years?|yrs?|months?)\\s*(?:comprehensive\\s+|standard\\s+|manufacturer\\s+)?warranty", I),
        Regex("warranty\\s*(?:period)?\\s*(?:of|:|-)?\\s*(\\d{1,2})\\s*(years?|yrs?|months?)", I),
    )
    private val extraRx = Regex("(\\d{1,2})\\s*(?:years?|yrs?)\\s*(?:warranty\\s*)?on\\s+(?:the\\s+)?(motor|compressor|panel|magnetron|inverter|drum|tank|heating\\s+element|battery|display)", I)

    private val brands = listOf(
        "Samsung", "LG", "Whirlpool", "IFB", "Bosch", "Sony", "Panasonic", "Haier", "Godrej", "Voltas", "Daikin", "Blue Star", "Hitachi",
        "Xiaomi", "Redmi", "Mi", "OnePlus", "TCL", "Vu", "Philips", "Bajaj", "Havells", "Crompton", "Kent", "Aquaguard", "Eureka Forbes",
        "Pureit", "Prestige", "Butterfly", "Lloyd", "Carrier", "Apple", "Dell", "HP", "Lenovo", "Asus", "Acer", "Realme", "Vivo", "Oppo",
        "Motorola", "Nothing", "Google", "Faber", "Elica", "Glen", "Sunflame", "AO Smith", "Racold", "V-Guard", "Usha", "Orient", "Atomberg",
        "Dyson", "Eureka", "Agaro", "Morphy Richards", "Kenstar", "Toshiba", "Sharp", "Acer", "Hisense", "Thomson", "Kodak", "BPL", "Onida",
    )
    private val types: List<Pair<ApplianceType, Regex>> = listOf(
        ApplianceType.WASHING_MACHINE to Regex("washing\\s+machine|washer|front\\s*load|top\\s*load|semi[\\s-]?automatic", I),
        ApplianceType.REFRIGERATOR to Regex("refrigerator|fridge|double\\s+door|single\\s+door|side\\s+by\\s+side|frost\\s+free", I),
        ApplianceType.AC to Regex("air\\s*conditioner|\\bac\\b|split\\s+ac|window\\s+ac|\\d(?:\\.\\d)?\\s*ton", I),
        ApplianceType.TV to Regex("\\btv\\b|television|smart\\s+tv|led\\s+tv|oled|qled|uhd|\\b4k\\b", I),
        ApplianceType.MICROWAVE to Regex("microwave|\\botg\\b|oven", I),
        ApplianceType.LAPTOP to Regex("laptop|notebook|macbook|chromebook|thinkpad|vivobook|ideapad", I),
        ApplianceType.PHONE to Regex("smartphone|mobile\\s+phone|iphone|\\bimei\\b|galaxy\\s+[a-z]?\\d", I),
        ApplianceType.WATER_PURIFIER to Regex("water\\s+purifier|\\bro\\b\\s*(?:\\+|purifier)|\\bro\\s*\\+\\s*uv", I),
        ApplianceType.GEYSER to Regex("geyser|water\\s+heater", I),
        ApplianceType.DISHWASHER to Regex("dish\\s*washer", I),
        ApplianceType.CHIMNEY to Regex("chimney", I),
        ApplianceType.VACUUM to Regex("vacuum|robot\\s+cleaner", I),
        ApplianceType.MIXER to Regex("mixer|grinder|juicer|food\\s+processor", I),
        ApplianceType.FAN to Regex("\\bfan\\b|ceiling\\s+fan|bldc", I),
    )

    fun parse(text: String, today: LocalDate = LocalDate.now()): InvoiceData {
        val lines = text.lines().map { it.trim() }.filter { it.isNotEmpty() }
        val flat = lines.joinToString("\n")

        val merchant = lines.take(6).firstOrNull { l ->
            l.count { it.isLetter() } >= 3 && !headerNoise.containsMatchIn(l) && !gstinRx.containsMatchIn(l) && l.count { it.isDigit() } < 4
        }?.let(::tidy)

        val toll = tollFreeRx.find(flat)?.let { "${it.groupValues[1]}-${it.groupValues[2]}-${it.groupValues[3]}" }
        val phone = mobileRx.find(flat)?.let { it.groupValues[1] + it.groupValues[2] }
            ?: landlineRx.find(flat)?.let { "${it.groupValues[1]}-${it.groupValues[2]}" }

        val type = types.firstOrNull { it.second.containsMatchIn(flat) }?.first
        val brand = brands.firstOrNull { Regex("(?<![A-Za-z])" + Regex.escape(it) + "(?![A-Za-z])", if (it.length <= 3) setOf() else setOf(I)).containsMatchIn(flat) }

        val warranty = warrantyRx.firstNotNullOfOrNull { rx ->
            rx.find(flat)?.let { m -> val n = m.groupValues[1].toInt(); if (m.groupValues[2].startsWith("m", true)) n else n * 12 }
        }
        val extra = extraRx.find(flat)?.let { "${it.groupValues[1]} years on ${it.groupValues[2].lowercase()}" }

        return InvoiceData(
            merchant = merchant,
            totalPaise = findTotal(lines),
            date = SmsDates.find(flat, today),
            gstin = gstinRx.find(flat)?.value,
            storePhone = phone,
            customerCare = toll,
            invoiceNo = invoiceNoRx.find(flat)?.groupValues?.get(1),
            brand = brand,
            model = modelRx.find(flat)?.groupValues?.get(1),
            serial = serialRx.find(flat)?.groupValues?.get(1),
            applianceType = type,
            variant = type?.let { variant(it, flat) },
            warrantyMonths = warranty,
            extraWarranty = extra,
            address = lines.drop(1).take(4).firstOrNull { Regex("road|rd\\b|street|nagar|layout|main|cross|sector|mall|complex|floor|\\b\\d{6}\\b", I).containsMatchIn(it) }?.let(::tidy),
        )
    }

    private fun findTotal(lines: List<String>): Long? {
        for (key in totalKeys) {
            for ((i, l) in lines.withIndex()) {
                if (!l.contains(key, ignoreCase = true) || notTotal.containsMatchIn(l)) continue
                val after = l.substring(l.indexOf(key, ignoreCase = true) + key.length)
                amounts(after).lastOrNull()?.let { return it }
                lines.getOrNull(i + 1)?.let { n -> amounts(n).lastOrNull()?.let { return it } }
            }
        }
        // Fallback: the biggest money-looking figure.
        return lines.flatMap { l -> if (Regex("[₹]|rs\\.?|inr|\\.\\d{2}\\b", I).containsMatchIn(l)) amounts(l) else emptyList() }.maxOrNull()
    }

    private fun amounts(s: String): List<Long> = amountRx.findAll(s).mapNotNull { Money.parse(it.groupValues[1]) }.filter { it in 100..10_000_000_00L }.toList()

    private fun variant(type: ApplianceType, t: String): String? = when (type) {
        ApplianceType.WASHING_MACHINE -> when {
            Regex("front\\s*load", I).containsMatchIn(t) -> "Front load"
            Regex("top\\s*load", I).containsMatchIn(t) -> "Top load"
            Regex("semi", I).containsMatchIn(t) -> "Semi-automatic"
            else -> null
        }
        ApplianceType.TV, ApplianceType.LAPTOP -> {
            val inch = Regex("(\\d{2}(?:\\.\\d)?)\\s*(?:inch|inches|\"|in\\b)", I).find(t)?.groupValues?.get(1)?.toDoubleOrNull()
                ?: Regex("(\\d{2,3})\\s*cm", I).find(t)?.groupValues?.get(1)?.toDoubleOrNull()?.let { it / 2.54 }
            inch?.let { v ->
                val opts = type.variants.mapNotNull { o -> o.substringBefore(' ').toDoubleOrNull()?.let { it to o } }
                opts.minByOrNull { kotlin.math.abs(it.first - v) }?.takeIf { kotlin.math.abs(it.first - v) < 2.5 }?.second ?: "${Math.round(v)} inch"
            }
        }
        ApplianceType.REFRIGERATOR -> when {
            Regex("side\\s*by\\s*side", I).containsMatchIn(t) -> "Side-by-side"
            Regex("french", I).containsMatchIn(t) -> "French door"
            Regex("double\\s*door|frost\\s*free", I).containsMatchIn(t) -> "Double door"
            Regex("single\\s*door|direct\\s*cool", I).containsMatchIn(t) -> "Single door"
            else -> null
        }
        ApplianceType.AC -> when {
            Regex("window", I).containsMatchIn(t) -> "Window"
            Regex("portable", I).containsMatchIn(t) -> "Portable"
            Regex("split", I).containsMatchIn(t) -> "Split"
            else -> null
        }
        ApplianceType.MICROWAVE -> listOf("Convection", "Grill", "Solo", "OTG").firstOrNull { t.contains(it, true) }
        ApplianceType.WATER_PURIFIER -> when {
            Regex("ro\\s*\\+\\s*uv", I).containsMatchIn(t) -> "RO + UV"
            Regex("\\bro\\b", I).containsMatchIn(t) -> "RO"
            Regex("\\buv\\b", I).containsMatchIn(t) -> "UV"
            else -> null
        }
        else -> type.variants.firstOrNull { t.contains(it, true) }
    }

    private fun tidy(s: String) = s.replace(Regex("\\s+"), " ").trim().trim('-', ':', '.', ',', '*').take(60)
}
