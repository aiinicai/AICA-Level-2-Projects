package com.samlaun.billing.local

import android.util.Log
import com.google.gson.JsonArray
import com.google.gson.JsonElement
import com.google.gson.JsonObject
import com.google.gson.JsonParser
import java.io.OutputStreamWriter
import java.net.HttpURLConnection
import java.net.URL
import java.util.concurrent.Executors
import java.util.concurrent.atomic.AtomicBoolean
import java.util.concurrent.atomic.AtomicLong

/**
 * Local-first multi-phone sync with Google Apps Script.
 *
 * - Phone DB is source of edits; Sheet is the shared store
 * - New device: pull+merge FIRST (never push empty seed)
 * - Pull/push merge by key + "Updated At" (last-write-wins)
 * - Empty tabs are never used to wipe Sheet or local data
 */
class SheetSync(private val db: LocalDb) {

    fun pull(): JsonObject {
        val s = db.readSettings()
        val base = s.get("GAS WebApp URL")?.asString?.trim().orEmpty()
        val secret = s.get("SYNC_SECRET")?.asString?.trim().orEmpty()
        if (base.isBlank() || secret.isBlank()) {
            return obj("ok" to false, "detail" to "Set GAS WebApp URL + SYNC_SECRET in Settings")
        }
        return try {
            val data = postGas(
                base,
                JsonObject().apply {
                    addProperty("action", "pull")
                    addProperty("secret", secret)
                },
            )
            if (data.get("ok")?.asBoolean != true) {
                return obj("ok" to false, "detail" to (data.get("error")?.asString ?: "pull failed"))
            }
            val tabs = data.getAsJsonObject("tabs") ?: JsonObject()
            val counts = db.exclusive { applyTabsMerge(tabs) }
            db.setSyncBootstrapped(true)
            obj(
                "ok" to true,
                "direction" to "pull",
                "method" to "apps_script-merge",
                "spreadsheet" to (data.get("spreadsheet")?.asString ?: ""),
                "spreadsheet_id" to (data.get("spreadsheet_id")?.asString ?: ""),
                "counts" to countsToJson(counts),
            )
        } catch (e: Exception) {
            Log.e(TAG, "pull failed", e)
            obj("ok" to false, "detail" to (e.message ?: "pull failed"))
        }
    }

    fun push(): JsonObject {
        val s = db.readSettings()
        val base = s.get("GAS WebApp URL")?.asString?.trim().orEmpty()
        val secret = s.get("SYNC_SECRET")?.asString?.trim().orEmpty()
        if (base.isBlank() || secret.isBlank()) {
            return obj("ok" to false, "detail" to "Set GAS WebApp URL + SYNC_SECRET in Settings")
        }
        // New join: fetch Sheet into phone DB before any upload
        if (!db.isSyncBootstrapped()) {
            val pulled = pull()
            if (pulled.get("ok")?.asBoolean != true) {
                return obj(
                    "ok" to false,
                    "detail" to ("Bootstrap pull required before push: " + (pulled.get("detail")?.asString ?: "")),
                )
            }
        }
        return try {
            val genAtStart = dirtyGen.get()
            val tabs = db.exclusive { buildTabsPayload() }
            if (tabs.size() == 0) {
                if (dirtyGen.get() == genAtStart) dirty.set(false)
                return obj("ok" to true, "detail" to "nothing to push", "counts" to JsonObject())
            }
            val data = postGas(
                base,
                JsonObject().apply {
                    addProperty("action", "mirror")
                    addProperty("mode", "merge")
                    addProperty("secret", secret)
                    add("tabs", tabs)
                },
            )
            if (data.get("ok")?.asBoolean != true) {
                return obj("ok" to false, "detail" to (data.get("error")?.asString ?: "push failed"))
            }
            // Only clear dirty if no newer local write happened during this push
            if (dirtyGen.get() == genAtStart) dirty.set(false)
            obj(
                "ok" to true,
                "direction" to "push",
                "method" to "apps_script-merge",
                "spreadsheet" to (data.get("spreadsheet")?.asString ?: ""),
                "spreadsheet_id" to (data.get("spreadsheet_id")?.asString ?: ""),
                "counts" to (data.get("counts") ?: countsFromTabs(tabs)),
            )
        } catch (e: Exception) {
            Log.e(TAG, "push failed", e)
            obj("ok" to false, "detail" to (e.message ?: "push failed"))
        }
    }

    /**
     * Always merge-push then pull.
     * (Idle-only pull used to skip upload after app restart because the in-memory
     * dirty flag was lost — invoices stayed on the phone and never reached Sheet.)
     */
    fun syncCycle(): JsonObject {
        markDirty()
        val pushRes = push()
        if (pushRes.get("ok")?.asBoolean != true) return pushRes
        val pullRes = pull()
        return if (pullRes.get("ok")?.asBoolean == true) {
            obj("ok" to true, "pushed" to pushRes, "pulled" to pullRes)
        } else {
            // Push already succeeded — still report ok so we don't hammer retries forever
            obj(
                "ok" to true,
                "pushed" to pushRes,
                "pulled" to pullRes,
                "detail" to (pullRes.get("detail")?.asString ?: ""),
            )
        }
    }

    private fun buildTabsPayload(): JsonObject {
        val tabs = JsonObject()
        fun addIfNonEmpty(name: String, pack: JsonObject) {
            val rows = pack.getAsJsonArray("rows")
            if (rows != null && rows.size() > 0) tabs.add(name, pack)
        }
        addIfNonEmpty("Settings", packSettings())
        addIfNonEmpty("Menu", packArray(HEADERS_MENU, db.readMenu()))
        addIfNonEmpty("Guests", packArray(HEADERS_GUESTS, db.array("guests")))
        // Adjustments before Invoices in payload; settlement fields refreshed for push
        addIfNonEmpty("Adjustments", packArray(HEADERS_ADJUSTMENTS, db.array("adjustments")))
        addIfNonEmpty("Invoices", packArray(HEADERS_INVOICES, settledInvoices()))
        addIfNonEmpty("InvoiceItems", packArray(HEADERS_INVOICE_ITEMS, db.array("invoice_items")))
        addIfNonEmpty("Receipts", packArray(HEADERS_RECEIPTS, settledReceipts()))
        addIfNonEmpty("KOTs", packArray(HEADERS_KOTS, db.array("kots")))
        addIfNonEmpty("KOTItems", packArray(HEADERS_KOT_ITEMS, db.array("kot_items")))
        addIfNonEmpty("Users", packArray(HEADERS_USERS, db.array("users")))
        addIfNonEmpty("References", packArray(HEADERS_REFERENCES, db.array("references")))
        return tabs
    }

    private fun packSettings(): JsonObject {
        val settings = db.readSettings()
        val rows = JsonArray()
        for ((key, el) in settings.entrySet()) {
            if (key in PHONE_ONLY_SETTINGS || key.startsWith("_Sync")) continue
            val row = JsonArray()
            row.add(key)
            row.add(cell(el))
            row.add("")
            rows.add(row)
        }
        return JsonObject().apply {
            add("headers", stringArray(HEADERS_SETTINGS))
            add("rows", rows)
        }
    }

    /** Ensure Paid/Balance/Payment Status match adjustments before mirror. */
    private fun settledInvoices(): JsonArray {
        val adjs = db.array("adjustments")
        val out = JsonArray()
        for (el in db.array("invoices")) {
            if (!el.isJsonObject) continue
            val inv = el.asJsonObject.deepCopy()
            val invNo = inv.get("Invoice No")?.asString.orEmpty()
            if ((inv.get("Status")?.asString ?: "") == "Cancelled") {
                inv.addProperty("Paid/Adjusted", "0.00")
                inv.addProperty("Paid / Adjusted", "0.00")
                inv.addProperty("Balance", "0.00")
                inv.addProperty("Payment Status", "Cancelled")
            } else {
                var paid = 0.0
                for (a in adjs) {
                    val adj = a.asJsonObject
                    if (adj.get("Invoice No")?.asString == invNo) {
                        paid += (adj.get("Amount")?.asString ?: "0").toDoubleOrNull() ?: 0.0
                    }
                }
                val grand = (inv.get("Grand Total")?.asString ?: "0").toDoubleOrNull() ?: 0.0
                val bal = (grand - paid).coerceAtLeast(0.0)
                inv.addProperty("Paid/Adjusted", "%.2f".format(paid))
                inv.addProperty("Paid / Adjusted", "%.2f".format(paid))
                inv.addProperty("Balance", "%.2f".format(bal))
                inv.addProperty(
                    "Payment Status",
                    when {
                        bal <= 0.009 -> "Paid"
                        paid > 0.009 -> "Partly Paid"
                        else -> "Pending"
                    },
                )
            }
            out.add(inv)
        }
        return out
    }

    private fun settledReceipts(): JsonArray {
        val adjs = db.array("adjustments")
        val out = JsonArray()
        for (el in db.array("receipts")) {
            if (!el.isJsonObject) continue
            val rc = el.asJsonObject.deepCopy()
            val rcNo = rc.get("Receipt No")?.asString.orEmpty()
            if ((rc.get("Type")?.asString ?: "") == "Refund") {
                val total = (rc.get("Total")?.asString ?: "0").toDoubleOrNull() ?: 0.0
                rc.addProperty("Adjusted", "%.2f".format(kotlin.math.abs(total)))
                rc.addProperty("Unadjusted", "0.00")
            } else {
                var paid = 0.0
                for (a in adjs) {
                    val adj = a.asJsonObject
                    if (adj.get("Receipt No")?.asString == rcNo) {
                        paid += (adj.get("Amount")?.asString ?: "0").toDoubleOrNull() ?: 0.0
                    }
                }
                val total = (rc.get("Total")?.asString ?: "0").toDoubleOrNull() ?: 0.0
                rc.addProperty("Adjusted", "%.2f".format(paid))
                rc.addProperty("Unadjusted", "%.2f".format((total - paid).coerceAtLeast(0.0)))
            }
            out.add(rc)
        }
        return out
    }

    private fun packArray(headers: List<String>, arr: JsonArray): JsonObject {
        val rows = JsonArray()
        val stamp = db.isoNow()
        for (el in arr) {
            if (!el.isJsonObject) continue
            // Copy only — never mutate live DB rows during pack (avoids Sheet-only newer Updated At)
            val o = el.asJsonObject.deepCopy()
            if (!o.has("Updated At") || o.get("Updated At")?.asString.isNullOrBlank()) {
                o.addProperty("Updated At", stamp)
            }
            val row = JsonArray()
            for (h in headers) row.add(field(o, h))
            rows.add(row)
        }
        return JsonObject().apply {
            add("headers", stringArray(headers))
            add("rows", rows)
        }
    }

    private fun field(o: JsonObject, header: String): String {
        if (o.has(header) && !o.get(header).isJsonNull) {
            val v = cell(o.get(header))
            if (v.isNotEmpty()) return v
        }
        for (alias in FIELD_ALIASES[header] ?: emptyList()) {
            if (o.has(alias) && !o.get(alias).isJsonNull) {
                val v = cell(o.get(alias))
                if (v.isNotEmpty()) return v
            }
        }
        return ""
    }

    private fun applyTabsMerge(tabs: JsonObject): Map<String, Int> {
        val counts = linkedMapOf<String, Int>()

        if (tabs.has("Settings") && tabs.get("Settings").isJsonObject) {
            val pack = tabs.getAsJsonObject("Settings")
            val headers = headerList(pack)
            val rows = pack.getAsJsonArray("rows") ?: JsonArray()
            val keyIdx = headers.indexOf("Key").takeIf { it >= 0 } ?: 0
            val valIdx = headers.indexOf("Value").takeIf { it >= 0 } ?: 1
            val cur = db.readSettings()
            val preserve = PHONE_ONLY_SETTINGS.associateWith { cur.get(it)?.asString.orEmpty() }.toMutableMap()
            preserve["_Sync Bootstrapped"] = cur.get("_Sync Bootstrapped")?.asString.orEmpty()
            var n = 0
            for (el in rows) {
                if (!el.isJsonArray) continue
                val row = el.asJsonArray
                val key = rowCell(row, keyIdx)
                if (key.isBlank() || key in PHONE_ONLY_SETTINGS || key.startsWith("_Sync")) continue
                cur.addProperty(key, rowCell(row, valIdx))
                n++
            }
            for ((k, v) in preserve) {
                if (v.isNotEmpty() || !cur.has(k)) cur.addProperty(k, v)
            }
            db.writeSettings(cur)
            counts["Settings"] = n
        }

        if (tabs.has("Menu") && tabs.get("Menu").isJsonObject) {
            val remote = rowsToObjects(tabs.getAsJsonObject("Menu"), HEADERS_MENU)
            if (remote.size() > 0) {
                val merged = mergeByKey(db.readMenu(), remote, ::menuKey)
                db.writeMenu(merged)
                counts["Menu"] = merged.size()
            }
        }

        val mapping = listOf(
            Triple("Guests", "guests", HEADERS_GUESTS),
            Triple("Invoices", "invoices", HEADERS_INVOICES),
            Triple("InvoiceItems", "invoice_items", HEADERS_INVOICE_ITEMS),
            Triple("Receipts", "receipts", HEADERS_RECEIPTS),
            Triple("Adjustments", "adjustments", HEADERS_ADJUSTMENTS),
            Triple("References", "references", HEADERS_REFERENCES),
            Triple("KOTs", "kots", HEADERS_KOTS),
            Triple("KOTItems", "kot_items", HEADERS_KOT_ITEMS),
        )
        for ((tab, localKey, headers) in mapping) {
            if (!tabs.has(tab) || !tabs.get(tab).isJsonObject) continue
            val remote = rowsToObjects(tabs.getAsJsonObject(tab), headers)
            val local = db.array(localKey)
            // Empty remote must not wipe non-empty local (stale/partial pull)
            if (remote.size() == 0 && local.size() > 0) {
                counts[tab] = local.size()
                continue
            }
            val merged = when (tab) {
                "InvoiceItems" -> mergeChildRows(local, remote, "Invoice No")
                "KOTItems" -> mergeChildRows(local, remote, "KOT No")
                "References" -> mergeByKey(local, remote) { refKey(it) }
                else -> {
                    val keyFn: (JsonObject) -> String = when (tab) {
                        "Guests" -> { o -> o.get("Guest ID")?.asString.orEmpty() }
                        "Invoices" -> { o -> o.get("Invoice No")?.asString.orEmpty() }
                        "Receipts" -> { o -> o.get("Receipt No")?.asString.orEmpty() }
                        "Adjustments" -> { o -> o.get("Adj ID")?.asString.orEmpty() }
                        "KOTs" -> { o -> o.get("KOT No")?.asString.orEmpty() }
                        else -> { o -> o.toString() }
                    }
                    mergeByKey(local, remote, keyFn)
                }
            }
            db.replaceArray(localKey, merged)
            counts[tab] = merged.size()
        }

        if (tabs.has("Users") && tabs.get("Users").isJsonObject) {
            val remote = rowsToObjects(tabs.getAsJsonObject("Users"), HEADERS_USERS)
            if (remote.size() > 0) {
                val merged = mergeByKey(db.array("users"), remote) { it.get("Username")?.asString.orEmpty() }
                db.replaceArray("users", merged)
                counts["Users"] = merged.size()
            }
        }

        return counts
    }

    private fun mergeByKey(
        local: JsonArray,
        remote: JsonArray,
        keyOf: (JsonObject) -> String,
    ): JsonArray {
        val map = linkedMapOf<String, JsonObject>()
        fun ingest(arr: JsonArray) {
            for (el in arr) {
                if (!el.isJsonObject) continue
                val o = el.asJsonObject.deepCopy()
                val key = keyOf(o).trim()
                if (key.isBlank()) continue
                val prev = map[key]
                if (prev == null || newer(o, prev)) map[key] = o
            }
        }
        // Remote first, then local — local wins on equal/newer timestamps
        ingest(remote)
        ingest(local)
        val out = JsonArray()
        for (v in map.values) out.add(v)
        return out
    }

    private fun newer(a: JsonObject, b: JsonObject): Boolean {
        val ta = ts(a)
        val tb = ts(b)
        return ta >= tb
    }

    /** Normalize to sortable yyyy-MM-dd… so dd-MM-yyyy fallbacks compare correctly. */
    private fun ts(o: JsonObject): String {
        val u = o.get("Updated At")?.asString?.trim().orEmpty()
        if (u.isNotEmpty()) return normalizeTs(u)
        val d = o.get("Date")?.asString?.trim().orEmpty()
        val t = o.get("Time")?.asString?.trim().orEmpty()
        if (d.isEmpty()) return ""
        return normalizeTs("$d $t".trim())
    }

    private fun normalizeTs(raw: String): String {
        val m = Regex("""^(\d{2})-(\d{2})-(\d{4})(.*)$""").find(raw.trim()) ?: return raw.trim()
        val (dd, mm, yyyy, rest) = m.destructured
        return "$yyyy-$mm-$dd$rest"
    }

    private fun menuKey(o: JsonObject) = o.get("Item Code")?.asString.orEmpty()

    private fun refKey(o: JsonObject): String =
        o.get("Reference Name")?.asString?.trim().orEmpty()
            .ifBlank { o.get("Name")?.asString?.trim().orEmpty() }

    /**
     * Per-parent line sets: keep the side with the newer max Updated At.
     * (Push to Sheet still does full per-parent replace in Code.gs.)
     */
    private fun mergeChildRows(local: JsonArray, remote: JsonArray, parentField: String): JsonArray {
        fun parentOf(o: JsonObject) = o.get(parentField)?.asString?.trim().orEmpty()
        fun group(arr: JsonArray): Map<String, JsonArray> {
            val map = linkedMapOf<String, JsonArray>()
            for (el in arr) {
                if (!el.isJsonObject) continue
                val o = el.asJsonObject
                val p = parentOf(o)
                if (p.isBlank()) continue
                map.getOrPut(p) { JsonArray() }.add(o.deepCopy())
            }
            return map
        }
        fun maxTs(arr: JsonArray): String {
            var best = ""
            for (el in arr) {
                if (!el.isJsonObject) continue
                val t = ts(el.asJsonObject)
                if (t > best) best = t
            }
            return best
        }
        val localG = group(local)
        val remoteG = group(remote)
        val out = JsonArray()
        val parents = linkedSetOf<String>().also {
            it.addAll(localG.keys)
            it.addAll(remoteG.keys)
        }
        for (p in parents) {
            val l = localG[p]
            val r = remoteG[p]
            val chosen = when {
                l == null -> r!!
                r == null -> l
                maxTs(l) >= maxTs(r) -> l
                else -> r
            }
            for (el in chosen) out.add(el)
        }
        return out
    }

    private fun rowsToObjects(pack: JsonObject, fallbackHeaders: List<String>): JsonArray {
        val headers = headerList(pack).ifEmpty { fallbackHeaders }
        val rows = pack.getAsJsonArray("rows") ?: JsonArray()
        val out = JsonArray()
        for (el in rows) {
            if (!el.isJsonArray) continue
            val row = el.asJsonArray
            if (rowCell(row, 0).isBlank()) continue
            val o = JsonObject()
            for (i in headers.indices) o.addProperty(headers[i], rowCell(row, i))
            if (o.has("Paid / Adjusted") && !o.has("Paid/Adjusted")) {
                o.addProperty("Paid/Adjusted", o.get("Paid / Adjusted").asString)
            }
            out.add(o)
        }
        return out
    }

    private fun headerList(pack: JsonObject): List<String> {
        val h = pack.getAsJsonArray("headers") ?: return emptyList()
        return h.map { cell(it) }
    }

    private fun countsFromTabs(tabs: JsonObject): JsonObject {
        val o = JsonObject()
        for ((name, el) in tabs.entrySet()) {
            val rows = el.asJsonObject.getAsJsonArray("rows")
            o.addProperty(name, rows?.size() ?: 0)
        }
        return o
    }

    private fun countsToJson(counts: Map<String, Int>): JsonObject {
        val o = JsonObject()
        for ((k, v) in counts) o.addProperty(k, v)
        return o
    }

    private fun postGas(url: String, payload: JsonObject): JsonObject {
        var currentUrl = url
        var method = "POST"
        var body: String? = payload.toString()
        var hops = 0
        while (true) {
            val conn = (URL(currentUrl).openConnection() as HttpURLConnection).apply {
                requestMethod = method
                connectTimeout = 25_000
                readTimeout = 120_000
                doInput = true
                instanceFollowRedirects = false
                setRequestProperty("Accept", "application/json")
                if (body != null) {
                    doOutput = true
                    setRequestProperty("Content-Type", "application/json; charset=utf-8")
                }
            }
            if (body != null) {
                OutputStreamWriter(conn.outputStream, Charsets.UTF_8).use { it.write(body) }
            }
            val code = conn.responseCode
            if (code in listOf(301, 302, 303, 307, 308)) {
                hops++
                if (hops > 6) throw IllegalStateException("Too many redirects from Apps Script")
                val loc = conn.getHeaderField("Location")
                    ?: throw IllegalStateException("Apps Script redirect without Location (HTTP $code)")
                currentUrl = loc
                method = "GET"
                body = null
                conn.disconnect()
                continue
            }
            val stream = if (code in 200..299) conn.inputStream else conn.errorStream
            val text = stream?.bufferedReader()?.readText().orEmpty()
            conn.disconnect()
            if (code !in 200..299) throw IllegalStateException("HTTP $code: ${text.take(300)}")
            val trimmed = text.trim()
            if (trimmed.isEmpty() || trimmed == "ok" || trimmed == "dup") {
                throw IllegalStateException(
                    "Apps Script returned non-JSON '$trimmed' — redeploy Code.gs and check SYNC_SECRET",
                )
            }
            return try {
                JsonParser.parseString(trimmed).asJsonObject
            } catch (e: Exception) {
                throw IllegalStateException("Apps Script returned non-JSON: ${trimmed.take(300)}", e)
            }
        }
    }

    private fun stringArray(items: List<String>): JsonArray =
        JsonArray().also { for (s in items) it.add(s) }

    private fun cell(el: JsonElement): String =
        when {
            el.isJsonNull -> ""
            el.isJsonPrimitive -> el.asString
            else -> el.toString()
        }

    private fun rowCell(row: JsonArray, idx: Int): String {
        if (idx < 0 || idx >= row.size()) return ""
        return cell(row.get(idx))
    }

    private fun obj(vararg pairs: Pair<String, Any?>): JsonObject {
        val o = JsonObject()
        for ((k, v) in pairs) {
            when (v) {
                null -> o.add(k, null)
                is String -> o.addProperty(k, v)
                is Boolean -> o.addProperty(k, v)
                is Number -> o.addProperty(k, v)
                is JsonObject -> o.add(k, v)
                is JsonArray -> o.add(k, v)
                else -> o.addProperty(k, v.toString())
            }
        }
        return o
    }

    companion object {
        private const val TAG = "SamlaunSheetSync"
        private val syncBusy = AtomicBoolean(false)
        private val dirty = AtomicBoolean(false)
        private val dirtyGen = AtomicLong(0)
        private val pushSeq = AtomicLong(0)
        private val retryScheduled = AtomicBoolean(false)
        private val exec = Executors.newSingleThreadExecutor()

        fun markDirty() {
            dirty.set(true)
            dirtyGen.incrementAndGet()
        }

        /** Persist pending-upload so a killed app still pushes on next launch. */
        fun markDirtyPersistent(db: LocalDb) {
            markDirty()
            try {
                val cur = db.readSettings()
                if (!(cur.get("_Sync Dirty")?.asString ?: "").equals("Yes", true)) {
                    cur.addProperty("_Sync Dirty", "Yes")
                    db.writeSettings(cur)
                }
            } catch (e: Exception) {
                Log.w(TAG, "persist dirty: ${e.message}")
            }
        }

        fun clearDirtyPersistent(db: LocalDb) {
            try {
                val cur = db.readSettings()
                if ((cur.get("_Sync Dirty")?.asString ?: "").isNotBlank()) {
                    cur.addProperty("_Sync Dirty", "No")
                    db.writeSettings(cur)
                }
            } catch (_: Exception) {
            }
        }

        /** After local write: debounce then push+pull (local-first). */
        fun maybePushAsync(db: LocalDb) {
            markDirtyPersistent(db)
            val seq = pushSeq.incrementAndGet()
            exec.execute {
                try {
                    Thread.sleep(1500)
                    if (seq != pushSeq.get()) return@execute // newer write supersedes
                    runSyncExclusive(db, "write-sync")
                } catch (e: Exception) {
                    Log.w(TAG, "sync failed: ${e.message}")
                    syncBusy.set(false)
                    scheduleRetry(db)
                }
            }
        }

        /** New phone / reconfigure: pull Sheet first, then merge-push any local-only rows. */
        fun bootstrapAsync(db: LocalDb) {
            exec.execute {
                if (!syncBusy.compareAndSet(false, true)) {
                    scheduleRetry(db)
                    return@execute
                }
                try {
                    val sync = SheetSync(db)
                    val pulled = sync.pull()
                    if (pulled.get("ok")?.asBoolean != true) {
                        Log.w(TAG, "bootstrap pull: ${pulled.get("detail")?.asString}")
                        return@execute
                    }
                    Log.i(TAG, "bootstrap pull ok — merge-pushing local changes")
                    markDirtyPersistent(db)
                    val pushed = sync.push()
                    if (pushed.get("ok")?.asBoolean == true) {
                        clearDirtyPersistent(db)
                        Log.i(TAG, "bootstrap push ok")
                    } else {
                        Log.w(TAG, "bootstrap push: ${pushed.get("detail")?.asString}")
                    }
                } catch (e: Exception) {
                    Log.w(TAG, "bootstrap failed: ${e.message}")
                } finally {
                    syncBusy.set(false)
                }
            }
        }

        fun backgroundSync(db: LocalDb) {
            runSyncExclusive(db, "bg-sync")
        }

        /** Manual Upload / Refresh from UI — same lock as background sync. */
        fun pullExclusive(db: LocalDb): JsonObject = lockedOp(db, "manual-pull") { SheetSync(db).pull() }

        fun pushExclusive(db: LocalDb): JsonObject {
            markDirtyPersistent(db)
            return lockedOp(db, "manual-push") {
                val res = SheetSync(db).push()
                if (res.get("ok")?.asBoolean == true) clearDirtyPersistent(db)
                res
            }
        }

        private fun lockedOp(db: LocalDb, label: String, block: () -> JsonObject): JsonObject {
            // Wait briefly for in-flight sync instead of overlapping merges
            var waits = 0
            while (!syncBusy.compareAndSet(false, true)) {
                if (waits++ > 40) {
                    return JsonObject().apply {
                        addProperty("ok", false)
                        addProperty("detail", "Sync busy — try again in a moment")
                    }
                }
                try {
                    Thread.sleep(250)
                } catch (_: InterruptedException) {
                    break
                }
            }
            return try {
                val res = block()
                if (res.get("ok")?.asBoolean != true) {
                    Log.w(TAG, "$label: ${res.get("detail")?.asString}")
                }
                res
            } catch (e: Exception) {
                Log.w(TAG, "$label failed: ${e.message}")
                JsonObject().apply {
                    addProperty("ok", false)
                    addProperty("detail", e.message ?: "$label failed")
                }
            } finally {
                syncBusy.set(false)
            }
        }

        private fun runSyncExclusive(db: LocalDb, label: String) {
            if (!syncBusy.compareAndSet(false, true)) {
                scheduleRetry(db)
                return
            }
            try {
                val s = db.readSettings()
                val url = s.get("GAS WebApp URL")?.asString?.trim().orEmpty()
                val secret = s.get("SYNC_SECRET")?.asString?.trim().orEmpty()
                if (url.isBlank() || secret.isBlank()) {
                    Log.w(TAG, "$label skipped: set GAS WebApp URL + SYNC_SECRET in Settings")
                    return
                }
                // Recover uploads after process death
                if ((s.get("_Sync Dirty")?.asString ?: "").equals("Yes", true)) {
                    markDirty()
                }
                val res = SheetSync(db).syncCycle()
                if (res.get("ok")?.asBoolean != true) {
                    Log.w(TAG, "$label: ${res.get("detail")?.asString}")
                    scheduleRetry(db)
                } else {
                    clearDirtyPersistent(db)
                    Log.i(TAG, "$label ok")
                }
            } catch (e: Exception) {
                Log.w(TAG, "$label failed: ${e.message}")
                scheduleRetry(db)
            } finally {
                syncBusy.set(false)
            }
        }

        private fun scheduleRetry(db: LocalDb) {
            if (!retryScheduled.compareAndSet(false, true)) return
            exec.execute {
                try {
                    Thread.sleep(2500)
                    runSyncExclusive(db, "retry-sync")
                } finally {
                    retryScheduled.set(false)
                }
            }
        }

        private val PHONE_ONLY_SETTINGS = setOf(
            "GAS WebApp URL",
            "SYNC_SECRET",
            "Station ID",
            "Thermal Printer IP",
            "Thermal Printer Port",
            "Thermal Width",
            "_Sync Bootstrapped",
            "_Sync Dirty",
        )

        private val FIELD_ALIASES = mapOf(
            "Paid / Adjusted" to listOf("Paid/Adjusted"),
            "Paid/Adjusted" to listOf("Paid / Adjusted"),
            "Reference Name" to listOf("Name"),
            "Received By" to listOf("Created By"),
            "By" to listOf("Created By"),
            "Sub Total (GST Items)" to listOf("Food Sub"),
            "Taxable Value" to listOf("Taxable"),
            "Food Sub" to listOf("Sub Total (GST Items)"),
            "Taxable" to listOf("Taxable Value"),
        )

        private val HEADERS_SETTINGS = listOf("Key", "Value", "Note")
        private val HEADERS_MENU = listOf("Item Code", "Category", "Item Name", "Rate", "Tax Type", "Active", "Updated At")
        private val HEADERS_GUESTS = listOf(
            "Guest ID", "Guest Name", "Room No", "Mobile",
            "Check-in", "Check-out", "Status", "Remarks", "Updated At",
        )
        private val HEADERS_REFERENCES = listOf("Reference Name", "Commission %", "Mobile", "Active", "Updated At")
        private val HEADERS_INVOICES = listOf(
            "Invoice No", "Date", "Time", "Guest ID", "Guest Name", "Room No", "Table No", "Total Qty",
            "Sub Total (GST Items)", "Sub Total (MRP Items)", "Discount %", "Discount Amt",
            "Taxable Value", "CGST", "SGST", "Round Off", "Grand Total",
            "Reference", "Commission %", "Commission Amt",
            "Status", "Paid / Adjusted", "Balance", "Payment Status", "Created By", "PDF Link", "Updated At",
        )
        private val HEADERS_INVOICE_ITEMS = listOf(
            "Invoice No", "Date", "Guest Name", "Item Code", "Item Name", "Category",
            "Qty", "Rate", "Amount", "Tax Type", "Status", "Updated At",
        )
        private val HEADERS_RECEIPTS = listOf(
            "Receipt No", "Date", "Time", "Guest ID", "Guest Name", "Room No", "Table No", "Type",
            "Cash", "Bank", "Bank Mode", "Total", "Remarks", "Received By",
            "Adjusted", "Unadjusted", "Updated At",
        )
        private val HEADERS_ADJUSTMENTS = listOf(
            "Adj ID", "Date", "Receipt No", "Invoice No", "Guest Name", "Amount", "Method", "By", "Updated At",
        )
        private val HEADERS_KOTS = listOf(
            "KOT No", "Date", "Time", "Guest ID", "Guest Name", "Room No", "Table No", "Mobile",
            "Status", "Station", "Created By", "Delivered By", "Delivered At",
            "Invoice No", "Remarks", "Updated At",
        )
        private val HEADERS_KOT_ITEMS = listOf(
            "KOT No", "Date", "Guest Name", "Item Code", "Item Name", "Category",
            "Qty", "Rate", "Amount", "Tax Type", "Status", "Updated At",
        )
        private val HEADERS_USERS = listOf("Username", "Password", "Role", "Active", "Password Hash", "Updated At")
    }
}
