package com.ghabga.app.data

import android.content.Context
import androidx.room.AutoMigration
import androidx.room.Database
import androidx.room.Room
import androidx.room.RoomDatabase

@Database(
    entities = [Account::class, Category::class, Txn::class, MerchantRule::class, Bill::class, TripEvent::class, SmsPattern::class, Split::class, Appliance::class, OrderNote::class, BankNotice::class, Membership::class],
    version = 4,
    exportSchema = true,
    autoMigrations = [AutoMigration(from = 1, to = 2), AutoMigration(from = 2, to = 3), AutoMigration(from = 3, to = 4)],
)
abstract class GhabgaDatabase : RoomDatabase() {
    abstract fun accounts(): AccountDao
    abstract fun categories(): CategoryDao
    abstract fun txns(): TxnDao
    abstract fun rules(): RuleDao
    abstract fun bills(): BillDao
    abstract fun events(): EventDao
    abstract fun patterns(): PatternDao
    abstract fun splits(): SplitDao
    abstract fun appliances(): ApplianceDao
    abstract fun orders(): OrderDao
    abstract fun notices(): NoticeDao
    abstract fun memberships(): MembershipDao

    companion object {
        @Volatile private var instance: GhabgaDatabase? = null

        fun get(context: Context): GhabgaDatabase = instance ?: synchronized(this) {
            instance ?: Room.databaseBuilder(context.applicationContext, GhabgaDatabase::class.java, "ghabga.db")
                .build().also { instance = it }
        }
    }
}
