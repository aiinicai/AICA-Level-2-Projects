package com.ghabga.app.data

import android.content.Context
import android.content.SharedPreferences
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow

enum class ThemeMode { SYSTEM, LIGHT, DARK }

data class Settings(
    val onboardingDone: Boolean = false,
    val userName: String = "",
    val overallBudgetPaise: Long? = null,
    val notifyPostSpend: Boolean = true,
    val notifyBudget: Boolean = true,
    val notifyBills: Boolean = true,
    val notifyEvents: Boolean = true,
    val billReminderDays: Int = 3,
    val storeRawSms: Boolean = true,
    /** 0 = keep forever */
    val rawSmsRetentionDays: Int = 90,
    val scanDays: Int = 180,
    val lastScanAt: Long = 0,
    val themeMode: ThemeMode = ThemeMode.SYSTEM,
    val hideBalances: Boolean = false,
    /** Profile photo copied into private storage. */
    val photoPath: String? = null,
    /** Employer and salary day, detected from salary credit SMS or set by the user. */
    val employer: String = "",
    val salaryDay: Int = 0,
    val salaryManual: Boolean = false,
    val notifyBigSpend: Boolean = true,
    val bigSpendPaise: Long = 10_000_00,
    val notifyForeign: Boolean = true,
    /** Animated tile shown inside the app when a new SMS transaction arrives. */
    val inAppTiles: Boolean = true,
    /** Monthly "money story" at the start of each cycle. */
    val monthlyStory: Boolean = true,
    /** Day of month the story cycle starts (1–28); 0 = salary day. */
    val storyCycleDay: Int = 1,
    val lastStoryKey: String = "",
    /** "institution|TYPE|last4" of auto-detected accounts the user removed; their SMS stay unlinked. */
    val blockedAccounts: Set<String> = emptySet(),
    val backupUri: String? = null,
    val backupPassEnc: String? = null,
    val autoBackup: Boolean = false,
    val backupPhotos: Boolean = true,
    val lastBackupAt: Long = 0,
    /** "female", "male", "other" or "" (not said) — picks the default avatar when there's no photo. */
    val gender: String = "",
    /** Colour theme id from [com.ghabga.app.ui.theme.Palettes]. */
    val palette: String = "forest",
    /** Android 12+ wallpaper colours instead of the chosen palette. */
    val dynamicColor: Boolean = false,
    val reduceMotion: Boolean = false,
    /** User consented to reading order notifications from food / grocery / shopping apps. */
    val readOrders: Boolean = false,
    /** Packages the user switched OFF (empty = all supported apps allowed). */
    val orderApps: Set<String> = emptySet(),
    /** Opt-in: read transaction alerts from the banking / wallet apps in [bankApps] (an allow-list the user picks). */
    val readBankNotifs: Boolean = false,
    val bankApps: Set<String> = emptySet(),
    /** Extra trip reminder N hours before departure (0 = off). */
    val tripHoursBefore: Int = 3,
    /** Flight web check-in reminder (24 h before). */
    val tripCheckin: Boolean = true,
    /** Ask for fingerprint / face / screen lock when opening Ghabga. */
    val appLock: Boolean = false,
    /** Bind Ghabga (and auto-backup) to the SIM(s) present when this was turned on. */
    val simBinding: Boolean = false,
    val boundSim: String? = null,
    /** Set when the bound SIM went missing; cleared after the owner unlocks. */
    val simLocked: Boolean = false,
    /** Version of Terms & Privacy Policy the user accepted. */
    val termsVersion: Int = 0,
    /** Weekly quick summary: notification + shown once on the first open of the week. */
    val weeklySummary: Boolean = true,
    /** ISO week ("2026-W50") whose summary the user has already seen. */
    val lastSummaryWeek: String = "",
    /** Dormant / re-KYC / inactive bank account alerts. */
    val healthAlerts: Boolean = true,
    /** Health items the user dismissed ("institution|last4|STATUS"). */
    val dismissedHealth: Set<String> = emptySet(),
    /** Avatar look when there is no photo: "pro" (blazer) or "casual". */
    val avatarStyle: String = "pro",
    /** Avatar skin tone index 0..3. */
    val avatarTone: Int = 1,
    /** ISO 4217 code ("INR", "USD"…); "" = from the phone's region. Display only — amounts are not converted. */
    val currency: String = "",
    /** BCP-47 tag for number separators/grouping ("en-IN", "de-DE"…); "" = the phone's language & region. */
    val numberLocale: String = "",
    /** Short amounts: "auto", "indian" (K · L · Cr) or "intl" (K · M · B · T). */
    val compactStyle: String = "auto",
    /** App language tag ("hi", "ar" …); "" = follow the phone. */
    val language: String = "",
) {
    fun moneyRegion() = com.ghabga.app.model.Money.Region(currency, numberLocale, compactStyle)
    /** Day of month the monthly story cycle starts, resolving "salary day". */
    val storyDay: Int get() = if (storyCycleDay == 0) (if (salaryDay in 1..31) salaryDay.coerceAtMost(28) else 1) else storyCycleDay.coerceIn(1, 28)
}

/** Small settings store backed by SharedPreferences, exposed as a StateFlow for Compose. */
class Prefs(context: Context) {
    private val sp: SharedPreferences = context.getSharedPreferences("ghabga_prefs", Context.MODE_PRIVATE)
    private val _state = MutableStateFlow(read()).also {
        com.ghabga.app.model.Money.region = it.value.moneyRegion()
        com.ghabga.app.i18n.L10n.init(context.assets, it.value.language)
    }
    val state: StateFlow<Settings> = _state.asStateFlow()
    val current: Settings get() = _state.value

    private fun read() = Settings(
        onboardingDone = sp.getBoolean("onboardingDone", false),
        userName = sp.getString("userName", "") ?: "",
        overallBudgetPaise = sp.getLong("overallBudget", -1).takeIf { it >= 0 },
        notifyPostSpend = sp.getBoolean("notifyPostSpend", true),
        notifyBudget = sp.getBoolean("notifyBudget", true),
        notifyBills = sp.getBoolean("notifyBills", true),
        notifyEvents = sp.getBoolean("notifyEvents", true),
        billReminderDays = sp.getInt("billReminderDays", 3),
        storeRawSms = sp.getBoolean("storeRawSms", true),
        rawSmsRetentionDays = sp.getInt("rawSmsRetentionDays", 90),
        scanDays = sp.getInt("scanDays", 180),
        lastScanAt = sp.getLong("lastScanAt", 0),
        themeMode = runCatching { ThemeMode.valueOf(sp.getString("themeMode", "SYSTEM")!!) }.getOrDefault(ThemeMode.SYSTEM),
        hideBalances = sp.getBoolean("hideBalances", false),
        photoPath = sp.getString("photoPath", null),
        employer = sp.getString("employer", "") ?: "",
        salaryDay = sp.getInt("salaryDay", 0),
        salaryManual = sp.getBoolean("salaryManual", false),
        notifyBigSpend = sp.getBoolean("notifyBigSpend", true),
        bigSpendPaise = sp.getLong("bigSpendPaise", 10_000_00),
        notifyForeign = sp.getBoolean("notifyForeign", true),
        inAppTiles = sp.getBoolean("inAppTiles", true),
        monthlyStory = sp.getBoolean("monthlyStory", true),
        storyCycleDay = sp.getInt("storyCycleDay", 1),
        lastStoryKey = sp.getString("lastStoryKey", "") ?: "",
        blockedAccounts = sp.getStringSet("blockedAccounts", emptySet())?.toSet() ?: emptySet(),
        backupUri = sp.getString("backupUri", null),
        backupPassEnc = sp.getString("backupPassEnc", null),
        autoBackup = sp.getBoolean("autoBackup", false),
        backupPhotos = sp.getBoolean("backupPhotos", true),
        lastBackupAt = sp.getLong("lastBackupAt", 0),
        gender = sp.getString("gender", "") ?: "",
        palette = sp.getString("palette", "forest") ?: "forest",
        dynamicColor = sp.getBoolean("dynamicColor", false),
        reduceMotion = sp.getBoolean("reduceMotion", false),
        readOrders = sp.getBoolean("readOrders", false),
        orderApps = sp.getStringSet("orderApps", null)?.toSet() ?: emptySet(),
        readBankNotifs = sp.getBoolean("readBankNotifs", false),
        bankApps = sp.getStringSet("bankApps", null)?.toSet() ?: emptySet(),
        tripHoursBefore = sp.getInt("tripHoursBefore", 3),
        tripCheckin = sp.getBoolean("tripCheckin", true),
        appLock = sp.getBoolean("appLock", false),
        simBinding = sp.getBoolean("simBinding", false),
        boundSim = sp.getString("boundSim", null),
        simLocked = sp.getBoolean("simLocked", false),
        termsVersion = sp.getInt("termsVersion", 0),
        weeklySummary = sp.getBoolean("weeklySummary", true),
        lastSummaryWeek = sp.getString("lastSummaryWeek", "") ?: "",
        healthAlerts = sp.getBoolean("healthAlerts", true),
        dismissedHealth = sp.getStringSet("dismissedHealth", null)?.toSet() ?: emptySet(),
        avatarStyle = sp.getString("avatarStyle", "pro") ?: "pro",
        avatarTone = sp.getInt("avatarTone", 1),
        currency = sp.getString("currency", "") ?: "",
        numberLocale = sp.getString("numberLocale", "") ?: "",
        compactStyle = sp.getString("compactStyle", "auto") ?: "auto",
        language = sp.getString("language", "") ?: "",
    )

    fun update(block: (Settings) -> Settings) {
        val s = block(_state.value)
        sp.edit()
            .putBoolean("onboardingDone", s.onboardingDone)
            .putString("userName", s.userName)
            .putLong("overallBudget", s.overallBudgetPaise ?: -1)
            .putBoolean("notifyPostSpend", s.notifyPostSpend)
            .putBoolean("notifyBudget", s.notifyBudget)
            .putBoolean("notifyBills", s.notifyBills)
            .putBoolean("notifyEvents", s.notifyEvents)
            .putInt("billReminderDays", s.billReminderDays)
            .putBoolean("storeRawSms", s.storeRawSms)
            .putInt("rawSmsRetentionDays", s.rawSmsRetentionDays)
            .putInt("scanDays", s.scanDays)
            .putLong("lastScanAt", s.lastScanAt)
            .putString("themeMode", s.themeMode.name)
            .putBoolean("hideBalances", s.hideBalances)
            .putString("photoPath", s.photoPath)
            .putString("employer", s.employer)
            .putInt("salaryDay", s.salaryDay)
            .putBoolean("salaryManual", s.salaryManual)
            .putBoolean("notifyBigSpend", s.notifyBigSpend)
            .putLong("bigSpendPaise", s.bigSpendPaise)
            .putBoolean("notifyForeign", s.notifyForeign)
            .putBoolean("inAppTiles", s.inAppTiles)
            .putBoolean("monthlyStory", s.monthlyStory)
            .putInt("storyCycleDay", s.storyCycleDay)
            .putString("lastStoryKey", s.lastStoryKey)
            .putStringSet("blockedAccounts", s.blockedAccounts)
            .putString("backupUri", s.backupUri)
            .putString("backupPassEnc", s.backupPassEnc)
            .putBoolean("autoBackup", s.autoBackup)
            .putBoolean("backupPhotos", s.backupPhotos)
            .putLong("lastBackupAt", s.lastBackupAt)
            .putString("gender", s.gender)
            .putString("palette", s.palette)
            .putBoolean("dynamicColor", s.dynamicColor)
            .putBoolean("reduceMotion", s.reduceMotion)
            .putBoolean("readOrders", s.readOrders)
            .putStringSet("orderApps", s.orderApps)
            .putBoolean("readBankNotifs", s.readBankNotifs)
            .putStringSet("bankApps", s.bankApps)
            .putInt("tripHoursBefore", s.tripHoursBefore)
            .putBoolean("tripCheckin", s.tripCheckin)
            .putBoolean("appLock", s.appLock)
            .putBoolean("simBinding", s.simBinding)
            .putString("boundSim", s.boundSim)
            .putBoolean("simLocked", s.simLocked)
            .putInt("termsVersion", s.termsVersion)
            .putBoolean("weeklySummary", s.weeklySummary)
            .putString("lastSummaryWeek", s.lastSummaryWeek)
            .putBoolean("healthAlerts", s.healthAlerts)
            .putStringSet("dismissedHealth", s.dismissedHealth)
            .putString("avatarStyle", s.avatarStyle)
            .putInt("avatarTone", s.avatarTone)
            .putString("currency", s.currency)
            .putString("numberLocale", s.numberLocale)
            .putString("compactStyle", s.compactStyle)
            .putString("language", s.language)
            .apply()
        val old = _state.value
        if (old.currency != s.currency || old.numberLocale != s.numberLocale || old.compactStyle != s.compactStyle) {
            com.ghabga.app.model.Money.region = s.moneyRegion()
        }
        if (old.language != s.language) com.ghabga.app.i18n.L10n.apply(s.language)
        _state.value = s
    }

    /** One-shot flags so a given alert (e.g. "Food 80% of cap, Dec 2026") fires only once. */
    fun firstTime(flag: String): Boolean {
        val key = "flag_$flag"
        if (sp.getBoolean(key, false)) return false
        sp.edit().putBoolean(key, true).apply()
        return true
    }

    fun clearFlags() {
        val e = sp.edit()
        sp.all.keys.filter { it.startsWith("flag_") }.forEach { e.remove(it) }
        e.apply()
    }
}
