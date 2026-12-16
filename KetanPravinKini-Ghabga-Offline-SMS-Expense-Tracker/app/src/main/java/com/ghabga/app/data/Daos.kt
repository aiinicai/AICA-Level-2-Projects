package com.ghabga.app.data

import androidx.room.Dao
import androidx.room.Delete
import androidx.room.Insert
import androidx.room.OnConflictStrategy
import androidx.room.Query
import androidx.room.Update
import androidx.room.Upsert
import com.ghabga.app.model.AccountType
import com.ghabga.app.model.BillType
import com.ghabga.app.model.Direction
import com.ghabga.app.model.TxnSource
import kotlinx.coroutines.flow.Flow

@Dao
interface AccountDao {
    @Query("SELECT * FROM accounts WHERE archived = 0 ORDER BY type, name")
    fun observeAll(): Flow<List<Account>>

    @Query("SELECT * FROM accounts")
    suspend fun all(): List<Account>

    @Query("SELECT * FROM accounts WHERE id = :id")
    suspend fun get(id: Long): Account?

    @Query("SELECT * FROM accounts WHERE id = :id")
    fun observe(id: Long): Flow<Account?>

    @Query("SELECT * FROM accounts WHERE institution = :institution AND type = :type AND last4 = :last4 LIMIT 1")
    suspend fun find(institution: String, type: AccountType, last4: String): Account?

    @Query("SELECT * FROM accounts WHERE type = :type ORDER BY id LIMIT 1")
    suspend fun firstOfType(type: AccountType): Account?

    @Query("SELECT * FROM accounts WHERE institution = :institution AND type = :type AND archived = 0")
    suspend fun ofInstitution(institution: String, type: AccountType): List<Account>

    @Query("UPDATE accounts SET parentAccountId = NULL WHERE parentAccountId = :id")
    suspend fun unlinkChildren(id: Long)

    @Insert(onConflict = OnConflictStrategy.REPLACE)
    suspend fun insertAll(list: List<Account>)

    @Query("DELETE FROM accounts") suspend fun deleteAll()

    @Insert(onConflict = OnConflictStrategy.IGNORE)
    suspend fun insert(a: Account): Long

    @Update suspend fun update(a: Account)
    @Delete suspend fun delete(a: Account)
}

@Dao
interface CategoryDao {
    @Query("SELECT * FROM categories WHERE archived = 0 ORDER BY sortOrder, name")
    fun observeAll(): Flow<List<Category>>

    @Query("SELECT * FROM categories")
    suspend fun all(): List<Category>

    @Query("SELECT * FROM categories WHERE `key` = :key LIMIT 1")
    suspend fun byKey(key: String): Category?

    @Query("SELECT * FROM categories WHERE id = :id")
    suspend fun get(id: Long): Category?

    @Query("SELECT COUNT(*) FROM categories")
    suspend fun count(): Int

    @Query("SELECT COALESCE(MAX(sortOrder), 0) FROM categories")
    suspend fun maxSort(): Int

    @Insert(onConflict = OnConflictStrategy.IGNORE)
    suspend fun insertAll(list: List<Category>)

    @Insert(onConflict = OnConflictStrategy.ABORT)
    suspend fun insert(c: Category): Long

    @Insert(onConflict = OnConflictStrategy.REPLACE)
    suspend fun replaceAll(list: List<Category>)

    @Query("DELETE FROM categories") suspend fun deleteAll()

    @Update suspend fun update(c: Category)
}

@Dao
interface TxnDao {
    @Query("SELECT * FROM transactions ORDER BY timestamp DESC")
    fun observeAll(): Flow<List<Txn>>

    @Query("SELECT * FROM transactions WHERE id = :id")
    fun observe(id: Long): Flow<Txn?>

    @Query("SELECT * FROM transactions WHERE id = :id")
    suspend fun get(id: Long): Txn?

    @Query("SELECT * FROM transactions ORDER BY timestamp DESC")
    suspend fun all(): List<Txn>

    @Query("SELECT EXISTS(SELECT 1 FROM transactions WHERE smsHash = :hash)")
    suspend fun hashExists(hash: String): Boolean

    @Insert(onConflict = OnConflictStrategy.IGNORE)
    suspend fun insert(t: Txn): Long

    @Update suspend fun update(t: Txn)

    @Query("DELETE FROM transactions WHERE id = :id")
    suspend fun delete(id: Long)

    /** Opposite leg of a possible self-transfer: same amount, other direction, other account, close in time. */
    @Query(
        """SELECT * FROM transactions WHERE amountPaise = :amount AND direction = :direction
           AND accountId != :accountId AND timestamp BETWEEN :from AND :to
           AND transferPairId IS NULL AND kind IN ('EXPENSE','INCOME','TRANSFER') LIMIT 1""",
    )
    suspend fun transferCandidate(amount: Long, direction: Direction, accountId: Long, from: Long, to: Long): Txn?

    @Query("UPDATE transactions SET categoryId = :categoryId, needsReview = 0 WHERE merchantKey = :merchantKey")
    suspend fun recategoriseMerchant(merchantKey: String, categoryId: Long): Int

    @Query("SELECT COUNT(*) FROM transactions WHERE merchantKey = :merchantKey AND id != :exceptId")
    suspend fun countForMerchant(merchantKey: String, exceptId: Long): Int

    /** A wallet leg Ghabga created from the bank side, waiting to be matched with the wallet's own SMS. */
    @Query(
        """SELECT * FROM transactions WHERE accountId = :accountId AND amountPaise = :amount AND direction = 'CREDIT'
           AND smsHash IS NULL AND transferPairId IS NOT NULL AND timestamp BETWEEN :from AND :to LIMIT 1""",
    )
    suspend fun syntheticWalletLeg(accountId: Long, amount: Long, from: Long, to: Long): Txn?

    /** Earlier records of possibly the same money movement on this account (for SMS-vs-SMS duplicates). */
    @Query(
        """SELECT * FROM transactions WHERE accountId = :accountId AND direction = :direction AND amountPaise BETWEEN :lo AND :hi
           AND timestamp BETWEEN :from AND :to AND source IN ('SMS','LEARNED','NOTIFICATION') ORDER BY ABS(timestamp - :at) LIMIT 5""",
    )
    suspend fun nearSame(accountId: Long, direction: Direction, lo: Long, hi: Long, from: Long, to: Long, at: Long): List<Txn>

    /** The same spend recorded from the other source (SMS vs. app notification): same amount and direction, closest in time. */
    @Query(
        """SELECT * FROM transactions WHERE amountPaise = :amount AND direction = :direction AND source = :source
           AND timestamp BETWEEN :from AND :to AND id NOT IN (:exclude) ORDER BY ABS(timestamp - :at) LIMIT 1""",
    )
    suspend fun twin(amount: Long, direction: Direction, source: TxnSource, from: Long, to: Long, at: Long, exclude: List<Long>): Txn?

    @Query("UPDATE transactions SET accountId = 0 WHERE accountId = :accountId")
    suspend fun unlinkAccount(accountId: Long): Int

    @Query("SELECT * FROM transactions WHERE direction = 'DEBIT' AND amountPaise = :amount AND timestamp BETWEEN :from AND :to ORDER BY timestamp DESC LIMIT 1")
    suspend fun debitByAmount(amount: Long, from: Long, to: Long): Txn?

    @Query("SELECT * FROM transactions WHERE accountId = :accountId AND timestamp BETWEEN :from AND :to")
    suspend fun forAccountBetween(accountId: Long, from: Long, to: Long): List<Txn>

    @Insert(onConflict = OnConflictStrategy.REPLACE)
    suspend fun insertAll(list: List<Txn>)

    @Query("UPDATE transactions SET categoryId = :to WHERE categoryId = :from")
    suspend fun moveCategory(from: Long, to: Long)

    @Query("UPDATE transactions SET accountId = :to WHERE accountId = :from")
    suspend fun moveAccount(from: Long, to: Long)

    @Query("UPDATE transactions SET smsBody = NULL WHERE smsBody IS NOT NULL AND timestamp < :before")
    suspend fun purgeSmsBodies(before: Long): Int

    @Query("UPDATE transactions SET smsBody = NULL")
    suspend fun purgeAllSmsBodies()

    @Query("DELETE FROM transactions WHERE source != 'MANUAL'")
    suspend fun deleteSmsImported()

    @Query("DELETE FROM transactions")
    suspend fun deleteAll()

    @Query(
        """SELECT COALESCE(SUM(amountPaise),0) FROM transactions WHERE direction = 'DEBIT' AND kind = 'EXPENSE'
           AND excluded = 0 AND timestamp BETWEEN :from AND :to""",
    )
    suspend fun spent(from: Long, to: Long): Long

    @Query(
        """SELECT COALESCE(SUM(amountPaise),0) FROM transactions WHERE direction = 'DEBIT' AND kind = 'EXPENSE'
           AND excluded = 0 AND categoryId = :categoryId AND timestamp BETWEEN :from AND :to""",
    )
    suspend fun spentInCategory(categoryId: Long, from: Long, to: Long): Long

    @Query("SELECT COALESCE(SUM(CASE WHEN direction='CREDIT' THEN amountPaise ELSE -amountPaise END),0) FROM transactions WHERE accountId = :accountId")
    suspend fun netForAccount(accountId: Long): Long
}

@Dao
interface RuleDao {
    @Query("SELECT * FROM merchant_rules WHERE merchantKey = :key")
    suspend fun get(key: String): MerchantRule?

    @Upsert suspend fun upsert(r: MerchantRule)

    @Query("UPDATE merchant_rules SET categoryId = :to WHERE categoryId = :from")
    suspend fun moveCategory(from: Long, to: Long)

    @Query("DELETE FROM merchant_rules")
    suspend fun deleteAll()

    @Query("SELECT * FROM merchant_rules") suspend fun all(): List<MerchantRule>
    @Insert(onConflict = OnConflictStrategy.REPLACE) suspend fun insertAll(list: List<MerchantRule>)
}

@Dao
interface BillDao {
    @Query("SELECT * FROM bills ORDER BY paid, CASE WHEN dueDate IS NULL THEN 1 ELSE 0 END, dueDate")
    fun observeAll(): Flow<List<Bill>>

    @Query("SELECT * FROM bills WHERE paid = 0 AND dueDate IS NOT NULL AND dueDate <= :until ORDER BY dueDate")
    suspend fun pendingDueBefore(until: Long): List<Bill>

    @Query("SELECT * FROM bills WHERE paid = 0 AND type = :type AND provider = :provider AND (:last4 IS NULL OR last4 = :last4) ORDER BY dueDate DESC LIMIT 1")
    suspend fun latestPending(type: BillType, provider: String, last4: String?): Bill?

    @Query("SELECT * FROM bills WHERE paid = 0 AND type = 'CREDIT_CARD' AND last4 = :last4 ORDER BY dueDate DESC LIMIT 1")
    suspend fun pendingCardBill(last4: String): Bill?

    @Query("SELECT EXISTS(SELECT 1 FROM bills WHERE smsHash = :hash)")
    suspend fun hashExists(hash: String): Boolean

    @Query("SELECT * FROM bills WHERE paid = 0 AND type != 'CREDIT_CARD'")
    suspend fun pendingUtilities(): List<Bill>

    @Insert(onConflict = OnConflictStrategy.IGNORE) suspend fun insert(b: Bill): Long
    @Update suspend fun update(b: Bill)
    @Delete suspend fun delete(b: Bill)

    @Query("DELETE FROM bills") suspend fun deleteAll()

    @Query("SELECT * FROM bills") suspend fun all(): List<Bill>
    @Insert(onConflict = OnConflictStrategy.REPLACE) suspend fun insertAll(list: List<Bill>)

    @Query("SELECT * FROM bills WHERE type = 'CREDIT_CARD' AND (accountId = :accountId OR last4 = :last4) ORDER BY dueDate DESC")
    suspend fun cardBills(accountId: Long, last4: String): List<Bill>

    @Query("UPDATE bills SET accountId = NULL WHERE accountId = :accountId")
    suspend fun unlinkAccount(accountId: Long)
}

@Dao
interface EventDao {
    @Query("SELECT * FROM trip_events WHERE dismissed = 0 ORDER BY CASE WHEN eventTime IS NULL THEN 1 ELSE 0 END, eventTime")
    fun observeAll(): Flow<List<TripEvent>>

    @Query("SELECT * FROM trip_events WHERE dismissed = 0 AND eventTime BETWEEN :from AND :to")
    suspend fun between(from: Long, to: Long): List<TripEvent>

    @Query("SELECT EXISTS(SELECT 1 FROM trip_events WHERE smsHash = :hash)")
    suspend fun hashExists(hash: String): Boolean

    @Insert(onConflict = OnConflictStrategy.IGNORE) suspend fun insert(e: TripEvent): Long
    @Update suspend fun update(e: TripEvent)
    @Delete suspend fun delete(e: TripEvent)
    @Query("DELETE FROM trip_events") suspend fun deleteAll()

    @Query("SELECT * FROM trip_events") suspend fun all(): List<TripEvent>
    @Query("SELECT * FROM trip_events WHERE id = :id") suspend fun get(id: Long): TripEvent?
    @Query("SELECT * FROM trip_events WHERE dismissed = 0 AND remindMuted = 0 AND eventTime > :now") suspend fun upcoming(now: Long): List<TripEvent>
    /** Rescanning the inbox fills in the message / details for bookings saved before they were kept. */
    @Query("UPDATE trip_events SET smsBody = COALESCE(smsBody, :body), details = COALESCE(details, :details) WHERE smsHash = :hash")
    suspend fun backfill(hash: String, body: String?, details: String?)
    /** Keeps the message for upcoming trips; clears it for trips that ended before [before]. */
    @Query("UPDATE trip_events SET smsBody = NULL WHERE smsBody IS NOT NULL AND COALESCE(eventTime, createdAt) < :before") suspend fun clearBodiesBefore(before: Long)
    @Query("UPDATE trip_events SET smsBody = NULL") suspend fun clearAllBodies()
    @Insert(onConflict = OnConflictStrategy.REPLACE) suspend fun insertAll(list: List<TripEvent>)
}

@Dao
interface PatternDao {
    @Query("SELECT * FROM sms_patterns ORDER BY hits DESC")
    suspend fun all(): List<SmsPattern>

    @Query("SELECT * FROM sms_patterns ORDER BY createdAt DESC")
    fun observeAll(): Flow<List<SmsPattern>>

    @Insert suspend fun insert(p: SmsPattern): Long
    @Update suspend fun update(p: SmsPattern)
    @Delete suspend fun delete(p: SmsPattern)
    @Query("DELETE FROM sms_patterns") suspend fun deleteAll()
    @Insert(onConflict = OnConflictStrategy.REPLACE) suspend fun insertAll(list: List<SmsPattern>)
}

@Dao
interface SplitDao {
    @Query("SELECT * FROM splits ORDER BY settled, id DESC")
    fun observeAll(): Flow<List<Split>>

    @Query("SELECT * FROM splits WHERE txnId = :txnId")
    fun observeFor(txnId: Long): Flow<List<Split>>

    @Insert(onConflict = OnConflictStrategy.REPLACE) suspend fun insertAll(list: List<Split>)
    @Insert suspend fun insert(s: Split): Long
    @Update suspend fun update(s: Split)
    @Delete suspend fun delete(s: Split)
    @Query("DELETE FROM splits WHERE txnId = :txnId AND txnId != 0") suspend fun deleteFor(txnId: Long)
    @Query("DELETE FROM splits") suspend fun deleteAll()
    @Query("SELECT * FROM splits") suspend fun all(): List<Split>
    @Query("SELECT * FROM splits WHERE token = :token") suspend fun byToken(token: String): List<Split>
}

@Dao
interface ApplianceDao {
    @Query("SELECT * FROM appliances ORDER BY purchaseDate DESC")
    fun observeAll(): Flow<List<Appliance>>

    @Query("SELECT * FROM appliances WHERE id = :id")
    fun observe(id: Long): Flow<Appliance?>

    @Query("SELECT * FROM appliances") suspend fun all(): List<Appliance>
    @Query("SELECT * FROM appliances WHERE id = :id") suspend fun get(id: Long): Appliance?
    @Query("SELECT txnId FROM appliances WHERE txnId IS NOT NULL") suspend fun linkedTxnIds(): List<Long>
    @Insert suspend fun insert(a: Appliance): Long
    @Insert(onConflict = OnConflictStrategy.REPLACE) suspend fun insertAll(list: List<Appliance>)
    @Update suspend fun update(a: Appliance)
    @Delete suspend fun delete(a: Appliance)
    @Query("DELETE FROM appliances") suspend fun deleteAll()
}

@Dao
interface OrderDao {
    @Query("SELECT * FROM order_notes ORDER BY postedAt DESC") fun observeAll(): Flow<List<OrderNote>>
    @Query("SELECT * FROM order_notes ORDER BY postedAt DESC") suspend fun all(): List<OrderNote>
    @Query("SELECT * FROM order_notes WHERE app = :app AND updatedAt >= :since ORDER BY updatedAt DESC LIMIT 1") suspend fun recentFor(app: String, since: Long): OrderNote?
    @Query("SELECT * FROM order_notes WHERE txnId = :txnId LIMIT 1") fun observeForTxn(txnId: Long): Flow<OrderNote?>
    @Query("SELECT * FROM order_notes WHERE txnId IS NULL AND amountPaise = :amount AND postedAt BETWEEN :from AND :to ORDER BY postedAt DESC LIMIT 1")
    suspend fun unlinkedByAmount(amount: Long, from: Long, to: Long): OrderNote?
    @Insert suspend fun insert(o: OrderNote): Long
    @Insert(onConflict = OnConflictStrategy.REPLACE) suspend fun insertAll(list: List<OrderNote>)
    @Update suspend fun update(o: OrderNote)
    @Query("DELETE FROM order_notes") suspend fun deleteAll()
    @Query("DELETE FROM order_notes WHERE postedAt < :before") suspend fun deleteBefore(before: Long)
}


@Dao
interface NoticeDao {
    @Query("SELECT * FROM bank_notices ORDER BY postedAt DESC") fun observeAll(): Flow<List<BankNotice>>
    @Query("SELECT * FROM bank_notices ORDER BY postedAt DESC") suspend fun all(): List<BankNotice>
    @Query("SELECT EXISTS(SELECT 1 FROM bank_notices WHERE smsHash = :hash)") suspend fun hashExists(hash: String): Boolean
    @Insert(onConflict = OnConflictStrategy.IGNORE) suspend fun insert(n: BankNotice): Long
    @Query("DELETE FROM bank_notices") suspend fun deleteAll()
    @Query("DELETE FROM bank_notices WHERE postedAt < :before") suspend fun deleteBefore(before: Long)
}

@Dao
interface MembershipDao {
    @Query("SELECT * FROM memberships ORDER BY startAt DESC") fun observeAll(): Flow<List<Membership>>
    @Query("SELECT * FROM memberships ORDER BY startAt DESC") suspend fun all(): List<Membership>
    @Insert suspend fun insert(m: Membership): Long
    @Insert suspend fun insertAll(m: List<Membership>)
    @Update suspend fun update(m: Membership)
    @Delete suspend fun delete(m: Membership)
    @Query("DELETE FROM memberships") suspend fun deleteAll()
}
