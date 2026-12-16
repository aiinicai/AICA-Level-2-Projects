package com.ghabga.app.data

import android.content.Context
import android.net.Uri
import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties
import android.util.Base64 as ABase64
import androidx.room.withTransaction
import com.ghabga.app.model.AccountType
import com.ghabga.app.model.ApplianceType
import com.ghabga.app.model.BillType
import com.ghabga.app.model.Channel
import com.ghabga.app.model.Direction
import com.ghabga.app.model.EventType
import com.ghabga.app.model.TxnKind
import com.ghabga.app.model.TxnSource
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import org.json.JSONArray
import org.json.JSONObject
import java.io.DataInputStream
import java.io.DataOutputStream
import java.io.File
import java.io.InputStream
import java.io.OutputStream
import java.nio.ByteBuffer
import java.security.KeyStore
import java.security.SecureRandom
import java.util.zip.ZipEntry
import java.util.zip.ZipInputStream
import java.util.zip.ZipOutputStream
import javax.crypto.Cipher
import javax.crypto.KeyGenerator
import javax.crypto.SecretKey
import javax.crypto.SecretKeyFactory
import javax.crypto.spec.GCMParameterSpec
import javax.crypto.spec.PBEKeySpec
import javax.crypto.spec.SecretKeySpec

class BackupException(message: String) : Exception(message)

data class BackupInfo(val transactions: Int, val photos: Int, val bytes: Long)

/**
 * Encrypted backup to a file the user picks — typically Google Drive through Android's "Save to" screen, so Ghabga itself
 * needs no internet permission and no Google sign-in. Format:
 *   "GHABGA-BKP1" | salt(16) | baseIv(12) | chunks…   each chunk = [int len][AES-256-GCM(ciphertext)]
 * The key comes from the user's passphrase (PBKDF2-SHA256). Each chunk authenticates its index and whether it is last,
 * so a file that was cut short or tampered with is rejected.
 */
class BackupManager(private val context: Context, private val repo: Repository) {

    private val db get() = repo.db

    suspend fun export(uri: Uri, passphrase: CharArray, includePhotos: Boolean): BackupInfo = withContext(Dispatchers.IO) {
        if (passphrase.size < 6) throw BackupException("Use a passphrase of at least 6 characters")
        // "wt" truncates; some providers (incl. older Google Drive builds) only accept "w", which replaces the file there.
        val out = (runCatching { context.contentResolver.openOutputStream(uri, "wt") }.getOrNull()
            ?: runCatching { context.contentResolver.openOutputStream(uri, "w") }.getOrNull())
            ?: throw BackupException("Couldn't write to that location. Pick a folder in Drive or on the phone and try again.")
        var photos = 0
        var txnCount = 0
        val counter = CountingOutputStream(out)
        counter.use { raw ->
            val salt = ByteArray(16).also { rnd.nextBytes(it) }
            val iv = ByteArray(12).also { rnd.nextBytes(it) }
            raw.write(MAGIC); raw.write(salt); raw.write(iv)
            val enc = ChunkedEncryptStream(raw, deriveKey(passphrase, salt), iv)
            ZipOutputStream(enc).use { zip ->
                val json = dumpJson()
                txnCount = json.getJSONArray("transactions").length()
                zip.putNextEntry(ZipEntry(JSON_NAME)); zip.write(json.toString().toByteArray(Charsets.UTF_8)); zip.closeEntry()
                if (includePhotos) for ((folder, f) in photoFiles()) {
                    zip.putNextEntry(ZipEntry("files/${folder}__${f.name}"))
                    f.inputStream().use { it.copyTo(zip) }
                    zip.closeEntry(); photos++
                }
            }
        }
        repo.prefs.update { it.copy(lastBackupAt = System.currentTimeMillis()) }
        BackupInfo(txnCount, photos, counter.count)
    }

    suspend fun restore(uri: Uri, passphrase: CharArray): BackupInfo = withContext(Dispatchers.IO) {
        val input = context.contentResolver.openInputStream(uri) ?: throw BackupException("Couldn't open that file")
        val staged = File(context.cacheDir, "restore").apply { deleteRecursively(); mkdirs() }
        var json: JSONObject? = null
        var photos = 0
        var total = 0L
        input.use { raw ->
            val din = DataInputStream(raw)
            val magic = ByteArray(MAGIC.size).also { runCatching { din.readFully(it) }.getOrElse { throw BackupException("Not a Ghabga backup file") } }
            if (!magic.contentEquals(MAGIC)) throw BackupException("Not a Ghabga backup file")
            val salt = ByteArray(16).also { din.readFully(it) }
            val iv = ByteArray(12).also { din.readFully(it) }
            val dec = ChunkedDecryptStream(din, deriveKey(passphrase, salt), iv)
            ZipInputStream(dec).use { zip ->
                while (true) {
                    val e = zip.nextEntry ?: break
                    val name = e.name
                    when {
                        name == JSON_NAME -> json = JSONObject(String(readCapped(zip, MAX_JSON), Charsets.UTF_8))
                        name.startsWith("files/") -> {
                            val rest = name.removePrefix("files/")
                            val folder = rest.substringBefore("__")
                            val file = rest.substringAfter("__", "")
                            if (folder !in PHOTO_FOLDERS || !SAFE_NAME.matches(file)) throw BackupException("Backup contains an unexpected file")
                            val bytes = readCapped(zip, MAX_FILE)
                            total += bytes.size
                            if (total > MAX_TOTAL) throw BackupException("Backup is too large")
                            File(staged, "${folder}__$file").writeBytes(bytes); photos++
                        }
                        else -> throw BackupException("Backup contains an unexpected entry")
                    }
                }
            }
        }
        val data = json ?: throw BackupException("Backup is missing its data")
        if (data.optInt("format") != FORMAT) throw BackupException("This backup was made by a newer version of Ghabga")
        val count = load(data, staged)
        staged.deleteRecursively()
        BackupInfo(count, photos, total)
    }

    // ------------------------------------------------------------------ JSON out

    private fun photoFiles(): List<Pair<String, File>> = PHOTO_FOLDERS.flatMap { folder ->
        File(context.filesDir, folder).listFiles()?.filter { it.isFile && SAFE_NAME.matches(it.name) }?.map { folder to it } ?: emptyList()
    }

    private suspend fun dumpJson(): JSONObject {
        val o = JSONObject().put("format", FORMAT).put("createdAt", System.currentTimeMillis())
        o.put("accounts", JSONArray(repo.accounts.all().map { a ->
            JSONObject().put("id", a.id).put("name", a.name).put("institution", a.institution).put("type", a.type.name).put("last4", a.last4)
                .putOpt("balancePaise", a.balancePaise).putOpt("balanceUpdatedAt", a.balanceUpdatedAt).putOpt("creditLimitPaise", a.creditLimitPaise)
                .putOpt("availableLimitPaise", a.availableLimitPaise).put("autoCreated", a.autoCreated).put("includeInTotal", a.includeInTotal)
                .put("archived", a.archived).put("colorIndex", a.colorIndex).put("createdAt", a.createdAt).putOpt("statementDay", a.statementDay)
                .putOpt("dueDay", a.dueDay).putOpt("parentAccountId", a.parentAccountId).putOpt("network", a.network)
        }))
        o.put("categories", JSONArray(repo.categories.all().map { c ->
            JSONObject().put("id", c.id).put("key", c.key).put("name", c.name).put("iconKey", c.iconKey).put("colorArgb", c.colorArgb)
                .put("group", c.group.name).putOpt("monthlyBudgetPaise", c.monthlyBudgetPaise).put("isSystem", c.isSystem)
                .put("sortOrder", c.sortOrder).put("archived", c.archived)
        }))
        o.put("transactions", JSONArray(repo.txns.all().map { t ->
            JSONObject().put("id", t.id).put("accountId", t.accountId).put("amountPaise", t.amountPaise).put("direction", t.direction.name)
                .put("kind", t.kind.name).put("channel", t.channel.name).putOpt("merchant", t.merchant).putOpt("merchantKey", t.merchantKey)
                .put("categoryId", t.categoryId).put("note", t.note).put("tags", t.tags).put("timestamp", t.timestamp).put("source", t.source.name)
                .putOpt("smsSender", t.smsSender).putOpt("smsBody", t.smsBody).putOpt("smsHash", t.smsHash).putOpt("reference", t.reference)
                .put("excluded", t.excluded).put("needsReview", t.needsReview).putOpt("attachment", t.attachmentPath?.let { photoRef(it) })
                .putOpt("transferPairId", t.transferPairId).put("createdAt", t.createdAt).putOpt("foreignCurrency", t.foreignCurrency)
                .putOpt("foreignAmount", t.foreignAmount)
        }))
        o.put("rules", JSONArray(repo.rules.all().map { r ->
            JSONObject().put("merchantKey", r.merchantKey).put("categoryId", r.categoryId).putOpt("kind", r.kind?.name).put("updatedAt", r.updatedAt)
        }))
        o.put("bills", JSONArray(repo.bills.all().map { b ->
            JSONObject().put("id", b.id).put("type", b.type.name).put("provider", b.provider).putOpt("accountId", b.accountId).putOpt("last4", b.last4)
                .putOpt("amountPaise", b.amountPaise).putOpt("minDuePaise", b.minDuePaise).putOpt("dueDate", b.dueDate).put("paid", b.paid)
                .putOpt("paidAt", b.paidAt).put("source", b.source.name).putOpt("smsHash", b.smsHash).put("note", b.note).put("createdAt", b.createdAt)
        }))
        o.put("events", JSONArray(repo.events.all().map { e ->
            JSONObject().put("id", e.id).put("type", e.type.name).put("title", e.title).putOpt("subtitle", e.subtitle).putOpt("reference", e.reference)
                .putOpt("eventTime", e.eventTime).putOpt("smsHash", e.smsHash).put("source", e.source.name).put("dismissed", e.dismissed).put("createdAt", e.createdAt)
                .putOpt("smsBody", e.smsBody).putOpt("details", e.details).put("remindMuted", e.remindMuted)
        }))
        o.put("orders", JSONArray(repo.orders.all().map { n ->
            JSONObject().put("id", n.id).put("app", n.app).put("appName", n.appName).put("kind", n.kind).putOpt("store", n.store).putOpt("items", n.items)
                .putOpt("amountPaise", n.amountPaise).put("status", n.status).put("postedAt", n.postedAt).put("updatedAt", n.updatedAt).putOpt("txnId", n.txnId).putOpt("savedPaise", n.savedPaise)
        }))
        o.put("memberships", JSONArray(repo.memberships.all().map { m ->
            JSONObject().put("id", m.id).put("plan", m.plan).put("name", m.name).put("pricePaise", m.pricePaise).put("startAt", m.startAt).put("months", m.months)
                .putOpt("txnId", m.txnId).putOpt("benefitPerOrderPaise", m.benefitPerOrderPaise).put("hidden", m.hidden).put("createdAt", m.createdAt)
        }))
        o.put("patterns", JSONArray(repo.patterns.all().map { p ->
            JSONObject().put("id", p.id).put("senderCore", p.senderCore).put("regex", p.regex).put("direction", p.direction.name).put("kind", p.kind.name)
                .put("categoryId", p.categoryId).put("accountId", p.accountId).put("sample", p.sample).put("hits", p.hits).put("createdAt", p.createdAt)
        }))
        o.put("splits", JSONArray(repo.splits.all().map { s ->
            JSONObject().put("id", s.id).put("txnId", s.txnId).put("person", s.person).put("sharePaise", s.sharePaise).put("settled", s.settled)
                .putOpt("settledAt", s.settledAt).putOpt("phone", s.phone).put("iOwe", s.iOwe).putOpt("token", s.token).putOpt("title", s.title).put("createdAt", s.createdAt)
        }))
        o.put("appliances", JSONArray(repo.appliances.all().map { a ->
            JSONObject().put("id", a.id).put("type", a.type.name).putOpt("variant", a.variant).put("name", a.name).putOpt("brand", a.brand).putOpt("model", a.model)
                .putOpt("serial", a.serial).put("purchaseDate", a.purchaseDate).putOpt("pricePaise", a.pricePaise).put("warrantyMonths", a.warrantyMonths)
                .putOpt("extraWarranty", a.extraWarranty).putOpt("storeName", a.storeName).putOpt("storePhone", a.storePhone).putOpt("storeAddress", a.storeAddress)
                .putOpt("customerCare", a.customerCare).putOpt("invoiceNo", a.invoiceNo).putOpt("invoice", a.invoicePath?.let { photoRef(it) })
                .putOpt("photo", a.photoPath?.let { photoRef(it) }).putOpt("txnId", a.txnId).put("note", a.note).put("createdAt", a.createdAt)
        }))
        val s = repo.prefs.current
        o.put("settings", JSONObject().put("userName", s.userName).putOpt("overallBudgetPaise", s.overallBudgetPaise).put("employer", s.employer)
            .put("salaryDay", s.salaryDay).put("salaryManual", s.salaryManual).put("bigSpendPaise", s.bigSpendPaise).put("storyCycleDay", s.storyCycleDay)
            .putOpt("photo", s.photoPath?.let { photoRef(it) }).put("blocked", JSONArray(s.blockedAccounts.toList()))
            .put("gender", s.gender).put("palette", s.palette).put("themeMode", s.themeMode.name)
            .put("currency", s.currency).put("numberLocale", s.numberLocale).put("compactStyle", s.compactStyle))
        return o
    }

    /** "/data/.../files/appliances/x.jpg" → "appliances__x.jpg" */
    private fun photoRef(path: String): String? {
        val f = File(path)
        val folder = f.parentFile?.name ?: return null
        return if (folder in PHOTO_FOLDERS && SAFE_NAME.matches(f.name)) "${folder}__${f.name}" else null
    }

    // ------------------------------------------------------------------ JSON in (strictly validated)

    private suspend fun load(o: JSONObject, staged: File): Int {
        fun photo(ref: String?): String? {
            if (ref == null) return null
            val folder = ref.substringBefore("__"); val name = ref.substringAfter("__", "")
            if (folder !in PHOTO_FOLDERS || !SAFE_NAME.matches(name)) return null
            val src = File(staged, ref)
            if (!src.exists()) return null
            val dir = File(context.filesDir, folder).apply { mkdirs() }
            val dst = File(dir, name)
            src.copyTo(dst, overwrite = true)
            return dst.absolutePath
        }
        val accounts = o.arr("accounts").map { j ->
            Account(id = j.long("id"), name = j.str("name", 120), institution = j.str("institution", 120), type = j.enum("type"), last4 = j.str("last4", 6),
                balancePaise = j.longOrNull("balancePaise"), balanceUpdatedAt = j.longOrNull("balanceUpdatedAt"), creditLimitPaise = j.longOrNull("creditLimitPaise"),
                availableLimitPaise = j.longOrNull("availableLimitPaise"), autoCreated = j.bool("autoCreated"), includeInTotal = j.bool("includeInTotal", true),
                archived = j.bool("archived"), colorIndex = j.int("colorIndex"), createdAt = j.long("createdAt"), statementDay = j.intOrNull("statementDay")?.coerceIn(1, 31),
                dueDay = j.intOrNull("dueDay")?.coerceIn(1, 31), parentAccountId = j.longOrNull("parentAccountId"), network = j.strOrNull("network", 20))
        }
        val categories = o.arr("categories").map { j ->
            Category(id = j.long("id"), key = j.str("key", 60), name = j.str("name", 60), iconKey = j.str("iconKey", 40), colorArgb = j.int("colorArgb"),
                group = j.enum("group"), monthlyBudgetPaise = j.longOrNull("monthlyBudgetPaise"), isSystem = j.bool("isSystem"),
                sortOrder = j.int("sortOrder"), archived = j.bool("archived"))
        }
        val txns = o.arr("transactions").map { j ->
            Txn(id = j.long("id"), accountId = j.long("accountId"), amountPaise = j.long("amountPaise").coerceAtLeast(0), direction = j.enum<Direction>("direction"),
                kind = j.enum<TxnKind>("kind"), channel = j.enum<Channel>("channel"), merchant = j.strOrNull("merchant", 120), merchantKey = j.strOrNull("merchantKey", 60),
                categoryId = j.long("categoryId"), note = j.str("note", 2000), tags = j.str("tags", 500), timestamp = j.long("timestamp"),
                source = j.enum<TxnSource>("source"), smsSender = j.strOrNull("smsSender", 40), smsBody = j.strOrNull("smsBody", 2000),
                smsHash = j.strOrNull("smsHash", 64), reference = j.strOrNull("reference", 40), excluded = j.bool("excluded"),
                needsReview = j.bool("needsReview"), attachmentPath = photo(j.strOrNull("attachment", 140)), transferPairId = j.longOrNull("transferPairId"),
                createdAt = j.long("createdAt"), foreignCurrency = j.strOrNull("foreignCurrency", 6), foreignAmount = j.longOrNull("foreignAmount"))
        }
        val rules = o.arr("rules").map { j ->
            MerchantRule(merchantKey = j.str("merchantKey", 60), categoryId = j.long("categoryId"), kind = j.strOrNull("kind", 20)?.let { k -> TxnKind.entries.firstOrNull { it.name == k } },
                updatedAt = j.long("updatedAt"))
        }
        val bills = o.arr("bills").map { j ->
            Bill(id = j.long("id"), type = j.enum<BillType>("type"), provider = j.str("provider", 80), accountId = j.longOrNull("accountId"), last4 = j.strOrNull("last4", 6),
                amountPaise = j.longOrNull("amountPaise"), minDuePaise = j.longOrNull("minDuePaise"), dueDate = j.longOrNull("dueDate"), paid = j.bool("paid"),
                paidAt = j.longOrNull("paidAt"), source = j.enum<TxnSource>("source"), smsHash = j.strOrNull("smsHash", 64), note = j.str("note", 500), createdAt = j.long("createdAt"))
        }
        val events = o.arr("events").map { j ->
            TripEvent(id = j.long("id"), type = j.enum<EventType>("type"), title = j.str("title", 120), subtitle = j.strOrNull("subtitle", 200),
                reference = j.strOrNull("reference", 40), eventTime = j.longOrNull("eventTime"), smsHash = j.strOrNull("smsHash", 64),
                source = j.enum<TxnSource>("source"), dismissed = j.bool("dismissed"), createdAt = j.long("createdAt"),
                smsBody = j.strOrNull("smsBody", 2000), details = if (j.has("details") && !j.isNull("details")) j.optString("details").filter { c -> c == '\u001E' || c == '\u001F' || !c.isISOControl() }.take(2000) else null, remindMuted = j.bool("remindMuted"))
        }
        val kinds = setOf("FOOD", "GROCERY", "SHOPPING", "RIDE")
        val orders = o.arr("orders").mapNotNull { j ->
            val app = j.str("app", 80)
            if (com.ghabga.app.sms.OrderParser.app(app) == null) return@mapNotNull null // only known apps
            OrderNote(id = j.long("id"), app = app, appName = j.str("appName", 40), kind = j.str("kind", 10).takeIf { it in kinds } ?: return@mapNotNull null,
                store = j.strOrNull("store", 80), items = j.strOrNull("items", 120), amountPaise = j.longOrNull("amountPaise"), status = j.str("status", 20),
                postedAt = j.long("postedAt"), updatedAt = j.long("updatedAt"), txnId = j.longOrNull("txnId"), savedPaise = j.longOrNull("savedPaise")?.coerceAtLeast(0))
        }
        val memberships = o.arr("memberships").mapNotNull { j ->
            val plan = j.str("plan", 30)
            if (com.ghabga.app.ui.MembershipPlans.all.none { it.key == plan }) return@mapNotNull null // only known plan keys
            Membership(id = j.long("id"), plan = plan, name = j.str("name", 40), pricePaise = j.long("pricePaise").coerceIn(0, 10_00_000_00L), startAt = j.long("startAt"),
                months = j.int("months").coerceIn(1, 60), txnId = j.longOrNull("txnId"), benefitPerOrderPaise = j.longOrNull("benefitPerOrderPaise")?.coerceIn(0, 10_000_00L),
                hidden = j.bool("hidden"), createdAt = j.long("createdAt"))
        }
        val patterns = o.arr("patterns").mapNotNull { j ->
            val rx = j.str("regex", 2000)
            if (runCatching { Regex(rx) }.isFailure) return@mapNotNull null
            SmsPattern(id = j.long("id"), senderCore = j.str("senderCore", 40), regex = rx, direction = j.enum<Direction>("direction"), kind = j.enum<TxnKind>("kind"),
                categoryId = j.long("categoryId"), accountId = j.long("accountId"), sample = j.str("sample", 300), hits = j.int("hits"), createdAt = j.long("createdAt"))
        }
        val splits = o.arr("splits").map { j ->
            Split(id = j.long("id"), txnId = j.long("txnId"), person = j.str("person", 60), sharePaise = j.long("sharePaise").coerceAtLeast(0), settled = j.bool("settled"),
                settledAt = j.longOrNull("settledAt"), phone = j.strOrNull("phone", 16), iOwe = j.bool("iOwe"), token = j.strOrNull("token", 40),
                title = j.strOrNull("title", 80), createdAt = j.long("createdAt"))
        }
        val appliances = o.arr("appliances").map { j ->
            Appliance(id = j.long("id"), type = j.enum<ApplianceType>("type"), variant = j.strOrNull("variant", 40), name = j.str("name", 80), brand = j.strOrNull("brand", 40),
                model = j.strOrNull("model", 60), serial = j.strOrNull("serial", 60), purchaseDate = j.long("purchaseDate"), pricePaise = j.longOrNull("pricePaise"),
                warrantyMonths = j.int("warrantyMonths").coerceIn(0, 600), extraWarranty = j.strOrNull("extraWarranty", 120), storeName = j.strOrNull("storeName", 80),
                storePhone = j.strOrNull("storePhone", 20), storeAddress = j.strOrNull("storeAddress", 200), customerCare = j.strOrNull("customerCare", 20),
                invoiceNo = j.strOrNull("invoiceNo", 40), invoicePath = photo(j.strOrNull("invoice", 140)), photoPath = photo(j.strOrNull("photo", 140)),
                txnId = j.longOrNull("txnId"), note = j.str("note", 1000), createdAt = j.long("createdAt"))
        }
        db.withTransaction {
            db.clearAllTables()
            repo.categories.replaceAll(categories)
            repo.accounts.insertAll(accounts)
            repo.txns.insertAll(txns)
            repo.rules.insertAll(rules)
            repo.bills.insertAll(bills)
            repo.events.insertAll(events)
            repo.patterns.insertAll(patterns)
            repo.splits.insertAll(splits)
            repo.appliances.insertAll(appliances)
            repo.orders.insertAll(orders)
            repo.memberships.insertAll(memberships)
        }
        o.optJSONObject("settings")?.let { s ->
            val blocked = s.optJSONArray("blocked")?.let { a -> (0 until a.length()).map { a.optString(it).take(120) }.toSet() } ?: emptySet()
            val photoPath = photo(s.strOrNull("photo", 140))
            repo.prefs.update {
                it.copy(userName = s.str("userName", 60), overallBudgetPaise = s.longOrNull("overallBudgetPaise"), employer = s.str("employer", 80),
                    salaryDay = s.int("salaryDay").coerceIn(0, 31), salaryManual = s.bool("salaryManual"), bigSpendPaise = s.longOrNull("bigSpendPaise") ?: it.bigSpendPaise,
                    storyCycleDay = s.int("storyCycleDay").coerceIn(0, 28), photoPath = photoPath ?: it.photoPath, blockedAccounts = blocked, onboardingDone = true,
                    gender = s.str("gender", 10).takeIf { g -> g in setOf("", "female", "male", "other") } ?: "",
                    palette = s.str("palette", 20).takeIf { p -> com.ghabga.app.ui.theme.Palettes.all.any { pl -> pl.id == p } } ?: it.palette,
                    themeMode = runCatching { com.ghabga.app.data.ThemeMode.valueOf(s.str("themeMode", 10)) }.getOrDefault(it.themeMode),
                    // Region: only a real ISO 4217 code / a plain BCP-47 tag / a known style is accepted.
                    currency = s.str("currency", 3).uppercase().takeIf { c -> c.isEmpty() || runCatching { java.util.Currency.getInstance(c) }.isSuccess } ?: it.currency,
                    numberLocale = s.str("numberLocale", 20).takeIf { t -> Regex("^([a-zA-Z]{2,3}(-[a-zA-Z0-9]{2,8})*)?$").matches(t) } ?: it.numberLocale,
                    compactStyle = s.str("compactStyle", 6).takeIf { c -> c in setOf("auto", "indian", "intl") } ?: it.compactStyle)
            }
        }
        return txns.size
    }

    // ------------------------------------------------------------------ helpers

    private fun JSONObject.arr(k: String): List<JSONObject> {
        val a = optJSONArray(k) ?: return emptyList()
        if (a.length() > 500_000) throw BackupException("Backup has too many records")
        return (0 until a.length()).map { a.optJSONObject(it) ?: throw BackupException("Backup data is damaged") }
    }
    private fun JSONObject.long(k: String): Long = if (has(k) && !isNull(k)) runCatching { getLong(k) }.getOrElse { throw BackupException("Bad value for $k") } else 0L
    private fun JSONObject.longOrNull(k: String): Long? = if (has(k) && !isNull(k)) long(k) else null
    private fun JSONObject.int(k: String): Int = if (has(k) && !isNull(k)) runCatching { getInt(k) }.getOrElse { throw BackupException("Bad value for $k") } else 0
    private fun JSONObject.intOrNull(k: String): Int? = if (has(k) && !isNull(k)) int(k) else null
    private fun JSONObject.bool(k: String, def: Boolean = false): Boolean = if (has(k) && !isNull(k)) optBoolean(k, def) else def
    private fun JSONObject.str(k: String, max: Int): String = (if (has(k) && !isNull(k)) optString(k) else "").filter { it == '\n' || !it.isISOControl() }.take(max)
    private fun JSONObject.strOrNull(k: String, max: Int): String? = if (has(k) && !isNull(k)) str(k, max) else null
    private inline fun <reified E : Enum<E>> JSONObject.enum(k: String): E {
        val v = optString(k)
        return enumValues<E>().firstOrNull { it.name == v } ?: throw BackupException("Unknown value \"${v.take(20)}\" in backup")
    }

    private fun readCapped(input: InputStream, max: Int): ByteArray {
        val out = java.io.ByteArrayOutputStream()
        val buf = ByteArray(16 * 1024)
        var total = 0
        while (true) {
            val n = input.read(buf)
            if (n < 0) break
            total += n
            if (total > max) throw BackupException("Backup entry is too large")
            out.write(buf, 0, n)
        }
        return out.toByteArray()
    }

    companion object {
        private val MAGIC = "GHABGA-BKP1".toByteArray(Charsets.US_ASCII)
        private const val FORMAT = 1
        private const val JSON_NAME = "ghabga.json"
        private const val CHUNK = 256 * 1024
        private const val MAX_JSON = 96 * 1024 * 1024
        private const val MAX_FILE = 40 * 1024 * 1024
        private const val MAX_TOTAL = 2_000L * 1024 * 1024
        private val PHOTO_FOLDERS = setOf("attachments", "appliances", "profile")
        private val SAFE_NAME = Regex("^[A-Za-z0-9_.-]{1,100}$")
        private val rnd = SecureRandom()

        fun deriveKey(pass: CharArray, salt: ByteArray): SecretKey {
            val spec = PBEKeySpec(pass, salt, 150_000, 256)
            val bytes = SecretKeyFactory.getInstance("PBKDF2WithHmacSHA256").generateSecret(spec).encoded
            spec.clearPassword()
            return SecretKeySpec(bytes, "AES")
        }

        private fun chunkIv(base: ByteArray, index: Long): ByteArray {
            val iv = base.copyOf()
            val b = ByteBuffer.allocate(8).putLong(index).array()
            for (i in 0 until 8) iv[4 + i] = (iv[4 + i].toInt() xor b[i].toInt()).toByte()
            return iv
        }

        private fun aad(index: Long, last: Boolean) = ByteBuffer.allocate(9).putLong(index).put(if (last) 1 else 0).array()
    }

    private class ChunkedEncryptStream(private val out: OutputStream, private val key: SecretKey, private val baseIv: ByteArray) : OutputStream() {
        private val buf = ByteArray(CHUNK)
        private var len = 0
        private var index = 0L
        private val dout = DataOutputStream(out)
        override fun write(b: Int) { if (len == CHUNK) flushChunk(false); buf[len++] = b.toByte() }
        override fun write(b: ByteArray, off: Int, l: Int) {
            var o = off; var r = l
            while (r > 0) {
                if (len == CHUNK) flushChunk(false)
                val n = minOf(r, CHUNK - len)
                System.arraycopy(b, o, buf, len, n); len += n; o += n; r -= n
            }
        }
        private fun flushChunk(last: Boolean) {
            val c = Cipher.getInstance("AES/GCM/NoPadding")
            c.init(Cipher.ENCRYPT_MODE, key, GCMParameterSpec(128, chunkIv(baseIv, index)))
            c.updateAAD(aad(index, last))
            val ct = c.doFinal(buf, 0, len)
            dout.writeInt(ct.size); dout.write(ct)
            index++; len = 0
        }
        override fun close() { flushChunk(true); dout.flush(); out.close() }
    }

    private class ChunkedDecryptStream(private val din: DataInputStream, private val key: SecretKey, private val baseIv: ByteArray) : InputStream() {
        private var plain = ByteArray(0)
        private var pos = 0
        private var index = 0L
        private var done = false
        private fun next(): Boolean {
            if (done) return false
            val size = runCatching { din.readInt() }.getOrElse { throw BackupException("Backup file is incomplete") }
            if (size !in 16..(CHUNK + 16)) throw BackupException("Backup file is damaged")
            val ct = ByteArray(size).also { runCatching { din.readFully(it) }.getOrElse { throw BackupException("Backup file is incomplete") } }
            // Try as a middle chunk first, then as the final one.
            for (last in listOf(false, true)) {
                val c = Cipher.getInstance("AES/GCM/NoPadding")
                c.init(Cipher.DECRYPT_MODE, key, GCMParameterSpec(128, chunkIv(baseIv, index)))
                c.updateAAD(aad(index, last))
                val p = runCatching { c.doFinal(ct) }.getOrNull() ?: continue
                plain = p; pos = 0; index++; done = last
                return true
            }
            throw BackupException(if (index == 0L) "Wrong passphrase, or this file isn't a valid backup" else "Backup file is damaged")
        }
        override fun read(): Int {
            while (pos >= plain.size) if (!next()) return -1
            return plain[pos++].toInt() and 0xFF
        }
        override fun read(b: ByteArray, off: Int, len: Int): Int {
            while (pos >= plain.size) if (!next()) return -1
            val n = minOf(len, plain.size - pos)
            System.arraycopy(plain, pos, b, off, n); pos += n
            return n
        }
    }

    private class CountingOutputStream(private val out: OutputStream) : OutputStream() {
        var count = 0L
        override fun write(b: Int) { out.write(b); count++ }
        override fun write(b: ByteArray, off: Int, len: Int) { out.write(b, off, len); count += len }
        override fun flush() = out.flush()
        override fun close() = out.close()
    }
}

/** Keeps the auto-backup passphrase encrypted with a key that never leaves the phone's secure hardware (Android Keystore). */
object PassVault {
    private const val ALIAS = "ghabga_backup_pass"

    private fun key(): SecretKey {
        val ks = KeyStore.getInstance("AndroidKeyStore").apply { load(null) }
        (ks.getKey(ALIAS, null) as? SecretKey)?.let { return it }
        val gen = KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, "AndroidKeyStore")
        gen.init(KeyGenParameterSpec.Builder(ALIAS, KeyProperties.PURPOSE_ENCRYPT or KeyProperties.PURPOSE_DECRYPT)
            .setBlockModes(KeyProperties.BLOCK_MODE_GCM).setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE).build())
        return gen.generateKey()
    }

    fun seal(pass: CharArray): String? = runCatching {
        val c = Cipher.getInstance("AES/GCM/NoPadding"); c.init(Cipher.ENCRYPT_MODE, key())
        val ct = c.doFinal(String(pass).toByteArray(Charsets.UTF_8))
        ABase64.encodeToString(c.iv + ct, ABase64.NO_WRAP)
    }.getOrNull()

    fun open(sealed: String): CharArray? = runCatching {
        val all = ABase64.decode(sealed, ABase64.NO_WRAP)
        val c = Cipher.getInstance("AES/GCM/NoPadding")
        c.init(Cipher.DECRYPT_MODE, key(), GCMParameterSpec(128, all.copyOfRange(0, 12)))
        String(c.doFinal(all.copyOfRange(12, all.size)), Charsets.UTF_8).toCharArray()
    }.getOrNull()
}
