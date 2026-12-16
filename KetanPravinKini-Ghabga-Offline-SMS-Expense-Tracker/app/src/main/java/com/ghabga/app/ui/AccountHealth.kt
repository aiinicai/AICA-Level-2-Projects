package com.ghabga.app.ui

import com.ghabga.app.i18n.tr
import com.ghabga.app.data.Account
import com.ghabga.app.data.BankNotice
import com.ghabga.app.data.Category
import com.ghabga.app.data.Txn
import com.ghabga.app.model.AccountType
import com.ghabga.app.model.TxnKind
import java.util.concurrent.TimeUnit

/**
 * Spots bank accounts that need attention: dormant / inoperative notices, re-KYC alerts, minimum-balance charges,
 * and accounts where the only messages are interest credits, charges and service notices (no transaction by the user).
 * Pure Kotlin so it is unit-tested.
 */
object AccountHealth {
    enum class Status(val label: String, val severity: Int) {
        DORMANT(tr("Dormant"), 5), KYC(tr("Re-KYC due"), 4), CHARGES(tr("Charges"), 3), INACTIVE(tr("Inactive"), 2), QUIET(tr("Quiet"), 1)
    }

    data class Item(
        val accountId: Long?,
        val institution: String,
        val last4: String?,
        val flags: List<Status>,
        /** Last transaction the user made (not interest / charges). */
        val lastActiveAt: Long?,
        val detail: String,
        val advice: String,
    ) {
        val status: Status get() = flags.first()
        val key: String get() = "$institution|${last4.orEmpty()}|${status.name}"
        val title: String get() = institution + (last4?.takeIf { it.isNotBlank() }?.let { " ••$it" } ?: "")
    }

    private val DAY = TimeUnit.DAYS.toMillis(1)
    private val passiveRx = Regex("\\bint(?:erest)?\\.?\\s*(?:pd|paid|credit)|\\binterest\\b|\\bcharges?\\b|non[\\s-]?maintenance|\\bfee\\b|\\bgst\\b|sms\\s+(?:alert\\s+)?ch|annual|\\bamb\\b|\\bmab\\b|dividend|\\bpenal", RegexOption.IGNORE_CASE)
    private val chargeRx = Regex("non[\\s-]?maintenance|min(?:imum)?\\s+(?:avg\\.?\\s+|average\\s+|monthly\\s+)?bal|\\bamb\\b|\\bmab\\b", RegexOption.IGNORE_CASE)

    /** Interest, charges, dividends: money that moved without the user doing anything. */
    fun isPassive(t: Txn, cats: Map<Long, Category>): Boolean {
        val key = cats[t.categoryId]?.key
        if (key == "interest" || key == "fees") return true
        val text = listOfNotNull(t.merchant, t.note, t.smsBody).joinToString(" ")
        return passiveRx.containsMatchIn(text) && (t.kind == TxnKind.INCOME || t.kind == TxnKind.EXPENSE)
    }

    fun advice(s: Status): String = when (s) {
        Status.DORMANT -> tr("Banks mark an account inoperative after about 2 years without a transaction by you. Make a small deposit or transfer, or visit the branch with your KYC to reactivate it. Close it if you don't need it.")
        Status.KYC -> tr("Complete re-KYC only through the bank's official app, net banking or branch. Never through links in SMS, WhatsApp or callers.")
        Status.CHARGES -> tr("You're paying minimum-balance charges. Top it up, ask to convert it to a zero-balance account, or close it.")
        Status.INACTIVE -> tr("Use it every few months, or move the money and close it, so it doesn't turn inoperative or keep collecting charges.")
        Status.QUIET -> tr("No transactions by you for over 3 months.")
    }

    fun compute(
        accounts: List<Account>,
        txns: List<Txn>,
        notices: List<BankNotice>,
        cats: Map<Long, Category>,
        dismissed: Set<String> = emptySet(),
        now: Long = System.currentTimeMillis(),
    ): List<Item> {
        val banks = accounts.filter { it.type == AccountType.BANK && !it.archived }
        val byAccount = txns.filter { it.accountId != 0L }.groupBy { it.accountId }
        val used = HashSet<BankNotice>()
        val out = ArrayList<Item>()

        fun matches(n: BankNotice, a: Account): Boolean {
            if (!n.institution.equals(a.institution, true)) return false
            val l = n.last4?.takeIf { it.isNotBlank() }
            if (l == null) return banks.count { it.institution.equals(a.institution, true) } == 1
            return a.last4.isNotBlank() && (a.last4.endsWith(l.takeLast(4)) || l.endsWith(a.last4.takeLast(4)))
        }

        for (a in banks) {
            val list = byAccount[a.id].orEmpty()
            val mine = notices.filter { matches(it, a) }
            used += mine
            val lastCustomer = list.filter { !isPassive(it, cats) }.maxOfOrNull { it.timestamp }
            val lastAny = (list.map { it.timestamp } + mine.map { it.postedAt }).maxOrNull()
            val charges = mine.any { it.kind == "MIN_BALANCE" && now - it.postedAt < 120 * DAY } ||
                list.any { now - it.timestamp < 120 * DAY && isPassive(it, cats) && chargeRx.containsMatchIn(listOfNotNull(it.merchant, it.smsBody).joinToString(" ")) }
            flagsFor(mine, lastCustomer, lastAny, charges, a.autoCreated || list.isNotEmpty(), now)?.let { (flags, detail) ->
                out += Item(a.id, a.institution, a.last4.ifBlank { null }, flags, lastCustomer, detail, advice(flags.first()))
            }
        }

        // Banks that only ever send notices (no account was created from a transaction).
        notices.filter { it !in used }
            .groupBy { it.institution to it.last4?.takeIf { l -> l.isNotBlank() }?.takeLast(4) }
            .forEach { (k, list) ->
                flagsFor(list, null, list.maxOf { it.postedAt }, list.any { it.kind == "MIN_BALANCE" && now - it.postedAt < 120 * DAY }, true, now)?.let { (flags, detail) ->
                    out += Item(null, k.first, k.second, flags, null, detail, advice(flags.first()))
                }
            }

        return out.filter { it.key !in dismissed }.sortedWith(compareByDescending<Item> { it.status.severity }.thenBy { it.institution })
    }

    private fun flagsFor(
        notices: List<BankNotice>, lastCustomer: Long?, lastAny: Long?, charges: Boolean, exists: Boolean, now: Long,
    ): Pair<List<Status>, String>? {
        val flags = ArrayList<Status>()
        val parts = ArrayList<String>()
        val dormant = notices.filter { it.kind == "DORMANT" }.maxByOrNull { it.postedAt }
        if (dormant != null && (lastCustomer == null || lastCustomer < dormant.postedAt)) {
            flags += Status.DORMANT; parts += tr("The bank says this account is dormant / inoperative ({0}).", com.ghabga.app.util.Time.short(dormant.postedAt))
        }
        val kyc = notices.filter { it.kind == "KYC" && now - it.postedAt < 180 * DAY }.maxByOrNull { it.postedAt }
        if (kyc != null) { flags += Status.KYC; parts += tr("Re-KYC reminder on {0}.", com.ghabga.app.util.Time.short(kyc.postedAt)) }
        if (charges) { flags += Status.CHARGES; parts += tr("Minimum-balance charges recently.") }
        val idleDays = lastCustomer?.let { (now - it) / DAY }
        val seenRecently = lastAny != null && now - lastAny < 400 * DAY
        if (exists && seenRecently && dormant == null) {
            when {
                idleDays == null -> { flags += Status.INACTIVE; parts += tr("Only interest, charges or service messages. No transaction by you in your SMS history.") }
                idleDays > 180 -> { flags += Status.INACTIVE; parts += tr("No transaction by you for {0} months; only service messages since.", idleDays / 30) }
                idleDays > 90 -> { flags += Status.QUIET; parts += tr("No transaction by you for {0} months.", idleDays / 30) }
            }
        }
        if (flags.isEmpty()) return null
        return flags.sortedByDescending { it.severity } to parts.joinToString(" ")
    }
}
