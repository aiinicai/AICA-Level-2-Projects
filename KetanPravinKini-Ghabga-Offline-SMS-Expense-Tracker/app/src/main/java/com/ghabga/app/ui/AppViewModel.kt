package com.ghabga.app.ui

import com.ghabga.app.i18n.trn
import com.ghabga.app.i18n.tr
import android.app.Application
import android.net.Uri
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import com.ghabga.app.data.Account
import com.ghabga.app.data.Appliance
import com.ghabga.app.data.ApplyScope
import com.ghabga.app.data.BackupException
import com.ghabga.app.data.BackupManager
import com.ghabga.app.data.PassVault
import com.ghabga.app.data.SplitMessage
import com.ghabga.app.data.SplitShareInput
import com.ghabga.app.util.InvoiceData
import com.ghabga.app.util.InvoiceScanner
import com.ghabga.app.data.Bill
import com.ghabga.app.data.Category
import com.ghabga.app.data.Repository
import com.ghabga.app.data.SampleData
import com.ghabga.app.data.Settings
import com.ghabga.app.data.TripEvent
import com.ghabga.app.data.Txn
import com.ghabga.app.model.Direction
import com.ghabga.app.model.TxnKind
import com.ghabga.app.sms.InboxScanner
import com.ghabga.app.sms.InboxSms
import com.ghabga.app.sms.ScanResult
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.SharingStarted
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.map
import kotlinx.coroutines.flow.stateIn
import kotlinx.coroutines.flow.flowOn
import kotlinx.coroutines.launch

sealed interface ScanState {
    data object Idle : ScanState
    data class Running(val done: Int, val total: Int) : ScanState
    data class Done(val result: ScanResult) : ScanState
}

class AppViewModel(app: Application) : AndroidViewModel(app) {
    val repo = Repository.get(app)

    private fun <T> Flow<List<T>>.state() = stateIn(viewModelScope, SharingStarted.Eagerly, emptyList())

    val settings: StateFlow<Settings> = repo.prefs.state
    val accounts = repo.accounts.observeAll().state()
    val categories = repo.categories.observeAll().state()
    val categoryMap: StateFlow<Map<Long, Category>> = repo.categories.observeAll().map { l -> l.associateBy { it.id } }
        .stateIn(viewModelScope, SharingStarted.Eagerly, emptyMap())
    val txns = repo.txns.observeAll().state()
    val bills = repo.bills.observeAll().state()
    val events = repo.events.observeAll().state()
    val splits = repo.splits.observeAll().state()
    val patterns = repo.patterns.observeAll().state()
    val appliances = repo.appliances.observeAll().state()
    val orders = repo.orders.observeAll().state()
    val notices = repo.notices.observeAll().state()
    val savedMemberships = repo.memberships.observeAll().state()

    /** Bank accounts that need attention (dormant, re-KYC, charges, inactive). */
    val health: StateFlow<List<AccountHealth.Item>> = kotlinx.coroutines.flow.combine(accounts, txns, notices, categoryMap, settings) { a, t, n, c, s ->
        AccountHealth.compute(a, t, n, c, s.dismissedHealth)
    }.flowOn(kotlinx.coroutines.Dispatchers.Default).stateIn(viewModelScope, SharingStarted.Eagerly, emptyList())

    /** Saved + auto-detected memberships. */
    val memberships: StateFlow<List<com.ghabga.app.data.Membership>> = kotlinx.coroutines.flow.combine(savedMemberships, txns, orders) { m, t, o ->
        MembershipValue.detect(m, t, o)
    }.flowOn(kotlinx.coroutines.Dispatchers.Default).stateIn(viewModelScope, SharingStarted.Eagerly, emptyList())

    fun dismissHealth(item: AccountHealth.Item) { updateSettings { it.copy(dismissedHealth = it.dismissedHealth + item.key) }; toast(tr("Marked as done")) }
    fun saveMembership(m: com.ghabga.app.data.Membership) = viewModelScope.launch { repo.saveMembership(m) }
    fun deleteMembership(m: com.ghabga.app.data.Membership) = viewModelScope.launch {
        // Auto-detected ones (id 0) are hidden rather than deleted, so they don't come back on the next scan.
        if (m.id == 0L) repo.saveMembership(m.copy(hidden = true)) else repo.deleteMembership(m)
        toast(tr("{0} removed", m.name))
    }
    fun markSummarySeen() = updateSettings { it.copy(lastSummaryWeek = Summary.weekKey()) }

    fun observeOrderForTxn(id: Long) = repo.orders.observeForTxn(id)
    fun deleteOrderHistory() = viewModelScope.launch { repo.deleteOrderHistory(); toast(tr("Order history deleted")) }

    /** Copies a booking code / detail to the clipboard. */
    fun copy(label: String, value: String) {
        val cm = getApplication<Application>().getSystemService(android.content.ClipboardManager::class.java)
        cm?.setPrimaryClip(android.content.ClipData.newPlainText(label, value))
        if (android.os.Build.VERSION.SDK_INT < 33) toast(tr("{0} copied", label))
    }
    val liveTxns = repo.liveTxns
    private val backup = BackupManager(app, repo)

    private val _busy = MutableStateFlow<String?>(null)
    /** Long-running work label (backup, restore, OCR) for a progress indicator. */
    val busy: StateFlow<String?> = _busy.asStateFlow()

    private val _scan = MutableStateFlow<ScanState>(ScanState.Idle)
    val scan: StateFlow<ScanState> = _scan.asStateFlow()

    /** One-off messages for a snackbar. */
    private val _toast = MutableStateFlow<String?>(null)
    val toast: StateFlow<String?> = _toast.asStateFlow()
    fun toast(msg: String) { _toast.value = msg }
    fun toastShown() { _toast.value = null }

    init { viewModelScope.launch { repo.ensureSeeded() } }

    fun observeTxn(id: Long) = repo.txns.observe(id)
    suspend fun txnNow(id: Long): Txn? = repo.txns.get(id)
    fun splitsFor(id: Long) = repo.splits.observeFor(id)

    fun updateSettings(block: (Settings) -> Settings) = repo.prefs.update(block)

    fun scanInbox(days: Int = settings.value.scanDays) {
        if (_scan.value is ScanState.Running) return
        viewModelScope.launch {
            _scan.value = ScanState.Running(0, 0)
            val r = InboxScanner.scan(getApplication(), days) { d, t -> _scan.value = ScanState.Running(d, t) }
            _scan.value = ScanState.Done(r)
        }
    }

    fun loadSample() = viewModelScope.launch {
        _scan.value = ScanState.Running(0, 0)
        val n = SampleData.load(repo)
        _scan.value = ScanState.Done(ScanResult(n, n, 0, 0, 0))
        toast(tr("Loaded sample data"))
    }

    fun resetScan() { _scan.value = ScanState.Idle }

    suspend fun unrecognisedSms(): List<InboxSms> = InboxScanner.unrecognised(getApplication())

    fun addTxn(t: Txn, done: (Long) -> Unit = {}) = viewModelScope.launch { done(repo.addManual(t)) }
    /** Saves a manual transaction, then attaches the invoice photo to it (in that order). */
    fun addTxn(t: Txn, invoice: Uri?, done: (Long) -> Unit) = viewModelScope.launch {
        val id = repo.addManual(t)
        if (invoice != null && !repo.attach(id, invoice)) toast(tr("Saved, but couldn't attach the invoice photo"))
        done(id)
    }

    fun saveTxn(t: Txn, scope: ApplyScope) = viewModelScope.launch {
        val applied = repo.saveTxn(t, scope)
        when {
            applied > 0 -> toast(trn(applied, "Updated this and {0} other transaction from {1}", "Updated this and {0} other transactions from {1}", t.merchant))
            scope == ApplyScope.THIS_AND_FUTURE -> toast(tr("Saved. Future {0} transactions will use this category", t.merchant))
        }
    }

    suspend fun similarCount(t: Txn): Int = repo.similarCount(t)

    fun deleteTxn(id: Long) = viewModelScope.launch { repo.deleteTxn(id) }
    suspend fun statementTxns(accountId: Long, from: java.time.LocalDate, to: java.time.LocalDate) = repo.statementTxns(accountId, from, to)
    suspend fun addFromStatement(accountId: Long, lines: List<com.ghabga.app.statement.StatementLine>): Int =
        repo.addFromStatement(accountId, lines).also { n -> toast(trn(n, "Added {0} transaction from the statement", "Added {0} transactions from the statement")) }
    suspend fun excludeTxns(ids: Collection<Long>) = repo.excludeTxns(ids)
    suspend fun deleteTxnNow(id: Long) = repo.deleteTxn(id)
    fun attach(id: Long, uri: Uri) = viewModelScope.launch { if (!repo.attach(id, uri)) toast(tr("Couldn't attach that file")) }
    fun removeAttachment(id: Long) = viewModelScope.launch { repo.removeAttachment(id) }
    fun confirm(id: Long) = viewModelScope.launch { repo.confirmCategory(id) }

    fun saveSplits(id: Long, shares: List<SplitShareInput>) = viewModelScope.launch { repo.saveSplits(id, shares); toast(tr("Split saved")) }

    /** Text shared into Ghabga (e.g. from WhatsApp). Returns true if it contained a split code. */
    fun receiveShared(text: String): Boolean {
        val msg = SplitMessage.find(text) ?: return false
        viewModelScope.launch { toast(repo.receiveSplit(msg)) }
        return true
    }
    fun deleteSplit(s: com.ghabga.app.data.Split) = viewModelScope.launch { repo.splits.delete(s) }
    fun settleSplit(s: com.ghabga.app.data.Split, settled: Boolean) = viewModelScope.launch {
        repo.splits.update(s.copy(settled = settled, settledAt = if (settled) System.currentTimeMillis() else null))
    }

    fun saveCategory(c: Category) = viewModelScope.launch { repo.saveCategory(c) }
    /** Create a category and hand back its id, so a picker can select it straight away. */
    suspend fun createCategory(c: Category): Long = repo.saveCategory(c)
    fun deleteCategory(c: Category, moveTo: Long) = viewModelScope.launch { repo.deleteCategory(c, moveTo); toast(tr("{0} removed", c.label)) }
    fun setCategoryBudget(c: Category, paise: Long?) = viewModelScope.launch { repo.categories.update(c.copy(monthlyBudgetPaise = paise)) }

    fun saveAccount(a: Account) = viewModelScope.launch { repo.saveAccount(a) }
    fun mergeAccounts(from: Account, into: Account) = viewModelScope.launch { repo.mergeAccounts(from, into); toast(tr("Merged into {0}", into.name)) }
    fun archiveAccount(a: Account) = viewModelScope.launch { repo.accounts.update(a.copy(archived = true)) }
    fun deleteAccount(a: Account) = viewModelScope.launch { repo.deleteAccount(a); toast(tr("{0} removed. Its transactions are kept without an account.", a.name)) }
    fun restoreAccountDetection() { repo.restoreAccountDetection(); toast(tr("Removed accounts will be detected again from new SMS")) }

    fun setProfilePhoto(uri: Uri) = viewModelScope.launch { if (!repo.setProfilePhoto(uri)) toast(tr("Couldn't use that photo")) }
    fun removeProfilePhoto() { settings.value.photoPath?.let { java.io.File(it).delete() }; repo.profileOriginal.delete(); updateSettings { it.copy(photoPath = null) } }
    fun setProfilePhotoCropped(cropped: android.graphics.Bitmap, original: android.graphics.Bitmap?) = viewModelScope.launch {
        if (repo.setProfilePhotoCropped(cropped, original)) toast(tr("Profile photo updated")) else toast(tr("Couldn't save that photo"))
    }
    fun hasProfileOriginal(): Boolean = repo.profileOriginal.exists()
    val profileOriginal: java.io.File get() = repo.profileOriginal

    fun saveAppliance(a: Appliance, done: (Long) -> Unit = {}) = viewModelScope.launch { done(repo.saveAppliance(a)) }
    fun deleteAppliance(a: Appliance) = viewModelScope.launch { repo.deleteAppliance(a); toast(tr("{0} removed", a.name)) }
    fun observeAppliance(id: Long) = repo.appliances.observe(id)
    suspend fun saveImage(uri: Uri, folder: String, prefix: String): String? = repo.saveImage(uri, folder, prefix)

    /** On-device OCR of an invoice photo. */
    suspend fun scanInvoice(uri: Uri): InvoiceData? {
        _busy.value = tr("Reading invoice…")
        return try { InvoiceScanner.scan(getApplication(), uri) } finally { _busy.value = null }
    }

    /** Backup password held while the system file picker is open (survives rotation; never written to disk). */
    private var pendingBackupPass: CharArray? = null
    fun holdBackupPass(p: CharArray) { pendingBackupPass?.fill(' '); pendingBackupPass = p }
    fun takeBackupPass(): CharArray? = pendingBackupPass.also { pendingBackupPass = null }

    fun backupNow(uri: Uri, pass: CharArray, photos: Boolean, remember: Boolean) = viewModelScope.launch {
        _busy.value = tr("Encrypting backup…")
        try {
            val info = backup.export(uri, pass, photos)
            if (remember) {
                runCatching { getApplication<Application>().contentResolver.takePersistableUriPermission(uri, android.content.Intent.FLAG_GRANT_READ_URI_PERMISSION or android.content.Intent.FLAG_GRANT_WRITE_URI_PERMISSION) }
                val sealed = PassVault.seal(pass)
                updateSettings { it.copy(backupUri = uri.toString(), backupPassEnc = sealed, autoBackup = sealed != null, backupPhotos = photos) }
            }
            toast(tr("Backed up {0} transactions", info.transactions) + (if (info.photos > 0) tr(" and {0} photos", info.photos) else "") + tr(" ({0} KB)", info.bytes / 1024))
        } catch (e: BackupException) { toast(e.message ?: tr("Backup failed")) } catch (e: Exception) { toast(tr("Backup failed: {0}", e.javaClass.simpleName)) }
        finally { _busy.value = null; pass.fill(' ') }
    }

    fun restoreBackup(uri: Uri, pass: CharArray, done: () -> Unit = {}) = viewModelScope.launch {
        _busy.value = tr("Restoring…")
        try {
            val info = backup.restore(uri, pass)
            toast(tr("Restored {0} transactions", info.transactions) + if (info.photos > 0) tr(" and {0} photos", info.photos) else "")
            done()
        } catch (e: BackupException) { toast(e.message ?: tr("Restore failed")) } catch (e: Exception) { toast(tr("Restore failed: {0}", e.javaClass.simpleName)) }
        finally { _busy.value = null; pass.fill(' ') }
    }

    fun stopAutoBackup() = updateSettings { it.copy(autoBackup = false, backupPassEnc = null) }

    fun saveBill(b: Bill) = viewModelScope.launch { if (b.id == 0L) repo.bills.insert(b) else repo.bills.update(b) }
    fun deleteBill(b: Bill) = viewModelScope.launch { repo.bills.delete(b) }
    fun saveEvent(e: TripEvent) = viewModelScope.launch {
        val saved = if (e.id == 0L) e.copy(id = repo.events.insert(e)) else { repo.events.update(e); e }
        com.ghabga.app.notify.TripReminders.schedule(getApplication(), saved)
    }

    fun deletePattern(p: com.ghabga.app.data.SmsPattern) = viewModelScope.launch { repo.patterns.delete(p) }

    fun reportSms(
        sender: String, body: String, ts: Long, amount: String, merchant: String?, direction: Direction, kind: TxnKind,
        categoryId: Long, accountId: Long, done: () -> Unit,
    ) = viewModelScope.launch {
        val learned = repo.reportMissedSms(sender, body, ts, amount, merchant, direction, kind, categoryId, accountId)
        toast(if (learned) tr("Saved. Similar messages will be detected automatically.") else tr("Saved the transaction. Couldn't learn a pattern from this text."))
        done()
    }

    fun exportCsv(uri: Uri) = viewModelScope.launch { repo.exportCsv(uri); toast(tr("Exported")) }
    fun applyRetention() = viewModelScope.launch { repo.applyRetention() }
    fun clearSmsText() = viewModelScope.launch { repo.txns.purgeAllSmsBodies(); toast(tr("Stored SMS text cleared")) }
    fun deleteSmsData() = viewModelScope.launch { repo.deleteSmsData(); toast(tr("SMS-imported data deleted")) }
    fun deleteEverything() = viewModelScope.launch { repo.deleteEverything(); toast(tr("All data deleted")) }
}
