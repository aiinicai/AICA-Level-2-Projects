package com.ghabga.app.data

import androidx.room.ColumnInfo
import androidx.room.Entity
import androidx.room.Index
import androidx.room.PrimaryKey
import com.ghabga.app.model.AccountType
import com.ghabga.app.model.BillType
import com.ghabga.app.model.Channel
import com.ghabga.app.model.Direction
import com.ghabga.app.model.EventType
import com.ghabga.app.model.TxnKind
import com.ghabga.app.model.TxnSource

/**
 * A bank account, credit card, wallet, meal card or cash pocket.
 * Accounts are created automatically the first time an SMS mentions them.
 * Credit-card balances are stored as a negative number (amount owed).
 */
@Entity(tableName = "accounts", indices = [Index(value = ["institution", "type", "last4"], unique = true)])
data class Account(
    @PrimaryKey(autoGenerate = true) val id: Long = 0,
    val name: String,
    val institution: String,
    val type: AccountType,
    /** Last digits of the account/card number, "" when not applicable (cash). */
    val last4: String = "",
    val balancePaise: Long? = null,
    val balanceUpdatedAt: Long? = null,
    val creditLimitPaise: Long? = null,
    val availableLimitPaise: Long? = null,
    val autoCreated: Boolean = false,
    val includeInTotal: Boolean = true,
    val archived: Boolean = false,
    val colorIndex: Int = 0,
    val createdAt: Long = System.currentTimeMillis(),
    /** Credit card: day of month the statement is generated (detected from statement SMS or set by the user). */
    val statementDay: Int? = null,
    /** Credit card: day of month the payment is due. */
    val dueDay: Int? = null,
    /** Debit card: the bank account it draws from. */
    val parentAccountId: Long? = null,
    /** Card network if known (Visa, Mastercard, RuPay, Amex, Diners). */
    val network: String? = null,
)

enum class CategoryGroup { EXPENSE, INCOME, OTHER }

@Entity(tableName = "categories", indices = [Index(value = ["key"], unique = true)])
data class Category(
    @PrimaryKey(autoGenerate = true) val id: Long = 0,
    /** Stable identifier used by the auto-categoriser. User-made categories get "custom_<n>". */
    val key: String,
    val name: String,
    val iconKey: String,
    val colorArgb: Int,
    val group: CategoryGroup = CategoryGroup.EXPENSE,
    /** Category-specific monthly spending cap. */
    val monthlyBudgetPaise: Long? = null,
    val isSystem: Boolean = false,
    val sortOrder: Int = 0,
    val archived: Boolean = false,
) {
    /** Name in the app language. Built-in names are translated; names the user typed are shown as typed. */
    val label: String get() = com.ghabga.app.i18n.tr(name)
}

@Entity(
    tableName = "transactions",
    indices = [
        Index("accountId"), Index("categoryId"), Index("timestamp"), Index("merchantKey"),
        Index(value = ["smsHash"], unique = true),
    ],
)
data class Txn(
    @PrimaryKey(autoGenerate = true) val id: Long = 0,
    /** 0 = not linked to any account (e.g. the account was deleted by the user). */
    val accountId: Long,
    val amountPaise: Long,
    val direction: Direction,
    val kind: TxnKind,
    val channel: Channel,
    val merchant: String?,
    val merchantKey: String?,
    val categoryId: Long,
    val note: String = "",
    /** Normalised as ",goa-trip,office," so `LIKE '%,tag,%'` works. */
    val tags: String = "",
    val timestamp: Long,
    val source: TxnSource,
    val smsSender: String? = null,
    /** Raw SMS text, kept only while the user's retention setting allows. */
    val smsBody: String? = null,
    val smsHash: String? = null,
    val reference: String? = null,
    /** Excluded from spending analysis (e.g. reimbursable, one-off). */
    val excluded: Boolean = false,
    /** Auto-categorised and not yet confirmed by the user. */
    val needsReview: Boolean = false,
    val attachmentPath: String? = null,
    /** For contra entries: the matching leg on the other own account. */
    val transferPairId: Long? = null,
    val createdAt: Long = System.currentTimeMillis(),
    /** Spends abroad / in another currency: ISO code and amount in that currency (×100). [amountPaise] holds the INR value. */
    val foreignCurrency: String? = null,
    val foreignAmount: Long? = null,
) {
    val tagList: List<String> get() = tags.split(',').filter { it.isNotBlank() }

    /** Positive for money in, negative for money out. */
    val signedPaise: Long get() = if (direction == Direction.CREDIT) amountPaise else -amountPaise

    companion object {
        fun normaliseTags(input: Collection<String>): String {
            val clean = input.map { it.trim().lowercase().replace(Regex("[^a-z0-9\\- ]"), "").replace(' ', '-') }
                .filter { it.isNotBlank() }.distinct()
            return if (clean.isEmpty()) "" else clean.joinToString(",", prefix = ",", postfix = ",")
        }
    }
}

/** Remembered category choice for a merchant ("always put Swiggy in Food"). */
@Entity(tableName = "merchant_rules")
data class MerchantRule(
    @PrimaryKey val merchantKey: String,
    val categoryId: Long,
    val kind: TxnKind? = null,
    val updatedAt: Long = System.currentTimeMillis(),
)

@Entity(tableName = "bills", indices = [Index(value = ["smsHash"], unique = true), Index("dueDate")])
data class Bill(
    @PrimaryKey(autoGenerate = true) val id: Long = 0,
    val type: BillType,
    val provider: String,
    val accountId: Long? = null,
    val last4: String? = null,
    val amountPaise: Long? = null,
    val minDuePaise: Long? = null,
    val dueDate: Long? = null,
    val paid: Boolean = false,
    val paidAt: Long? = null,
    val source: TxnSource = TxnSource.SMS,
    val smsHash: String? = null,
    val lastRemindedAt: Long? = null,
    val note: String = "",
    val createdAt: Long = System.currentTimeMillis(),
)

@Entity(tableName = "trip_events", indices = [Index(value = ["smsHash"], unique = true), Index("eventTime")])
data class TripEvent(
    @PrimaryKey(autoGenerate = true) val id: Long = 0,
    val type: EventType,
    val title: String,
    val subtitle: String? = null,
    val reference: String? = null,
    val eventTime: Long? = null,
    val smsHash: String? = null,
    val source: TxnSource = TxnSource.SMS,
    val dismissed: Boolean = false,
    val remindedAt: Long? = null,
    val createdAt: Long = System.currentTimeMillis(),
    /** Original confirmation SMS (kept per the raw-SMS retention setting). */
    val smsBody: String? = null,
    /** Copyable details (PNR, seat, gate…) as "label\u001Fvalue" pairs joined by \u001E. Kept even after the SMS text is cleared. */
    val details: String? = null,
    @ColumnInfo(defaultValue = "0") val remindMuted: Boolean = false,
)

/**
 * What was ordered, read (with the user's consent) from a food / grocery / shopping app's notification.
 * Only these parsed fields are stored — never the full notification or anything from other apps.
 */
@Entity(tableName = "order_notes", indices = [Index("postedAt")])
data class OrderNote(
    @PrimaryKey(autoGenerate = true) val id: Long = 0,
    val app: String,
    val appName: String,
    /** FOOD, GROCERY or SHOPPING */
    val kind: String,
    val store: String? = null,
    val items: String? = null,
    val amountPaise: Long? = null,
    val status: String = "",
    val postedAt: Long,
    val updatedAt: Long = postedAt,
    val txnId: Long? = null,
    /** "You saved ₹45" stated by the app (membership / offer savings), when the notification says so. */
    val savedPaise: Long? = null,
)

/**
 * Service messages from a bank that say something about the health of an account: dormant / inoperative,
 * re-KYC due, minimum-balance charges, or plain service notices. Used to spot accounts that see no real use.
 */
@Entity(tableName = "bank_notices", indices = [Index(value = ["smsHash"], unique = true), Index("institution")])
data class BankNotice(
    @PrimaryKey(autoGenerate = true) val id: Long = 0,
    val institution: String,
    val last4: String? = null,
    /** DORMANT, KYC, MIN_BALANCE or SERVICE */
    val kind: String,
    val postedAt: Long,
    val smsHash: String,
)

/** A paid membership / subscription (Swiggy One, Zomato Gold, Uber One, Prime, Netflix…) added or confirmed by the user. */
@Entity(tableName = "memberships")
data class Membership(
    @PrimaryKey(autoGenerate = true) val id: Long = 0,
    /** Plan key from [com.ghabga.app.ui.MembershipPlans] ("swiggy_one", "netflix", "other"…). */
    val plan: String,
    val name: String,
    val pricePaise: Long,
    val startAt: Long,
    val months: Int = 1,
    val txnId: Long? = null,
    /** User's own estimate of the saving per order / ride (overrides the plan default). */
    val benefitPerOrderPaise: Long? = null,
    /** Hide an auto-detected membership (the user said it isn't one). */
    val hidden: Boolean = false,
    val createdAt: Long = System.currentTimeMillis(),
)

/** A template learned from an SMS the user reported as "missed". */
@Entity(tableName = "sms_patterns")
data class SmsPattern(
    @PrimaryKey(autoGenerate = true) val id: Long = 0,
    val senderCore: String,
    val regex: String,
    val direction: Direction,
    val kind: TxnKind,
    val categoryId: Long,
    val accountId: Long,
    val sample: String,
    val hits: Int = 0,
    val createdAt: Long = System.currentTimeMillis(),
)

@Entity(tableName = "splits", indices = [Index("txnId")])
data class Split(
    @PrimaryKey(autoGenerate = true) val id: Long = 0,
    /** The shared expense; 0 for a request received from a friend's Ghabga. */
    val txnId: Long,
    val person: String,
    val sharePaise: Long,
    val settled: Boolean = false,
    val settledAt: Long? = null,
    val phone: String? = null,
    /** true = I owe this person (request received from them). */
    @ColumnInfo(defaultValue = "0") val iOwe: Boolean = false,
    /** Shared id so a friend's Ghabga can send back "paid". */
    val token: String? = null,
    val title: String? = null,
    @ColumnInfo(defaultValue = "0") val createdAt: Long = 0,
)

/** Warranty locker: an appliance or gadget with its invoice, warranty and service contacts. */
@Entity(tableName = "appliances")
data class Appliance(
    @PrimaryKey(autoGenerate = true) val id: Long = 0,
    val type: com.ghabga.app.model.ApplianceType,
    val variant: String? = null,
    val name: String,
    val brand: String? = null,
    val model: String? = null,
    val serial: String? = null,
    val purchaseDate: Long,
    val pricePaise: Long? = null,
    val warrantyMonths: Int = 12,
    /** Extra warranty on a part, e.g. "10 years on motor". */
    val extraWarranty: String? = null,
    val storeName: String? = null,
    val storePhone: String? = null,
    val storeAddress: String? = null,
    val customerCare: String? = null,
    val invoiceNo: String? = null,
    val invoicePath: String? = null,
    val photoPath: String? = null,
    val txnId: Long? = null,
    val note: String = "",
    val remindedAt: Long? = null,
    val createdAt: Long = System.currentTimeMillis(),
) {
    val warrantyEnds: Long get() = java.time.Instant.ofEpochMilli(purchaseDate).atZone(java.time.ZoneId.systemDefault())
        .plusMonths(warrantyMonths.toLong()).toInstant().toEpochMilli()
}
