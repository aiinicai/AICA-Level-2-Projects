package com.ghabga.app

import android.app.Application
import android.graphics.Bitmap
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.compose.ui.test.junit4.createAndroidComposeRule
import androidx.compose.ui.test.onFirst
import androidx.compose.ui.test.performClick
import androidx.compose.ui.test.performScrollToIndex
import androidx.test.core.app.ApplicationProvider
import com.ghabga.app.data.SampleData
import com.ghabga.app.ui.AppViewModel
import com.ghabga.app.ui.GhabgaNav
import com.ghabga.app.ui.screens.OnboardingFlow
import com.ghabga.app.ui.theme.GhabgaTheme
import com.ghabga.app.data.ThemeMode
import kotlinx.coroutines.runBlocking
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config
import org.robolectric.annotation.GraphicsMode
import java.io.File

/**
 * Renders real screens (real Room DB, sample SMS run through the real parser) to PNGs in
 * app/build/screens. Run: ./gradlew :app:testDebugUnitTest --tests "*ScreenshotTest*"
 */
@RunWith(RobolectricTestRunner::class)
@GraphicsMode(GraphicsMode.Mode.NATIVE)
@Config(sdk = [34], qualifiers = "en-rIN-w392dp-h850dp-xhdpi")
class ScreenshotTest {
    @get:Rule val rule = createAndroidComposeRule<androidx.activity.ComponentActivity>()
    private val out = File("build/screens").apply { mkdirs() }

    /** Manually advance the clock: infinite illustration animations would otherwise never let Compose idle. */
    private fun settle(rounds: Int = 6) {
        repeat(rounds) {
            rule.mainClock.advanceTimeBy(350)
            Thread.sleep(60) // let Room deliver on its IO threads
            org.robolectric.Shadows.shadowOf(android.os.Looper.getMainLooper()).idle()
        }
    }

    private fun shot(name: String) {
        settle()
        val view = rule.activity.window.decorView
        val bmp = Bitmap.createBitmap(view.width, view.height, Bitmap.Config.ARGB_8888)
        view.draw(android.graphics.Canvas(bmp))
        File(out, "$name.png").outputStream().use { bmp.compress(Bitmap.CompressFormat.PNG, 100, it) }
    }

    /** One test method on purpose: the app's DB singleton must not outlive a Robolectric app instance. */
    @Test fun allScreens() {
        rule.mainClock.autoAdvance = false
        val app = ApplicationProvider.getApplicationContext<Application>()
        val vm = AppViewModel(app)
        var stage by mutableStateOf(0)
        var route by mutableStateOf<String?>(null)
        var dark by mutableStateOf(false)
        var fontScale by mutableStateOf(1f)
        var statement by mutableStateOf<com.ghabga.app.statement.ParsedStatement?>(null)
        rule.setContent {
            val st by vm.settings.collectAsState()
            val d = androidx.compose.ui.platform.LocalDensity.current
            androidx.compose.runtime.CompositionLocalProvider(androidx.compose.ui.platform.LocalDensity provides androidx.compose.ui.unit.Density(d.density, fontScale)) {
                GhabgaTheme(if (dark) ThemeMode.DARK else ThemeMode.LIGHT, st.palette) {
                    when (stage) {
                        0 -> OnboardingFlow(vm)
                        2 -> com.ghabga.app.ui.screens.StatementScreen(vm, androidx.navigation.compose.rememberNavController(), preview = statement)
                        else -> GhabgaNav(vm, route) { route = null }
                    }
                }
            }
        }
        shot("00_onboarding")
        // Walk the five-screen intro from the design handoff.
        listOf("Get started", "Continue", "Continue", "Continue").forEachIndexed { k, cta ->
            rule.onAllNodes(androidx.compose.ui.test.hasClickAction() and androidx.compose.ui.test.hasText(cta)).onFirst().performClick()
            shot("00_intro_${k + 2}")
        }
        rule.onAllNodes(androidx.compose.ui.test.hasClickAction() and androidx.compose.ui.test.hasText("I already have an account")).onFirst().performClick()
        shot("00_intro_restore")

        runBlocking { SampleData.load(vm.repo) }
        vm.updateSettings { it.copy(onboardingDone = true, userName = "Arjun Kumar", lastSummaryWeek = com.ghabga.app.ui.Summary.weekKey()) }
        val deadline = System.currentTimeMillis() + 20_000
        while (!(vm.txns.value.size > 50 && vm.accounts.value.size > 3 && vm.bills.value.isNotEmpty()) && System.currentTimeMillis() < deadline) settle(1)
        stage = 1
        shot("01_home")
        val firstTxn = vm.txns.value.first { it.needsReview }.id
        val day = 86_400_000L
        val wm = runBlocking {
            vm.repo.saveAppliance(com.ghabga.app.data.Appliance(type = com.ghabga.app.model.ApplianceType.WASHING_MACHINE, variant = "Front load", name = "LG 8 kg Front Load",
                brand = "LG", model = "FHM1408BDL", purchaseDate = System.currentTimeMillis() - 200 * day, pricePaise = 38_990_00, warrantyMonths = 24,
                extraWarranty = "10 years on motor", storeName = "Croma Whitefield", storePhone = "08041234567", customerCare = "18001809999"))
            vm.repo.saveAppliance(com.ghabga.app.data.Appliance(type = com.ghabga.app.model.ApplianceType.TV, variant = "55 inch", name = "Sony Bravia 55\"",
                brand = "Sony", purchaseDate = System.currentTimeMillis() - 340 * day, pricePaise = 57_990_00, warrantyMonths = 12, storeName = "Reliance Digital"))
            vm.repo.saveAppliance(com.ghabga.app.data.Appliance(type = com.ghabga.app.model.ApplianceType.REFRIGERATOR, variant = "Double door", name = "Samsung 300 L",
                brand = "Samsung", purchaseDate = System.currentTimeMillis() - 40 * day, pricePaise = 32_500_00, warrantyMonths = 12))
        }
        val card = vm.accounts.value.first { it.type == com.ghabga.app.model.AccountType.CREDIT_CARD }.id
        runBlocking {
            val now = System.currentTimeMillis()
            listOf(
                com.ghabga.app.data.OrderNote(app = "in.swiggy.android", appName = "Swiggy", kind = "FOOD", store = "Meghana Foods", items = "Chicken Biryani x1, Raita x1", amountPaise = 452_00, status = "Delivered", postedAt = now - 2 * day),
                com.ghabga.app.data.OrderNote(app = "com.application.zomato", appName = "Zomato", kind = "FOOD", store = "Truffles", items = "Chicken Biryani x1, Brownie x1", amountPaise = 610_00, status = "Delivered", postedAt = now - 5 * day),
                com.ghabga.app.data.OrderNote(app = "com.grofers.customerapp", appName = "Blinkit", kind = "GROCERY", items = "Amul Milk 1L, Bread and 3 more items", amountPaise = 389_00, status = "Delivered", postedAt = now - day),
                com.ghabga.app.data.OrderNote(app = "in.amazon.mShop.android.shopping", appName = "Amazon", kind = "SHOPPING", items = "boAt Rockerz 450 Headphones", status = "Shipped", postedAt = now - 3 * day),
            ).forEach { vm.repo.orders.insert(it) }
            val nowMs = System.currentTimeMillis(); val d = 86_400_000L
            vm.repo.orders.insert(com.ghabga.app.data.OrderNote(app = "com.ubercab", appName = "Uber", kind = "RIDE", store = "Uber Black", amountPaise = 124000, status = "Completed", postedAt = nowMs - 6 * d))
            vm.repo.orders.insert(com.ghabga.app.data.OrderNote(app = "com.ubercab", appName = "Uber", kind = "RIDE", store = "Uber Go", amountPaise = 31000, status = "Completed", postedAt = nowMs - 3 * d))
            vm.repo.memberships.insert(com.ghabga.app.data.Membership(plan = "swiggy_one", name = "Swiggy One", pricePaise = 29900, startAt = nowMs - 40 * d, months = 3))
            vm.repo.memberships.insert(com.ghabga.app.data.Membership(plan = "netflix", name = "Netflix", pricePaise = 64900, startAt = nowMs - 12 * d, months = 1))
            vm.repo.notices.insert(com.ghabga.app.data.BankNotice(institution = "Saraswat Bank", last4 = "3456", kind = "DORMANT", postedAt = nowMs - 9 * d, smsHash = "s1"))
            vm.repo.notices.insert(com.ghabga.app.data.BankNotice(institution = "State Bank of India", last4 = "5678", kind = "KYC", postedAt = nowMs - 4 * d, smsHash = "s2"))
        }
        vm.updateSettings { it.copy(readOrders = true, gender = "female") }
        listOf(1 to "02_activity", 2 to "03_insights", 3 to "04_accounts", 0 to "01b_home_avatar").forEach { (i, name) ->
            com.ghabga.app.ui.TabBus.request.value = i
            shot(name)
        }
        // Large system text (phones set to 130 %): badges and hero amounts must not wrap.
        fontScale = 1.3f
        listOf(3 to "04b_accounts_font130", 0 to "01c_home_font130").forEach { (i, name) ->
            com.ghabga.app.ui.TabBus.request.value = i
            shot(name)
        }
        fontScale = 1f
        listOf(
            "summary" to "30_summary", "value" to "31_value", "health" to "32_health", "budgets" to "05_budgets", "bills" to "06_bills", "events" to "07_events", "txn/$firstTxn" to "08_txn_detail",
            "add" to "09_add", "categories" to "10_categories", "split/$firstTxn" to "11_split", "report" to "12_report",
            "more" to "13_more", "settings" to "14_settings", "account/$card" to "16_card_detail", "splits" to "17_splits",
            "appliances" to "18_appliances", "appliance/$wm" to "19_appliance_detail", "appliance_edit" to "20_appliance_edit",
            "story" to "21_story", "backup" to "22_backup", "themes" to "23_themes", "security" to "24_security",
            "order_access" to "25_order_access", "legal/privacy" to "26_privacy",
        ).forEach { (r, name) ->
            route = r
            shot(name)
        }
        vm.updateSettings { it.copy(palette = "ocean") }
        route = "themes"
        shot("27_themes_ocean")
        dark = true
        vm.updateSettings { it.copy(palette = "royal") }
        route = "home"
        shot("15_home_dark_royal")

        // Statement check, fed last month's sample bank lines plus a few the SMS never mentioned.
        dark = false
        vm.updateSettings { it.copy(palette = "forest") }
        statement = com.ghabga.app.statement.StatementParser.fromTable(com.ghabga.app.statement.StatementReader.Csv.rows(sampleStatementCsv()))
        stage = 2
        shot("33_statement")
        rule.onAllNodes(androidx.compose.ui.test.hasScrollAction()).onFirst().performScrollToIndex(5)
        shot("34_statement_more")
    }

    /** Last month's HDFC XX4821 lines from the sample SMS, plus a missed spend, an EMI, charges, a refund pair and interest. */
    private fun sampleStatementCsv(): String {
        val zone = java.time.ZoneId.systemDefault()
        val month = java.time.LocalDate.now().minusMonths(1)
        val f = java.time.format.DateTimeFormatter.ofPattern("dd/MM/yy")
        fun m(p: Long) = if (p == 0L) "" else "\"" + String.format(java.util.Locale.US, "%,.2f", p / 100.0) + "\""
        val rows = ArrayList<Triple<java.time.LocalDate, String, Pair<Long, Long>>>()
        for (sms in SampleData.generate()) {
            val r = com.ghabga.app.sms.SmsParser.parse(sms.sender, sms.body, sms.ts, zone) as? com.ghabga.app.sms.SmsResult.Txn ?: continue
            val d = java.time.Instant.ofEpochMilli(sms.ts).atZone(zone).toLocalDate()
            if (r.last4 != "4821" || d.year != month.year || d.month != month.month) continue
            val debit = r.direction == com.ghabga.app.model.Direction.DEBIT
            rows += Triple(d, (if (debit) "UPI-" else "NEFT CR-") + (r.merchant ?: "TRANSFER").uppercase(), if (debit) r.amountPaise to 0L else 0L to r.amountPaise)
        }
        fun add(day: Int, text: String, dr: Long = 0, cr: Long = 0) { rows += Triple(month.withDayOfMonth(day), text, dr to cr) }
        add(8, "POS 4321XXXXXXXX4821 AMAZON RETAIL INDIA", dr = 2_349_00)
        add(10, "EMI 0012 OF 0024 BAJAJ FINANCE LTD LOAN", dr = 4_250_00)
        add(15, "SMS ALERT CHARGES QTR", dr = 15_00); add(15, "GST ON SMS ALERT CHARGES", dr = 2_70)
        add(20, "DEBIT CARD ANNUAL FEE 4821", dr = 500_00); add(20, "IGST ON DEBIT CARD ANNUAL FEE", dr = 90_00)
        add(22, "UPI-FLIPKART INTERNET", dr = 1_299_00); add(24, "REV-UPI-FLIPKART INTERNET", cr = 1_299_00)
        add(28, "CREDIT INTEREST CAPITALISED", cr = 312_00)
        rows.sortBy { it.first }
        val sb = StringBuilder("Account No :,XXXXXXXXXX4821,,,,,\nDate,Narration,Chq./Ref.No.,Value Dt,Withdrawal Amt.,Deposit Amt.,Closing Balance\n")
        for ((d, t, a) in rows) sb.append("${d.format(f)},$t,,${d.format(f)},${m(a.first)},${m(a.second)},\n")
        return sb.toString()
    }
}
