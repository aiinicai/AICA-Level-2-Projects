package com.samlaun.billing.local

import android.graphics.Canvas
import android.graphics.Paint
import android.graphics.Typeface
import android.graphics.pdf.PdfDocument
import com.google.gson.JsonObject
import java.io.File
import java.io.FileOutputStream
import kotlin.math.max

/** Thermal-style invoice PDF for WhatsApp / file share (no WeasyPrint on device). */
object InvoicePdf {
    private const val PAGE_W = 226 // ~80mm at 72dpi
    private const val MARGIN = 10f
    private const val LINE = 11f

    fun writeInvoice(db: LocalDb, invNo: String, outFile: File): File {
        val billing = LocalBilling(db)
        val detail = billing.getInvoiceDetail(invNo)
        val inv = detail.getAsJsonObject("invoice")
        val items = detail.getAsJsonArray("items")
        val s = db.readSettings()

        val lines = ArrayList<DrawLine>()
        fun add(text: String, bold: Boolean = false, center: Boolean = false, size: Float = 9f) {
            lines.add(DrawLine(text, bold, center, size))
        }
        fun dash() = add("-".repeat(34), center = true, size = 8f)

        val biz = s.str("Business Name").ifBlank { s.str("Bill Title") }
        add(biz.uppercase(), bold = true, center = true, size = 11f)
        val billTitle = s.str("Bill Title")
        if (billTitle.isNotBlank() && billTitle != biz) add(billTitle, center = true, size = 8f)
        if (s.str("Email").isNotBlank()) add("Email: ${s.str("Email")}", center = true, size = 8f)
        if (s.str("Phone").isNotBlank()) add("Phone: ${s.str("Phone")}", center = true, size = 8f)
        val gstPan = buildString {
            if (s.str("GSTIN").isNotBlank()) append("GST No: ${s.str("GSTIN")}")
            if (s.str("GSTIN").isNotBlank() && s.str("PAN").isNotBlank()) append(", ")
            if (s.str("PAN").isNotBlank()) append("PAN No: ${s.str("PAN")}")
        }
        if (gstPan.isNotBlank()) add(gstPan, center = true, size = 8f)
        val wm = inv.str("Payment Status").ifBlank { "PENDING" }.uppercase()
        if (wm != "PAID") {
            add("This Is A ${wm.lowercase().replaceFirstChar { it.titlecase() }} Copy.", center = true, size = 8f)
        }
        dash()
        add("Bill No: $invNo", bold = true)
        add("Date: ${inv.str("Date")}")
        if (inv.str("Created By").isNotBlank()) add("By: ${inv.str("Created By")}")
        if (inv.str("Guest Name").isNotBlank()) add("Party: ${inv.str("Guest Name")}")
        if (inv.str("Mobile").isNotBlank()) add("Phone: ${inv.str("Mobile")}")
        dash()
        add("#  Item                  Qty   Amt", bold = true, size = 8f)
        dash()
        var i = 1
        var qtySum = 0.0
        for (el in items) {
            val it = el.asJsonObject
            val qty = it.str("Qty")
            qtySum += qty.toDoubleOrNull() ?: 0.0
            val name = it.str("Item Name").let { n -> if (n.length > 18) n.take(17) + "…" else n }
            val amt = money(it.str("Amount"))
            add(String.format("%-2d %-18s %4s %6s", i, name, qty, amt), size = 8f)
            i++
        }
        dash()
        val sub = firstMoney(inv, "Food Sub", "Sub Total (GST Items)")
        add(kv("Sub Total", money(sub)))
        val disc = firstMoney(inv, "Discount Amt")
        if ((disc.toDoubleOrNull() ?: 0.0) > 0) {
            val pct = inv.str("Discount %")
            add(kv(if (pct.isNotBlank()) "Discount (@ $pct%)" else "Discount", money(disc)))
        }
        add(kv("GST (CGST @ ${s.str("CGST %").ifBlank { "2.5" }}%)", money(inv.str("CGST"))))
        add(kv("SGST (@ ${s.str("SGST %").ifBlank { "2.5" }}%)", money(inv.str("SGST"))))
        val taxable = firstMoney(inv, "Taxable", "Taxable Value").ifBlank { sub }
        add(kv("Total QTY: ${fmtQty(qtySum)}", "Net: ${money(taxable)}"))
        val ro = firstMoney(inv, "Round Off")
        if (kotlin.math.abs(ro.toDoubleOrNull() ?: 0.0) > 0.0001) {
            add(kv("Round Off", money(ro)))
        }
        add(kv("Grand Total", money(inv.str("Grand Total"))), bold = true, size = 10f)
        val bal = inv.str("Balance")
        if ((bal.toDoubleOrNull() ?: 0.0) > 0.009) add(kv("Balance", money(bal)))
        dash()
        add(s.str("Footer").ifBlank { "Thank You, Please Visit Again" }, bold = true, center = true)

        val contentH = MARGIN * 2 + lines.size * LINE + 20f
        val pageH = max(320, contentH.toInt() + 1)

        val doc = PdfDocument()
        val pageInfo = PdfDocument.PageInfo.Builder(PAGE_W, pageH, 1).create()
        val page = doc.startPage(pageInfo)
        draw(page.canvas, lines)
        doc.finishPage(page)

        outFile.parentFile?.mkdirs()
        FileOutputStream(outFile).use { doc.writeTo(it) }
        doc.close()
        return outFile
    }

    private fun draw(canvas: Canvas, lines: List<DrawLine>) {
        val paint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
            color = android.graphics.Color.BLACK
            textAlign = Paint.Align.LEFT
        }
        var y = MARGIN + 10f
        for (line in lines) {
            paint.textSize = line.size
            paint.typeface = if (line.bold) Typeface.create(Typeface.MONOSPACE, Typeface.BOLD)
            else Typeface.MONOSPACE
            paint.textAlign = if (line.center) Paint.Align.CENTER else Paint.Align.LEFT
            val x = if (line.center) PAGE_W / 2f else MARGIN
            canvas.drawText(line.text, x, y, paint)
            y += LINE
        }
    }

    private data class DrawLine(
        val text: String,
        val bold: Boolean,
        val center: Boolean,
        val size: Float,
    )

    private fun kv(left: String, right: String): String {
        val width = 34
        val space = (width - left.length - right.length).coerceAtLeast(1)
        return left + " ".repeat(space) + right
    }

    private fun JsonObject.str(key: String) =
        try {
            get(key)?.asString?.trim().orEmpty()
        } catch (_: Exception) {
            ""
        }

    private fun money(raw: String): String {
        val v = raw.toDoubleOrNull() ?: return raw.ifBlank { "0.00" }
        return "%.2f".format(v)
    }

    private fun firstMoney(inv: JsonObject, vararg keys: String): String {
        for (k in keys) {
            val v = inv.str(k)
            if (v.isNotBlank()) return v
        }
        return ""
    }

    private fun fmtQty(v: Double): String =
        if (v == v.toLong().toDouble()) v.toLong().toString() else "%.2f".format(v)
}
