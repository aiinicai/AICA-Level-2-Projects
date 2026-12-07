package com.samlaun.billing.local

import com.google.gson.JsonArray
import com.google.gson.JsonObject
import java.util.UUID
import kotlin.math.round

/** Business operations for the on-device store (parity with PC local_ops). */
class LocalBilling(private val db: LocalDb) {

    fun preview(body: JsonObject): JsonObject {
        val lines = body.getAsJsonArray("lines") ?: JsonArray()
        var food = 0.0
        var mrp = 0.0
        var qtySum = 0.0
        for (el in lines) {
            val l = el.asJsonObject
            val qty = num(l, "qty")
            val rate = num(l, "rate")
            qtySum += qty
            val tax = (l.get("tax_type")?.asString ?: "GST").uppercase()
            if (tax == "MRP") mrp += qty * rate else food += qty * rate
        }
        val discPctIn = optNum(body, "discount_pct")
        val discFlat = optNum(body, "discount_flat")
        var discPct = 0.0
        val disc = when {
            discFlat > 0 -> {
                val amt = discFlat.coerceAtMost(food)
                if (food > 0) discPct = round2(amt / food * 100.0)
                amt
            }
            discPctIn > 0 -> {
                discPct = discPctIn
                (food * discPctIn / 100.0).coerceAtMost(food)
            }
            else -> 0.0
        }
        val foodR = round2(food)
        val discR = round2(disc.coerceAtMost(foodR))
        val taxable = round2((foodR - discR).coerceAtLeast(0.0))
        val s = db.readSettings()
        val cgstPct = (s.get("CGST %")?.asString ?: "2.5").toDoubleOrNull() ?: 2.5
        val sgstPct = (s.get("SGST %")?.asString ?: "2.5").toDoubleOrNull() ?: 2.5
        val cgst = round2(taxable * cgstPct / 100.0)
        val sgst = round2(taxable * sgstPct / 100.0)
        val mrpR = round2(mrp)
        val net = round2(taxable + cgst + sgst + mrpR)
        // Nearest rupee (half-up) — matches PC round_rupee; settle without paise
        val grand = roundRupee(net)
        val roundOff = round2(grand - net)
        val commissionPct = optNum(body, "commission_pct")
        val commissionAmt = round2(taxable * commissionPct / 100.0)
        return o(
            "food_sub" to f(foodR),
            "mrp_sub" to f(mrpR),
            "discount_pct" to f(discPct),
            "discount_amt" to f(discR),
            "taxable" to f(taxable),
            "cgst" to f(cgst),
            "sgst" to f(sgst),
            "net" to f(net),
            "round_off" to f(roundOff),
            "grand_total" to f(grand),
            "commission_pct" to f(commissionPct),
            "commission_amt" to f(commissionAmt),
            "total_qty" to f(qtySum),
        )
    }

    fun createInvoice(body: JsonObject, by: String): JsonObject {
        val totals = preview(body)
        val invNo = db.nextNo("Invoice Prefix", "invoices", "Invoice No")
        val date = body.get("date")?.asString?.takeIf { it.isNotBlank() } ?: db.todayDmy()
        val grand = totals.get("grand_total").asString
        val inv = JsonObject().apply {
            addProperty("Invoice No", invNo)
            addProperty("Date", date)
            addProperty("Time", java.text.SimpleDateFormat("HH:mm", java.util.Locale.US).format(java.util.Date()))
            addProperty("Guest Name", str(body, "guest_name"))
            addProperty("Mobile", str(body, "mobile"))
            addProperty("Guest ID", str(body, "guest_id"))
            addProperty("Room No", str(body, "room_no"))
            addProperty("Table No", str(body, "table_no").ifBlank { str(body, "Table No") })
            addProperty("Reference", str(body, "reference"))
            addProperty("Grand Total", grand)
            addProperty("Balance", grand)
            addProperty("Paid/Adjusted", "0.00")
            addProperty("Paid / Adjusted", "0.00")
            addProperty("Payment Status", "Pending")
            addProperty("Status", "Active")
            addProperty("Created By", by)
        }
        applyTotals(inv, totals)
        db.append("invoices", inv)
        appendInvoiceLines(invNo, body.getAsJsonArray("lines") ?: JsonArray())
        maybeSettle(invNo, body, by, grand)
        return o("invoice_no" to invNo, "totals" to totals, "pdf_link" to "")
    }

    fun updateInvoice(invNo: String, body: JsonObject, by: String): JsonObject {
        val existing = findInvoice(invNo) ?: throw IllegalArgumentException("Invoice not found")
        if ((existing.get("Payment Status")?.asString ?: "") == "Paid") {
            throw IllegalArgumentException("Paid invoice cannot be edited")
        }
        if ((existing.get("Status")?.asString ?: "") == "Cancelled") {
            throw IllegalArgumentException("Cancelled invoice cannot be edited")
        }
        val totals = preview(body)
        val grand = totals.get("grand_total").asString
        val next = JsonArray()
        for (el in db.array("invoices")) {
            val inv = el.asJsonObject
            if (inv.get("Invoice No")?.asString == invNo) {
                inv.addProperty("Guest Name", str(body, "guest_name"))
                inv.addProperty("Mobile", str(body, "mobile"))
                inv.addProperty("Guest ID", str(body, "guest_id"))
                inv.addProperty("Room No", str(body, "room_no").ifBlank { str(inv, "Room No") })
                inv.addProperty(
                    "Table No",
                    str(body, "table_no").ifBlank { str(body, "Table No").ifBlank { str(inv, "Table No") } },
                )
                inv.addProperty("Grand Total", grand)
                inv.addProperty("Updated By", by)
                applyTotals(inv, totals)
                // Recompute settlement from adjustments against new grand total
                applySettlementFields(inv)
                db.touch(inv)
            }
            next.add(inv)
        }
        db.replaceArray("invoices", next)
        val keep = JsonArray()
        for (el in db.array("invoice_items")) {
            if (el.asJsonObject.get("Invoice No")?.asString != invNo) keep.add(el)
        }
        db.replaceArray("invoice_items", keep)
        appendInvoiceLines(invNo, body.getAsJsonArray("lines") ?: JsonArray())
        return o("invoice_no" to invNo, "totals" to totals)
    }

    fun getInvoiceDetail(invNo: String): JsonObject {
        val inv = findInvoice(invNo) ?: throw IllegalArgumentException("Invoice not found")
        val items = JsonArray()
        for (el in db.array("invoice_items")) {
            if (el.asJsonObject.get("Invoice No")?.asString == invNo) items.add(el)
        }
        val adjs = JsonArray()
        for (el in db.array("adjustments")) {
            if (el.asJsonObject.get("Invoice No")?.asString == invNo) adjs.add(el)
        }
        return o("invoice" to inv, "items" to items, "adjustments" to adjs)
    }

    fun cancelInvoice(invNo: String, reason: String, by: String): JsonObject {
        // Drop adjustments for this invoice (PC parity) so Sheet SUMIF goes to 0
        val keepAdj = JsonArray()
        for (el in db.array("adjustments")) {
            if (el.asJsonObject.get("Invoice No")?.asString != invNo) keepAdj.add(el)
        }
        db.replaceArray("adjustments", keepAdj)

        val next = JsonArray()
        var found: JsonObject? = null
        for (el in db.array("invoices")) {
            val inv = el.asJsonObject
            if (inv.get("Invoice No")?.asString == invNo) {
                inv.addProperty("Status", "Cancelled")
                inv.addProperty("Payment Status", "Cancelled")
                inv.addProperty("Balance", "0.00")
                inv.addProperty("Paid/Adjusted", "0.00")
                inv.addProperty("Paid / Adjusted", "0.00")
                inv.addProperty("Cancel Reason", reason)
                inv.addProperty("Cancelled By", by)
                db.touch(inv)
                found = inv
            }
            next.add(inv)
        }
        if (found == null) throw IllegalArgumentException("Invoice not found")
        db.replaceArray("invoices", next)

        val items = JsonArray()
        for (el in db.array("invoice_items")) {
            val it = el.asJsonObject
            if (it.get("Invoice No")?.asString == invNo) {
                it.addProperty("Status", "Cancelled")
                db.touch(it)
            }
            items.add(it)
        }
        db.replaceArray("invoice_items", items)
        return found!!
    }

    fun patchInvoiceGuest(invNo: String, name: String, guestId: String, mobile: String): JsonObject {
        val next = JsonArray()
        var found: JsonObject? = null
        for (el in db.array("invoices")) {
            val inv = el.asJsonObject
            if (inv.get("Invoice No")?.asString == invNo) {
                if (name.isNotBlank()) inv.addProperty("Guest Name", name)
                if (guestId.isNotBlank()) inv.addProperty("Guest ID", guestId)
                if (mobile.isNotBlank()) inv.addProperty("Mobile", mobile)
                db.touch(inv)
                found = inv
            }
            next.add(inv)
        }
        if (found == null) throw IllegalArgumentException("Invoice not found")
        db.replaceArray("invoices", next)
        return found!!
    }

    fun createReceipt(body: JsonObject, by: String): JsonObject {
        val payment = body.getAsJsonObject("payment") ?: JsonObject()
        val type = str(body, "type").ifBlank { "Advance" }
        val isRefund = type.equals("Refund", true)
        var cash = optNum(payment, "cash")
        var bank = optNum(payment, "bank")
        var amount = optNum(payment, "amount")
        if (amount == 0.0) amount = cash + bank
        // Refunds may arrive as negative amounts from /refunds — store absolute total
        if (isRefund) {
            amount = kotlin.math.abs(amount)
            cash = kotlin.math.abs(cash)
            bank = kotlin.math.abs(bank)
            if (amount <= 0) throw IllegalArgumentException("Refund amount required")
        } else if (amount <= 0) {
            throw IllegalArgumentException("Amount required")
        }
        val rcNo = nextReceiptNo()
        val date = body.get("date")?.asString?.takeIf { it.isNotBlank() } ?: db.todayDmy()
        val guestId = str(body, "guest_id")
        val guestName = str(body, "guest_name")
        val invoiceNos = body.getAsJsonArray("invoice_nos") ?: JsonArray()
        var unadjusted = if (isRefund) 0.0 else amount
        val rc = JsonObject().apply {
            addProperty("Receipt No", rcNo)
            addProperty("Date", date)
            addProperty("Guest ID", guestId)
            addProperty("Guest Name", guestName)
            addProperty("Room No", str(body, "room_no"))
            addProperty("Table No", str(body, "table_no").ifBlank { str(body, "Table No") })
            addProperty("Type", type)
            addProperty("Total", f(if (isRefund) -amount else amount))
            addProperty("Cash", f(if (isRefund) -cash else cash))
            addProperty("Bank", f(if (isRefund) -bank else bank))
            addProperty("Bank Mode", str(payment, "bank_mode").ifBlank { "UPI" })
            addProperty("Mode", str(payment, "mode").ifBlank { "Cash" })
            addProperty("Time", java.text.SimpleDateFormat("HH:mm", java.util.Locale.US).format(java.util.Date()))
            addProperty("Adjusted", f(if (isRefund) amount else 0.0))
            addProperty("Unadjusted", f(unadjusted))
            addProperty("Remarks", str(payment, "remarks").ifBlank { str(body, "remarks") })
            addProperty("Received By", by)
            addProperty("Created By", by)
        }
        db.append("receipts", rc)

        if (!isRefund) {
            // Apply to invoices if provided
            for (el in invoiceNos) {
                if (unadjusted <= 0) break
                val invNo = el.asString
                val inv = findInvoice(invNo) ?: continue
                val bal = (inv.get("Balance")?.asString ?: "0").toDoubleOrNull() ?: 0.0
                if (bal <= 0) continue
                val apply = minOf(unadjusted, bal)
                applyPayment(invNo, rcNo, apply, str(payment, "mode").ifBlank { "Payment" }, by)
                unadjusted -= apply
            }
            updateReceiptUnadjusted(rcNo, unadjusted)
        }
        return o("receipt_no" to rcNo, "unadjusted" to f(unadjusted))
    }

    fun manualAdjust(pairs: JsonArray, method: String, by: String): JsonObject {
        val out = JsonArray()
        for (el in pairs) {
            val p = el.asJsonObject
            val rcNo = str(p, "receipt_no")
            val invNo = str(p, "invoice_no")
            val amount = optNum(p, "amount")
            if (rcNo.isBlank() || invNo.isBlank() || amount <= 0) continue
            applyPayment(invNo, rcNo, amount, method.ifBlank { "Advance Adjusted" }, by)
            val rc = findReceipt(rcNo)
            if (rc != null) {
                val left = ((rc.get("Unadjusted")?.asString ?: "0").toDoubleOrNull() ?: 0.0) - amount
                updateReceiptUnadjusted(rcNo, left.coerceAtLeast(0.0))
            }
            out.add(o("receipt_no" to rcNo, "invoice_no" to invNo, "amount" to f(amount)))
        }
        return o("ok" to true, "applied" to out)
    }

    fun autoAdjust(guestId: String, by: String): JsonObject {
        val receipts = db.array("receipts").map { it.asJsonObject }
            .filter {
                it.get("Guest ID")?.asString == guestId &&
                    ((it.get("Unadjusted")?.asString ?: "0").toDoubleOrNull() ?: 0.0) > 0
            }
            .sortedBy { it.get("Date")?.asString }
        val invoices = db.array("invoices").map { it.asJsonObject }
            .filter {
                it.get("Guest ID")?.asString == guestId &&
                    (it.get("Status")?.asString ?: "") != "Cancelled" &&
                    ((it.get("Balance")?.asString ?: "0").toDoubleOrNull() ?: 0.0) > 0
            }
            .sortedBy { it.get("Date")?.asString }
        val pairs = JsonArray()
        for (rc in receipts) {
            var left = (rc.get("Unadjusted")?.asString ?: "0").toDoubleOrNull() ?: 0.0
            if (left <= 0) continue
            for (inv in invoices) {
                if (left <= 0) break
                val bal = (inv.get("Balance")?.asString ?: "0").toDoubleOrNull() ?: 0.0
                if (bal <= 0) continue
                val apply = minOf(left, bal)
                pairs.add(
                    o(
                        "receipt_no" to (rc.get("Receipt No")?.asString ?: ""),
                        "invoice_no" to (inv.get("Invoice No")?.asString ?: ""),
                        "amount" to apply,
                    ),
                )
                left -= apply
                inv.addProperty("Balance", f(bal - apply)) // temp for loop
            }
        }
        return manualAdjust(pairs, "Advance Adjusted", by)
    }

    fun upsertGuest(name: String, mobile: String, remarks: String = "", status: String = "Walk-in"): JsonObject {
        val want = mobile.filter { it.isDigit() }
        if (want.isNotBlank()) {
            for (el in db.array("guests")) {
                val g = el.asJsonObject
                if (g.get("Mobile")?.asString?.filter { it.isDigit() } == want) {
                    if (name.isNotBlank()) g.addProperty("Guest Name", name)
                    if (remarks.isNotBlank()) g.addProperty("Remarks", remarks)
                    db.touch(g)
                    val all = db.array("guests")
                    db.replaceArray("guests", all)
                    return g
                }
            }
        }
        val g = JsonObject().apply {
            addProperty("Guest ID", "G-${UUID.randomUUID().toString().take(8).uppercase()}")
            addProperty("Guest Name", name.ifBlank { if (want.isNotBlank()) "Guest $want" else "Guest" })
            addProperty("Mobile", want)
            addProperty("Status", status.ifBlank { "Walk-in" })
            addProperty("Remarks", remarks)
            addProperty("Created", db.todayDmy())
        }
        return db.append("guests", g)
    }

    fun updateGuest(id: String, name: String, mobile: String, status: String, remarks: String): JsonObject {
        val next = JsonArray()
        var found: JsonObject? = null
        for (el in db.array("guests")) {
            val g = el.asJsonObject
            if (g.get("Guest ID")?.asString == id) {
                if (name.isNotBlank()) g.addProperty("Guest Name", name)
                g.addProperty("Mobile", mobile.filter { it.isDigit() })
                if (status.isNotBlank()) g.addProperty("Status", status)
                g.addProperty("Remarks", remarks)
                db.touch(g)
                found = g
            }
            next.add(g)
        }
        if (found == null) throw IllegalArgumentException("Guest not found")
        db.replaceArray("guests", next)
        return found!!
    }

    fun lookupGuest(mobile: String): JsonObject? {
        val want = mobile.filter { it.isDigit() }
        if (want.isBlank()) return null
        return db.array("guests").map { it.asJsonObject }.firstOrNull {
            it.get("Mobile")?.asString?.filter { ch -> ch.isDigit() } == want
        }
    }

    fun guestLedger(guestId: String): JsonObject {
        val guest = db.array("guests").map { it.asJsonObject }
            .firstOrNull { it.get("Guest ID")?.asString == guestId }
            ?: throw IllegalArgumentException("Guest not found")
        val invoices = JsonArray()
        var due = 0.0
        for (el in db.array("invoices")) {
            val inv = el.asJsonObject
            if (inv.get("Guest ID")?.asString != guestId) continue
            if ((inv.get("Status")?.asString ?: "") == "Cancelled") continue
            invoices.add(inv)
            due += (inv.get("Balance")?.asString ?: "0").toDoubleOrNull() ?: 0.0
        }
        val receipts = JsonArray()
        var advance = 0.0
        for (el in db.array("receipts")) {
            val rc = el.asJsonObject
            if (rc.get("Guest ID")?.asString != guestId) continue
            receipts.add(rc)
            advance += (rc.get("Unadjusted")?.asString ?: "0").toDoubleOrNull() ?: 0.0
        }
        return o(
            "guest" to guest,
            "invoices" to invoices,
            "receipts" to receipts,
            "due" to f(due),
            "advance" to f(advance),
        )
    }

    fun upsertMenu(body: JsonObject): JsonObject {
        var code = str(body, "item_code").ifBlank { str(body, "Item Code") }
        if (code.isBlank()) code = nextMenuCode()
        val item = JsonObject().apply {
            addProperty("Item Code", code)
            addProperty("Category", str(body, "category").ifBlank { str(body, "Category") })
            addProperty("Item Name", str(body, "item_name").ifBlank { str(body, "Item Name") })
            addProperty("Rate", str(body, "rate").ifBlank { str(body, "Rate") }.ifBlank { "0" })
            addProperty("Tax Type", str(body, "tax_type").ifBlank { str(body, "Tax Type") }.ifBlank { "GST" })
            addProperty("Active", str(body, "active").ifBlank { str(body, "Active") }.ifBlank { "Yes" })
        }
        db.touch(item)
        val menu = db.readMenu()
        val next = JsonArray()
        var replaced = false
        for (el in menu) {
            val m = el.asJsonObject
            if (m.get("Item Code")?.asString == code) {
                next.add(item)
                replaced = true
            } else next.add(m)
        }
        if (!replaced) next.add(item)
        db.writeMenu(next)
        return item
    }

    fun deactivateMenu(code: String): Boolean {
        val menu = db.readMenu()
        var ok = false
        val next = JsonArray()
        for (el in menu) {
            val m = el.asJsonObject
            if (m.get("Item Code")?.asString == code) {
                m.addProperty("Active", "No")
                db.touch(m)
                ok = true
            }
            next.add(m)
        }
        if (ok) db.writeMenu(next)
        return ok
    }

    fun upsertUser(username: String, password: String, role: String): JsonObject {
        val users = db.array("users")
        val next = JsonArray()
        var found: JsonObject? = null
        for (el in users) {
            val u = el.asJsonObject
            if (u.get("Username")?.asString.equals(username, true)) {
                if (password.isNotBlank()) u.addProperty("Password", password)
                u.addProperty("Role", LocalDb.normalizeRole(role))
                u.addProperty("Active", "Yes")
                db.touch(u)
                found = u
            }
            next.add(u)
        }
        if (found == null) {
            found = JsonObject().apply {
                addProperty("Username", username)
                addProperty("Password", password)
                addProperty("Role", LocalDb.normalizeRole(role))
                addProperty("Active", "Yes")
                addProperty("Password Hash", "")
            }
            db.touch(found)
            next.add(found)
        }
        db.replaceArray("users", next)
        return found!!
    }

    fun upsertReference(name: String, pct: Double, mobile: String = ""): JsonObject {
        val refs = db.array("references")
        val next = JsonArray()
        var found: JsonObject? = null
        for (el in refs) {
            val r = el.asJsonObject
            val existing = r.get("Reference Name")?.asString ?: r.get("Name")?.asString
            if (existing.equals(name, true)) {
                r.addProperty("Reference Name", name)
                r.remove("Name")
                r.addProperty("Commission %", f(pct))
                if (mobile.isNotBlank()) r.addProperty("Mobile", mobile)
                db.touch(r)
                found = r
            }
            next.add(r)
        }
        if (found == null) {
            found = JsonObject().apply {
                addProperty("Reference Name", name)
                addProperty("Commission %", f(pct))
                addProperty("Mobile", mobile)
                addProperty("Active", "Yes")
            }
            db.touch(found)
            next.add(found)
        }
        db.replaceArray("references", next)
        return found!!
    }

    fun dashboard(from: String?, to: String?): JsonObject {
        var sales = 0.0
        var pending = 0.0
        var paid = 0.0
        var count = 0
        for (el in db.array("invoices")) {
            val inv = el.asJsonObject
            if ((inv.get("Status")?.asString ?: "") == "Cancelled") continue
            val d = inv.get("Date")?.asString ?: ""
            if (!from.isNullOrBlank() && d < from && !d.contains("-")) { /* skip loose */ }
            val grand = (inv.get("Grand Total")?.asString ?: "0").toDoubleOrNull() ?: 0.0
            val bal = (inv.get("Balance")?.asString ?: "0").toDoubleOrNull() ?: 0.0
            sales += grand
            pending += bal
            paid += grand - bal
            count++
        }
        return o(
            "invoice_count" to count,
            "sales" to f(sales),
            "collected" to f(paid),
            "pending" to f(pending),
            "kot_open" to db.array("kots").count {
                val st = it.asJsonObject.get("Status")?.asString ?: ""
                st !in listOf("Invoiced", "Cancelled")
            },
        )
    }

    // ---- helpers ----

    private fun appendInvoiceLines(invNo: String, lines: JsonArray) {
        val inv = findInvoice(invNo)
        val guestName = inv?.get("Guest Name")?.asString.orEmpty()
        val date = inv?.get("Date")?.asString?.ifBlank { null } ?: db.todayDmy()
        for (el in lines) {
            val l = el.asJsonObject
            val name = str(l, "item_name").ifBlank { str(l, "Item Name") }
            if (name.isBlank()) continue
            val qty = str(l, "qty").ifBlank { str(l, "Qty") }.ifBlank { "1" }
            val rate = str(l, "rate").ifBlank { str(l, "Rate") }.ifBlank { "0" }
            db.append(
                "invoice_items",
                JsonObject().apply {
                    addProperty("Invoice No", invNo)
                    addProperty("Date", date)
                    addProperty("Guest Name", guestName)
                    addProperty("Item Code", str(l, "item_code").ifBlank { str(l, "Item Code") })
                    addProperty("Item Name", name)
                    addProperty("Category", str(l, "category").ifBlank { str(l, "Category") })
                    addProperty("Qty", qty)
                    addProperty("Rate", rate)
                    addProperty("Amount", f((qty.toDoubleOrNull() ?: 0.0) * (rate.toDoubleOrNull() ?: 0.0)))
                    addProperty("Tax Type", str(l, "tax_type").ifBlank { str(l, "Tax Type") }.ifBlank { "GST" })
                    addProperty("Status", "Active")
                },
            )
        }
    }

    private fun maybeSettle(invNo: String, body: JsonObject, by: String, grand: String) {
        val settle = str(body, "settle")
        val payment = body.getAsJsonObject("payment")
        if (settle == "pay_now" && payment != null) {
            createReceipt(
                JsonObject().apply {
                    addProperty("guest_id", str(body, "guest_id"))
                    addProperty("guest_name", str(body, "guest_name"))
                    addProperty("type", "Bill Payment")
                    add("invoice_nos", JsonArray().also { it.add(invNo) })
                    add("payment", payment)
                },
                by,
            )
        } else if (settle == "adjust_advance") {
            val gid = str(body, "guest_id")
            if (gid.isNotBlank()) autoAdjust(gid, by)
        }
    }

    private fun applyPayment(invNo: String, rcNo: String, amount: Double, method: String, by: String) {
        val invRow = findInvoice(invNo)
        val guestName = invRow?.get("Guest Name")?.asString.orEmpty()
        db.append(
            "adjustments",
            JsonObject().apply {
                addProperty("Adj ID", "A-${UUID.randomUUID().toString().take(8)}")
                addProperty("Date", db.todayDmy())
                addProperty("Receipt No", rcNo)
                addProperty("Invoice No", invNo)
                addProperty("Guest Name", guestName)
                addProperty("Amount", f(amount))
                addProperty("Method", method)
                addProperty("By", by)
                addProperty("Created By", by)
            },
        )
        // Always recompute + bump Updated At so Sheet LWW keeps Paid/Balance
        refreshInvoiceSettlement(invNo)
    }

    /** Recompute Paid/Balance/Payment Status from adjustments (PC parity). */
    private fun refreshInvoiceSettlement(invNo: String) {
        val next = JsonArray()
        for (el in db.array("invoices")) {
            val inv = el.asJsonObject
            if (inv.get("Invoice No")?.asString == invNo) {
                applySettlementFields(inv)
                db.touch(inv)
            }
            next.add(inv)
        }
        db.replaceArray("invoices", next)
    }

    private fun applySettlementFields(inv: JsonObject) {
        if ((inv.get("Status")?.asString ?: "") == "Cancelled") {
            inv.addProperty("Paid/Adjusted", "0.00")
            inv.addProperty("Paid / Adjusted", "0.00")
            inv.addProperty("Balance", "0.00")
            inv.addProperty("Payment Status", "Cancelled")
            return
        }
        val invNo = inv.get("Invoice No")?.asString.orEmpty()
        val paid = invoicePaid(invNo)
        val grand = (inv.get("Grand Total")?.asString ?: "0").toDoubleOrNull() ?: 0.0
        val bal = (grand - paid).coerceAtLeast(0.0)
        inv.addProperty("Paid/Adjusted", f(paid))
        inv.addProperty("Paid / Adjusted", f(paid))
        inv.addProperty("Balance", f(bal))
        inv.addProperty(
            "Payment Status",
            when {
                bal <= 0.009 -> "Paid"
                paid > 0.009 -> "Partly Paid"
                else -> "Pending"
            },
        )
    }

    private fun invoicePaid(invNo: String): Double {
        var sum = 0.0
        for (el in db.array("adjustments")) {
            val a = el.asJsonObject
            if (a.get("Invoice No")?.asString == invNo) {
                sum += (a.get("Amount")?.asString ?: "0").toDoubleOrNull() ?: 0.0
            }
        }
        return sum
    }

    fun findInvoice(no: String) =
        db.array("invoices").map { it.asJsonObject }.firstOrNull { it.get("Invoice No")?.asString == no }

    fun findReceipt(no: String) =
        db.array("receipts").map { it.asJsonObject }.firstOrNull { it.get("Receipt No")?.asString == no }

    /** Plain-text bill for WhatsApp share (installed app). */
    fun whatsAppBillText(invNo: String): JsonObject {
        val detail = getInvoiceDetail(invNo)
        val inv = detail.getAsJsonObject("invoice")
        val items = detail.getAsJsonArray("items")
        val s = db.readSettings()
        val biz = s.get("Business Name")?.asString?.ifBlank { null }
            ?: s.get("Bill Title")?.asString
            ?: "Samlaun"
        val sb = StringBuilder()
        sb.appendLine("*$biz*")
        val title = s.get("Bill Title")?.asString.orEmpty()
        if (title.isNotBlank() && title != biz) sb.appendLine(title)
        sb.appendLine("Bill No: *$invNo*")
        sb.appendLine("Date: ${str(inv, "Date")}${str(inv, "Time").let { if (it.isBlank()) "" else " $it" }}")
        val party = str(inv, "Guest Name")
        if (party.isNotBlank()) sb.appendLine("Party: $party")
        val mobile = str(inv, "Mobile")
        if (mobile.isNotBlank()) sb.appendLine("Phone: $mobile")
        sb.appendLine("----------")
        var i = 1
        for (el in items) {
            val it = el.asJsonObject
            val name = str(it, "Item Name")
            if (name.isBlank()) continue
            val qty = str(it, "Qty").ifBlank { "1" }
            val amt = money(str(it, "Amount"))
            sb.appendLine("$i. $name x$qty = $amt")
            i++
        }
        sb.appendLine("----------")
        val food = str(inv, "Food Sub").ifBlank { str(inv, "Sub Total (GST Items)") }
        if (food.isNotBlank()) sb.appendLine("Sub Total: ${money(food)}")
        val disc = str(inv, "Discount Amt")
        if ((disc.toDoubleOrNull() ?: 0.0) > 0) {
            val pct = str(inv, "Discount %")
            sb.appendLine(if (pct.isNotBlank()) "Discount (@ $pct%): ${money(disc)}" else "Discount: ${money(disc)}")
        }
        val cgst = str(inv, "CGST")
        val sgst = str(inv, "SGST")
        if (cgst.isNotBlank()) sb.appendLine("CGST: ${money(cgst)}")
        if (sgst.isNotBlank()) sb.appendLine("SGST: ${money(sgst)}")
        val ro = str(inv, "Round Off")
        if (kotlin.math.abs(ro.toDoubleOrNull() ?: 0.0) > 0.0001) {
            sb.appendLine("Round Off: ${money(ro)}")
        }
        sb.appendLine("*Grand Total: ${money(str(inv, "Grand Total"))}*")
        val bal = str(inv, "Balance")
        if ((bal.toDoubleOrNull() ?: 0.0) > 0.009) {
            sb.appendLine("Balance: ${money(bal)}")
        }
        val status = str(inv, "Payment Status")
        if (status.isNotBlank()) sb.appendLine("Status: $status")
        sb.appendLine("----------")
        sb.appendLine(s.get("Footer")?.asString?.ifBlank { null } ?: "Thank You, Please Visit Again")
        return o(
            "invoice_no" to invNo,
            "mobile" to mobile,
            "text" to sb.toString().trim(),
        )
    }

    private fun money(raw: String): String {
        val v = raw.toDoubleOrNull() ?: return raw.ifBlank { "0.00" }
        return "%.2f".format(v)
    }

    private fun updateReceiptUnadjusted(rcNo: String, left: Double) {
        val next = JsonArray()
        for (el in db.array("receipts")) {
            val rc = el.asJsonObject
            if (rc.get("Receipt No")?.asString == rcNo) {
                val total = (rc.get("Total")?.asString ?: "0").toDoubleOrNull() ?: 0.0
                val unadj = left.coerceAtLeast(0.0)
                rc.addProperty("Unadjusted", f(unadj))
                rc.addProperty("Adjusted", f((total - unadj).coerceAtLeast(0.0)))
                db.touch(rc)
            }
            next.add(rc)
        }
        db.replaceArray("receipts", next)
    }

    private fun nextReceiptNo(): String =
        db.nextNo("Receipt Prefix", "receipts", "Receipt No")

    private fun nextMenuCode(): String {
        var maxN = 0
        for (el in db.readMenu()) {
            val code = el.asJsonObject.get("Item Code")?.asString ?: continue
            val n = code.filter { it.isDigit() }.toIntOrNull() ?: continue
            if (n > maxN) maxN = n
        }
        return "IT%03d".format(maxN + 1)
    }

    private fun num(o: JsonObject, key: String) =
        o.get(key)?.asString?.toDoubleOrNull()
            ?: o.get(key)?.asDouble
            ?: 0.0

    private fun optNum(o: JsonObject, key: String): Double {
        if (!o.has(key) || o.get(key).isJsonNull) return 0.0
        return try {
            o.get(key).asDouble
        } catch (_: Exception) {
            o.get(key).asString.toDoubleOrNull() ?: 0.0
        }
    }

    private fun str(o: JsonObject, key: String) =
        try {
            o.get(key)?.asString?.trim().orEmpty()
        } catch (_: Exception) {
            ""
        }

    /** Persist bill totals under both local aliases and Sheet column names. */
    private fun applyTotals(inv: JsonObject, totals: JsonObject) {
        val food = totals.get("food_sub").asString
        val mrp = totals.get("mrp_sub").asString
        val discAmt = totals.get("discount_amt").asString
        val discPct = totals.get("discount_pct").asString
        val taxable = totals.get("taxable").asString
        inv.addProperty("Discount %", if ((discPct.toDoubleOrNull() ?: 0.0) > 0) discPct else "")
        inv.addProperty("Discount Amt", discAmt)
        inv.addProperty("Food Sub", food)
        inv.addProperty("Sub Total (GST Items)", food)
        inv.addProperty("Sub Total (MRP Items)", mrp)
        inv.addProperty("Taxable", taxable)
        inv.addProperty("Taxable Value", taxable)
        inv.addProperty("CGST", totals.get("cgst").asString)
        inv.addProperty("SGST", totals.get("sgst").asString)
        inv.addProperty("Round Off", totals.get("round_off").asString)
        inv.addProperty("Total Qty", totals.get("total_qty").asString)
        inv.addProperty("Commission %", totals.get("commission_pct").asString)
        inv.addProperty("Commission Amt", totals.get("commission_amt").asString)
    }

    private fun f(v: Double) = "%.2f".format(v)
    private fun round2(v: Double) = round(v * 100.0) / 100.0
    /** Nearest whole rupee (half-up for positive amounts). */
    private fun roundRupee(v: Double) = round(v).toDouble()

    private fun o(vararg pairs: Pair<String, Any?>): JsonObject {
        val obj = JsonObject()
        for ((k, v) in pairs) {
            when (v) {
                null -> obj.add(k, null)
                is String -> obj.addProperty(k, v)
                is Number -> obj.addProperty(k, v)
                is Boolean -> obj.addProperty(k, v)
                is JsonObject -> obj.add(k, v)
                is JsonArray -> obj.add(k, v)
                else -> obj.addProperty(k, v.toString())
            }
        }
        return obj
    }
}
