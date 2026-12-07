package com.samlaun.billing.local

import com.google.gson.JsonObject
import java.io.ByteArrayOutputStream
import java.net.InetSocketAddress
import java.net.Socket
import java.nio.charset.Charset
/**
 * Build ESC/POS bytes for 58/80mm Wi‑Fi thermal printers (raw TCP, usually port 9100).
 */
object ThermalEscPos {
    private val charset: Charset = Charset.forName("UTF-8")

    fun sendToPrinter(host: String, port: Int, payload: ByteArray, timeoutMs: Int = 8000) {
        require(host.isNotBlank()) { "Thermal Printer IP not set in Settings" }
        Socket().use { sock ->
            sock.connect(InetSocketAddress(host.trim(), port), timeoutMs)
            sock.soTimeout = timeoutMs
            sock.getOutputStream().use { out ->
                out.write(payload)
                out.flush()
            }
        }
    }

    fun invoice(db: LocalDb, invNo: String): ByteArray {
        val billing = LocalBilling(db)
        val detail = billing.getInvoiceDetail(invNo)
        val inv = detail.getAsJsonObject("invoice")
        val items = detail.getAsJsonArray("items")
        val s = db.readSettings()
        val width = paperChars(s)
        val out = ByteArrayOutputStream()
        init(out)
        center(out)
        bold(out, true)
        line(out, trunc(s.str("Business Name").ifBlank { s.str("Bill Title") }, width))
        bold(out, false)
        val billTitle = s.str("Bill Title")
        if (billTitle.isNotBlank() && billTitle != s.str("Business Name")) {
            line(out, trunc(billTitle, width))
        }
        if (s.str("Email").isNotBlank()) line(out, trunc("Email: ${s.str("Email")}", width))
        if (s.str("Phone").isNotBlank()) line(out, trunc("Phone: ${s.str("Phone")}", width))
        val gstPan = buildString {
            if (s.str("GSTIN").isNotBlank()) append("GST No: ${s.str("GSTIN")}")
            if (s.str("GSTIN").isNotBlank() && s.str("PAN").isNotBlank()) append(", ")
            if (s.str("PAN").isNotBlank()) append("PAN No: ${s.str("PAN")}")
        }
        if (gstPan.isNotBlank()) line(out, trunc(gstPan, width))
        val wm = (inv.str("Payment Status").ifBlank { "PENDING" }).uppercase()
        if (wm != "PAID") line(out, trunc("This Is A ${wm.lowercase().replaceFirstChar { it.titlecase() }} Copy.", width))
        left(out)
        dash(out, width)
        kv(out, width, "Bill No:", inv.str("Invoice No"))
        kv(out, width, "Date:", inv.str("Date"))
        if (inv.str("Created By").isNotBlank()) kv(out, width, "By:", inv.str("Created By"))
        if (inv.str("Guest Name").isNotBlank()) kv(out, width, "Party:", inv.str("Guest Name"))
        if (inv.str("Mobile").isNotBlank()) kv(out, width, "Phone:", inv.str("Mobile"))
        dash(out, width)
        // header
        line(out, colHeader(width))
        dash(out, width)
        var sn = 1
        var qtySum = 0.0
        for (el in items) {
            val it = el.asJsonObject
            val name = it.str("Item Name")
            val qty = it.str("Qty")
            val rate = money(it.str("Rate"))
            val amt = money(it.str("Amount"))
            qtySum += qty.toDoubleOrNull() ?: 0.0
            line(out, itemLine(width, sn++, name, qty, rate, amt))
        }
        dash(out, width)
        val food = money(
            inv.str("Food Sub").ifBlank {
                inv.str("Sub Total (GST Items)")
            },
        )
        kv(out, width, "Sub Total", food)
        val disc = inv.str("Discount Amt")
        if (disc.isNotBlank() && disc.toDoubleOrNull()?.let { it > 0 } == true) {
            val pct = inv.str("Discount %")
            kv(out, width, if (pct.isNotBlank()) "Discount (@ $pct%)" else "Discount", money(disc))
        }
        val cgstPct = s.str("CGST %").ifBlank { "2.5" }
        val sgstPct = s.str("SGST %").ifBlank { "2.5" }
        kv(out, width, "GST (CGST @ $cgstPct%)", money(inv.str("CGST")))
        kv(out, width, "SGST (@ $sgstPct%)", money(inv.str("SGST")))
        val taxable = inv.str("Taxable").ifBlank { inv.str("Taxable Value") }.ifBlank { food }
        kv(out, width, "Total QTY: ${fmtQty(qtySum)}", "Net: ${money(taxable)}")
        val roundOff = inv.str("Round Off")
        if (roundOff.isNotBlank() && kotlin.math.abs(roundOff.toDoubleOrNull() ?: 0.0) > 0.0001) {
            kv(out, width, "Round Off", money(roundOff))
        }
        bold(out, true)
        kv(out, width, "Grand Total", money(inv.str("Grand Total")))
        bold(out, false)
        val bal = inv.str("Balance")
        if (bal.isNotBlank() && (bal.toDoubleOrNull() ?: 0.0) > 0.009) {
            kv(out, width, "Balance", money(bal))
        }
        dash(out, width)
        center(out)
        bold(out, true)
        line(out, trunc(s.str("Footer").ifBlank { "Thank You, Please Visit Again" }, width))
        bold(out, false)
        left(out)
        feed(out, 3)
        cut(out)
        return out.toByteArray()
    }

    fun receipt(db: LocalDb, rcNo: String): ByteArray {
        val rc = LocalBilling(db).findReceipt(rcNo) ?: throw IllegalArgumentException("Receipt not found")
        val s = db.readSettings()
        val width = paperChars(s)
        val out = ByteArrayOutputStream()
        init(out)
        center(out)
        bold(out, true)
        line(out, trunc(s.str("Business Name").ifBlank { s.str("Bill Title") }, width))
        bold(out, false)
        if (s.str("Phone").isNotBlank()) line(out, trunc("Phone: ${s.str("Phone")}", width))
        if (s.str("GSTIN").isNotBlank()) line(out, trunc("GST No: ${s.str("GSTIN")}", width))
        bold(out, true)
        line(out, "RECEIPT")
        bold(out, false)
        left(out)
        dash(out, width)
        kv(out, width, "Receipt No:", rc.str("Receipt No"))
        kv(out, width, "Date:", rc.str("Date"))
        if (rc.str("Guest Name").isNotBlank()) kv(out, width, "Party:", rc.str("Guest Name"))
        kv(out, width, "Type:", rc.str("Type"))
        dash(out, width)
        kv(out, width, "Cash", money(rc.str("Cash")))
        val bankLabel = if (rc.str("Bank Mode").isNotBlank()) "Bank (${rc.str("Bank Mode")})" else "Bank"
        kv(out, width, bankLabel, money(rc.str("Bank")))
        bold(out, true)
        kv(out, width, "Total", money(rc.str("Total")))
        bold(out, false)
        val un = rc.str("Unadjusted")
        if (un.isNotBlank() && (un.toDoubleOrNull() ?: 0.0) > 0.009) {
            kv(out, width, "Unadjusted", money(un))
        }
        dash(out, width)
        center(out)
        bold(out, true)
        line(out, trunc(s.str("Footer").ifBlank { "Thank You, Please Visit Again" }, width))
        bold(out, false)
        left(out)
        feed(out, 3)
        cut(out)
        return out.toByteArray()
    }

    private fun paperChars(s: JsonObject): Int {
        val w = s.str("Thermal Width").ifBlank { "80" }
        return if (w.startsWith("58")) 32 else 42 // approx chars for 58mm / 80mm
    }

    private fun JsonObject.str(key: String) =
        try {
            get(key)?.asString?.trim().orEmpty()
        } catch (_: Exception) {
            ""
        }

    private fun init(out: ByteArrayOutputStream) {
        out.write(byteArrayOf(0x1B, 0x40)) // ESC @
        out.write(byteArrayOf(0x1B, 0x74, 0x00)) // code page
    }

    private fun bold(out: ByteArrayOutputStream, on: Boolean) {
        out.write(byteArrayOf(0x1B, 0x45, if (on) 0x01 else 0x00))
    }

    private fun center(out: ByteArrayOutputStream) {
        out.write(byteArrayOf(0x1B, 0x61, 0x01))
    }

    private fun left(out: ByteArrayOutputStream) {
        out.write(byteArrayOf(0x1B, 0x61, 0x00))
    }

    private fun feed(out: ByteArrayOutputStream, n: Int) {
        repeat(n) { out.write(0x0A) }
    }

    private fun cut(out: ByteArrayOutputStream) {
        out.write(byteArrayOf(0x1D, 0x56, 0x00)) // full cut
    }

    private fun line(out: ByteArrayOutputStream, text: String) {
        out.write(text.toByteArray(charset))
        out.write(0x0A)
    }

    private fun dash(out: ByteArrayOutputStream, width: Int) {
        line(out, "-".repeat(width))
    }

    private fun trunc(s: String, width: Int) =
        if (s.length <= width) s else s.take(width - 1) + "…"

    private fun kv(out: ByteArrayOutputStream, width: Int, left: String, right: String) {
        val r = right.trim()
        val l = left.trim()
        val space = width - l.length - r.length
        val line = if (space >= 1) l + " ".repeat(space) + r else trunc("$l $r", width)
        line(out, line)
    }

    private fun colHeader(width: Int): String {
        // # Desc........ QTY Rate  Amt
        val sn = "#"
        val qty = "QTY"
        val rate = "Rate"
        val amt = "Amt"
        val fixed = 2 + qty.length + 1 + rate.length + 1 + amt.length
        val descW = (width - fixed).coerceAtLeast(8)
        return pad(sn, 2) + pad("Desc", descW) + pad(qty, qty.length + 1) + pad(rate, rate.length + 1) + padLeft(amt, amt.length)
    }

    private fun itemLine(width: Int, sn: Int, name: String, qty: String, rate: String, amt: String): String {
        val qtyS = fmtQty(qty.toDoubleOrNull() ?: 0.0)
        val fixed = 2 + 4 + 1 + 6 + 1 + 7
        val descW = (width - fixed).coerceAtLeast(8)
        return pad(sn.toString(), 2) + pad(trunc(name, descW), descW) + pad(qtyS, 4) + padLeft(rate, 7) + padLeft(amt, 7)
    }

    private fun pad(s: String, w: Int) = (s + " ".repeat(w)).take(w)
    private fun padLeft(s: String, w: Int) = (" ".repeat(w) + s).takeLast(w)

    private fun money(raw: String): String {
        val v = raw.toDoubleOrNull() ?: return raw.ifBlank { "0.00" }
        return "%.2f".format(v)
    }

    private fun fmtQty(v: Double): String =
        if (v == v.toLong().toDouble()) v.toLong().toString() else "%.2f".format(v)
}
