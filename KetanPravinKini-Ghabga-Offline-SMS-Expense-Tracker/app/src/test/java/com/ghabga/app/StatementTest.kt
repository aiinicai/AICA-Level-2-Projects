package com.ghabga.app

import com.ghabga.app.data.Txn
import com.ghabga.app.model.Channel
import com.ghabga.app.model.Direction
import com.ghabga.app.model.TxnKind
import com.ghabga.app.model.TxnSource
import com.ghabga.app.statement.LineKind
import com.ghabga.app.statement.Reconciler
import com.ghabga.app.statement.StatementParser
import com.ghabga.app.statement.StatementReader
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.time.LocalDate
import java.time.ZoneId

class StatementTest {

    private val zone = ZoneId.of("Asia/Kolkata")

    private val bankCsv = """
        HDFC BANK LTD,,,,,,
        Account No :,50100123454821,,,,,
        Date,Narration,Chq./Ref.No.,Value Dt,Withdrawal Amt.,Deposit Amt.,Closing Balance
        01/12/26,UPI-SWIGGY-swiggy@icici-634512345678,0000634512345678,01/12/26,450.00,,"10,550.00"
        02/12/26,NEFT CR-ACME TECHNOLOGIES-SALARY DEC,N123456,02/12/26,,"85,000.00","95,550.00"
        03/12/26,CONSOLIDATED CHARGES FOR A/C,,03/12/26,236.00,,"95,314.00"
        05/12/26,REV-UPI-SWIGGY-swiggy@icici-634512345678,,05/12/26,,450.00,"95,764.00"
        07/12/26,EMI 12345678 CHQ S1234567,,07/12/26,"5,200.00",,"90,564.00"
        31/12/26,CREDIT INTEREST CAPITALISED,,31/12/26,,312.00,"90,876.00"
    """.trimIndent()

    private val cardText = """
        HDFC Bank Credit Card Statement
        Card No: 4321 XXXX XXXX 4821
        Statement Date 15/12/2026  Total Amount Due 7,484.23  Minimum Amount Due 380.00
        Date Transaction Description Amount (in Rs.)
        10/12/2026 NETFLIX.COM MUMBAI 649.00
        10/12/2026 ANTHROPIC SAN FRANCISCO 1,712.30
        11/12/2026 IGST-VPS2531234567-RATE 18.0 -11 (Ref# 12345) 63.00
        12/12/2026 PAYMENT RECEIVED - THANK YOU 5,000.00 Cr
        13/12/2026 MARKUP FEE ON FOREIGN TXN 59.93
    """.trimIndent()

    private fun txn(id: Long, day: Int, paise: Long, dir: Direction = Direction.DEBIT, merchant: String = "x", fx: String? = null) = Txn(
        id = id, accountId = 1, amountPaise = paise, direction = dir, kind = TxnKind.EXPENSE, channel = Channel.CARD, merchant = merchant,
        merchantKey = merchant.lowercase(), categoryId = 1, timestamp = LocalDate.of(2026, 12, day).atTime(10, 0).atZone(zone).toInstant().toEpochMilli(),
        source = TxnSource.SMS, foreignCurrency = fx,
    )

    @Test fun amountsAndDates() {
        assertEquals(12345678L to null, StatementParser.amount("1,23,456.78"))
        assertEquals(45000L to Direction.CREDIT, StatementParser.amount("₹ 450.00 Cr"))
        assertEquals(120000L to Direction.DEBIT, StatementParser.amount("(1,200.00)"))
        assertEquals(123456L to null, StatementParser.amount("1.234,56"))
        assertNull(StatementParser.amount("—"))
        assertEquals(LocalDate.of(2026, 12, 1), StatementParser.date("01/12/26"))
        assertEquals(LocalDate.of(2026, 12, 10), StatementParser.date("10-Dec-2026"))
        assertEquals(LocalDate.of(2026, 12, 10), StatementParser.date("2026-12-10 10:15:22"))
        assertEquals(LocalDate.of(2023, 12, 31), StatementParser.date("45291"))
        assertEquals(LocalDate.of(2026, 3, 12), StatementParser.date("3/12/2026", monthFirst = true))
    }

    @Test fun bankCsvIsReadAndClassified() {
        val st = StatementParser.fromTable(StatementReader.Csv.rows(bankCsv))
        assertEquals(6, st.lines.size)
        val swiggy = st.lines[0]
        assertEquals(45000L, swiggy.amountPaise); assertEquals(Direction.DEBIT, swiggy.direction); assertEquals(LineKind.SPEND, swiggy.kind)
        assertEquals(Direction.CREDIT, st.lines[1].direction); assertEquals(LineKind.INCOME, st.lines[1].kind)
        assertEquals(LineKind.CHARGE, st.lines[2].kind)
        assertEquals(LineKind.REVERSAL, st.lines[3].kind)
        assertEquals(LineKind.EMI, st.lines[4].kind)
        assertEquals(LineKind.INTEREST, st.lines[5].kind)
        assertEquals(9087600L, st.lines[5].balancePaise)
    }

    @Test fun htmlXlsExportIsRead() {
        val html = "<html><table><tr><th>Txn Date</th><th>Description</th><th>Debit</th><th>Credit</th><th>Balance</th></tr>" +
            "<tr><td>05-12-2026</td><td>POS AMAZON &amp; CO</td><td>1,299.00</td><td></td><td>8,701.00</td></tr></table></html>"
        val st = StatementParser.fromTable(StatementReader.Html.rows(html))
        assertEquals(1, st.lines.size)
        assertEquals("POS AMAZON & CO", st.lines[0].description)
        assertEquals(129900L, st.lines[0].amountPaise)
    }

    @Test fun cardPdfTextIsRead() {
        val st = StatementParser.fromText(cardText)
        assertTrue(st.isCard)
        assertEquals("4821", st.last4)
        assertEquals(5, st.lines.size)
        assertEquals(6300L, st.lines[2].amountPaise)
        assertEquals(LineKind.CHARGE, st.lines[2].kind)
        assertEquals(Direction.CREDIT, st.lines[3].direction)
        assertEquals(LineKind.PAYMENT, st.lines[3].kind)
        assertEquals(LineKind.CHARGE, st.lines[4].kind)
    }

    @Test fun reconcileFindsMissingChargesAndDuplicates() {
        val st = StatementParser.fromText(cardText)
        val txns = listOf(
            txn(1, 10, 64900, merchant = "netflix"),
            txn(2, 10, 64900, merchant = "netflix"),            // a second SMS for the same Netflix charge
            txn(3, 9, 168000, merchant = "anthropic", fx = "USD"), // SMS showed an estimate in rupees
        )
        val r = Reconciler.reconcile(st.lines, txns, zone)
        assertEquals(2, r.matched.size)
        assertEquals(3, r.missing.size)                 // IGST, payment, markup fee
        assertEquals(12293L, r.chargesTotal)             // 63.00 + 59.93
        assertEquals(1, r.unbilled.size)
        assertEquals(2L, r.unbilled[0].txn.id)
        assertNotNull(r.unbilled[0].likelyDuplicateOf)
    }

    @Test fun reversalPairsWithItsDebit() {
        val st = StatementParser.fromTable(StatementReader.Csv.rows(bankCsv))
        val r = Reconciler.reconcile(st.lines, emptyList(), zone)
        assertEquals(1, r.reversals.size)
        assertEquals(45000L, r.reversals[0].credit.amountPaise)
        assertNotNull(r.reversals[0].debit)
        assertEquals(520000L, r.emiTotal)
        assertEquals(6, r.missing.size)
    }
}
