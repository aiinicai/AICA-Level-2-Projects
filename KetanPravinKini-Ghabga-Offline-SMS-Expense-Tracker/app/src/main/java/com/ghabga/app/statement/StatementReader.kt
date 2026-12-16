package com.ghabga.app.statement

import android.content.Context
import android.net.Uri
import android.provider.OpenableColumns
import com.ghabga.app.i18n.tr
import java.io.ByteArrayInputStream
import java.io.InputStream
import java.util.zip.ZipInputStream

sealed interface ReadResult {
    data class Ok(val statement: ParsedStatement, val fileName: String) : ReadResult
    /** The PDF is locked; ask for its password (often a date of birth or part of the customer ID). */
    data object NeedPassword : ReadResult
    data object WrongPassword : ReadResult
    data class Failed(val message: String) : ReadResult
}

/**
 * Reads a bank / card statement the user picked (PDF, CSV, Excel .xlsx, or the HTML-table ".xls" many banks export).
 * Everything happens on the phone; the file is read once into memory and nothing is copied or kept.
 * The password is used only to open the PDF and is never stored.
 */
object StatementReader {

    private const val MAX_BYTES = 20L * 1024 * 1024
    private const val MAX_UNZIPPED = 60L * 1024 * 1024
    private const val MAX_PDF_PAGES = 80

    fun read(context: Context, uri: Uri, password: String?): ReadResult {
        val name = displayName(context, uri)
        val bytes = runCatching {
            context.contentResolver.openInputStream(uri)?.use { readCapped(it, MAX_BYTES) }
        }.getOrElse { return ReadResult.Failed(if (it is TooBig) tr("That file is larger than 20 MB.") else tr("Couldn't open that file.")) }
            ?: return ReadResult.Failed(tr("Couldn't open that file."))
        val monthFirst = com.ghabga.app.model.Money.region.locale.country in setOf("US", "PH")
        return runCatching { parseBytes(context, bytes, name, password, monthFirst) }.getOrElse {
            ReadResult.Failed(tr("Couldn't read that file. Try the PDF, CSV or Excel version of the statement."))
        }
    }

    fun parseBytes(context: Context?, bytes: ByteArray, name: String, password: String?, monthFirst: Boolean = false): ReadResult {
        val head = bytes.copyOf(minOf(8, bytes.size))
        val statement = when {
            head.startsWith("%PDF") -> return readPdf(context, bytes, password, monthFirst, name)
            head.size >= 4 && head[0] == 'P'.code.toByte() && head[1] == 'K'.code.toByte() -> StatementParser.fromTable(Xlsx.rows(ByteArrayInputStream(bytes), MAX_UNZIPPED), monthFirst)
            head.size >= 4 && head[0] == 0xD0.toByte() && head[1] == 0xCF.toByte() ->
                return ReadResult.Failed(tr("This Excel file is password-protected or in the old .xls format. Open it in Excel or Google Sheets and save it as .xlsx without a password, or as CSV, then try again."))
            else -> {
                val text = String(bytes, Charsets.UTF_8).removePrefix("﻿")
                if (Regex("<\\s*(table|tr|html)", RegexOption.IGNORE_CASE).containsMatchIn(text.take(20000))) StatementParser.fromTable(Html.rows(text), monthFirst)
                else StatementParser.fromTable(Csv.rows(text), monthFirst)
            }
        }
        return if (statement.lines.isEmpty()) ReadResult.Failed(tr("No transactions found in that file. If it is a scanned image, download the statement again from net banking."))
        else ReadResult.Ok(statement, name)
    }

    private fun readPdf(context: Context?, bytes: ByteArray, password: String?, monthFirst: Boolean, name: String): ReadResult {
        context?.let { com.tom_roush.pdfbox.android.PDFBoxResourceLoader.init(it.applicationContext) }
        val doc = try {
            com.tom_roush.pdfbox.pdmodel.PDDocument.load(bytes, password ?: "")
        } catch (e: com.tom_roush.pdfbox.pdmodel.encryption.InvalidPasswordException) {
            return if (password.isNullOrEmpty()) ReadResult.NeedPassword else ReadResult.WrongPassword
        }
        val text = doc.use { d ->
            val stripper = com.tom_roush.pdfbox.text.PDFTextStripper().apply {
                sortByPosition = true
                endPage = minOf(d.numberOfPages, MAX_PDF_PAGES)
            }
            stripper.getText(d)
        }
        val st = StatementParser.fromText(text, monthFirst)
        return if (st.lines.isEmpty()) ReadResult.Failed(tr("No transactions found in that file. If it is a scanned image, download the statement again from net banking."))
        else ReadResult.Ok(st, name)
    }

    private fun ByteArray.startsWith(s: String) = size >= s.length && s.indices.all { this[it] == s[it].code.toByte() }

    private class TooBig : Exception()

    private fun readCapped(input: InputStream, max: Long): ByteArray {
        val out = java.io.ByteArrayOutputStream()
        val buf = ByteArray(64 * 1024)
        var total = 0L
        while (true) {
            val n = input.read(buf); if (n < 0) break
            total += n; if (total > max) throw TooBig()
            out.write(buf, 0, n)
        }
        return out.toByteArray()
    }

    private fun displayName(context: Context, uri: Uri): String = runCatching {
        context.contentResolver.query(uri, arrayOf(OpenableColumns.DISPLAY_NAME), null, null, null)?.use { c ->
            if (c.moveToFirst()) c.getString(0) else null
        }
    }.getOrNull()?.take(80) ?: tr("Statement")

    // ---------- CSV ----------
    object Csv {
        fun rows(text: String): List<List<String>> {
            val sample = text.lineSequence().take(30).joinToString("\n")
            val delim = listOf(',', ';', '\t', '|').maxBy { d -> sample.count { it == d } }
            val rows = ArrayList<List<String>>()
            var row = ArrayList<String>(); val cell = StringBuilder(); var quoted = false; var i = 0
            while (i < text.length && rows.size < StatementParser.MAX_LINES + 200) {
                val ch = text[i]
                when {
                    quoted && ch == '"' && i + 1 < text.length && text[i + 1] == '"' -> { cell.append('"'); i++ }
                    ch == '"' -> quoted = !quoted
                    !quoted && ch == delim -> { row += cell.toString(); cell.clear() }
                    !quoted && (ch == '\n' || ch == '\r') -> {
                        if (ch == '\r' && i + 1 < text.length && text[i + 1] == '\n') i++
                        row += cell.toString(); cell.clear(); if (row.any { it.isNotBlank() }) rows += row; row = ArrayList()
                    }
                    else -> if (cell.length < 500) cell.append(ch)
                }
                i++
            }
            row += cell.toString(); if (row.any { it.isNotBlank() }) rows += row
            return rows
        }
    }

    // ---------- HTML table (".xls" exports that are really web pages) ----------
    object Html {
        private val I = RegexOption.IGNORE_CASE
        fun rows(html: String): List<List<String>> =
            Regex("<tr[^>]*>(.*?)</tr>", setOf(I, RegexOption.DOT_MATCHES_ALL)).findAll(html).take(StatementParser.MAX_LINES + 200).map { tr ->
                Regex("<t[dh][^>]*>(.*?)</t[dh]>", setOf(I, RegexOption.DOT_MATCHES_ALL)).findAll(tr.groupValues[1]).map { unescape(it.groupValues[1].replace(Regex("<[^>]+>"), " ")) }.toList()
            }.filter { r -> r.any { it.isNotBlank() } }.toList()

        private fun unescape(s: String) = s.replace("&nbsp;", " ").replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">").replace("&quot;", "\"").replace("&#39;", "'")
            .replace(Regex("&#(\\d{1,5});")) { m -> m.groupValues[1].toIntOrNull()?.takeIf { it in 32..0xFFFF }?.toChar()?.toString() ?: " " }
            .replace(Regex("\\s+"), " ").trim()
    }

    // ---------- XLSX (first worksheet) ----------
    object Xlsx {
        fun rows(input: InputStream, maxUnzipped: Long): List<List<String>> {
            val entries = HashMap<String, ByteArray>()
            var total = 0L
            ZipInputStream(input).use { z ->
                while (true) {
                    val e = z.nextEntry ?: break
                    val n = e.name
                    if (n == "xl/sharedStrings.xml" || n == "xl/workbook.xml" || (n.startsWith("xl/worksheets/sheet") && n.endsWith(".xml"))) {
                        val bytes = readCapped(z, maxUnzipped - total); total += bytes.size
                        entries[n] = bytes
                    }
                }
            }
            val shared = entries["xl/sharedStrings.xml"]?.let { sharedStrings(String(it, Charsets.UTF_8)) } ?: emptyList()
            val sheet = entries.keys.filter { it.startsWith("xl/worksheets/sheet") }.minByOrNull { it.filter(Char::isDigit).toIntOrNull() ?: 99 } ?: return emptyList()
            return sheetRows(String(entries[sheet]!!, Charsets.UTF_8), shared)
        }

        private fun text(xml: String) = xml.replace(Regex("<[^>]+>"), "").replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">").replace("&quot;", "\"").replace("&apos;", "'")

        private fun sharedStrings(xml: String): List<String> =
            Regex("<si>(.*?)</si>", RegexOption.DOT_MATCHES_ALL).findAll(xml).map { si ->
                Regex("<t[^>]*>(.*?)</t>", RegexOption.DOT_MATCHES_ALL).findAll(si.groupValues[1]).joinToString("") { text(it.groupValues[1]) }
            }.toList()

        private fun colIndex(ref: String): Int {
            var n = 0
            for (ch in ref) { if (!ch.isLetter()) break; n = n * 26 + (ch.uppercaseChar() - 'A' + 1) }
            return (n - 1).coerceIn(0, 200)
        }

        private fun sheetRows(xml: String, shared: List<String>): List<List<String>> {
            val out = ArrayList<List<String>>()
            for (row in Regex("<row[^>]*>(.*?)</row>", RegexOption.DOT_MATCHES_ALL).findAll(xml)) {
                if (out.size > StatementParser.MAX_LINES + 200) break
                val cells = ArrayList<String>()
                for (c in Regex("<c([^>]*?)(?:/>|>(.*?)</c>)", RegexOption.DOT_MATCHES_ALL).findAll(row.groupValues[1])) {
                    val attrs = c.groupValues[1]
                    val idx = Regex("r=\"([A-Z]+)\\d+\"").find(attrs)?.groupValues?.get(1)?.let(::colIndex) ?: cells.size
                    val type = Regex("t=\"(\\w+)\"").find(attrs)?.groupValues?.get(1)
                    val inner = c.groupValues[2]
                    val v = Regex("<v>(.*?)</v>", RegexOption.DOT_MATCHES_ALL).find(inner)?.groupValues?.get(1)
                    val value = when (type) {
                        "s" -> v?.toIntOrNull()?.let { shared.getOrNull(it) } ?: ""
                        "inlineStr" -> Regex("<t[^>]*>(.*?)</t>", RegexOption.DOT_MATCHES_ALL).findAll(inner).joinToString("") { text(it.groupValues[1]) }
                        else -> v?.let(::text) ?: ""
                    }
                    while (cells.size < idx) cells += ""
                    if (cells.size == idx) cells += value.take(500) else if (idx < cells.size) cells[idx] = value.take(500)
                }
                if (cells.any { it.isNotBlank() }) out += cells
            }
            return out
        }
    }
}
