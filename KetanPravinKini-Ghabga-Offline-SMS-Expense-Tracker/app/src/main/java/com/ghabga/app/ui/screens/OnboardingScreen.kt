package com.ghabga.app.ui.screens

import com.ghabga.app.i18n.tr
import androidx.compose.material.icons.rounded.Translate
import androidx.compose.foundation.clickable

import androidx.compose.ui.graphics.graphicsLayer

import androidx.activity.compose.BackHandler
import androidx.compose.animation.AnimatedVisibility
import androidx.compose.animation.Crossfade
import androidx.compose.animation.core.Animatable
import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.animation.core.tween
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.animation.togetherWith
import androidx.compose.foundation.interaction.MutableInteractionSource
import androidx.compose.foundation.interaction.collectIsPressedAsState
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material.icons.automirrored.rounded.ArrowBack
import androidx.compose.material3.ripple
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.ui.draw.shadow
import androidx.compose.ui.platform.LocalConfiguration
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.clearAndSetSemantics
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.unit.sp
import com.ghabga.app.ui.components.SvgIllustration
import com.ghabga.app.ui.components.rememberSvg
import com.ghabga.app.ui.theme.BrandFonts
import com.ghabga.app.ui.theme.LocalReduceMotion
import com.ghabga.app.ui.theme.Lux
import com.ghabga.app.ui.theme.rememberBrandFonts
import android.Manifest
import android.os.Build
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.animation.AnimatedContent
import androidx.compose.animation.core.animateDpAsState
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.pager.HorizontalPager
import androidx.compose.foundation.pager.rememberPagerState
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.rounded.ArrowForward
import androidx.compose.material.icons.rounded.Block
import androidx.compose.material.icons.rounded.CheckCircle
import androidx.compose.material.icons.rounded.CloudOff
import androidx.compose.material.icons.rounded.DeleteForever
import androidx.compose.material.icons.rounded.Lock
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.Icon
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.unit.dp
import com.ghabga.app.R
import com.ghabga.app.ui.AppViewModel
import com.ghabga.app.ui.ScanState
import kotlinx.coroutines.launch

private data class IntroPage(val art: String, val eyebrow: String?, val title: String, val body: String, val cta: String)

// Copy is final (design handoff). Rupee amounts inside the illustrations are sample values.
private val intro get() = listOf(
    IntroPage("onboarding/welcome.svg", null, tr("Your money, beautifully organised."), tr("Every account, card and goal in one calm, private place."), tr("Get started")),
    IntroPage("onboarding/track.svg", tr("Track"), tr("Understand where every rupee goes."), tr("Spending sorts itself into clear categories, so you see patterns, not just transactions."), tr("Continue")),
    IntroPage("onboarding/save.svg", tr("Save"), tr("Build your savings, one goal at a time."), tr("Set a goal, choose an amount and watch your jar fill with every deposit."), tr("Continue")),
    IntroPage("onboarding/grow.svg", tr("Grow"), tr("Watch your wealth grow with smarter decisions."), tr("Clear insights and gentle nudges help today\u2019s choices compound into tomorrow\u2019s wealth."), tr("Continue")),
    IntroPage("onboarding/get-started.svg", tr("Get started"), tr("Create your personal finance dashboard."), tr("Set it up in a few minutes and make it entirely yours."), tr("Create my dashboard")),
)

@Composable
fun OnboardingFlow(vm: AppViewModel) {
    var stage by rememberSaveable { mutableStateOf(0) } // 0 = intro, 1 = setup, 2 = restore
    // The design is ivory/emerald in both light and dark mode.
    MaterialTheme(colorScheme = Lux.scheme, typography = MaterialTheme.typography, shapes = MaterialTheme.shapes) {
        AnimatedContent(stage, label = "onboarding",
            transitionSpec = { fadeIn(tween(320, easing = Lux.Premium)) togetherWith fadeOut(tween(200)) }) { s ->
            when (s) {
                0 -> {
                    val st by vm.settings.collectAsState()
                    var langOpen by remember { mutableStateOf(false) }
                    Intro(onCreate = { stage = 1 }, onRestore = { stage = 2 }, language = languageLabel(st.language).substringAfter("(").substringBefore(")"), onLanguage = { langOpen = true })
                    if (langOpen) LanguageDialog(st.language, { tag -> vm.updateSettings { it.copy(language = tag) }; langOpen = false }, { langOpen = false })
                }
                2 -> RestoreIntro(vm, onBack = { stage = 0 }, onNew = { stage = 1 })
                else -> Setup(vm)
            }
        }
    }
}

/** "Replay introduction" from More: the same tour, ending back in the app (already set up, so the CTA just closes it). */
@Composable
fun IntroReplay(onDone: () -> Unit, onRestore: () -> Unit) {
    MaterialTheme(colorScheme = Lux.scheme, typography = MaterialTheme.typography, shapes = MaterialTheme.shapes) {
        Intro(onCreate = onDone, onRestore = onRestore, lastCta = tr("Back to my dashboard"), showRestore = false)
    }
}

@Composable
private fun Wordmark(fonts: BrandFonts) {
    Row(verticalAlignment = Alignment.CenterVertically, modifier = Modifier.semantics(mergeDescendants = true) { }) {
        Box(Modifier.size(34.dp).clip(RoundedCornerShape(11.dp)).background(Lux.Emerald), contentAlignment = Alignment.Center) {
            Text("G", fontFamily = fonts.display, fontWeight = FontWeight.SemiBold, fontSize = 20.sp, color = Lux.GoldLight)
        }
        Spacer(Modifier.width(10.dp))
        Text(tr("Ghabga"), fontFamily = fonts.display, fontWeight = FontWeight.SemiBold, fontSize = 21.sp, color = Lux.Text)
    }
}

@Composable
private fun RoundBack(onClick: () -> Unit) {
    Box(Modifier.size(48.dp).clip(CircleShape).background(Lux.Champagne).clickable(role = Role.Button, onClickLabel = tr("Back"), onClick = onClick)
        .semantics { contentDescription = tr("Back") }, contentAlignment = Alignment.Center) {
        Icon(Icons.AutoMirrored.Rounded.ArrowBack, null, Modifier.size(20.dp), tint = Lux.Text)
    }
}

/** Primary pill: 56dp, emerald, soft emerald shadow, presses to .97 and the deeper emerald. */
@Composable
private fun LuxButton(text: String, fonts: BrandFonts, modifier: Modifier = Modifier, enabled: Boolean = true, arrow: Boolean = true, onClick: () -> Unit) {
    val interaction = remember { MutableInteractionSource() }
    val pressed by interaction.collectIsPressedAsState()
    val reduce = LocalReduceMotion.current
    val sc by animateFloatAsState(if (pressed && !reduce) .97f else 1f, tween(120), label = "press")
    val shape = RoundedCornerShape(28.dp)
    Box(
        modifier.fillMaxWidth().height(56.dp).graphicsLayer { scaleX = sc; scaleY = sc; alpha = if (enabled) 1f else .5f }
            .shadow(if (enabled) 14.dp else 0.dp, shape, ambientColor = Lux.Emerald.copy(alpha = .28f), spotColor = Lux.Emerald.copy(alpha = .28f))
            .clip(shape).background(if (pressed) Lux.EmeraldDeep else Lux.Emerald)
            .clickable(interaction, indication = ripple(color = Lux.OnEmerald), enabled = enabled, role = Role.Button, onClick = onClick),
        contentAlignment = Alignment.Center,
    ) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            AnimatedContent(text, label = "cta", transitionSpec = { fadeIn(tween(200)) togetherWith fadeOut(tween(120)) }) { t ->
                Text(t, fontFamily = fonts.ui, fontWeight = FontWeight.SemiBold, fontSize = 16.sp, color = Lux.OnEmerald)
            }
            if (arrow) { Spacer(Modifier.width(10.dp)); Icon(Icons.AutoMirrored.Rounded.ArrowForward, null, Modifier.size(20.dp), tint = Lux.OnEmerald) }
        }
    }
}

@Composable
private fun LuxTextButton(text: String, fonts: BrandFonts, modifier: Modifier = Modifier, onClick: () -> Unit) {
    TextButton(onClick = onClick, modifier = modifier.heightIn(min = 48.dp)) {
        Text(text, fontFamily = fonts.ui, fontWeight = FontWeight.Medium, fontSize = 15.sp, color = Lux.Emerald)
    }
}

@Composable
private fun Intro(onCreate: () -> Unit, onRestore: () -> Unit, lastCta: String? = null, showRestore: Boolean = true, language: String? = null, onLanguage: (() -> Unit)? = null) {
    val fonts = rememberBrandFonts()
    val reduce = LocalReduceMotion.current
    val pager = rememberPagerState { intro.size }
    val scope = rememberCoroutineScope()
    val last = intro.lastIndex
    val page = pager.targetPage
    val small = LocalConfiguration.current.screenHeightDp < 700
    fun go(k: Int) {
        scope.launch {
            // Reduce motion: no slide, just a cross-fade of the content.
            if (reduce) pager.scrollToPage(k) else pager.animateScrollToPage(k, animationSpec = tween(320, easing = Lux.Premium))
        }
    }
    BackHandler(enabled = pager.currentPage > 0) { go(pager.currentPage - 1) }

    Column(Modifier.fillMaxSize().background(Lux.Ivory).statusBarsPadding().navigationBarsPadding()) {
        Row(Modifier.fillMaxWidth().heightIn(min = 64.dp).padding(start = 24.dp, end = 24.dp, top = 16.dp), verticalAlignment = Alignment.CenterVertically) {
            Crossfade(page == 0, label = "head") { first -> if (first) Wordmark(fonts) else RoundBack { go(pager.currentPage - 1) } }
            Spacer(Modifier.weight(1f))
            // First screen: pick a language before reading anything else.
            if (onLanguage != null && language != null && page == 0) {
                TextButton(onClick = onLanguage, modifier = Modifier.heightIn(min = 48.dp)) {
                    Icon(androidx.compose.material.icons.Icons.Rounded.Translate, null, Modifier.size(18.dp), tint = Lux.Emerald)
                    Spacer(Modifier.width(6.dp))
                    Text(language, fontFamily = fonts.ui, fontWeight = FontWeight.Medium, fontSize = 15.sp, color = Lux.Emerald)
                }
            }
            val skipAlpha by animateFloatAsState(if (page == last) 0f else 1f, tween(240), label = "skip")
            LuxTextButton(tr("Skip"), fonts, Modifier.graphicsLayer { alpha = skipAlpha }) { if (page != last) go(last) }
        }
        HorizontalPager(pager, Modifier.weight(1f).fillMaxWidth()) { i ->
            val p = intro[i]
            val active = i == pager.targetPage
            Column(Modifier.fillMaxSize().semantics { contentDescription = tr("Step {0} of {1}", i + 1, intro.size) }) {
                Box(Modifier.weight(1f).fillMaxWidth(), contentAlignment = Alignment.Center) {
                    rememberSvg(p.art, fonts.svg)?.let { doc ->
                        SvgIllustration(doc, animate = active && !reduce,
                            modifier = Modifier.fillMaxWidth().heightIn(max = if (small) 300.dp else 420.dp).aspectRatio(390f / 420f, matchHeightConstraintsFirst = true))
                    }
                }
                // Copy rises in when its slide becomes active (700ms, 18dp).
                val rise = remember { Animatable(1f) }
                LaunchedEffect(active, reduce) {
                    if (active && !reduce) { rise.snapTo(0f); rise.animateTo(1f, tween(700, easing = Lux.Premium)) } else rise.snapTo(1f)
                }
                Column(
                    Modifier.fillMaxWidth().padding(start = 28.dp, end = 28.dp, top = 8.dp, bottom = 12.dp)
                        .graphicsLayer { alpha = rise.value; translationY = (1f - rise.value) * 18.dp.toPx() },
                    verticalArrangement = Arrangement.spacedBy(14.dp),
                ) {
                    Row(horizontalArrangement = Arrangement.spacedBy(6.dp), modifier = Modifier.clearAndSetSemantics { }) {
                        intro.indices.forEach { k ->
                            val w by animateDpAsState(if (k == i) 24.dp else 8.dp, tween(240), label = "dot")
                            Box(Modifier.width(w).height(8.dp).clip(RoundedCornerShape(4.dp)).background(if (k == i) Lux.Emerald else Lux.DotOff))
                        }
                    }
                    p.eyebrow?.let {
                        Text(it.uppercase(), fontFamily = fonts.ui, fontWeight = FontWeight.SemiBold, fontSize = 12.sp, lineHeight = 16.sp, letterSpacing = 1.44.sp, color = Lux.Eyebrow)
                    }
                    Text(p.title, fontFamily = fonts.display, fontWeight = FontWeight.Medium, fontSize = if (small) 28.sp else 32.sp,
                        lineHeight = if (small) 32.sp else 37.sp, letterSpacing = (-0.64).sp, color = Lux.Text,
                        modifier = Modifier.semantics { heading() })
                    Text(p.body, fontFamily = fonts.ui, fontSize = 16.sp, lineHeight = 24.sp, color = Lux.Text2)
                }
            }
        }
        Column(Modifier.fillMaxWidth().padding(start = 24.dp, end = 24.dp, top = 8.dp, bottom = 28.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
            LuxButton(if (page == last && lastCta != null) lastCta else intro[page].cta, fonts) { if (pager.currentPage < last) go(pager.currentPage + 1) else onCreate() }
            AnimatedVisibility(page == last && showRestore) {
                LuxTextButton(tr("I already have an account"), fonts, Modifier.fillMaxWidth(), onRestore)
            }
        }
    }
}

/** "I already have an account" → Ghabga has no sign-in (nothing leaves the phone), so this restores an encrypted backup. */
@Composable
private fun RestoreIntro(vm: AppViewModel, onBack: () -> Unit, onNew: () -> Unit) {
    val fonts = rememberBrandFonts()
    val busy by vm.busy.collectAsState()
    var uri by remember { mutableStateOf<android.net.Uri?>(null) }
    val picker = rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()) { uri = it }
    BackHandler(onBack = onBack)
    Column(Modifier.fillMaxSize().background(Lux.Ivory).statusBarsPadding().navigationBarsPadding()) {
        Row(Modifier.fillMaxWidth().heightIn(min = 64.dp).padding(start = 24.dp, end = 24.dp, top = 16.dp), verticalAlignment = Alignment.CenterVertically) {
            RoundBack(onBack)
        }
        Box(Modifier.weight(1f).fillMaxWidth(), contentAlignment = Alignment.Center) {
            rememberSvg("onboarding/welcome.svg", fonts.svg)?.let { SvgIllustration(it, animate = !LocalReduceMotion.current, modifier = Modifier.fillMaxWidth().heightIn(max = 340.dp).aspectRatio(390f / 420f, matchHeightConstraintsFirst = true)) }
        }
        Column(Modifier.fillMaxWidth().padding(horizontal = 28.dp, vertical = 8.dp), verticalArrangement = Arrangement.spacedBy(14.dp)) {
            Text(tr("WELCOME BACK"), fontFamily = fonts.ui, fontWeight = FontWeight.SemiBold, fontSize = 12.sp, letterSpacing = 1.44.sp, color = Lux.Eyebrow)
            Text(tr("Restore your Ghabga backup."), fontFamily = fonts.display, fontWeight = FontWeight.Medium, fontSize = 30.sp, lineHeight = 35.sp, letterSpacing = (-0.6).sp, color = Lux.Text,
                modifier = Modifier.semantics { heading() })
            Text(tr("Ghabga has no online account \u2014 your data lives only on your phone. Choose the encrypted backup you saved to Google Drive or this phone, and enter its password."),
                fontFamily = fonts.ui, fontSize = 16.sp, lineHeight = 24.sp, color = Lux.Text2)
        }
        Column(Modifier.fillMaxWidth().padding(start = 24.dp, end = 24.dp, top = 12.dp, bottom = 28.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
            if (busy != null) Row(Modifier.fillMaxWidth().height(56.dp), verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.Center) {
                CircularProgressIndicator(Modifier.size(22.dp), color = Lux.Emerald, strokeWidth = 2.5.dp)
                Spacer(Modifier.width(12.dp)); Text(busy ?: "", fontFamily = fonts.ui, color = Lux.Text)
            } else LuxButton(tr("Choose backup file"), fonts) { picker.launch(arrayOf("*/*")) }
            LuxTextButton(tr("Set up as new instead"), fonts, Modifier.fillMaxWidth(), onNew)
        }
    }
    uri?.let { u ->
        var pass by remember { mutableStateOf("") }
        androidx.compose.material3.AlertDialog(
            onDismissRequest = { uri = null },
            title = { Text(tr("Backup password")) },
            text = {
                OutlinedTextField(pass, { pass = it.take(64) }, Modifier.fillMaxWidth(), label = { Text(tr("Password")) }, singleLine = true,
                    visualTransformation = PasswordVisualTransformation(), keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Password))
            },
            confirmButton = { Button(onClick = { vm.restoreBackup(u, pass.toCharArray()); pass = ""; uri = null }, enabled = pass.isNotEmpty()) { Text(tr("Restore")) } },
            dismissButton = { TextButton(onClick = { uri = null }) { Text(tr("Cancel")) } },
        )
    }
}

@Composable
private fun Setup(vm: AppViewModel) {
    val scan by vm.scan.collectAsState()
    var name by rememberSaveable { mutableStateOf("") }
    var denied by remember { mutableStateOf(false) }
    var gender by rememberSaveable { mutableStateOf("") }
    var agreed by rememberSaveable { mutableStateOf(false) }
    var legal by remember { mutableStateOf<String?>(null) }
    val notifLauncher = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) { }
    val smsLauncher = rememberLauncherForActivityResult(ActivityResultContracts.RequestMultiplePermissions()) { res ->
        if (res[Manifest.permission.READ_SMS] == true) vm.scanInbox() else denied = true
        if (Build.VERSION.SDK_INT >= 33) notifLauncher.launch(Manifest.permission.POST_NOTIFICATIONS)
    }
    fun finish() {
        vm.updateSettings { it.copy(onboardingDone = true, userName = name.trim(), gender = gender, termsVersion = com.ghabga.app.ui.Legal.VERSION) }
        vm.resetScan()
    }

    Column(
        Modifier.fillMaxSize().background(Lux.Ivory).statusBarsPadding().navigationBarsPadding()
            .verticalScroll(rememberScrollState()).padding(24.dp),
    ) {
        Image(painterResource(R.drawable.ic_logo_mark), null, Modifier.size(56.dp))
        Spacer(Modifier.height(8.dp))
        Text(tr("Set up Ghabga"), fontFamily = rememberBrandFonts().display, fontWeight = FontWeight.Medium, fontSize = 30.sp, letterSpacing = (-0.6).sp, color = Lux.Text)
        Spacer(Modifier.height(6.dp))
        Text(stringResource(R.string.sms_rationale), style = MaterialTheme.typography.bodyMedium, color = MaterialTheme.colorScheme.onSurfaceVariant)
        Spacer(Modifier.height(18.dp))

        Promise(Icons.Rounded.Lock, tr("Parsed on this phone"), tr("Messages are analysed locally; raw text never leaves the device."))
        Promise(Icons.Rounded.Block, tr("Transactional SMS only"), tr("Personal chats and OTPs are skipped before they're read."))
        Promise(Icons.Rounded.CloudOff, tr("No internet permission"), tr("Ghabga can't upload anything, even if it wanted to."))
        Promise(Icons.Rounded.DeleteForever, tr("You control retention"), tr("Choose how long SMS text is kept, or delete everything any time."))

        Spacer(Modifier.height(18.dp))
        OutlinedTextField(name, { name = it.take(40) }, label = { Text(tr("What should we call you? (optional)")) }, singleLine = true, modifier = Modifier.fillMaxWidth())
        Spacer(Modifier.height(14.dp))
        Text(tr("Pick an avatar (optional — you can add a photo later)"), style = MaterialTheme.typography.labelLarge)
        GenderPicker(gender) { gender = it }
        Spacer(Modifier.height(14.dp))
        Row(Modifier.fillMaxWidth().clip(MaterialTheme.shapes.medium).clickable { agreed = !agreed }, verticalAlignment = Alignment.CenterVertically) {
            androidx.compose.material3.Checkbox(agreed, { agreed = it })
            Column(Modifier.weight(1f)) {
                Text(tr("I agree to the Terms & Conditions and Privacy Policy"), style = MaterialTheme.typography.bodyMedium)
                Row {
                    TextButton(onClick = { legal = "terms" }, contentPadding = androidx.compose.foundation.layout.PaddingValues(horizontal = 4.dp)) { Text(tr("Read Terms")) }
                    TextButton(onClick = { legal = "privacy" }, contentPadding = androidx.compose.foundation.layout.PaddingValues(horizontal = 4.dp)) { Text(tr("Read Privacy Policy")) }
                }
            }
        }
        Spacer(Modifier.height(12.dp))

        when (val s = scan) {
            is ScanState.Running -> {
                Text(if (s.total == 0) tr("Getting ready…") else tr("Reading {0} of {1} messages…", s.done, s.total), style = MaterialTheme.typography.titleSmall)
                Spacer(Modifier.height(8.dp))
                if (s.total > 0) LinearProgressIndicator(progress = { s.done.toFloat() / s.total }, Modifier.fillMaxWidth())
                else LinearProgressIndicator(Modifier.fillMaxWidth())
            }
            is ScanState.Done -> {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Icon(Icons.Rounded.CheckCircle, null, tint = MaterialTheme.colorScheme.primary)
                    Spacer(Modifier.width(8.dp))
                    Text(tr("Found {0} transactions, {1} bills and {2} bookings.", s.result.transactions, s.result.bills, s.result.events), style = MaterialTheme.typography.titleSmall)
                }
                Spacer(Modifier.height(16.dp))
                Button(onClick = ::finish, Modifier.fillMaxWidth().height(56.dp), enabled = agreed, shape = RoundedCornerShape(28.dp)) { Text(if (agreed) tr("Open my dashboard") else tr("Accept the terms above to continue")) }
            }
            ScanState.Idle -> {
                Button(
                    onClick = { smsLauncher.launch(arrayOf(Manifest.permission.READ_SMS, Manifest.permission.RECEIVE_SMS)) },
                    modifier = Modifier.fillMaxWidth().height(56.dp), enabled = agreed, shape = RoundedCornerShape(28.dp),
                ) { Text(tr("Allow SMS access & scan")) }
                if (denied) Text(
                    tr("SMS access was declined. You can still add cash spends manually, or enable it later in Settings."),
                    style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.error, modifier = Modifier.padding(top = 8.dp),
                )
                Spacer(Modifier.height(8.dp))
                TextButton(onClick = { vm.loadSample() }, Modifier.fillMaxWidth(), enabled = agreed) { Text(tr("Explore with sample data")) }
                TextButton(onClick = ::finish, Modifier.fillMaxWidth(), enabled = agreed) { Text(tr("Skip — I'll add transactions manually")) }
            }
        }
    }
    legal?.let { LegalDialog(it) { legal = null } }
}

@Composable
private fun LegalDialog(which: String, onDismiss: () -> Unit) {
    androidx.compose.material3.AlertDialog(
        onDismissRequest = onDismiss,
        title = { Text(if (which == "terms") tr("Terms & Conditions") else tr("Privacy Policy")) },
        text = {
            Column(Modifier.verticalScroll(rememberScrollState())) {
                (if (which == "terms") com.ghabga.app.ui.Legal.terms else com.ghabga.app.ui.Legal.privacy).forEach { (h, b) ->
                    Text(h, style = MaterialTheme.typography.titleSmall, modifier = Modifier.padding(top = 8.dp))
                    Text(b, style = MaterialTheme.typography.bodySmall)
                }
            }
        },
        confirmButton = { TextButton(onClick = onDismiss) { Text(tr("Close")) } },
    )
}

@Composable
private fun Promise(icon: ImageVector, title: String, body: String) {
    Row(Modifier.fillMaxWidth().padding(vertical = 7.dp), verticalAlignment = Alignment.Top) {
        Box(Modifier.size(36.dp).clip(CircleShape).background(MaterialTheme.colorScheme.primaryContainer), contentAlignment = Alignment.Center) {
            Icon(icon, null, Modifier.size(18.dp), tint = MaterialTheme.colorScheme.onPrimaryContainer)
        }
        Spacer(Modifier.width(12.dp))
        Column {
            Text(title, style = MaterialTheme.typography.titleSmall)
            Text(body, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
        }
    }
}

