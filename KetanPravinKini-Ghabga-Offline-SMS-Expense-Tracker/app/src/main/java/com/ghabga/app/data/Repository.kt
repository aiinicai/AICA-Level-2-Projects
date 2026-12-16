package com.ghabga.app.data

import com.ghabga.app.i18n.tr
import com.ghabga.app.notify.TripReminders

import com.ghabga.app.sms.OrderParser

import com.ghabga.app.sms.TripDetails

import android.content.Context
import android.net.Uri
import androidx.room.withTransaction
import com.ghabga.app.model.AccountType
import com.ghabga.app.model.BillType
import com.ghabga.app.model.Channel
import com.ghabga.app.model.Direction
import com.ghabga.app.model.Money
import com.ghabga.app.model.TxnKind
import com.ghabga.app.model.TxnSource
import com.ghabga.app.notify.Notifier
import com.ghabga.app.sms.Categorizer
import com.ghabga.app.sms.BankApps
import com.ghabga.app.sms.Institution
import com.ghabga.app.sms.Institutions
import com.ghabga.app.sms.PatternLearner
import com.ghabga.app.sms.SalaryDetector
import com.ghabga.app.sms.SmsDates
import com.ghabga.app.sms.SmsParser
import com.ghabga.app.sms.SmsResult
import com.ghabga.app.util.Time
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.flow.MutableSharedFlow
import kotlinx.coroutines.flow.SharedFlow
import kotlinx.coroutines.flow.asSharedFlow
import kotlinx.coroutines.withContext
import java.io.File
import java.security.MessageDigest
import java.util.concurrent.TimeUnit

enum class IngestOutcome { TRANSACTION, BILL, BILL_PAID, EVENT, NOTICE, DUPLICATE, IGNORED }

/** How far a category change reaches. */
enum class ApplyScope { ONLY_THIS, THIS_AND_FUTURE, ALL_PAST_AND_FUTURE }

class Repository(private val context: Context, val db: GhabgaDatabase, val prefs: Prefs) {

    val accounts = db.accounts()
    val categories = db.categories()
    val txns = db.txns()
    val bills = db.bills()
    val events = db.events()
    val patterns = db.patterns()
    val splits = db.splits()
    val appliances = db.appliances()
    val rules = db.rules()
    val orders = db.orders()
    val notices = db.notices()
    val memberships = db.memberships()

    /** New SMS transactions as they arrive, for the in-app animated tile. */
    private val _live = MutableSharedFlow<Long>(extraBufferCapacity = 8)
    val liveTxns: SharedFlow<Long> = _live.asSharedFlow()

    @Volatile private var seeded = false

    suspend fun ensureSeeded() {
        if (seeded) return
        // Inserting with IGNORE also adds categories introduced in app updates without touching the user's edits.
        categories.insertAll(DefaultData.categories())
        if (accounts.firstOfType(AccountType.CASH) == null) {
            accounts.insert(Account(name = "Cash", institution = "Cash", type = AccountType.CASH, last4 = "", balancePaise = 0))
        }
        repairCardBalances()
        seeded = true
    }

    // ---------------------------------------------------------------- SMS ingestion

    private fun hash(sender: String, body: String, ts: Long): String {
        val day = Time.date(ts).toString()
        val bytes = MessageDigest.getInstance("SHA-256").digest("$sender|${body.trim()}|$day".toByteArray())
        return bytes.take(16).joinToString("") { "%02x".format(it) }
    }

    /**
     * Parse one SMS and store whatever it describes. Safe to call repeatedly with the same message
     * (deduplicated by hash). [live] = message just arrived → may notify.
     */
    suspend fun ingestSms(sender: String, body: String, ts: Long, live: Boolean): IngestOutcome = withContext(Dispatchers.IO) {
        ensureSeeded()
        val h = hash(sender, body, ts)
        if (events.hashExists(h)) {
            // Older bookings were saved without the message; fill it in on a rescan.
            (SmsParser.parse(sender, body, ts) as? SmsResult.Event)?.let { r ->
                events.backfill(h, if (prefs.current.storeRawSms) body else null, TripDetails.encode(TripDetails.extract(r.type, body)))
            }
            return@withContext IngestOutcome.DUPLICATE
        }
        if (txns.hashExists(h) || bills.hashExists(h) || notices.hashExists(h)) return@withContext IngestOutcome.DUPLICATE

        // 1. Templates the user taught us take priority.
        learnedMatch(sender, body)?.let { (pattern, match) ->
            val cat = categories.get(pattern.categoryId) ?: categories.byKey("misc")!!
            val id = insertTxn(
                Txn(
                    accountId = pattern.accountId, amountPaise = match.amountPaise, direction = pattern.direction, kind = pattern.kind,
                    channel = Channel.OTHER, merchant = match.merchant, merchantKey = Categorizer.merchantKey(match.merchant),
                    categoryId = resolveCategory(match.merchant, cat.id), timestamp = ts, source = TxnSource.LEARNED,
                    smsSender = sender, smsBody = if (prefs.current.storeRawSms) body else null, smsHash = h,
                ),
                adjustBalance = true,
            )
            patterns.update(pattern.copy(hits = pattern.hits + 1))
            if (live && id > 0) afterLiveTxn(id)
            return@withContext IngestOutcome.TRANSACTION
        }

        when (val r = SmsParser.parse(sender, body, ts)) {
            is SmsResult.Txn -> {
                val id = storeParsedTxn(r, sender, body, ts, h, live)
                if (live && id > 0) afterLiveTxn(id)
                if (id > 0) IngestOutcome.TRANSACTION else IngestOutcome.DUPLICATE
            }
            is SmsResult.Bill -> { storeBill(r, h, ts); IngestOutcome.BILL }
            is SmsResult.BillPaid -> {
                bills.latestPending(r.type, r.provider, null)?.let { bills.update(it.copy(paid = true, paidAt = ts)) }
                IngestOutcome.BILL_PAID
            }
            is SmsResult.Event -> {
                val time = r.date?.let { SmsDates.toMillis(it, r.time) }
                events.insert(TripEvent(type = r.type, title = r.title, subtitle = r.subtitle, reference = r.reference, eventTime = time, smsHash = h,
                    smsBody = if (prefs.current.storeRawSms) body else null, details = TripDetails.encode(TripDetails.extract(r.type, body))))
                if (live) runCatching { TripReminders.rescheduleAll(context) }
                IngestOutcome.EVENT
            }
            is SmsResult.Notice -> {
                notices.insert(BankNotice(institution = r.institution, last4 = r.last4, kind = r.kind, postedAt = ts, smsHash = h))
                if (live && r.kind in setOf("DORMANT", "KYC") && prefs.current.healthAlerts) {
                    runCatching { com.ghabga.app.notify.Notifier.accountNotice(context, r.kind, r.institution, r.last4) }
                }
                IngestOutcome.NOTICE
            }
            is SmsResult.Ignored -> IngestOutcome.IGNORED
        }
    }

    private suspend fun learnedMatch(sender: String, body: String): Pair<SmsPattern, PatternLearner.Match>? {
        val core = Institutions.headerCore(sender)
        for (p in patterns.all()) {
            if (p.senderCore.isNotEmpty() && p.senderCore != core) continue
            PatternLearner.match(p.regex, body)?.let { return p to it }
        }
        return null
    }

    private fun blockKey(institution: String, type: AccountType, last4: String) = "$institution|${type.name}|$last4"

    private suspend fun storeParsedTxn(r: SmsResult.Txn, sender: String, body: String, ts: Long, h: String, live: Boolean, source: TxnSource = TxnSource.SMS): Long {
        val blocked = blockKey(r.institution, r.accountType, r.last4 ?: "") in prefs.current.blockedAccounts
        val account = if (blocked) null else findOrCreateAccount(r.institution, r.accountType, r.last4 ?: "", r.network)
        if (account == null) return storeUnlinked(r, sender, body, ts, h, source)

        // The wallet's own "money added" SMS for a top-up we already recorded from the bank side → merge, don't double count.
        if (account.type == AccountType.WALLET && r.direction == Direction.CREDIT && r.kind == TxnKind.TRANSFER) {
            val window = TimeUnit.HOURS.toMillis(6)
            txns.syntheticWalletLeg(account.id, r.amountPaise, ts - window, ts + window)?.let { leg ->
                txns.update(leg.copy(smsHash = h, smsSender = sender, smsBody = if (prefs.current.storeRawSms) body else null, source = TxnSource.SMS))
                r.balancePaise?.let { accounts.get(account.id)?.let { a -> accounts.update(a.copy(balancePaise = it, balanceUpdatedAt = ts)) } }
                return 0
            }
        }
        // Remember the latest balance / limit the bank reported.
        if (r.balancePaise != null || r.availableLimitPaise != null) {
            val newer = (account.balanceUpdatedAt ?: 0) <= ts
            if (newer) {
                var a: Account = account
                if (r.availableLimitPaise != null) {
                    a = a.copy(availableLimitPaise = r.availableLimitPaise)
                    a.creditLimitPaise?.let { lim -> a = a.copy(balancePaise = -(lim - r.availableLimitPaise)) }
                }
                if (r.balancePaise != null && account.type != AccountType.CREDIT_CARD) a = a.copy(balancePaise = r.balancePaise)
                accounts.update(a.copy(balanceUpdatedAt = ts))
            }
        }
        // A second SMS about the same recurring charge (AutoPay notice + card spend alert, e-mandate debit + "SI processed"): keep one.
        if (source != TxnSource.NOTIFICATION) smsTwin(account.id, r, body, ts)?.let { t ->
            if (t.merchant == null && r.merchant != null) txns.update(t.copy(merchant = r.merchant, merchantKey = Categorizer.merchantKey(r.merchant)))
            return 0
        }
        // The banking app already told us about this one (same amount and direction, minutes apart): the SMS completes it.
        if (source == TxnSource.SMS) {
            val w = TWIN_WINDOW
            txns.twin(r.amountPaise, r.direction, TxnSource.NOTIFICATION, ts - w, ts + w, ts, pairedIds())?.let { t ->
                markPaired(t.id)
                val moved = t.accountId != account.id
                if (moved) adjustAccount(t.accountId, -t.signedPaise)
                txns.update(t.copy(accountId = account.id, source = TxnSource.SMS, smsSender = sender, smsHash = h,
                    smsBody = if (prefs.current.storeRawSms) body else t.smsBody, reference = t.reference ?: r.reference,
                    merchant = t.merchant ?: r.merchant, merchantKey = t.merchantKey ?: Categorizer.merchantKey(r.merchant),
                    foreignCurrency = t.foreignCurrency ?: r.foreignCurrency, foreignAmount = t.foreignAmount ?: r.foreignAmount))
                val adjustNew = if (account.type == AccountType.CREDIT_CARD) !(r.availableLimitPaise != null && account.creditLimitPaise != null) else r.balancePaise == null
                if (moved && adjustNew) adjustAccount(account.id, t.signedPaise)
                return 0
            }
        }
        val fallback = categories.byKey(if (r.channel == Channel.ATM) "cash" else r.categoryKey) ?: categories.byKey("misc")!!
        val mk = Categorizer.merchantKey(r.merchant)
        val rule = mk?.let { rules.get(it) }
        val txn = Txn(
            accountId = account.id, amountPaise = r.amountPaise, direction = r.direction,
            kind = rule?.kind ?: r.kind, channel = r.channel, merchant = r.merchant, merchantKey = mk,
            categoryId = rule?.categoryId ?: fallback.id, timestamp = ts, source = source,
            smsSender = sender, smsBody = if (prefs.current.storeRawSms) body else null, smsHash = h,
            // Only brand-new spends ask for review; history imported by a scan is trusted as auto-categorised.
            reference = r.reference, needsReview = live && rule == null && r.kind == TxnKind.EXPENSE,
            foreignCurrency = r.foreignCurrency, foreignAmount = r.foreignAmount,
        )
        val adjust = if (account.type == AccountType.CREDIT_CARD) !(r.availableLimitPaise != null && account.creditLimitPaise != null)
            else r.balancePaise == null
        val id = insertTxn(txn, adjustBalance = adjust)
        if (id > 0) {
            if (r.channel == Channel.ATM && r.direction == Direction.DEBIT) recordCashLeg(txn.copy(id = id))
            else if (!detectContra(txn.copy(id = id)) && r.walletTarget != null) recordWalletLeg(txn.copy(id = id), r.walletTarget)
            if (r.direction == Direction.CREDIT && txn.categoryId == categories.byKey("salary")?.id) noteSalary(r.merchant, body, ts)
            // Paying a biller from the bank settles that biller's pending bill.
            if (r.direction == Direction.DEBIT && r.kind == TxnKind.EXPENSE) {
                val hay = ((r.merchant ?: "") + " " + body).lowercase()
                bills.pendingUtilities().firstOrNull { b -> hay.contains(b.provider.lowercase()) && (b.dueDate == null || ts in (b.dueDate - TimeUnit.DAYS.toMillis(40))..(b.dueDate + TimeUnit.DAYS.toMillis(15))) }
                    ?.let { bills.update(it.copy(paid = true, paidAt = ts)) }
            }
            // A credit landing on a card settles that card's open statement.
            if (account.type == AccountType.CREDIT_CARD && r.direction == Direction.CREDIT && r.kind == TxnKind.TRANSFER && account.last4.isNotEmpty()) {
                bills.pendingCardBill(account.last4)?.let { b ->
                    if (b.minDuePaise == null || r.amountPaise >= b.minDuePaise) bills.update(b.copy(paid = true, paidAt = ts))
                }
            }
        }
        return id
    }

    /**
     * The same debit already recorded from another SMS. Only for recurring charges (the new SMS mentions AutoPay / mandate / SI /
     * subscription, or it is a subscription merchant) or when both carry the same bank reference — two genuine ₹150 coffees stay two.
     * Foreign-currency charges match within 6%, since the two messages may convert at different rates.
     */
    private suspend fun smsTwin(accountId: Long, r: SmsResult.Txn, body: String, ts: Long): Txn? {
        if (r.direction != Direction.DEBIT || r.kind == TxnKind.TRANSFER) return null
        val subsId = categories.byKey("subscriptions")?.id
        val recurring = SmsParser.isRecurring(body) || r.categoryKey == "subscriptions"
        val tol = if (r.foreignCurrency != null || recurring) r.amountPaise * 6 / 100 else 0
        val window = TimeUnit.HOURS.toMillis(if (recurring) 72 else 6)
        val mk = Categorizer.merchantKey(r.merchant)
        return txns.nearSame(accountId, r.direction, r.amountPaise - tol, r.amountPaise + tol, ts - window, ts + window, ts).firstOrNull { t ->
            val sameRef = r.reference != null && r.reference == t.reference
            val sameMerchant = mk == null || t.merchantKey == null || mk == t.merchantKey || mk.take(5) == t.merchantKey.take(5)
            val exact = t.amountPaise == r.amountPaise || r.foreignCurrency != null || t.foreignCurrency != null
            sameRef || (sameMerchant && exact && (recurring || t.categoryId == subsId))
        }
    }

    /** The SMS belongs to an account the user removed: keep the money movement, just not linked to any account. */
    private suspend fun storeUnlinked(r: SmsResult.Txn, sender: String, body: String, ts: Long, h: String, source: TxnSource = TxnSource.SMS): Long {
        val mk = Categorizer.merchantKey(r.merchant)
        val rule = mk?.let { rules.get(it) }
        val fallback = categories.byKey(if (r.channel == Channel.ATM) "cash" else r.categoryKey) ?: categories.byKey("misc")!!
        return txns.insert(
            Txn(accountId = 0, amountPaise = r.amountPaise, direction = r.direction, kind = rule?.kind ?: r.kind, channel = r.channel,
                merchant = r.merchant, merchantKey = mk, categoryId = rule?.categoryId ?: fallback.id, timestamp = ts, source = source,
                smsSender = sender, smsBody = if (prefs.current.storeRawSms) body else null, smsHash = h, reference = r.reference,
                foreignCurrency = r.foreignCurrency, foreignAmount = r.foreignAmount),
        )
    }

    private suspend fun storeBill(r: SmsResult.Bill, h: String, ts: Long = System.currentTimeMillis()) {
        val due = r.dueDate?.let { SmsDates.toMillis(it) }
        val blocked = r.last4 != null && blockKey(r.provider, AccountType.CREDIT_CARD, r.last4) in prefs.current.blockedAccounts
        val acct = if (r.type == BillType.CREDIT_CARD && r.last4 != null && !blocked) accounts.find(r.provider, AccountType.CREDIT_CARD, r.last4)
            ?: findOrCreateAccount(r.provider, AccountType.CREDIT_CARD, r.last4) else null
        // Statement SMS arrive on the statement date → learn the card's billing cycle (unless the user set it).
        if (acct != null && (acct.statementDay == null || acct.dueDay == null)) {
            accounts.update(acct.copy(statementDay = acct.statementDay ?: Time.date(ts).dayOfMonth, dueDay = acct.dueDay ?: r.dueDate?.dayOfMonth))
        }
        val existing = bills.latestPending(r.type, r.provider, r.last4)
        val sameCycle = existing != null && (existing.dueDate == null || due == null ||
            kotlin.math.abs(existing.dueDate - due) < TimeUnit.DAYS.toMillis(10))
        if (existing != null && sameCycle) {
            bills.update(existing.copy(amountPaise = r.amountPaise ?: existing.amountPaise, minDuePaise = r.minDuePaise ?: existing.minDuePaise, dueDate = due ?: existing.dueDate))
        } else {
            // A newer statement/bill replaces an older unpaid one from the same provider.
            if (existing != null && due != null && (existing.dueDate ?: 0) < due) bills.update(existing.copy(paid = true, note = "Superseded by a newer bill"))
            bills.insert(Bill(type = r.type, provider = r.provider, accountId = acct?.id, last4 = r.last4, amountPaise = r.amountPaise, minDuePaise = r.minDuePaise, dueDate = due, smsHash = h))
        }
    }

    suspend fun findOrCreateAccount(institution: String, type: AccountType, last4: String, network: String? = null): Account {
        accounts.find(institution, type, last4)?.let { a ->
            if (network != null && a.network == null) { val u = a.copy(network = network); accounts.update(u); return u }
            return a
        }
        val name = when (type) {
            AccountType.CREDIT_CARD -> "$institution Card"
            AccountType.DEBIT_CARD -> "$institution Debit Card"
            AccountType.WALLET, AccountType.MEAL_CARD -> institution
            else -> institution
        } + if (last4.isNotEmpty()) " ••$last4" else ""
        // A debit card draws from a bank account of the same bank: link it to the most recently active one.
        val parent = if (type == AccountType.DEBIT_CARD) accounts.ofInstitution(institution, AccountType.BANK).maxByOrNull { it.balanceUpdatedAt ?: it.createdAt } else null
        val count = accounts.all().size
        val id = accounts.insert(
            Account(name = name, institution = institution, type = type, last4 = last4, autoCreated = true, colorIndex = count % 6,
                parentAccountId = parent?.id, network = network, includeInTotal = type != AccountType.DEBIT_CARD),
        )
        return accounts.get(id) ?: accounts.find(institution, type, last4)!!
    }

    private suspend fun resolveCategory(merchant: String?, fallback: Long): Long =
        Categorizer.merchantKey(merchant)?.let { rules.get(it)?.categoryId } ?: fallback

    private suspend fun insertTxn(t: Txn, adjustBalance: Boolean): Long {
        val id = txns.insert(t)
        if (id > 0 && adjustBalance) adjustAccount(t.accountId, t.signedPaise)
        return id
    }

    private suspend fun adjustAccount(accountId: Long, delta: Long) {
        var a = accounts.get(accountId) ?: return
        // Debit-card spends come out of the linked bank account.
        if (a.type == AccountType.DEBIT_CARD) a = a.parentAccountId?.let { accounts.get(it) } ?: return
        if (a.balancePaise == null && a.type != AccountType.CASH && a.type != AccountType.CREDIT_CARD) return
        val next = (a.balancePaise ?: 0) + delta
        // A card's outstanding is built from the spend/payment SMS we've seen. A payment usually also covers spends from before
        // the SMS history we read, so it can't take the card "into credit" — it clears it to zero.
        accounts.update(a.copy(balancePaise = if (a.type == AccountType.CREDIT_CARD) cardOutstanding(next) else next))
    }

    /**
     * Older versions let card payments push a card's balance far above zero (e.g. ₹7.6L paid vs ₹4.7L of spends seen), which then
     * showed as a negative "You owe". Rebuild such cards by replaying their SMS history with the clear-to-zero rule.
     */
    private suspend fun repairCardBalances() {
        accounts.all().filter { it.type == AccountType.CREDIT_CARD && (it.balancePaise ?: 0) > 0 }.forEach { card ->
            val lim = card.creditLimitPaise
            val avl = card.availableLimitPaise
            val fixed = if (lim != null && avl != null) -(lim - avl) else
                txns.forAccountBetween(card.id, 0, Long.MAX_VALUE).sortedBy { it.timestamp }
                    .fold(0L) { bal, t -> cardOutstanding(bal + if (t.direction == Direction.CREDIT) t.amountPaise else -t.amountPaise) }
            accounts.update(card.copy(balancePaise = fixed))
        }
    }

    /**
     * Contra detection: a debit on one own account and an equal credit on another within 3 hours
     * (e.g. HDFC → SBI self transfer) are marked as a transfer pair and excluded from spend/income.
     */
    private suspend fun detectContra(t: Txn): Boolean {
        if (t.kind != TxnKind.EXPENSE && t.kind != TxnKind.INCOME && t.kind != TxnKind.TRANSFER) return false
        val window = TimeUnit.HOURS.toMillis(3)
        val other = if (t.direction == Direction.DEBIT) Direction.CREDIT else Direction.DEBIT
        val match = txns.transferCandidate(t.amountPaise, other, t.accountId, t.timestamp - window, t.timestamp + window) ?: return false
        if (match.accountId == 0L) return false
        // A debit card and its own bank account are the same money, never a contra pair.
        val a = accounts.get(t.accountId); val b = accounts.get(match.accountId)
        if (a?.parentAccountId == b?.id && a?.parentAccountId != null || b?.parentAccountId == a?.id && b?.parentAccountId != null) return false
        val transfer = categories.byKey("transfer")!!.id
        txns.update(match.copy(kind = TxnKind.TRANSFER, categoryId = transfer, transferPairId = t.id, needsReview = false))
        txns.update(t.copy(kind = TxnKind.TRANSFER, categoryId = transfer, transferPairId = match.id, needsReview = false))
        return true
    }

    /**
     * Bank/card → wallet top-up: the money isn't spent yet, it moved into the wallet. Record the wallet's credit leg so the
     * later wallet spend is the only expense (no double booking). If the wallet's own SMS arrives later it is merged into this leg.
     */
    private suspend fun recordWalletLeg(source: Txn, walletName: String) {
        if (blockKey(walletName, AccountType.WALLET, "") in prefs.current.blockedAccounts) return
        val wallet = accounts.ofInstitution(walletName, AccountType.WALLET).firstOrNull() ?: findOrCreateAccount(walletName, AccountType.WALLET, "")
        val transfer = categories.byKey("transfer")!!.id
        val id = insertTxn(
            Txn(accountId = wallet.id, amountPaise = source.amountPaise, direction = Direction.CREDIT, kind = TxnKind.TRANSFER,
                channel = Channel.WALLET, merchant = "Top-up from ${accounts.get(source.accountId)?.name ?: "bank"}", merchantKey = null,
                categoryId = transfer, timestamp = source.timestamp, source = source.source, transferPairId = source.id),
            adjustBalance = wallet.balancePaise != null,
        )
        if (id > 0) txns.update(source.copy(kind = TxnKind.TRANSFER, categoryId = transfer, transferPairId = id, needsReview = false, merchant = source.merchant ?: "$walletName top-up"))
    }

    /** Salary credit → remember employer and pay day (unless the user typed them). */
    private fun noteSalary(merchant: String?, body: String, ts: Long) {
        val s = prefs.current
        if (s.salaryManual) return
        val employer = SalaryDetector.employer(body, merchant) ?: s.employer
        prefs.update { it.copy(employer = employer, salaryDay = Time.date(ts).dayOfMonth) }
    }

    /** ATM withdrawal = contra: money moves from the bank account into the Cash wallet. */
    private suspend fun recordCashLeg(bankLeg: Txn) {
        val cash = accounts.firstOfType(AccountType.CASH) ?: return
        val cat = categories.byKey("cash")!!.id
        val id = insertTxn(
            Txn(accountId = cash.id, amountPaise = bankLeg.amountPaise, direction = Direction.CREDIT, kind = TxnKind.TRANSFER,
                channel = Channel.ATM, merchant = "ATM withdrawal", merchantKey = null, categoryId = cat,
                timestamp = bankLeg.timestamp, source = bankLeg.source, transferPairId = bankLeg.id),
            adjustBalance = true,
        )
        if (id > 0) txns.update(bankLeg.copy(kind = TxnKind.TRANSFER, categoryId = cat, transferPairId = id, needsReview = false))
    }

    private suspend fun afterLiveTxn(id: Long) {
        val t = txns.get(id) ?: return
        val s = prefs.current
        _live.tryEmit(id)
        if (t.direction == Direction.DEBIT) linkOrderTo(t)
        if (t.direction == Direction.DEBIT) {
            val cat = categories.get(t.categoryId)
            if (t.foreignCurrency != null && s.notifyForeign) Notifier.foreignSpend(context, t)
            else if (t.amountPaise >= s.bigSpendPaise && s.notifyBigSpend && t.kind != TxnKind.TRANSFER) Notifier.bigSpend(context, t, cat)
            else if (t.kind == TxnKind.EXPENSE && s.notifyPostSpend) Notifier.postSpend(context, t, cat)
            if (t.kind == TxnKind.EXPENSE && s.notifyBudget) checkBudgets(t)
        }
    }

    // ---------------------------------------------------------------- budgets

    suspend fun checkBudgets(t: Txn) {
        val month = Time.month()
        val ym = Time.yearMonthKey()
        prefs.current.overallBudgetPaise?.takeIf { it > 0 }?.let { budget ->
            val spent = txns.spent(month.from, month.to)
            budgetAlert("overall_$ym", "Monthly budget", spent, budget)
        }
        val cat = categories.get(t.categoryId) ?: return
        cat.monthlyBudgetPaise?.takeIf { it > 0 }?.let { cap ->
            val spent = txns.spentInCategory(cat.id, month.from, month.to)
            budgetAlert("cat_${cat.id}_$ym", cat.label, spent, cap)
        }
    }

    private fun budgetAlert(scope: String, label: String, spent: Long, budget: Long) {
        val pct = spent * 100 / budget
        when {
            pct >= 100 && prefs.firstTime("${scope}_100") -> Notifier.budget(context, scope.hashCode(), "$label exceeded",
                "You've spent ${Money.format(spent, decimals = false)} of ${Money.format(budget, decimals = false)} (${pct}%).")
            pct in 80..99 && prefs.firstTime("${scope}_80") -> Notifier.budget(context, scope.hashCode(), "$label at ${pct}%",
                "${Money.format(budget - spent, decimals = false)} left for the rest of the month.")
        }
    }

    // ---------------------------------------------------------------- manual edits

    suspend fun addManual(t: Txn): Long = withContext(Dispatchers.IO) {
        val id = insertTxn(t.copy(source = TxnSource.MANUAL, merchantKey = Categorizer.merchantKey(t.merchant)), adjustBalance = true)
        t.merchant?.let { m -> Categorizer.merchantKey(m)?.let { rules.upsert(MerchantRule(it, t.categoryId)) } }
        if (id > 0 && prefs.current.notifyBudget && t.direction == Direction.DEBIT && t.kind == TxnKind.EXPENSE) checkBudgets(t.copy(id = id))
        id
    }

    /**
     * Save an edited transaction. When the category changed and [rememberForMerchant] is set, the choice is
     * stored as a rule and applied to every past transaction from the same merchant.
     */
    suspend fun saveTxn(updated: Txn, scope: ApplyScope): Int = withContext(Dispatchers.IO) {
        val old = txns.get(updated.id) ?: return@withContext 0
        db.withTransaction {
            if (old.accountId != updated.accountId || old.signedPaise != updated.signedPaise) {
                adjustAccount(old.accountId, -old.signedPaise)
                adjustAccount(updated.accountId, updated.signedPaise)
            }
            val mk = Categorizer.merchantKey(updated.merchant)
            txns.update(updated.copy(merchantKey = mk, needsReview = false))
            var applied = 0
            if (scope != ApplyScope.ONLY_THIS && mk != null && (old.categoryId != updated.categoryId || old.kind != updated.kind)) {
                rules.upsert(MerchantRule(mk, updated.categoryId, updated.kind.takeIf { it != old.kind }))
                if (scope == ApplyScope.ALL_PAST_AND_FUTURE) applied = txns.recategoriseMerchant(mk, updated.categoryId)
            }
            applied
        }
    }

    /** Other transactions from the same merchant — used to ask "apply to all?". */
    suspend fun similarCount(t: Txn): Int = withContext(Dispatchers.IO) {
        Categorizer.merchantKey(t.merchant)?.let { txns.countForMerchant(it, t.id) } ?: 0
    }

    suspend fun confirmCategory(id: Long) = withContext(Dispatchers.IO) {
        txns.get(id)?.let { t ->
            txns.update(t.copy(needsReview = false))
            t.merchantKey?.let { rules.upsert(MerchantRule(it, t.categoryId)) }
        }
    }

    suspend fun deleteTxn(id: Long) = withContext(Dispatchers.IO) {
        val t = txns.get(id) ?: return@withContext
        adjustAccount(t.accountId, -t.signedPaise)
        t.attachmentPath?.let { File(it).delete() }
        splits.deleteFor(id)
        txns.delete(id)
    }

    // ---------- statement check ----------

    /** Everything Ghabga has for [accountId] (and debit cards linked to it) around a statement's dates. */
    suspend fun statementTxns(accountId: Long, from: java.time.LocalDate, to: java.time.LocalDate): List<Txn> = withContext(Dispatchers.IO) {
        val zone = java.time.ZoneId.systemDefault()
        val a = from.minusDays(6).atStartOfDay(zone).toInstant().toEpochMilli()
        val b = to.plusDays(6).plusDays(1).atStartOfDay(zone).toInstant().toEpochMilli()
        val ids = listOf(accountId) + accounts.all().filter { it.parentAccountId == accountId }.map { it.id }
        ids.flatMap { txns.forAccountBetween(it, a, b) }
    }

    /**
     * Adds statement lines Ghabga never saw an SMS for. They are back-dated entries, so the account balance (which the
     * bank's own SMS keeps current) is left alone.
     */
    suspend fun addFromStatement(accountId: Long, lines: List<com.ghabga.app.statement.StatementLine>): Int = withContext(Dispatchers.IO) {
        ensureSeeded()
        val zone = java.time.ZoneId.systemDefault()
        var added = 0
        for (l in lines) {
            val desc = l.description.take(60)
            val (kind, key) = when (l.kind) {
                com.ghabga.app.statement.LineKind.CHARGE -> TxnKind.EXPENSE to "fees"
                com.ghabga.app.statement.LineKind.EMI -> TxnKind.EXPENSE to "emi"
                com.ghabga.app.statement.LineKind.INTEREST -> TxnKind.INCOME to "interest"
                com.ghabga.app.statement.LineKind.REVERSAL -> TxnKind.REFUND to "refund"
                com.ghabga.app.statement.LineKind.PAYMENT -> TxnKind.TRANSFER to "transfer"
                com.ghabga.app.statement.LineKind.INCOME -> TxnKind.INCOME to Categorizer.guess(desc, desc, TxnKind.INCOME)
                com.ghabga.app.statement.LineKind.SPEND -> TxnKind.EXPENSE to Categorizer.guess(desc, desc, TxnKind.EXPENSE)
            }
            val mk = Categorizer.merchantKey(desc)
            val rule = mk?.let { rules.get(it) }
            val cat = rule?.categoryId ?: (categories.byKey(key) ?: categories.byKey("misc")!!).id
            val id = insertTxn(
                Txn(accountId = accountId, amountPaise = l.amountPaise, direction = l.direction, kind = rule?.kind ?: kind, channel = Channel.OTHER,
                    merchant = desc, merchantKey = mk, categoryId = cat, note = tr("Added from statement"), tags = ",statement,",
                    timestamp = l.date.atTime(12, 0).atZone(zone).toInstant().toEpochMilli(), source = TxnSource.MANUAL, reference = l.reference),
                adjustBalance = false,
            )
            if (id > 0) added++
        }
        added
    }

    /** Keep these out of spending totals (a purchase and its reversal cancel out). */
    suspend fun excludeTxns(ids: Collection<Long>) = withContext(Dispatchers.IO) {
        ids.forEach { id -> txns.get(id)?.let { txns.update(it.copy(excluded = true)) } }
    }

    /** Copy a picked receipt image into private storage so it survives the source being deleted. */
    suspend fun attach(txnId: Long, uri: Uri): Boolean = withContext(Dispatchers.IO) {
        val t = txns.get(txnId) ?: return@withContext false
        val dir = File(context.filesDir, "attachments").apply { mkdirs() }
        val f = File(dir, "txn_${txnId}_${System.currentTimeMillis()}.jpg")
        context.contentResolver.openInputStream(uri)?.use { input -> f.outputStream().use { input.copyTo(it) } } ?: return@withContext false
        t.attachmentPath?.let { File(it).delete() }
        txns.update(t.copy(attachmentPath = f.absolutePath))
        true
    }

    suspend fun removeAttachment(txnId: Long) = withContext(Dispatchers.IO) {
        txns.get(txnId)?.let { t -> t.attachmentPath?.let { File(it).delete() }; txns.update(t.copy(attachmentPath = null)) }
    }

    // ---------------------------------------------------------------- splits

    suspend fun saveSplits(txnId: Long, shares: List<SplitShareInput>) = withContext(Dispatchers.IO) {
        val old = splits.all().filter { it.txnId == txnId }.associateBy { it.person.trim().lowercase() }
        val t = txns.get(txnId)
        splits.deleteFor(txnId)
        splits.insertAll(shares.filter { it.name.isNotBlank() && it.paise > 0 }.map {
            val prev = old[it.name.trim().lowercase()]
            Split(txnId = txnId, person = it.name.trim(), sharePaise = it.paise, phone = it.phone ?: prev?.phone,
                settled = prev?.settled ?: false, settledAt = prev?.settledAt, token = prev?.token ?: java.util.UUID.randomUUID().toString().take(12),
                title = t?.merchant, createdAt = prev?.createdAt ?: System.currentTimeMillis())
        })
    }

    /** A split request or "paid" reply shared from a friend's Ghabga. Returns a human summary. */
    suspend fun receiveSplit(msg: SplitMessage): String = withContext(Dispatchers.IO) {
        when (msg.kind) {
            SplitMessage.Kind.REQUEST -> {
                if (splits.byToken(msg.token).any { it.iOwe }) return@withContext "Already added: you owe ${msg.from} ${Money.format(msg.paise)}"
                splits.insert(Split(txnId = 0, person = msg.from, sharePaise = msg.paise, iOwe = true, token = msg.token, title = msg.title,
                    createdAt = msg.date, phone = msg.phone))
                "Added: you owe ${msg.from} ${Money.format(msg.paise)} for ${msg.title}"
            }
            SplitMessage.Kind.PAID -> {
                val mine = splits.byToken(msg.token).filter { !it.iOwe }
                if (mine.isEmpty()) return@withContext "No matching split found on this phone"
                mine.forEach { splits.update(it.copy(settled = true, settledAt = System.currentTimeMillis())) }
                "${mine.first().person} paid you back ${Money.format(mine.first().sharePaise)}"
            }
        }
    }

    // ---------------------------------------------------------------- categories & accounts

    suspend fun saveCategory(c: Category): Long = withContext(Dispatchers.IO) {
        if (c.id == 0L) categories.insert(c.copy(key = "custom_${System.currentTimeMillis()}", sortOrder = categories.maxSort() + 1))
        else { categories.update(c); c.id }
    }

    /** Archive a category and move its transactions/rules to [moveTo]. */
    suspend fun deleteCategory(c: Category, moveTo: Long) = withContext(Dispatchers.IO) {
        db.withTransaction {
            txns.moveCategory(c.id, moveTo)
            rules.moveCategory(c.id, moveTo)
            categories.update(c.copy(archived = true, monthlyBudgetPaise = null))
        }
    }

    suspend fun saveAccount(a: Account): Long = withContext(Dispatchers.IO) {
        val old = if (a.id == 0L) null else accounts.get(a.id)
        val lim = a.creditLimitPaise
        val avl = a.availableLimitPaise ?: old?.availableLimitPaise
        // Credit limit just entered/changed + the bank's latest "available limit" → exact outstanding right away.
        val fixed = if (a.type == AccountType.CREDIT_CARD && lim != null && avl != null && lim != old?.creditLimitPaise && avl <= lim)
            a.copy(balancePaise = -(lim - avl), availableLimitPaise = avl) else a
        if (fixed.id == 0L) accounts.insert(fixed) else { accounts.update(fixed); fixed.id }
    }

    /**
     * Remove an account. Its transactions stay (still counted as expense / income / transfer) but are no longer linked to
     * any account. Auto-detected accounts are remembered so future SMS for them don't re-create the account.
     */
    suspend fun deleteAccount(a: Account) = withContext(Dispatchers.IO) {
        db.withTransaction {
            txns.unlinkAccount(a.id)
            bills.unlinkAccount(a.id)
            accounts.unlinkChildren(a.id)
            accounts.delete(a)
        }
        if (a.autoCreated) prefs.update { it.copy(blockedAccounts = it.blockedAccounts + blockKey(a.institution, a.type, a.last4)) }
    }

    fun restoreAccountDetection() = prefs.update { it.copy(blockedAccounts = emptySet()) }

    // ---------------------------------------------------------------- images, profile, appliances

    /** Copy a picked/captured image into private storage. */
    suspend fun saveImage(uri: Uri, folder: String, prefix: String): String? = withContext(Dispatchers.IO) {
        val dir = File(context.filesDir, folder).apply { mkdirs() }
        val f = File(dir, "${prefix}_${System.currentTimeMillis()}.jpg")
        runCatching { context.contentResolver.openInputStream(uri)?.use { input -> f.outputStream().use { input.copyTo(it) } } }.getOrNull() ?: return@withContext null
        f.absolutePath
    }

    /** The uncropped photo the user picked, kept privately so the crop can be adjusted later. */
    val profileOriginal: File get() = File(File(context.filesDir, "profile"), "original.jpg")

    /** Saves the cropped square avatar (and, for a newly picked photo, a downsized copy of the original). */
    suspend fun setProfilePhotoCropped(cropped: android.graphics.Bitmap, original: android.graphics.Bitmap?): Boolean = withContext(Dispatchers.IO) {
        val dir = File(context.filesDir, "profile").apply { mkdirs() }
        val f = File(dir, "me_${System.currentTimeMillis()}.jpg")
        val ok = runCatching { f.outputStream().use { cropped.compress(android.graphics.Bitmap.CompressFormat.JPEG, 92, it) } }.getOrDefault(false)
        if (!ok) { f.delete(); return@withContext false }
        original?.let { o -> runCatching { profileOriginal.outputStream().use { o.compress(android.graphics.Bitmap.CompressFormat.JPEG, 90, it) } } }
        prefs.current.photoPath?.let { if (it != f.absolutePath) File(it).delete() }
        prefs.update { it.copy(photoPath = f.absolutePath) }
        true
    }

    suspend fun setProfilePhoto(uri: Uri): Boolean {
        val path = saveImage(uri, "profile", "me") ?: return false
        prefs.current.photoPath?.let { File(it).delete() }
        prefs.update { it.copy(photoPath = path) }
        return true
    }

    suspend fun saveAppliance(a: Appliance): Long = withContext(Dispatchers.IO) {
        if (a.id == 0L) appliances.insert(a) else { appliances.update(a); a.id }
    }

    suspend fun deleteAppliance(a: Appliance) = withContext(Dispatchers.IO) {
        a.invoicePath?.let { File(it).delete() }
        a.photoPath?.let { File(it).delete() }
        appliances.delete(a)
    }

    /** Merge [from] into [into] — useful when the same card was auto-created twice. */
    suspend fun mergeAccounts(from: Account, into: Account) = withContext(Dispatchers.IO) {
        db.withTransaction {
            txns.moveAccount(from.id, into.id)
            accounts.delete(from)
        }
    }

    // ---------------------------------------------------------------- reporting a missed SMS

    /**
     * The user reports an SMS the parser missed. We store the transaction and learn a template so the
     * next similar message from this sender is picked up automatically.
     */
    suspend fun reportMissedSms(
        sender: String, body: String, ts: Long, amountText: String, merchant: String?, direction: Direction,
        kind: TxnKind, categoryId: Long, accountId: Long,
    ): Boolean = withContext(Dispatchers.IO) {
        val amount = Money.parse(amountText) ?: return@withContext false
        val learned = PatternLearner.learn(body, amountText, merchant)
        if (learned != null) {
            patterns.insert(SmsPattern(senderCore = Institutions.headerCore(sender).takeIf { sender.isNotBlank() } ?: "", regex = learned.regex,
                direction = direction, kind = kind, categoryId = categoryId, accountId = accountId, sample = body.take(300)))
        }
        val mk = Categorizer.merchantKey(merchant)
        mk?.let { rules.upsert(MerchantRule(it, categoryId)) }
        insertTxn(
            Txn(accountId = accountId, amountPaise = amount, direction = direction, kind = kind, channel = Channel.OTHER,
                merchant = merchant?.takeIf { it.isNotBlank() }, merchantKey = mk, categoryId = categoryId, timestamp = ts,
                source = TxnSource.LEARNED, smsSender = sender, smsBody = if (prefs.current.storeRawSms) body else null,
                smsHash = hash(sender, body, ts)),
            adjustBalance = true,
        )
        learned != null
    }

    // ---------------------------------------------------------------- privacy

    // ---------------------------------------------------------------- order notifications (opt-in)

    /** Called by the notification listener for supported shopping / food apps only. Returns true if stored. */
    suspend fun ingestOrderNotification(pkg: String, title: String?, text: String?, postedAt: Long): Boolean = withContext(Dispatchers.IO) {
        val s = prefs.current
        if (!s.readOrders || pkg in s.orderApps) return@withContext false
        val p = OrderParser.parse(pkg, title, text) ?: return@withContext false
        // Several notifications describe one order (placed → on the way → delivered): merge them.
        val recent = orders.recentFor(pkg, postedAt - TimeUnit.HOURS.toMillis(if (p.app.kind == "SHOPPING") 72 else 4))
        val sameOrder = recent != null && p.status != "Membership" && recent.status != "Membership" && (p.store == null || recent.store == null || recent.store.equals(p.store, true)) &&
            (p.items == null || recent.items == null || recent.items.equals(p.items, true) || p.app.kind != "SHOPPING")
        val note = if (sameOrder) {
            val merged = recent!!.copy(store = recent.store ?: p.store, items = recent.items ?: p.items, amountPaise = recent.amountPaise ?: p.amountPaise,
                status = p.status, kind = if (p.kind != p.app.kind) p.kind else recent.kind, updatedAt = postedAt, savedPaise = recent.savedPaise ?: p.savedPaise)
            orders.update(merged); merged
        } else {
            val n = OrderNote(app = pkg, appName = p.app.name, kind = p.kind, store = p.store, items = p.items, amountPaise = p.amountPaise, status = p.status, postedAt = postedAt, savedPaise = p.savedPaise)
            n.copy(id = orders.insert(n))
        }
        if (note.txnId == null && note.amountPaise != null) {
            txns.debitByAmount(note.amountPaise, note.postedAt - TimeUnit.HOURS.toMillis(3), note.postedAt + TimeUnit.HOURS.toMillis(3))
                ?.let { orders.update(note.copy(txnId = it.id)) }
        }
        true
    }

    // ---------------------------------------------------------------- banking-app notifications (opt-in, allow-listed apps only)

    /**
     * A notification from a banking / wallet app the user ticked. Only transactions are kept (never OTPs, offers or notices),
     * and one the bank also sent by SMS is stored once: whichever arrives second just completes the first.
     */
    suspend fun ingestBankNotification(pkg: String, label: String, title: String?, text: String?, postedAt: Long): IngestOutcome = withContext(Dispatchers.IO) {
        val s = prefs.current
        if (!s.readBankNotifs || pkg !in s.bankApps) return@withContext IngestOutcome.IGNORED
        ensureSeeded()
        var body = BankApps.body(title, text)
        var hint = BankApps.institutionFor(pkg, label)
        if (BankApps.isTapToPay(pkg)) {
            val (synth, last4) = BankApps.tapToPayBody(title, text) ?: return@withContext IngestOutcome.IGNORED
            body = synth
            val card = last4?.let { l4 -> accounts.all().firstOrNull { it.last4 == l4 && (it.type == AccountType.CREDIT_CARD || it.type == AccountType.DEBIT_CARD) } }
            hint = card?.let { c -> (Institutions.brand(c.institution) ?: Institution(c.institution)).copy(name = c.institution, defaultType = c.type) }
                ?: Institution(label.ifBlank { "Phone wallet" }, AccountType.CREDIT_CARD)
        }
        if (body.isBlank() || body.length > 1500) return@withContext IngestOutcome.IGNORED
        val sender = BankApps.sender(pkg)
        val h = hash(sender, body, postedAt)
        if (txns.hashExists(h)) return@withContext IngestOutcome.DUPLICATE
        // Parsed under a neutral sender: a package name ("com.squareup.cash") must not be mistaken for a bank's SMS ID.
        var r = SmsParser.parse(BankApps.PARSE_SENDER, body, postedAt, hint = hint) as? SmsResult.Txn ?: return@withContext IngestOutcome.IGNORED
        // App alerts often leave out the account number: use the account already known for that bank.
        if (r.last4 == null) {
            accounts.all().filter { it.institution == r.institution && it.type == r.accountType && it.last4.isNotEmpty() }
                .maxByOrNull { it.balanceUpdatedAt ?: 0 }?.let { r = r.copy(last4 = it.last4) }
        }
        val w = TWIN_WINDOW
        txns.twin(r.amountPaise, r.direction, TxnSource.SMS, postedAt - w, postedAt + w, postedAt, pairedIds())?.let { t ->
            markPaired(t.id)
            if (t.merchant == null && r.merchant != null) txns.update(t.copy(merchant = r.merchant, merchantKey = Categorizer.merchantKey(r.merchant)))
            return@withContext IngestOutcome.DUPLICATE
        }
        val id = storeParsedTxn(r, sender, body, postedAt, h, live = true, source = TxnSource.NOTIFICATION)
        if (id > 0) { afterLiveTxn(id); IngestOutcome.TRANSACTION } else IngestOutcome.DUPLICATE
    }

    private val pairPrefs by lazy { context.getSharedPreferences("notif_pairs", Context.MODE_PRIVATE) }
    /** Transactions already matched across SMS and app notification, so a second identical spend isn't swallowed. */
    private fun pairedIds(): List<Long> = (pairPrefs.getStringSet("ids", null) ?: emptySet()).mapNotNull { it.toLongOrNull() }.ifEmpty { listOf(-1L) }
    private fun markPaired(id: Long) {
        val ids = (pairedIds().filter { it > 0 }.sortedDescending().take(400) + id).map { it.toString() }.toSet()
        pairPrefs.edit().putStringSet("ids", ids).apply()
    }

    /** A new bank/card spend: attach the matching order (same amount, within 3 hours) if one was seen. */
    private suspend fun linkOrderTo(t: Txn) {
        if (!prefs.current.readOrders) return
        val h = TimeUnit.HOURS.toMillis(3)
        orders.unlinkedByAmount(t.amountPaise, t.timestamp - h, t.timestamp + h)?.let { orders.update(it.copy(txnId = t.id)) }
    }

    suspend fun saveMembership(m: Membership) = withContext(Dispatchers.IO) { if (m.id == 0L) memberships.insert(m) else { memberships.update(m); m.id } }
    suspend fun deleteMembership(m: Membership) = withContext(Dispatchers.IO) { memberships.delete(m) }

    suspend fun deleteOrderHistory() = withContext(Dispatchers.IO) { orders.deleteAll() }

    suspend fun applyRetention() = withContext(Dispatchers.IO) {
        val s = prefs.current
        if (!s.storeRawSms) { txns.purgeAllSmsBodies(); events.clearAllBodies() }
        else if (s.rawSmsRetentionDays > 0) {
            val before = System.currentTimeMillis() - TimeUnit.DAYS.toMillis(s.rawSmsRetentionDays.toLong())
            txns.purgeSmsBodies(before); events.clearBodiesBefore(before)
        }
        orders.deleteBefore(System.currentTimeMillis() - TimeUnit.DAYS.toMillis(400))
        notices.deleteBefore(System.currentTimeMillis() - TimeUnit.DAYS.toMillis(800))
    }

    suspend fun deleteSmsData() = withContext(Dispatchers.IO) {
        db.withTransaction {
            txns.deleteSmsImported(); bills.deleteAll(); events.deleteAll(); patterns.deleteAll(); orders.deleteAll(); notices.deleteAll()
        }
    }

    suspend fun deleteEverything() = withContext(Dispatchers.IO) {
        db.clearAllTables()
        seeded = false
        File(context.filesDir, "attachments").deleteRecursively()
        File(context.filesDir, "appliances").deleteRecursively()
        prefs.clearFlags()
        prefs.update { it.copy(lastScanAt = 0, overallBudgetPaise = null, blockedAccounts = emptySet(), employer = "", salaryDay = 0, salaryManual = false) }
        ensureSeeded()
    }

    suspend fun exportCsv(uri: Uri) = withContext(Dispatchers.IO) {
        val cats = categories.all().associateBy { it.id }
        val accts = accounts.all().associateBy { it.id }
        context.contentResolver.openOutputStream(uri)?.bufferedWriter()?.use { w ->
            w.write("date,time,amount,direction,type,category,account,merchant,channel,tags,note,source\n")
            for (t in txns.all()) {
                fun q(s: String?) = "\"" + (s ?: "").replace("\"", "\"\"") + "\""
                w.write(listOf(
                    Time.date(t.timestamp).toString(), Time.timeOf(t.timestamp), Money.toPlainString(t.amountPaise), t.direction.name,
                    t.kind.name, q(cats[t.categoryId]?.name), q(accts[t.accountId]?.name ?: "Unlinked"), q(t.merchant), t.channel.name,
                    q(t.tagList.joinToString(" ")), q(t.note), t.source.name,
                ).joinToString(",") + "\n")
            }
        }
    }

    companion object {
        /** An app notification and the bank SMS for the same spend arrive within this of each other. */
        private val TWIN_WINDOW = TimeUnit.MINUTES.toMillis(30)
        @Volatile private var instance: Repository? = null
        fun get(context: Context): Repository = instance ?: synchronized(this) {
            instance ?: Repository(context.applicationContext, GhabgaDatabase.get(context), Prefs(context.applicationContext)).also { instance = it }
        }
    }
}

/** Card balances are ≤ 0 (negative = amount owed); a payment larger than what we've seen owed just clears the card. */
internal fun cardOutstanding(balance: Long): Long = minOf(0L, balance)
