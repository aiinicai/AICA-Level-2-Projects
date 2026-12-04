package com.samlaun.billing.local

import android.content.Context
import com.google.gson.Gson
import com.google.gson.JsonArray
import com.google.gson.JsonObject
import com.google.gson.JsonParser
import java.io.File
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale
import java.util.UUID
import java.util.concurrent.ConcurrentHashMap

/**
 * Phone-side mirror of PC `backend/data/local_db.json` + menu/settings.
 * Works offline; optional Google Sheet sync pushes/pulls this store.
 */
class LocalDb private constructor(private val ctx: Context) {
    private val gson = Gson()
    private val lock = Any()
    private val dbFile get() = File(ctx.filesDir, "local_db.json")
    private val menuFile get() = File(ctx.filesDir, "menu.json")
    private val settingsFile get() = File(ctx.filesDir, "settings.json")

    /** bearer token → username/role */
    private val sessions = ConcurrentHashMap<String, Pair<String, String>>()

    fun ensureSeeded() {
        synchronized(lock) {
            if (!dbFile.exists()) {
                ctx.assets.open("seed/local_db.json").use { input ->
                    dbFile.outputStream().use { input.copyTo(it) }
                }
            }
            if (!menuFile.exists()) {
                ctx.assets.open("seed/menu.json").use { input ->
                    menuFile.outputStream().use { input.copyTo(it) }
                }
            }
            if (!settingsFile.exists()) {
                val defaults = JsonObject().apply {
                    addProperty("Business Name", "Samlaun Hospitality Pvt Ltd")
                    addProperty("Bill Title", "Samlaun Food & Beverages")
                    addProperty("Phone", "9999699468")
                    addProperty("Email", "samlaunhospitality@gmail.com")
                    addProperty("GSTIN", "05ABSCS8274L1ZF")
                    addProperty("PAN", "ABSCS8274L")
                    addProperty("SAC Code", "996331")
                    addProperty("CGST %", "2.5")
                    addProperty("SGST %", "2.5")
                    addProperty("Invoice Prefix", "SH")
                    addProperty("Receipt Prefix", "RC")
                    addProperty("Refund Prefix", "RF")
                    addProperty("Footer", "Thank You, Please Visit Again")
                    // Unique per install so two phones never mint the same invoice/KOT numbers
                    addProperty(
                        "Station ID",
                        "M-" + UUID.randomUUID().toString().take(4).uppercase(),
                    )
                    addProperty("GAS WebApp URL", "")
                    addProperty("SYNC_SECRET", "")
                    addProperty("Thermal Printer IP", "")
                    addProperty("Thermal Printer Port", "9100")
                    addProperty("Thermal Width", "80")
                    addProperty("_Sync Bootstrapped", "No")
                }
                settingsFile.writeText(gson.toJson(defaults))
            } else {
                // Ensure sync / printer keys exist on upgrades
                val cur = JsonParser.parseString(settingsFile.readText()).asJsonObject
                var dirty = false
                fun ensure(key: String, value: String) {
                    if (!cur.has(key)) {
                        cur.addProperty(key, value)
                        dirty = true
                    }
                }
                ensure("GAS WebApp URL", "")
                ensure("SYNC_SECRET", "")
                ensure("Receipt Prefix", "RC")
                ensure("Thermal Printer IP", "")
                ensure("Thermal Printer Port", "9100")
                ensure("Thermal Width", "80")
                ensure("_Sync Bootstrapped", "No")
                if (dirty) settingsFile.writeText(gson.toJson(cur))
            }
        }
    }

    /** Hold the DB lock across a multi-step sync merge so concurrent writes can't lose rows. */
    fun <T> exclusive(block: () -> T): T = synchronized(lock) { block() }

    private fun readDb(): JsonObject = synchronized(lock) {
        JsonParser.parseString(dbFile.readText()).asJsonObject
    }

    private fun writeDb(obj: JsonObject) = synchronized(lock) {
        dbFile.writeText(gson.toJson(obj))
    }

    fun readMenu(): JsonArray = synchronized(lock) {
        JsonParser.parseString(menuFile.readText()).asJsonArray
    }

    fun writeMenu(arr: JsonArray) = synchronized(lock) {
        menuFile.writeText(gson.toJson(arr))
    }

    fun readSettings(): JsonObject = synchronized(lock) {
        JsonParser.parseString(settingsFile.readText()).asJsonObject
    }

    fun writeSettings(obj: JsonObject) = synchronized(lock) {
        settingsFile.writeText(gson.toJson(obj))
    }

    fun exportSnapshot(): JsonObject {
        val snap = JsonObject()
        snap.add("db", readDb())
        snap.add("menu", readMenu())
        snap.add("settings", readSettings())
        snap.addProperty("exported_at", isoNow())
        return snap
    }

    fun importSnapshot(snap: JsonObject) {
        synchronized(lock) {
            snap.getAsJsonObject("db")?.let { writeDb(it) }
            snap.getAsJsonArray("menu")?.let { writeMenu(it) }
            snap.getAsJsonObject("settings")?.let { writeSettings(it) }
        }
    }

    fun listUsers(): List<JsonObject> =
        readDb().getAsJsonArray("users")?.map { it.asJsonObject } ?: emptyList()

    fun findUser(username: String): JsonObject? =
        listUsers().firstOrNull {
            it.get("Username")?.asString.equals(username, ignoreCase = true)
        }

    fun login(username: String, password: String): JsonObject? {
        val user = findUser(username) ?: return null
        val active = user.get("Active")?.asString ?: "Yes"
        if (active.lowercase() !in listOf("yes", "y", "1", "true")) return null
        val plain = user.get("Password")?.asString?.trim().orEmpty()
        if (plain.isEmpty() || plain != password) return null
        val role = normalizeRole(user.get("Role")?.asString ?: "kot")
        val token = UUID.randomUUID().toString()
        sessions[token] = (user.get("Username")?.asString ?: username) to role
        return JsonObject().apply {
            addProperty("access_token", token)
            addProperty("token_type", "bearer")
            addProperty("role", role)
            addProperty("username", user.get("Username")?.asString ?: username)
        }
    }

    fun userFromAuth(header: String?): Pair<String, String>? {
        if (header.isNullOrBlank()) return null
        val token = header.removePrefix("Bearer").trim()
        return sessions[token]
    }

    fun array(key: String): JsonArray {
        val db = readDb()
        if (!db.has(key) || !db.get(key).isJsonArray) {
            db.add(key, JsonArray())
            writeDb(db)
        }
        return db.getAsJsonArray(key)
    }

    fun replaceArray(key: String, arr: JsonArray) {
        val db = readDb()
        db.add(key, arr)
        writeDb(db)
    }

    fun append(key: String, row: JsonObject): JsonObject {
        touch(row)
        val db = readDb()
        val arr = db.getAsJsonArray(key) ?: JsonArray().also { db.add(key, it) }
        arr.add(row)
        writeDb(db)
        return row
    }

    /** Stamp row so multi-phone sync can keep the newest change. */
    fun touch(row: JsonObject): JsonObject {
        row.addProperty("Updated At", isoNow())
        return row
    }

    fun isSyncBootstrapped(): Boolean =
        (readSettings().get("_Sync Bootstrapped")?.asString ?: "").equals("Yes", true)

    fun setSyncBootstrapped(ok: Boolean) {
        val cur = readSettings()
        cur.addProperty("_Sync Bootstrapped", if (ok) "Yes" else "No")
        writeSettings(cur)
    }

    fun todayDmy(): String = SimpleDateFormat("dd-MM-yyyy", Locale.US).format(Date())

    fun isoNow(): String = SimpleDateFormat("yyyy-MM-dd'T'HH:mm:ss", Locale.US).format(Date())

    fun stationTag(): String {
        val raw = (readSettings().get("Station ID")?.asString ?: "M1").trim()
        val clean = raw.replace(Regex("[^A-Za-z0-9]"), "")
        return clean.ifBlank { "M1" }
    }

    /** Per-station series so two phones never mint the same invoice/receipt no. */
    fun nextNo(prefixKey: String, listKey: String, field: String): String {
        val settings = readSettings()
        val prefix = settings.get(prefixKey)?.asString ?: "SH"
        val station = stationTag()
        val needle = "$prefix-$station-"
        val arr = array(listKey)
        var max = 0
        for (el in arr) {
            val no = el.asJsonObject.get(field)?.asString ?: continue
            if (!no.startsWith(needle)) continue
            val n = no.substringAfterLast("-").toIntOrNull() ?: continue
            if (n > max) max = n
        }
        return "%s-%s-%04d".format(prefix, station, max + 1)
    }

    companion object {
        @Volatile private var instance: LocalDb? = null

        fun get(ctx: Context): LocalDb =
            instance ?: synchronized(this) {
                instance ?: LocalDb(ctx.applicationContext).also {
                    it.ensureSeeded()
                    instance = it
                }
            }

        fun normalizeRole(raw: String): String {
            val r = raw.trim().lowercase()
            return when (r) {
                "admin", "owner", "ca", "chartered accountant", "accountant" -> "admin"
                "cashier", "billing" -> "cashier"
                "staff", "counter" -> "staff"
                "kot", "kitchen", "miraki" -> "kot"
                "waiter" -> "waiter"
                else -> r
            }
        }
    }
}
