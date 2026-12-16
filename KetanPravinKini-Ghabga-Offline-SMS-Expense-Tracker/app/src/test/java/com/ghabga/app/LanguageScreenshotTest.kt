package com.ghabga.app

import android.app.Application
import android.graphics.Bitmap
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.compose.ui.platform.LocalLayoutDirection
import androidx.compose.ui.test.junit4.createAndroidComposeRule
import androidx.compose.ui.unit.LayoutDirection
import androidx.test.core.app.ApplicationProvider
import com.ghabga.app.data.SampleData
import com.ghabga.app.data.ThemeMode
import com.ghabga.app.i18n.L10n
import com.ghabga.app.ui.AppViewModel
import com.ghabga.app.ui.GhabgaNav
import com.ghabga.app.ui.screens.OnboardingFlow
import com.ghabga.app.ui.theme.GhabgaTheme
import kotlinx.coroutines.runBlocking
import org.junit.Assert.assertEquals
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config
import org.robolectric.annotation.GraphicsMode
import java.io.File

/** Intro, Home and More in Hindi and Arabic (right-to-left), with sample data. PNGs in app/build/screens/lang_*. */
@RunWith(RobolectricTestRunner::class)
@GraphicsMode(GraphicsMode.Mode.NATIVE)
@Config(sdk = [34], qualifiers = "en-rIN-w392dp-h850dp-xhdpi")
class LanguageScreenshotTest {
    @get:Rule val rule = createAndroidComposeRule<androidx.activity.ComponentActivity>()
    private val out = File("build/screens").apply { mkdirs() }

    private fun settle(rounds: Int = 6) {
        repeat(rounds) {
            rule.mainClock.advanceTimeBy(350)
            Thread.sleep(60)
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

    @Test fun hindiAndArabic() {
        rule.mainClock.autoAdvance = false
        val app = ApplicationProvider.getApplicationContext<Application>()
        val vm = AppViewModel(app)
        vm.updateSettings { it.copy(language = "hi") }
        assertEquals("होम", com.ghabga.app.i18n.tr("Home"))
        var stage by mutableStateOf(0)
        var route by mutableStateOf<String?>(null)
        rule.setContent {
            val st by vm.settings.collectAsState()
            CompositionLocalProvider(LocalLayoutDirection provides if (L10n.isRtl) LayoutDirection.Rtl else LayoutDirection.Ltr) {
                GhabgaTheme(ThemeMode.LIGHT, st.palette) {
                    if (stage == 0) OnboardingFlow(vm) else GhabgaNav(vm, route) { route = null }
                }
            }
        }
        shot("lang_hi_intro")
        vm.updateSettings { it.copy(language = "ar") }
        shot("lang_ar_intro")

        runBlocking { SampleData.load(vm.repo) }
        vm.updateSettings { it.copy(onboardingDone = true, userName = "Arjun Kumar", language = "hi", lastSummaryWeek = com.ghabga.app.ui.Summary.weekKey()) }
        val deadline = System.currentTimeMillis() + 20_000
        while (!(vm.txns.value.size > 50 && vm.accounts.value.size > 3) && System.currentTimeMillis() < deadline) settle(1)
        stage = 1
        shot("lang_hi_home")
        route = "more"; shot("lang_hi_more")
        vm.updateSettings { it.copy(language = "ar") }
        shot("lang_ar_more")
        route = "home"; shot("lang_ar_home")
        vm.updateSettings { it.copy(language = "") }
    }
}
