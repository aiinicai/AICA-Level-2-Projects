package com.ghabga.app.ui.screens

import com.ghabga.app.i18n.tr
import com.ghabga.app.i18n.trn
import androidx.compose.material.icons.rounded.Gavel

import androidx.compose.material.icons.rounded.Policy

import androidx.compose.material.icons.rounded.AccountBalance
import androidx.compose.material.icons.rounded.Fastfood

import androidx.compose.material.icons.rounded.Shield

import androidx.compose.material.icons.rounded.Palette

import androidx.compose.ui.graphics.graphicsLayer

import com.ghabga.app.ui.goTab

import android.Manifest
import android.content.Intent
import android.os.Build
import android.provider.Settings as AndroidSettings
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.border
import androidx.compose.material3.FilterChip
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.material.icons.rounded.Animation
import androidx.compose.material.icons.rounded.AutoStories
import androidx.compose.material.icons.rounded.UploadFile
import androidx.compose.material.icons.rounded.CloudUpload
import androidx.compose.material.icons.rounded.Kitchen
import androidx.compose.material.icons.rounded.Public
import androidx.compose.material.icons.rounded.Warning
import androidx.compose.material.icons.rounded.Work
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.unit.Dp
import com.ghabga.app.model.Money
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.Language
import androidx.compose.material.icons.rounded.Crop
import androidx.compose.material3.Icon
import androidx.compose.material.icons.rounded.AccountBalanceWallet
import androidx.compose.material.icons.rounded.CallSplit
import androidx.compose.material.icons.rounded.Category
import androidx.compose.material.icons.rounded.CleaningServices
import androidx.compose.material.icons.rounded.DarkMode
import androidx.compose.material.icons.rounded.DeleteForever
import androidx.compose.material.icons.rounded.DeleteSweep
import androidx.compose.material.icons.rounded.Download
import androidx.compose.material.icons.rounded.EventNote
import androidx.compose.material.icons.rounded.Lock
import androidx.compose.material.icons.rounded.NotificationsActive
import androidx.compose.material.icons.rounded.Receipt
import androidx.compose.material.icons.rounded.Refresh
import androidx.compose.material.icons.rounded.Science
import androidx.compose.material.icons.rounded.Settings
import androidx.compose.material.icons.rounded.Sms
import androidx.compose.material.icons.rounded.Timer
import androidx.compose.material.icons.rounded.Tune
import androidx.compose.material.icons.rounded.VisibilityOff
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.unit.dp
import androidx.core.content.ContextCompat
import androidx.navigation.NavHostController
import com.ghabga.app.BuildConfig
import com.ghabga.app.R
import com.ghabga.app.data.ThemeMode
import com.ghabga.app.sms.InboxScanner
import com.ghabga.app.ui.AppViewModel
import com.ghabga.app.ui.ScanState
import com.ghabga.app.ui.components.ChipRow
import com.ghabga.app.ui.components.GCard
import com.ghabga.app.ui.components.SectionHeader
import com.ghabga.app.ui.components.SettingRow
import com.ghabga.app.ui.components.TopBar
import com.ghabga.app.ui.theme.G
import com.ghabga.app.util.Time

@Composable
fun MoreScreen(vm: AppViewModel, nav: NavHostController) {
    val settings by vm.settings.collectAsState()
    val bills by vm.bills.collectAsState()
    val events by vm.events.collectAsState()
    val splits by vm.splits.collectAsState()
    var editName by remember { mutableStateOf(false) }
    var photoMenu by remember { mutableStateOf(false) }
    val appliances by vm.appliances.collectAsState()
    var cropSource by remember { mutableStateOf<com.ghabga.app.ui.components.CropSource?>(null) }
    // Picked photo → crop first (circle preview), then save.
    val photoPicker = rememberLauncherForActivityResult(ActivityResultContracts.PickVisualMedia()) { uri -> uri?.let { cropSource = com.ghabga.app.ui.components.CropSource.Picked(it) } }

    LazyColumn(Modifier.fillMaxSize(), contentPadding = PaddingValues(start = 16.dp, end = 16.dp, bottom = 40.dp)) {
        item {
            TopBar(tr("More"), onBack = { nav.popBackStack() })
            GCard {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    ProfileAvatar(settings.photoPath, settings.userName, 64.dp, Modifier.clickable { photoMenu = true }, settings.gender, settings.avatarStyle, settings.avatarTone)
                    Spacer(Modifier.width(12.dp))
                    Column(Modifier.weight(1f).clickable { editName = true }) {
                        Text(settings.userName.ifBlank { tr("Your profile") }, style = MaterialTheme.typography.titleMedium)
                        Text(
                            if (settings.employer.isNotBlank()) tr("Salary from {0}", settings.employer) + (if (settings.salaryDay > 0) tr(" · day {0}", settings.salaryDay) else "")
                            else tr("Tap photo or name to edit"),
                            style = MaterialTheme.typography.bodySmall, color = G.colors.muted,
                        )
                    }
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        androidx.compose.material3.Icon(Icons.Rounded.Lock, null, Modifier.size(14.dp), tint = G.colors.positive)
                        Text(tr(" Private"), style = MaterialTheme.typography.labelMedium, color = G.colors.positive)
                    }
                }
            }
        }
        item {
            SectionHeader(tr("Money tools"))
            GCard(padding = PaddingValues(4.dp)) {
                SettingRow(Icons.Rounded.Tune, tr("Budgets & caps"), tr("Monthly budget and category limits")) { nav.navigate("budgets") }
                SettingRow(Icons.Rounded.Receipt, tr("Bills & card dues"), tr("{0} pending", bills.count { !it.paid })) { nav.navigate("bills") }
                SettingRow(Icons.Rounded.EventNote, tr("Trips & bookings"), tr("{0} saved", events.size)) { nav.navigate("events") }
                SettingRow(Icons.Rounded.CallSplit, tr("Splits"), tr("{0} unsettled", splits.count { !it.settled })) { nav.navigate("splits") }
                SettingRow(Icons.Rounded.AccountBalanceWallet, tr("Accounts & cards")) { nav.goTab("accounts") }
                SettingRow(Icons.Rounded.Kitchen, tr("Warranty locker"), trn(appliances.size, "{0} appliance · invoices, warranty & service numbers", "{0} appliances · invoices, warranty & service numbers")) { nav.navigate("appliances") }
                SettingRow(Icons.Rounded.AutoStories, tr("Quick summary"), tr("Your week as tiles and tips")) { nav.navigate("summary") }
                SettingRow(Icons.Rounded.AutoStories, tr("Memberships & value"), tr("Swiggy One, Zomato Gold, Uber One, Prime… worth it?")) { nav.navigate("value") }
                SettingRow(Icons.Rounded.UploadFile, tr("Statement check"), tr("Upload a bank or card statement (PDF, CSV, Excel) to find missed spends, charges and duplicates")) { nav.navigate("statement") }
                SettingRow(Icons.Rounded.AutoStories, tr("Bank account health"), tr("Dormant, re-KYC and inactive accounts")) { nav.navigate("health") }
                SettingRow(Icons.Rounded.AutoStories, tr("Replay introduction"), tr("The five-screen welcome tour")) { nav.navigate("intro") }
                SettingRow(Icons.Rounded.AutoStories, tr("Monthly money story"), if (settings.monthlyStory) tr("Your last cycle, animated") else tr("Turned off in Settings")) { nav.navigate("story") }
            }
        }
        item {
            SectionHeader(tr("Backup"))
            GCard(padding = PaddingValues(4.dp)) {
                SettingRow(Icons.Rounded.CloudUpload, tr("Backup to Google Drive"),
                    if (settings.lastBackupAt > 0) tr("Last {0}", Time.full(settings.lastBackupAt)) + (if (settings.autoBackup) tr(" · weekly") else "") else tr("Free, encrypted, in your own Drive")) { nav.navigate("backup") }
            }
        }
        item {
            SectionHeader(tr("Look & feel"))
            GCard(padding = PaddingValues(4.dp)) {
                SettingRow(Icons.Rounded.Palette, tr("Themes & colours"), tr("{0}{1} — preview and pick", com.ghabga.app.ui.theme.Palettes.byId(settings.palette).name, if (settings.dynamicColor) tr(" · wallpaper") else "")) { nav.navigate("themes") }
                LanguageRow(vm)
                SettingRow(Icons.Rounded.Language, tr("Region & currency"), "${com.ghabga.app.model.Money.region.code} · ${com.ghabga.app.model.Money.format(1_234_567_89)} · ${com.ghabga.app.model.Money.compact(12_40_500_00)}") { nav.navigate("region") }
            }
        }
        item {
            SectionHeader(tr("Privacy & security"))
            GCard(padding = PaddingValues(4.dp)) {
                SettingRow(Icons.Rounded.Shield, tr("Security"), listOfNotNull(if (settings.appLock) tr("App lock on") else null, if (settings.simBinding) tr("SIM bound") else null).joinToString(" · ").ifBlank { tr("App lock & SIM binding") }) { nav.navigate("security") }
                SettingRow(Icons.Rounded.Fastfood, tr("Order insights"), if (settings.readOrders) tr("On — food, grocery & shopping apps") else tr("Off — read order notifications to learn what you buy")) { nav.navigate("order_access") }
                SettingRow(Icons.Rounded.AccountBalance, tr("Bank-app alerts"), if (settings.readBankNotifs && settings.bankApps.isNotEmpty()) trn(settings.bankApps.size, "On — {0} app", "On — {0} apps") else tr("Off — record spends from your banking apps' notifications")) { nav.navigate("bank_alerts") }
                SettingRow(Icons.Rounded.Policy, tr("Privacy Policy"), tr("We never share or sell your data")) { nav.navigate("legal/privacy") }
                SettingRow(Icons.Rounded.Gavel, tr("Terms & Conditions")) { nav.navigate("legal/terms") }
            }
        }
        item {
            SectionHeader(tr("Customise"))
            GCard(padding = PaddingValues(4.dp)) {
                SettingRow(Icons.Rounded.Category, tr("Categories"), tr("Add, edit, choose icons & caps")) { nav.navigate("categories") }
                SettingRow(Icons.Rounded.Sms, tr("Report a missed SMS"), tr("Teach Ghabga new message formats")) { nav.navigate("report") }
                SettingRow(Icons.Rounded.Settings, tr("Settings"), tr("Alerts, privacy, data")) { nav.navigate("settings") }
            }
        }
        item {
            Spacer(Modifier.height(20.dp))
            Text(tr("Ghabga {0}", BuildConfig.VERSION_NAME), style = MaterialTheme.typography.labelSmall, color = G.colors.muted, modifier = Modifier.fillMaxWidth(),
                textAlign = androidx.compose.ui.text.style.TextAlign.Center)
        }
    }
    if (photoMenu) {
        AlertDialog(
            onDismissRequest = { photoMenu = false },
            title = { Text(tr("Profile photo")) },
            text = {
                Column {
                    Text(tr("Your photo stays on this phone (and in your encrypted backup if you choose). You can crop it after choosing."))
                    if (settings.photoPath != null && vm.hasProfileOriginal()) TextButton(
                        onClick = { photoMenu = false; cropSource = com.ghabga.app.ui.components.CropSource.Saved(vm.profileOriginal) },
                        modifier = Modifier.padding(top = 6.dp),
                    ) { Icon(Icons.Rounded.Crop, null, Modifier.size(18.dp)); Spacer(Modifier.width(6.dp)); Text(tr("Adjust crop")) }
                }
            },
            confirmButton = {
                Button(onClick = { photoMenu = false; photoPicker.launch(androidx.activity.result.PickVisualMediaRequest(ActivityResultContracts.PickVisualMedia.ImageOnly)) }) { Text(tr("Choose photo")) }
            },
            dismissButton = { if (settings.photoPath != null) TextButton(onClick = { vm.removeProfilePhoto(); photoMenu = false }) { Text(tr("Remove"), color = MaterialTheme.colorScheme.error) } },
        )
    }
    cropSource?.let { src ->
        com.ghabga.app.ui.components.PhotoCropDialog(src, onDismiss = { cropSource = null }) { cropped, original ->
            vm.setProfilePhotoCropped(cropped, original); cropSource = null
        }
    }
    if (editName) {
        var name by remember { mutableStateOf(settings.userName) }
        var gender by remember { mutableStateOf(settings.gender) }
        var style by remember { mutableStateOf(settings.avatarStyle) }
        var tone by remember { mutableStateOf(settings.avatarTone) }
        AlertDialog(
            onDismissRequest = { editName = false },
            title = { Text(tr("Your profile")) },
            text = {
                Column {
                    OutlinedTextField(name, { name = it.take(40) }, singleLine = true, label = { Text(tr("Name")) }, modifier = Modifier.fillMaxWidth())
                    Spacer(Modifier.height(12.dp))
                    Text(tr("Avatar (used when there's no photo)"), style = MaterialTheme.typography.labelMedium, color = G.colors.muted)
                    GenderPicker(gender, style, tone) { gender = it }
                    AvatarStylePicker(style, tone, { style = it }, { tone = it })
                }
            },
            confirmButton = { Button(onClick = { vm.updateSettings { it.copy(userName = name.trim(), gender = gender, avatarStyle = style, avatarTone = tone) }; editName = false }) { Text(tr("Save")) } },
            dismissButton = { TextButton(onClick = { editName = false }) { Text(tr("Cancel")) } },
        )
    }
}

@Composable
fun SettingsScreen(vm: AppViewModel, nav: NavHostController) {
    val context = LocalContext.current
    val s by vm.settings.collectAsState()
    val scan by vm.scan.collectAsState()
    var smsGranted by remember { mutableStateOf(InboxScanner.hasPermission(context)) }
    var notifGranted by remember {
        mutableStateOf(Build.VERSION.SDK_INT < 33 || ContextCompat.checkSelfPermission(context, Manifest.permission.POST_NOTIFICATIONS) == android.content.pm.PackageManager.PERMISSION_GRANTED)
    }
    var confirm by remember { mutableStateOf<String?>(null) }
    var editSalary by remember { mutableStateOf(false) }
    val smsLauncher = rememberLauncherForActivityResult(ActivityResultContracts.RequestMultiplePermissions()) { r -> smsGranted = r[Manifest.permission.READ_SMS] == true }
    val notifLauncher = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) { notifGranted = it }
    val exporter = rememberLauncherForActivityResult(ActivityResultContracts.CreateDocument("text/csv")) { uri -> uri?.let { vm.exportCsv(it) } }

    Column(Modifier.fillMaxSize()) {
        TopBar(tr("Settings"), onBack = { nav.popBackStack() })
        LazyColumn(contentPadding = PaddingValues(start = 16.dp, end = 16.dp, bottom = 40.dp)) {
            item {
                SectionHeader(tr("SMS tracking"))
                GCard(padding = PaddingValues(4.dp)) {
                    SettingRow(Icons.Rounded.Sms, tr("SMS access"), if (smsGranted) tr("Allowed — transactional SMS only; personal chats and OTPs are skipped") else tr("Not allowed — tap to enable automatic tracking"),
                        onClick = if (!smsGranted) ({ smsLauncher.launch(arrayOf(Manifest.permission.READ_SMS, Manifest.permission.RECEIVE_SMS)) }) else null)
                    if (smsGranted) {
                        SettingRow(Icons.Rounded.Refresh, tr("Rescan inbox"), if (s.lastScanAt > 0) tr("Last scan {0}", Time.full(s.lastScanAt)) else tr("Import past messages")) { vm.scanInbox() }
                        Column(Modifier.padding(horizontal = 12.dp, vertical = 4.dp)) {
                            Text(tr("Look back"), style = MaterialTheme.typography.labelMedium, color = G.colors.muted)
                            val opts = listOf(30, 90, 180, 365)
                            ChipRow(opts.map { tr("{0} days", it) }, opts.indexOf(s.scanDays).coerceAtLeast(0), { i -> vm.updateSettings { it.copy(scanDays = opts[i]) } }, Modifier.padding(vertical = 6.dp))
                        }
                    }
                    when (val st = scan) {
                        is ScanState.Running -> Column(Modifier.padding(12.dp)) {
                            Text(if (st.total > 0) tr("Scanning {0}/{1}…", st.done, st.total) else tr("Scanning…"), style = MaterialTheme.typography.bodySmall)
                            if (st.total > 0) LinearProgressIndicator(progress = { st.done.toFloat() / st.total }, Modifier.fillMaxWidth()) else LinearProgressIndicator(Modifier.fillMaxWidth())
                        }
                        is ScanState.Done -> Text(tr("Done: {0} transactions, {1} bills, {2} bookings (from {3} service messages).", st.result.transactions, st.result.bills, st.result.events, st.result.scanned),
                            style = MaterialTheme.typography.bodySmall, color = G.colors.positive, modifier = Modifier.padding(12.dp))
                        else -> Unit
                    }
                    SettingRow(Icons.Rounded.Science, tr("Load sample data"), tr("Explore the app with 6 months of demo SMS")) { vm.loadSample() }
                }
            }
            item {
                SectionHeader(tr("Alerts"))
                GCard(padding = PaddingValues(4.dp)) {
                    if (!notifGranted) SettingRow(Icons.Rounded.NotificationsActive, tr("Allow notifications"), tr("Needed for every alert below")) {
                        if (Build.VERSION.SDK_INT >= 33) notifLauncher.launch(Manifest.permission.POST_NOTIFICATIONS)
                    }
                    Toggle(tr("Categorise right after spending"), tr("Prompt after each new SMS spend"), s.notifyPostSpend) { v -> vm.updateSettings { it.copy(notifyPostSpend = v) } }
                    Toggle(tr("Over-budget warnings"), tr("At 80% and 100% of budget and caps"), s.notifyBudget) { v -> vm.updateSettings { it.copy(notifyBudget = v) } }
                    Toggle(tr("Bill & card due reminders"), tr("Credit card, electricity, DTH, gas, mobile, Wi-Fi"), s.notifyBills) { v -> vm.updateSettings { it.copy(notifyBills = v) } }
                    if (s.notifyBills) Column(Modifier.padding(horizontal = 12.dp, vertical = 4.dp)) {
                        Text(tr("Remind me"), style = MaterialTheme.typography.labelMedium, color = G.colors.muted)
                        val opts = listOf(1, 2, 3, 5, 7)
                        ChipRow(opts.map { trn(it, "{0} day before", "{0} days before") }, opts.indexOf(s.billReminderDays).coerceAtLeast(0),
                            { i -> vm.updateSettings { it.copy(billReminderDays = opts[i]) } }, Modifier.padding(vertical = 6.dp))
                    }
                    Toggle(tr("Trip & booking reminders"), tr("The day before travel or a show"), s.notifyEvents) { v -> vm.updateSettings { it.copy(notifyEvents = v) } }
                    Toggle(tr("Big spend alert"), tr("When a single spend is {0} or more", Money.format(s.bigSpendPaise, decimals = false)), s.notifyBigSpend, Icons.Rounded.Warning) { v -> vm.updateSettings { it.copy(notifyBigSpend = v) } }
                    if (s.notifyBigSpend) Column(Modifier.padding(horizontal = 12.dp, vertical = 4.dp)) {
                        Text(tr("Alert above"), style = MaterialTheme.typography.labelMedium, color = G.colors.muted)
                        val opts = listOf(2_000_00L, 5_000_00L, 10_000_00L, 25_000_00L, 50_000_00L)
                        ChipRow(opts.map { Money.compact(it) }, opts.indexOf(s.bigSpendPaise).coerceAtLeast(0),
                            { i -> vm.updateSettings { it.copy(bigSpendPaise = opts[i]) } }, Modifier.padding(vertical = 6.dp))
                    }
                    Toggle(tr("Foreign currency spend alert"), tr("Card used in another currency or abroad"), s.notifyForeign, Icons.Rounded.Public) { v -> vm.updateSettings { it.copy(notifyForeign = v) } }
                    Toggle(tr("Live tiles in the app"), tr("Animated tile when a new SMS transaction arrives"), s.inAppTiles, Icons.Rounded.Animation) { v -> vm.updateSettings { it.copy(inAppTiles = v) } }
                    SettingRow(Icons.Rounded.Settings, tr("System notification settings")) {
                        context.startActivity(Intent(AndroidSettings.ACTION_APP_NOTIFICATION_SETTINGS).putExtra(AndroidSettings.EXTRA_APP_PACKAGE, context.packageName))
                    }
                }
            }
            item {
                SectionHeader(tr("Salary & monthly story"))
                GCard(padding = PaddingValues(4.dp)) {
                    SettingRow(Icons.Rounded.Work, tr("Salary"),
                        if (s.employer.isBlank() && s.salaryDay == 0) tr("Not detected yet — tap to set") else listOfNotNull(s.employer.ifBlank { null }, if (s.salaryDay > 0) tr("credited around day {0}", s.salaryDay) else null).joinToString(" · ") +
                            if (s.salaryManual) tr(" (set by you)") else tr(" (from SMS)")) { editSalary = true }
                    Toggle(tr("Weekly quick summary"), tr("Tiles and tips for your week, every Monday"), s.weeklySummary, Icons.Rounded.AutoStories) { v -> vm.updateSettings { it.copy(weeklySummary = v) } }
                    Toggle(tr("Bank account health alerts"), tr("Dormant / re-KYC notices and inactive accounts"), s.healthAlerts, Icons.Rounded.AutoStories) { v -> vm.updateSettings { it.copy(healthAlerts = v) } }
                    Toggle(tr("Monthly money story"), tr("Animated recap of income and spending at the start of each cycle"), s.monthlyStory, Icons.Rounded.AutoStories) { v -> vm.updateSettings { it.copy(monthlyStory = v) } }
                    if (s.monthlyStory) Column(Modifier.padding(horizontal = 12.dp, vertical = 4.dp)) {
                        Text(tr("Cycle starts on"), style = MaterialTheme.typography.labelMedium, color = G.colors.muted)
                        val opts = listOf(1, 5, 10, 15, 25, 0)
                        ChipRow(opts.map { if (it == 0) tr("Salary day") else tr("Day {0}", it) }, opts.indexOf(s.storyCycleDay).let { if (it < 0) 0 else it },
                            { i -> vm.updateSettings { it.copy(storyCycleDay = opts[i]) } }, Modifier.padding(vertical = 6.dp))
                    }
                }
            }
            item {
                SectionHeader(tr("Privacy & data"))
                GCard(padding = PaddingValues(4.dp)) {
                    SettingRow(Icons.Rounded.Shield, tr("Security"), tr("App lock & SIM binding")) { nav.navigate("security") }
                    SettingRow(Icons.Rounded.Fastfood, tr("Order insights"), if (s.readOrders) tr("On") else tr("Off")) { nav.navigate("order_access") }
                    SettingRow(Icons.Rounded.AccountBalance, tr("Bank-app alerts"), if (s.readBankNotifs && s.bankApps.isNotEmpty()) tr("On") else tr("Off")) { nav.navigate("bank_alerts") }
                    Toggle(tr("Keep original SMS text"), tr("Lets you view the source message on a transaction"), s.storeRawSms) { v -> vm.updateSettings { it.copy(storeRawSms = v) }; vm.applyRetention() }
                    if (s.storeRawSms) Column(Modifier.padding(horizontal = 12.dp, vertical = 4.dp)) {
                        Text(tr("Delete SMS text after"), style = MaterialTheme.typography.labelMedium, color = G.colors.muted)
                        val opts = listOf(30, 90, 365, 0)
                        ChipRow(opts.map { if (it == 0) tr("Never") else tr("{0} days", it) }, opts.indexOf(s.rawSmsRetentionDays).coerceAtLeast(0),
                            { i -> vm.updateSettings { it.copy(rawSmsRetentionDays = opts[i]) }; vm.applyRetention() }, Modifier.padding(vertical = 6.dp))
                    }
                    SettingRow(Icons.Rounded.CleaningServices, tr("Clear stored SMS text now"), tr("Transactions stay; only the raw text is removed")) { confirm = "clearsms" }
                    SettingRow(Icons.Rounded.CloudUpload, tr("Backup to Google Drive"), tr("Free, encrypted with your password")) { nav.navigate("backup") }
                    SettingRow(Icons.Rounded.Download, tr("Export transactions (CSV)"), tr("Saved wherever you choose")) { exporter.launch("ghabga-transactions.csv") }
                    SettingRow(Icons.Rounded.DeleteSweep, tr("Delete SMS-imported data"), tr("Removes auto-detected transactions, bills and bookings")) { confirm = "sms" }
                    SettingRow(Icons.Rounded.DeleteForever, tr("Delete all data"), tr("Wipes everything and starts fresh")) { confirm = "all" }
                }
                Row(Modifier.padding(horizontal = 4.dp)) {
                    TextButton(onClick = { nav.navigate("legal/privacy") }) { Text(tr("Privacy Policy")) }
                    TextButton(onClick = { nav.navigate("legal/terms") }) { Text(tr("Terms & Conditions")) }
                }
                Text(tr("We do not share or sell your information with anyone. Ghabga has no internet permission and no analytics; SMS are read on this device only. Optional backups are encrypted before they go to your own Google Drive."),
                    style = MaterialTheme.typography.bodySmall, color = G.colors.muted, modifier = Modifier.padding(8.dp))
            }
            item {
                SectionHeader(tr("Appearance"))
                GCard(padding = PaddingValues(4.dp)) {
                    SettingRow(Icons.Rounded.Palette, tr("Themes & colours"), tr("Preview and choose from {0} themes", com.ghabga.app.ui.theme.Palettes.all.size)) { nav.navigate("themes") }
                    LanguageRow(vm)
                    SettingRow(Icons.Rounded.Language, tr("Region & currency"), tr("Currency symbol, number format, K · M · B or K · L · Cr")) { nav.navigate("region") }
                    Toggle(tr("Reduce motion"), tr("Fewer animations and quicker transitions"), s.reduceMotion, Icons.Rounded.Animation) { v -> vm.updateSettings { it.copy(reduceMotion = v) } }
                    Column(Modifier.padding(12.dp)) {
                        Row(verticalAlignment = Alignment.CenterVertically) {
                            androidx.compose.material3.Icon(Icons.Rounded.DarkMode, null, tint = MaterialTheme.colorScheme.onSurfaceVariant)
                            Spacer(Modifier.width(14.dp)); Text(tr("Theme"), style = MaterialTheme.typography.bodyLarge)
                        }
                        ChipRow(listOf(tr("System"), tr("Light"), tr("Dark")), s.themeMode.ordinal, { i -> vm.updateSettings { it.copy(themeMode = ThemeMode.entries[i]) } }, Modifier.padding(top = 8.dp))
                    }
                    Toggle(tr("Hide balances"), tr("Mask amounts on Home and Accounts"), s.hideBalances, Icons.Rounded.VisibilityOff) { v -> vm.updateSettings { it.copy(hideBalances = v) } }
                }
            }
        }
    }

    if (editSalary) {
        var emp by remember { mutableStateOf(s.employer) }
        var day by remember { mutableStateOf(if (s.salaryDay > 0) s.salaryDay.toString() else "") }
        AlertDialog(
            onDismissRequest = { editSalary = false },
            title = { Text(tr("Salary")) },
            text = {
                Column {
                    Text(tr("Ghabga reads this from salary credit SMS. Set it yourself if it's missing or wrong."), style = MaterialTheme.typography.bodySmall, color = G.colors.muted)
                    OutlinedTextField(emp, { emp = it.take(60) }, Modifier.fillMaxWidth().padding(top = 8.dp), label = { Text(tr("Company")) }, singleLine = true)
                    OutlinedTextField(day, { v -> day = v.filter { it.isDigit() }.take(2) }, Modifier.fillMaxWidth().padding(top = 6.dp), label = { Text(tr("Salary day (1–31)")) }, singleLine = true,
                        keyboardOptions = androidx.compose.foundation.text.KeyboardOptions(keyboardType = androidx.compose.ui.text.input.KeyboardType.Number))
                }
            },
            confirmButton = {
                Button(onClick = {
                    val d = day.toIntOrNull()?.takeIf { it in 1..31 } ?: 0
                    vm.updateSettings { it.copy(employer = emp.trim(), salaryDay = d, salaryManual = true) }; editSalary = false
                }) { Text(tr("Save")) }
            },
            dismissButton = {
                TextButton(onClick = { vm.updateSettings { it.copy(salaryManual = false) }; editSalary = false }) { Text(tr("Auto-detect")) }
            },
        )
    }

    confirm?.let { what ->
        val (title, body) = when (what) {
            "clearsms" -> tr("Clear stored SMS text?") to tr("Transactions are kept. You won't be able to view the original messages.")
            "sms" -> tr("Delete SMS-imported data?") to tr("Auto-detected transactions, bills, bookings and learned patterns are removed. Manual entries stay. You can rescan afterwards.")
            else -> tr("Delete all data?") to tr("Every transaction, account, budget and setting is erased from this phone. This can't be undone.")
        }
        AlertDialog(
            onDismissRequest = { confirm = null },
            title = { Text(title) }, text = { Text(body) },
            confirmButton = {
                TextButton(onClick = {
                    when (what) {
                        "clearsms" -> vm.clearSmsText()
                        "sms" -> vm.deleteSmsData()
                        else -> vm.deleteEverything()
                    }
                    confirm = null
                }) { Text(tr("Delete"), color = MaterialTheme.colorScheme.error) }
            },
            dismissButton = { TextButton(onClick = { confirm = null }) { Text(tr("Cancel")) } },
        )
    }
}

@Composable
private fun Toggle(title: String, subtitle: String, value: Boolean, icon: androidx.compose.ui.graphics.vector.ImageVector = Icons.Rounded.NotificationsActive, onChange: (Boolean) -> Unit) {
    SettingRow(icon, title, subtitle, trailing = { Switch(value, onChange) }, onClick = { onChange(!value) })
}


/** Round profile photo; otherwise an illustrated avatar for the user's gender, or their initial. */
@Composable
fun ProfileAvatar(path: String?, name: String, size: Dp, modifier: Modifier = Modifier, gender: String = "", style: String = "pro", tone: Int = 1) {
    val bmp = remember(path) {
        path?.let { p -> runCatching { android.graphics.BitmapFactory.decodeFile(p, android.graphics.BitmapFactory.Options().apply { inSampleSize = 2 }) }.getOrNull() }
    }
    Box(modifier.size(size).clip(CircleShape).background(MaterialTheme.colorScheme.primaryContainer), contentAlignment = Alignment.Center) {
        when {
            bmp != null -> Image(bmp.asImageBitmap(), tr("Profile photo"), Modifier.size(size), contentScale = ContentScale.Crop)
            gender.isNotBlank() -> com.ghabga.app.ui.components.PersonAvatar(gender, Modifier.size(size), style = style, tone = tone)
            name.isNotBlank() -> Text(name.trim().take(1).uppercase(), style = MaterialTheme.typography.titleLarge, color = MaterialTheme.colorScheme.onPrimaryContainer)
            else -> com.ghabga.app.ui.components.PersonAvatar("", Modifier.size(size), style = style, tone = tone)
        }
    }
}

/** Female / Male / Other / Prefer not to say, each with its animated avatar. */
@Composable
fun GenderPicker(selected: String, style: String = "pro", tone: Int = 1, onPick: (String) -> Unit) {
    Row(Modifier.fillMaxWidth().padding(top = 8.dp), horizontalArrangement = Arrangement.SpaceBetween) {
        listOf("female" to tr("Female"), "male" to tr("Male"), "other" to tr("Other"), "" to tr("Skip")).forEach { (k, label) ->
            val sel = selected == k
            val scale by androidx.compose.animation.core.animateFloatAsState(if (sel) 1.08f else 0.92f,
                androidx.compose.animation.core.spring(dampingRatio = 0.45f), label = "g")
            Column(
                Modifier.clip(MaterialTheme.shapes.medium).clickable { onPick(k) }.padding(4.dp)
                    .androidxScale(scale),
                horizontalAlignment = Alignment.CenterHorizontally,
            ) {
                Box(Modifier.size(54.dp).clip(CircleShape).background(if (sel) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.outlineVariant).padding(3.dp)) {
                    if (k.isEmpty()) Box(Modifier.size(48.dp).clip(CircleShape).background(MaterialTheme.colorScheme.surface), contentAlignment = Alignment.Center) { Text("—") }
                    else com.ghabga.app.ui.components.PersonAvatar(k, Modifier.size(48.dp), style = style, tone = tone)
                }
                Text(label, style = MaterialTheme.typography.labelMedium, color = if (sel) MaterialTheme.colorScheme.primary else G.colors.muted)
            }
        }
    }
}

/** Professional / Casual look and skin tone for the default avatar. */
@Composable
fun AvatarStylePicker(style: String, tone: Int, onStyle: (String) -> Unit, onTone: (Int) -> Unit) {
    Spacer(Modifier.height(10.dp))
    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        listOf("pro" to tr("Professional"), "casual" to tr("Casual")).forEach { (k, label) ->
            FilterChip(selected = style == k, onClick = { onStyle(k) }, label = { Text(label) })
        }
    }
    Row(Modifier.padding(top = 6.dp), horizontalArrangement = Arrangement.spacedBy(10.dp), verticalAlignment = Alignment.CenterVertically) {
        Text(tr("Skin tone"), style = MaterialTheme.typography.labelMedium, color = G.colors.muted)
        com.ghabga.app.ui.components.AvatarTones.forEachIndexed { i, t ->
            Box(Modifier.size(28.dp).clip(CircleShape).background(t.first)
                .border(if (tone == i) 3.dp else 1.dp, if (tone == i) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.outlineVariant, CircleShape)
                .clickable { onTone(i) })
        }
    }
}

private fun Modifier.androidxScale(s: Float) = this.then(Modifier.graphicsLayer { scaleX = s; scaleY = s })
