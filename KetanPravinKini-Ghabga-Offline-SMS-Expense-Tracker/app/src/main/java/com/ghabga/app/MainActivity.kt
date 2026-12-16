package com.ghabga.app

import android.content.Intent
import android.os.Bundle
import androidx.fragment.app.FragmentActivity
import com.ghabga.app.security.SimBinding
import com.ghabga.app.ui.screens.LockScreen
import com.ghabga.app.ui.screens.TermsGate
import com.ghabga.app.ui.Legal
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.activity.viewModels
import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.runtime.SideEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.ui.platform.LocalView
import androidx.core.view.WindowCompat
import com.ghabga.app.data.ThemeMode
import androidx.compose.runtime.getValue
import androidx.compose.animation.togetherWith
import androidx.compose.runtime.mutableStateOf
import androidx.core.splashscreen.SplashScreen.Companion.installSplashScreen
import com.ghabga.app.notify.Notifier
import com.ghabga.app.ui.AppViewModel
import com.ghabga.app.ui.GhabgaNav
import com.ghabga.app.ui.screens.OnboardingFlow
import com.ghabga.app.ui.theme.GhabgaTheme

class MainActivity : FragmentActivity() {
    private val vm: AppViewModel by viewModels()
    private val pendingRoute = mutableStateOf<String?>(null)
    /** App lock / SIM-change lock. */
    private val locked = mutableStateOf(false)
    private var backgroundAt = 0L

    override fun onCreate(savedInstanceState: Bundle?) {
        installSplashScreen()
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
        pendingRoute.value = intent?.getStringExtra(Notifier.EXTRA_ROUTE)
        if (savedInstanceState == null) handleShare(intent)
        val s0 = vm.settings.value
        locked.value = s0.onboardingDone && (s0.appLock || s0.simLocked)
        setContent {
            val settings by vm.settings.collectAsState()
            val systemDark = isSystemInDarkTheme()
            val dark = when (settings.themeMode) { ThemeMode.SYSTEM -> systemDark; ThemeMode.LIGHT -> false; ThemeMode.DARK -> true }
            // Light status-bar icons on dark backgrounds (dark theme and the deep-green onboarding).
            // Dark status-bar icons on light backgrounds; the onboarding is always ivory.
            val lightBars = !dark || !settings.onboardingDone
            val view = LocalView.current
            SideEffect {
                WindowCompat.getInsetsController(window, view).apply {
                    isAppearanceLightStatusBars = lightBars
                    isAppearanceLightNavigationBars = lightBars
                }
            }
            // Arabic lays the whole app out right-to-left; every other language left-to-right, whatever the phone uses.
            val direction = if (com.ghabga.app.i18n.L10n.isRtl) androidx.compose.ui.unit.LayoutDirection.Rtl else androidx.compose.ui.unit.LayoutDirection.Ltr
            androidx.compose.runtime.CompositionLocalProvider(androidx.compose.ui.platform.LocalLayoutDirection provides direction) {
            GhabgaTheme(settings.themeMode, settings.palette, settings.dynamicColor, settings.reduceMotion) {
                androidx.compose.animation.AnimatedContent(
                    when {
                        !settings.onboardingDone -> 0
                        locked.value || settings.simLocked -> 1
                        settings.termsVersion < Legal.VERSION -> 2
                        else -> 3
                    },
                    transitionSpec = { androidx.compose.animation.fadeIn(androidx.compose.animation.core.tween(350)) togetherWith androidx.compose.animation.fadeOut(androidx.compose.animation.core.tween(250)) },
                    label = "root",
                ) { stage ->
                    when (stage) {
                        0 -> OnboardingFlow(vm)
                        1 -> LockScreen(vm, simChanged = settings.simLocked) { locked.value = false }
                        2 -> TermsGate(vm)
                        else -> GhabgaNav(vm, pendingRoute.value) { pendingRoute.value = null }
                    }
                }
            }
            }
        }
    }

    override fun onStart() {
        super.onStart()
        val s = vm.settings.value
        if (!s.onboardingDone) return
        if (SimBinding.check(this, vm.repo.prefs)) locked.value = true
        // Re-lock after 60 s in the background.
        if (s.appLock && backgroundAt > 0 && System.currentTimeMillis() - backgroundAt > 60_000) locked.value = true
    }

    override fun onStop() {
        super.onStop()
        backgroundAt = System.currentTimeMillis()
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        intent.getStringExtra(Notifier.EXTRA_ROUTE)?.let { pendingRoute.value = it }
        handleShare(intent)
    }

    /** A split request / payment code shared into Ghabga from WhatsApp, SMS etc. */
    private fun handleShare(intent: Intent?) {
        if (intent?.action != Intent.ACTION_SEND || intent.type?.startsWith("text/") != true) return
        val text = intent.getStringExtra(Intent.EXTRA_TEXT)?.take(4000) ?: return
        if (vm.receiveShared(text)) pendingRoute.value = "splits"
        else vm.toast("No Ghabga split code found in the shared text")
    }
}
