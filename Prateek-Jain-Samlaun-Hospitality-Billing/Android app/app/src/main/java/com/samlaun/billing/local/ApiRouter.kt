package com.samlaun.billing.local

import com.google.gson.JsonArray
import com.google.gson.JsonObject
import com.google.gson.JsonParser
import fi.iki.elonen.NanoHTTPD
import fi.iki.elonen.NanoHTTPD.IHTTPSession
import fi.iki.elonen.NanoHTTPD.Method
import fi.iki.elonen.NanoHTTPD.Response
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale
/** Routes on-device /api paths for the local billing server. */
class ApiRouter(private val db: LocalDb) {
    private val billing = LocalBilling(db)

    fun handle(session: IHTTPSession, path: String, method: Method, body: String, auth: String?): Response {
        // CORS preflight
        if (method == Method.OPTIONS) {
            return NanoHTTPD.newFixedLengthResponse(Response.Status.OK, "text/plain", "").also { cors(it) }
        }

        fun user(): Pair<String, String>? {
            db.userFromAuth(auth)?.let { return it }
            // Print pages open via navigation (no Authorization header) — allow token query.
            val qToken = qp(session, "access_token")
            if (!qToken.isNullOrBlank()) return db.userFromAuth("Bearer $qToken")
            return null
        }
        fun needUser(): Pair<String, String> =
            user() ?: throw ApiEx(401, "Not authenticated")

        fun needRole(vararg roles: String): Pair<String, String> {
            val u = needUser()
            if (u.second != "admin" && u.second !in roles) throw ApiEx(403, "Insufficient permissions")
            return u
        }

        return try {
            when {
                path == "/auth/login" && method == Method.POST -> {
                    val o = parse(body)
                    json(db.login(str(o, "username"), str(o, "password")) ?: throw ApiEx(401, "Invalid credentials"))
                }
                path == "/auth/me" && method == Method.GET -> {
                    val u = needUser()
                    json(obj("username" to u.first, "role" to u.second, "active" to true))
                }

                path == "/menu" && method == Method.GET -> {
                    needUser()
                    val activeOnly = qp(session, "active_only") != "false"
                    val all = db.readMenu()
                    if (!activeOnly) return json(all)
                    val out = JsonArray()
                    for (el in all) {
                        val a = el.asJsonObject.get("Active")?.asString ?: "Yes"
                        if (a.equals("Yes", true) || a.equals("Y", true)) out.add(el)
                    }
                    json(out)
                }
                path == "/menu" && method == Method.POST -> {
                    needRole("admin")
                    json(writeAndMirror { billing.upsertMenu(parse(body)) })
                }
                path.startsWith("/menu/") && method == Method.PATCH -> {
                    needRole("admin")
                    val code = path.removePrefix("/menu/")
                    val o = parse(body)
                    o.addProperty("item_code", code)
                    json(writeAndMirror { billing.upsertMenu(o) })
                }
                path.startsWith("/menu/") && method == Method.DELETE -> {
                    needRole("admin")
                    val code = path.removePrefix("/menu/")
                    if (!billing.deactivateMenu(code)) throw ApiEx(404, "Item not found")
                    json(writeAndMirror { obj("ok" to true, "item_code" to code) })
                }
                path == "/menu/reload-seed" && method == Method.POST -> {
                    needRole("admin")
                    // re-copy from assets is handled at app level; here just return count
                    json(obj("count" to db.readMenu().size(), "message" to "Menu already seeded on device"))
                }

                path == "/settings" && method == Method.GET -> {
                    needUser(); json(db.readSettings())
                }
                path == "/settings" && method == Method.PUT -> {
                    needRole("admin")
                    val prev = db.readSettings()
                    val prevUrl = prev.get("GAS WebApp URL")?.asString?.trim().orEmpty()
                    val prevSecret = prev.get("SYNC_SECRET")?.asString?.trim().orEmpty()
                    val cur = db.readSettings()
                    for ((k, v) in parse(body).entrySet()) {
                        if (k.startsWith("_Sync")) continue // phone-managed
                        cur.add(k, v)
                    }
                    db.writeSettings(cur)
                    val url = cur.get("GAS WebApp URL")?.asString?.trim().orEmpty()
                    val secret = cur.get("SYNC_SECRET")?.asString?.trim().orEmpty()
                    val credsChanged = url != prevUrl || secret != prevSecret
                    if (url.isNotBlank() && secret.isNotBlank() && (credsChanged || !db.isSyncBootstrapped())) {
                        // New join / reconfigure: pull Sheet into phone FIRST, never push empty seed
                        db.setSyncBootstrapped(false)
                        SheetSync.bootstrapAsync(db)
                    } else if (url.isNotBlank() && secret.isNotBlank()) {
                        SheetSync.maybePushAsync(db)
                    }
                    json(cur)
                }

                path == "/kots" && method == Method.GET -> {
                    needUser()
                    json(listKots(qp(session, "active_only") == "true"))
                }
                path == "/kots" && method == Method.POST -> {
                    val u = needRole("admin", "cashier", "staff", "kot", "waiter")
                    json(writeAndMirror { createKot(parse(body), u.first) })
                }
                path == "/kots/invoice" && method == Method.POST -> {
                    val u = needRole("admin", "cashier", "staff", "kot", "waiter")
                    json(writeAndMirror { invoiceFromKots(parse(body), u.first) })
                }
                path.matches(Regex("""/kots/.+/status""")) && method == Method.POST -> {
                    val u = needRole("admin", "cashier", "staff", "kot", "waiter")
                    val kotNo = path.removePrefix("/kots/").removeSuffix("/status")
                    val want = str(parse(body), "status")
                    if (want.contains("Ready", true)) {
                        json(writeAndMirror {
                            invoiceFromKots(obj("kot_nos" to JsonArray().also { it.add(kotNo) }), u.first)
                        })
                    } else json(writeAndMirror { updateKotStatus(kotNo, want, u.first) })
                }
                path.startsWith("/kots/") && method == Method.GET -> {
                    needUser()
                    json(getKot(path.removePrefix("/kots/")))
                }
                path.startsWith("/kots/") && method == Method.PUT -> {
                    val u = needRole("admin", "cashier", "staff", "kot", "waiter")
                    json(writeAndMirror { replaceKot(path.removePrefix("/kots/"), parse(body), u.first) })
                }

                path == "/invoices/preview" && method == Method.POST -> {
                    needUser(); json(billing.preview(parse(body)))
                }
                path == "/invoices" && method == Method.GET -> {
                    needUser(); json(db.array("invoices"))
                }
                path == "/invoices" && method == Method.POST -> {
                    val u = needRole("admin", "cashier", "staff")
                    json(writeAndMirror { billing.createInvoice(parse(body), u.first) })
                }
                path.matches(Regex("""/invoices/.+/pdf""")) && method == Method.GET -> {
                    needUser()
                    val no = path.removePrefix("/invoices/").removeSuffix("/pdf")
                    html(PrintDocs.invoiceHtml(db, no))
                }
                path.matches(Regex("""/invoices/.+/whatsapp""")) && method == Method.GET -> {
                    needUser()
                    val no = path.removePrefix("/invoices/").removeSuffix("/whatsapp")
                    json(billing.whatsAppBillText(no))
                }
                path.matches(Regex("""/invoices/.+/cancel""")) && method == Method.POST -> {
                    val u = needRole("admin")
                    val no = path.removePrefix("/invoices/").removeSuffix("/cancel")
                    json(
                        writeAndMirror {
                            billing.cancelInvoice(no, str(parse(body), "reason").ifBlank { "Cancelled" }, u.first)
                        },
                    )
                }
                path.matches(Regex("""/invoices/.+/guest""")) && (method == Method.PATCH || method == Method.POST) -> {
                    needUser()
                    val no = path.removePrefix("/invoices/").removeSuffix("/guest")
                    val o = parse(body)
                    json(
                        writeAndMirror {
                            billing.patchInvoiceGuest(
                                no,
                                str(o, "guest_name"),
                                str(o, "guest_id"),
                                str(o, "mobile"),
                            )
                        },
                    )
                }
                path.startsWith("/invoices/") && method == Method.PUT -> {
                    val u = needRole("admin", "cashier", "staff")
                    json(writeAndMirror { billing.updateInvoice(path.removePrefix("/invoices/"), parse(body), u.first) })
                }
                path.startsWith("/invoices/") && method == Method.GET -> {
                    needUser()
                    json(billing.getInvoiceDetail(path.removePrefix("/invoices/")))
                }

                path == "/receipts" && method == Method.GET -> {
                    needUser()
                    var rows = db.array("receipts").map { it.asJsonObject }
                    if (qp(session, "unadjusted_only") == "true") {
                        rows = rows.filter { ((it.get("Unadjusted")?.asString ?: "0").toDoubleOrNull() ?: 0.0) > 0 }
                    }
                    val type = qp(session, "type")
                    if (!type.isNullOrBlank()) rows = rows.filter { (it.get("Type")?.asString ?: "").equals(type, true) }
                    val out = JsonArray(); rows.forEach { out.add(it) }
                    json(out)
                }
                path == "/receipts" && method == Method.POST -> {
                    val u = needUser()
                    json(writeAndMirror { billing.createReceipt(parse(body), u.first) })
                }
                path.matches(Regex("""/receipts/.+/pdf""")) && method == Method.GET -> {
                    needUser()
                    val no = path.removePrefix("/receipts/").removeSuffix("/pdf")
                    html(PrintDocs.receiptHtml(db, no))
                }

                path == "/adjustments" && method == Method.GET -> {
                    needUser(); json(db.array("adjustments"))
                }
                path == "/adjustments/manual" && method == Method.POST -> {
                    val u = needUser()
                    val o = parse(body)
                    json(
                        writeAndMirror {
                            billing.manualAdjust(o.getAsJsonArray("pairs") ?: JsonArray(), str(o, "method"), u.first)
                        },
                    )
                }
                path == "/adjustments/auto" && method == Method.POST -> {
                    val u = needUser()
                    json(writeAndMirror { billing.autoAdjust(str(parse(body), "guest_id"), u.first) })
                }

                path == "/guests/lookup" && method == Method.GET -> {
                    needUser()
                    val g = billing.lookupGuest(qp(session, "mobile") ?: "")
                    if (g == null) NanoHTTPD.newFixedLengthResponse(Response.Status.OK, "application/json", "null").also { cors(it) }
                    else json(g)
                }
                path == "/guests/upsert" && method == Method.POST -> {
                    needUser()
                    val o = parse(body)
                    json(
                        writeAndMirror {
                            billing.upsertGuest(
                                str(o, "guest_name"),
                                str(o, "mobile"),
                                str(o, "remarks"),
                                str(o, "status").ifBlank { "Walk-in" },
                            )
                        },
                    )
                }
                path == "/guests" && method == Method.GET -> {
                    needUser()
                    val status = qp(session, "status")
                    val rows = db.array("guests").map { it.asJsonObject }
                        .filter { status.isNullOrBlank() || (it.get("Status")?.asString ?: "").equals(status, true) }
                    val out = JsonArray(); rows.forEach { out.add(it) }
                    json(out)
                }
                path == "/guests" && method == Method.POST -> {
                    needUser()
                    val o = parse(body)
                    json(
                        writeAndMirror {
                            billing.upsertGuest(
                                str(o, "guest_name"),
                                str(o, "mobile"),
                                str(o, "remarks"),
                                str(o, "status").ifBlank { "Walk-in" },
                            )
                        },
                    )
                }
                path.matches(Regex("""/guests/.+/ledger""")) && method == Method.GET -> {
                    needUser()
                    json(billing.guestLedger(path.removePrefix("/guests/").removeSuffix("/ledger")))
                }
                path.matches(Regex("""/guests/.+/checkout""")) && method == Method.POST -> {
                    val u = needUser()
                    val gid = path.removePrefix("/guests/").removeSuffix("/checkout")
                    json(
                        writeAndMirror {
                            billing.autoAdjust(gid, u.first)
                            billing.guestLedger(gid)
                        },
                    )
                }
                path.startsWith("/guests/") && method == Method.PATCH -> {
                    needUser()
                    val id = path.removePrefix("/guests/")
                    val o = parse(body)
                    json(
                        writeAndMirror {
                            billing.updateGuest(
                                id,
                                str(o, "guest_name"),
                                str(o, "mobile"),
                                str(o, "status"),
                                str(o, "remarks"),
                            )
                        },
                    )
                }

                path == "/references" && method == Method.GET -> {
                    needUser(); json(db.array("references"))
                }
                path == "/references" && method == Method.POST -> {
                    needUser()
                    val o = parse(body)
                    json(
                        writeAndMirror {
                            billing.upsertReference(str(o, "name"), optNum(o, "commission_pct"), str(o, "mobile"))
                        },
                    )
                }

                path == "/dashboard" && method == Method.GET -> {
                    needUser()
                    json(billing.dashboard(qp(session, "from"), qp(session, "to")))
                }

                path == "/admin/users" && method == Method.GET -> {
                    needRole("admin")
                    val out = JsonArray()
                    for (row in db.listUsers()) {
                        out.add(
                            obj(
                                "username" to (row.get("Username")?.asString ?: ""),
                                "role" to (row.get("Role")?.asString ?: ""),
                                "active" to true,
                            ),
                        )
                    }
                    json(out)
                }
                path == "/admin/users" && method == Method.POST -> {
                    needRole("admin")
                    val o = parse(body)
                    json(writeAndMirror { billing.upsertUser(str(o, "username"), str(o, "password"), str(o, "role")) })
                }

                path == "/sheets/status" && method == Method.GET -> {
                    needUser()
                    val s = db.readSettings()
                    val url = s.get("GAS WebApp URL")?.asString?.trim().orEmpty()
                    val secret = s.get("SYNC_SECRET")?.asString?.trim().orEmpty()
                    val gasOk = url.isNotBlank() && secret.isNotBlank()
                    json(
                        obj(
                            "spreadsheet_id" to "",
                            "url" to "",
                            "credentials_ok" to gasOk,
                            "mirror_enabled" to gasOk,
                            "method" to if (gasOk) "Apps Script web app" else "Not configured",
                            "gas_webapp_ok" to gasOk,
                            "gas_webapp_url" to if (gasOk) url else "",
                            "service_account_email" to "",
                            "configured" to gasOk,
                            "mode" to "mobile-local",
                            "gas" to gasOk,
                            "hint" to if (gasOk) {
                                "Auto-sync every ~20s while the app is open (push+pull). Also syncs ~1.5s after each save."
                            } else {
                                "Set GAS WebApp URL + SYNC_SECRET in Settings (same values as PC .env)."
                            },
                            "message" to if (gasOk) "Sheet sync ready" else "Set GAS WebApp URL + SYNC_SECRET in Settings",
                        ),
                    )
                }
                path == "/sheets/pull" && method == Method.POST -> {
                    needUser()
                    val res = SheetSync.pullExclusive(db)
                    if (res.get("ok")?.asBoolean != true) {
                        throw ApiEx(502, res.get("detail")?.asString ?: "Sheet pull failed")
                    }
                    json(res)
                }
                path == "/sheets/sync" && method == Method.POST -> {
                    needUser()
                    val res = SheetSync.pushExclusive(db)
                    if (res.get("ok")?.asBoolean != true) {
                        throw ApiEx(502, res.get("detail")?.asString ?: "Sheet upload failed")
                    }
                    json(res)
                }
                path == "/sheets/unlock" && method == Method.POST -> {
                    needUser(); json(obj("ok" to true))
                }

                path == "/print/thermal" && method == Method.POST -> {
                    needUser()
                    val o = parse(body)
                    val kind = str(o, "kind").lowercase()
                    val id = str(o, "id")
                    if (id.isBlank()) throw ApiEx(400, "id required")
                    val s = db.readSettings()
                    val host = s.get("Thermal Printer IP")?.asString?.trim().orEmpty()
                    val port = s.get("Thermal Printer Port")?.asString?.toIntOrNull() ?: 9100
                    val bytes = when (kind) {
                        "invoice" -> ThermalEscPos.invoice(db, id)
                        "receipt" -> ThermalEscPos.receipt(db, id)
                        else -> throw ApiEx(400, "kind must be invoice or receipt")
                    }
                    try {
                        ThermalEscPos.sendToPrinter(host, port, bytes)
                        json(obj("ok" to true, "printer" to host, "port" to port))
                    } catch (e: Exception) {
                        throw ApiEx(502, e.message ?: "Printer unreachable")
                    }
                }

                path == "/refunds" && method == Method.POST -> {
                    // Refund stored as Type=Refund with signed totals (abs amount in API)
                    val u = needUser()
                    val o = parse(body)
                    val amt = kotlin.math.abs(optNum(o, "amount"))
                    if (amt <= 0) throw ApiEx(400, "Refund amount required")
                    val mode = str(o, "mode").ifBlank { "Cash" }
                    val isCash = mode.equals("Cash", true)
                    json(
                        writeAndMirror {
                            billing.createReceipt(
                                JsonObject().apply {
                                    addProperty("guest_id", str(o, "guest_id"))
                                    addProperty("guest_name", str(o, "guest_name"))
                                    addProperty("type", "Refund")
                                    add(
                                        "payment",
                                        JsonObject().apply {
                                            addProperty("mode", mode)
                                            addProperty("amount", amt)
                                            addProperty("cash", if (isCash) amt else 0)
                                            addProperty("bank", if (isCash) 0 else amt)
                                            addProperty("remarks", str(o, "remarks"))
                                        },
                                    )
                                },
                                u.first,
                            )
                        },
                    )
                }

                else -> throw ApiEx(404, "Not found: $path")
            }
        } catch (e: ApiEx) {
            jsonError(e.code, e.message ?: "error")
        } catch (e: IllegalArgumentException) {
            jsonError(400, e.message ?: "bad request")
        } catch (e: Exception) {
            jsonError(500, e.message ?: "error")
        }
    }

    // ---- KOT helpers ----

    private fun listKots(activeOnly: Boolean): JsonArray {
        val out = JsonArray()
        for (el in db.array("kots")) {
            val k = el.asJsonObject
            val st = k.get("Status")?.asString ?: ""
            if (activeOnly && st in listOf("Invoiced", "Cancelled")) continue
            val copy = k.deepCopy()
            val items = db.array("kot_items").map { it.asJsonObject }
                .filter { it.get("KOT No")?.asString == k.get("KOT No")?.asString }
            var amt = 0.0
            for (it in items) {
                amt += (it.get("Amount")?.asString?.toDoubleOrNull()
                    ?: ((it.get("Qty")?.asString?.toDoubleOrNull() ?: 0.0) *
                        (it.get("Rate")?.asString?.toDoubleOrNull() ?: 0.0)))
            }
            copy.addProperty("amount", "%.2f".format(amt))
            copy.addProperty("item_count", items.size)
            out.add(copy)
        }
        return out
    }

    private fun createKot(body: JsonObject, by: String): JsonObject {
        val station = db.stationTag()
        val needle = "KOT-$station-"
        var max = 0
        for (el in db.array("kots")) {
            val no = el.asJsonObject.get("KOT No")?.asString ?: continue
            if (!no.startsWith(needle)) continue
            val n = no.substringAfterLast("-").toIntOrNull() ?: continue
            if (n > max) max = n
        }
        val kotNo = "KOT-%s-%04d".format(station, max + 1)
        val guestName = str(body, "guest_name").ifBlank { str(body, "Guest Name") }
        val guestId = str(body, "guest_id").ifBlank { str(body, "Guest ID") }
        val roomNo = str(body, "room_no").ifBlank { str(body, "Room No") }
        val tableNo = str(body, "table_no").ifBlank { str(body, "Table No") }
        val mobile = str(body, "mobile").ifBlank { str(body, "Mobile") }
        val date = db.todayDmy()
        val kot = JsonObject().apply {
            addProperty("KOT No", kotNo)
            addProperty("Date", date)
            addProperty("Time", SimpleDateFormat("HH:mm", Locale.US).format(Date()))
            addProperty("Guest ID", guestId)
            addProperty("Guest Name", guestName)
            addProperty("Room No", roomNo)
            addProperty("Table No", tableNo)
            addProperty("Mobile", mobile)
            addProperty("Status", str(body, "status").ifBlank { "Pending" })
            addProperty("Station", station)
            addProperty("Created By", by)
        }
        db.append("kots", kot)
        val lines = body.getAsJsonArray("lines") ?: body.getAsJsonArray("items") ?: JsonArray()
        for (el in lines) {
            val l = el.asJsonObject
            val name = str(l, "item_name").ifBlank { str(l, "Item Name") }
            if (name.isBlank()) continue
            val qty = str(l, "qty").ifBlank { "1" }
            val rate = str(l, "rate").ifBlank { "0" }
            db.append(
                "kot_items",
                JsonObject().apply {
                    addProperty("KOT No", kotNo)
                    addProperty("Date", date)
                    addProperty("Guest Name", guestName)
                    addProperty("Item Code", str(l, "item_code").ifBlank { str(l, "Item Code") })
                    addProperty("Item Name", name)
                    addProperty("Category", str(l, "category").ifBlank { str(l, "Category") })
                    addProperty("Qty", qty)
                    addProperty("Rate", rate)
                    addProperty("Amount", "%.2f".format((qty.toDoubleOrNull() ?: 0.0) * (rate.toDoubleOrNull() ?: 0.0)))
                    addProperty("Tax Type", str(l, "tax_type").ifBlank { str(l, "Tax Type") }.ifBlank { "GST" })
                    addProperty("Status", "Pending")
                },
            )
        }
        return getKot(kotNo)
    }

    private fun getKot(kotNo: String): JsonObject {
        val k = db.array("kots").map { it.asJsonObject }
            .firstOrNull { it.get("KOT No")?.asString == kotNo }
            ?: throw ApiEx(404, "KOT not found")
        val items = JsonArray()
        db.array("kot_items").map { it.asJsonObject }
            .filter { it.get("KOT No")?.asString == kotNo }
            .forEach { items.add(it) }
        val out = k.deepCopy()
        out.add("items", items)
        return out
    }

    private fun replaceKot(kotNo: String, body: JsonObject, by: String): JsonObject {
        val next = JsonArray()
        var found = false
        for (el in db.array("kots")) {
            val k = el.asJsonObject
            if (k.get("KOT No")?.asString == kotNo) {
                k.addProperty("Guest Name", str(body, "guest_name").ifBlank { k.get("Guest Name")?.asString ?: "" })
                k.addProperty("Mobile", str(body, "mobile").ifBlank { k.get("Mobile")?.asString ?: "" })
                if (body.has("status")) k.addProperty("Status", str(body, "status"))
                k.addProperty("Updated By", by)
                db.touch(k)
                found = true
            }
            next.add(k)
        }
        if (!found) throw ApiEx(404, "KOT not found")
        db.replaceArray("kots", next)
        val keep = JsonArray()
        for (el in db.array("kot_items")) {
            if (el.asJsonObject.get("KOT No")?.asString != kotNo) keep.add(el)
        }
        db.replaceArray("kot_items", keep)
        val kot = getKot(kotNo)
        val guestName = kot.get("Guest Name")?.asString.orEmpty()
        val date = kot.get("Date")?.asString?.ifBlank { null } ?: db.todayDmy()
        val lines = body.getAsJsonArray("lines") ?: JsonArray()
        for (el in lines) {
            val l = el.asJsonObject
            val name = str(l, "item_name")
            if (name.isBlank()) continue
            val qty = str(l, "qty").ifBlank { "1" }
            val rate = str(l, "rate").ifBlank { "0" }
            db.append(
                "kot_items",
                JsonObject().apply {
                    addProperty("KOT No", kotNo)
                    addProperty("Date", date)
                    addProperty("Guest Name", guestName)
                    addProperty("Item Code", str(l, "item_code").ifBlank { str(l, "Item Code") })
                    addProperty("Item Name", name)
                    addProperty("Category", str(l, "category").ifBlank { str(l, "Category") })
                    addProperty("Qty", qty)
                    addProperty("Rate", rate)
                    addProperty("Amount", "%.2f".format((qty.toDoubleOrNull() ?: 0.0) * (rate.toDoubleOrNull() ?: 0.0)))
                    addProperty("Tax Type", str(l, "tax_type").ifBlank { str(l, "Tax Type") }.ifBlank { "GST" })
                    addProperty("Status", "Pending")
                },
            )
        }
        return getKot(kotNo)
    }

    private fun updateKotStatus(kotNo: String, status: String, by: String): JsonObject {
        val next = JsonArray()
        var found: JsonObject? = null
        for (el in db.array("kots")) {
            val k = el.asJsonObject
            if (k.get("KOT No")?.asString == kotNo) {
                k.addProperty("Status", status)
                k.addProperty("Updated By", by)
                db.touch(k)
                found = k
            }
            next.add(k)
        }
        db.replaceArray("kots", next)
        return found ?: throw ApiEx(404, "KOT not found")
    }

    private fun invoiceFromKots(body: JsonObject, by: String): JsonObject {
        val nos = body.getAsJsonArray("kot_nos") ?: JsonArray()
        val lines = JsonArray()
        var guest = ""
        var guestId = ""
        var mobile = ""
        var room = ""
        val kotNos = mutableListOf<String>()
        for (el in nos) {
            val no = el.asString
            if (no.isBlank()) continue
            kotNos.add(no)
            val detail = getKot(no)
            guest = guest.ifBlank { detail.get("Guest Name")?.asString ?: "" }
            guestId = guestId.ifBlank { detail.get("Guest ID")?.asString ?: "" }
            mobile = mobile.ifBlank { detail.get("Mobile")?.asString ?: "" }
            room = room.ifBlank { detail.get("Room No")?.asString ?: "" }
            for (it in detail.getAsJsonArray("items")) {
                val row = it.asJsonObject
                lines.add(
                    JsonObject().apply {
                        addProperty("item_code", row.get("Item Code")?.asString ?: "")
                        addProperty("item_name", row.get("Item Name")?.asString ?: "")
                        addProperty("category", row.get("Category")?.asString ?: "")
                        addProperty("qty", row.get("Qty")?.asString ?: "1")
                        addProperty("rate", row.get("Rate")?.asString ?: "0")
                        addProperty("tax_type", row.get("Tax Type")?.asString ?: "GST")
                    },
                )
            }
        }
        val created = billing.createInvoice(
            JsonObject().apply {
                addProperty("guest_id", guestId)
                addProperty("guest_name", guest)
                addProperty("mobile", mobile)
                addProperty("room_no", room)
                add("lines", lines)
                addProperty("settle", "pending")
            },
            by,
        )
        val invNo = created.get("invoice_no")?.asString.orEmpty()
        if (invNo.isNotBlank()) {
            val next = JsonArray()
            for (el in db.array("kots")) {
                val k = el.asJsonObject
                if (k.get("KOT No")?.asString in kotNos) {
                    k.addProperty("Status", "Invoiced")
                    k.addProperty("Invoice No", invNo)
                    k.addProperty("Updated By", by)
                    db.touch(k)
                }
                next.add(k)
            }
            db.replaceArray("kots", next)
        }
        return created
    }

    // ---- response helpers ----

    private fun <T : com.google.gson.JsonElement> writeAndMirror(block: () -> T): T {
        val out = block()
        SheetSync.maybePushAsync(db)
        return out
    }

    private class ApiEx(val code: Int, message: String) : Exception(message)

    private fun parse(raw: String) =
        if (raw.isBlank()) JsonObject() else JsonParser.parseString(raw).asJsonObject

    private fun str(o: JsonObject, key: String) =
        try {
            o.get(key)?.asString?.trim().orEmpty()
        } catch (_: Exception) {
            ""
        }

    private fun optNum(o: JsonObject, key: String): Double {
        if (!o.has(key) || o.get(key).isJsonNull) return 0.0
        return try {
            o.get(key).asDouble
        } catch (_: Exception) {
            o.get(key).asString.toDoubleOrNull() ?: 0.0
        }
    }

    private fun qp(session: IHTTPSession, key: String): String? =
        session.parameters[key]?.firstOrNull()

    private fun obj(vararg pairs: Pair<String, Any?>): JsonObject {
        val o = JsonObject()
        for ((k, v) in pairs) {
            when (v) {
                null -> o.add(k, null)
                is String -> o.addProperty(k, v)
                is Number -> o.addProperty(k, v)
                is Boolean -> o.addProperty(k, v)
                is JsonObject -> o.add(k, v)
                is JsonArray -> o.add(k, v)
                else -> o.addProperty(k, v.toString())
            }
        }
        return o
    }

    private fun json(el: com.google.gson.JsonElement): Response =
        NanoHTTPD.newFixedLengthResponse(Response.Status.OK, "application/json", el.toString()).also { cors(it) }

    private fun html(content: String): Response =
        NanoHTTPD.newFixedLengthResponse(Response.Status.OK, "text/html; charset=utf-8", content).also { cors(it) }

    private fun jsonError(code: Int, detail: String): Response {
        val status = Response.Status.lookup(code) ?: Response.Status.INTERNAL_ERROR
        return NanoHTTPD.newFixedLengthResponse(status, "application/json", obj("detail" to detail).toString()).also { cors(it) }
    }

    private fun cors(r: Response) {
        r.addHeader("Access-Control-Allow-Origin", "*")
        r.addHeader("Access-Control-Allow-Headers", "Authorization, Content-Type, Idempotency-Key")
        r.addHeader("Access-Control-Allow-Methods", "GET,POST,PUT,PATCH,DELETE,OPTIONS")
    }
}
