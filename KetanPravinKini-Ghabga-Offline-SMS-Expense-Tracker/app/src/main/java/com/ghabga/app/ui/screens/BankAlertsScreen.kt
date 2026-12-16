package com.ghabga.app.ui.screens

import com.ghabga.app.i18n.tr
import com.ghabga.app.i18n.trn
import android.content.Intent
import android.os.Build
import android.provider.Settings as AndroidSettings
import androidx.compose.foundation.Image
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.AccountBalance
import androidx.compose.material.icons.rounded.Block
import androidx.compose.material.icons.rounded.CloudOff
import androidx.compose.material.icons.rounded.SwapHoriz
import androidx.compose.material.icons.rounded.NotificationsActive
import androidx.compose.material.icons.rounded.Search
import androidx.compose.material.icons.rounded.Visibility
import androidx.compose.material3.Button
import androidx.compose.material3.Checkbox
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.produceState
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.ImageBitmap
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import androidx.core.graphics.drawable.toBitmap
import androidx.lifecycle.compose.LifecycleResumeEffect
import androidx.navigation.NavHostController
import com.ghabga.app.model.TxnSource
import com.ghabga.app.notify.OrderListener
import com.ghabga.app.sms.BankApps
import com.ghabga.app.ui.AppViewModel
import com.ghabga.app.ui.components.GCard
import com.ghabga.app.ui.components.IconBadge
import com.ghabga.app.ui.components.SectionHeader
import com.ghabga.app.ui.components.TopBar
import com.ghabga.app.ui.theme.G
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext

private data class PhoneApp(val pkg: String, val label: String, val suggested: Boolean)

/** Consent + allow-list for reading transaction alerts from banking / wallet apps. Off until the user picks apps and agrees. */
@Composable
fun BankAlertsScreen(vm: AppViewModel, nav: NavHostController) {
    val context = LocalContext.current
    val s by vm.settings.collectAsState()
    val txns by vm.txns.collectAsState()
    var granted by remember { mutableStateOf(OrderListener.isEnabled(context)) }
    LifecycleResumeEffect(Unit) { granted = OrderListener.isEnabled(context); onPauseOrDispose { } }
    var apps by remember { mutableStateOf<List<PhoneApp>?>(null) }
    var showAll by remember { mutableStateOf(false) }
    var query by remember { mutableStateOf("") }

    LaunchedEffect(Unit) {
        apps = withContext(Dispatchers.IO) {
            val pm = context.packageManager
            runCatching {
                pm.queryIntentActivities(Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_LAUNCHER), 0)
                    .map { it.activityInfo.packageName to it.loadLabel(pm).toString() }
                    .distinctBy { it.first }.filter { it.first != context.packageName }
                    .map { (p, l) -> PhoneApp(p, l, BankApps.isSuggested(p, l)) }
                    .sortedBy { it.label.lowercase() }
            }.getOrDefault(emptyList())
        }
    }

    fun openSystem() {
        val i = if (Build.VERSION.SDK_INT >= 30) Intent(AndroidSettings.ACTION_NOTIFICATION_LISTENER_DETAIL_SETTINGS)
            .putExtra(AndroidSettings.EXTRA_NOTIFICATION_LISTENER_COMPONENT_NAME, OrderListener.component(context).flattenToString())
        else Intent(AndroidSettings.ACTION_NOTIFICATION_LISTENER_SETTINGS)
        runCatching { context.startActivity(i) }.onFailure { runCatching { context.startActivity(Intent(AndroidSettings.ACTION_NOTIFICATION_LISTENER_SETTINGS)) } }
    }
    fun toggle(pkg: String, on: Boolean) = vm.updateSettings { st -> st.copy(bankApps = if (on) st.bankApps + pkg else st.bankApps - pkg) }

    val active = s.readBankNotifs && granted && s.bankApps.isNotEmpty()
    val fromApps = remember(txns) { txns.count { it.source == TxnSource.NOTIFICATION || it.smsSender?.startsWith("app:") == true } }
    val list = apps
    val chosenMissing = s.bankApps.filter { p -> list != null && list.none { it.pkg == p } }

    Column(Modifier.fillMaxSize()) {
        TopBar(tr("Bank-app alerts"), onBack = { nav.popBackStack() })
        LazyColumn(Modifier.weight(1f), contentPadding = PaddingValues(start = 16.dp, end = 16.dp, bottom = 24.dp)) {
            item {
                GCard {
                    IconBadge(Icons.Rounded.AccountBalance, MaterialTheme.colorScheme.primary, 44.dp, filled = true)
                    Spacer(Modifier.height(12.dp))
                    Text(tr("Record spends from your banking apps"), style = MaterialTheme.typography.titleMedium)
                    Text(tr("In many countries banks send a notification from their app instead of an SMS (\"You paid £12.40 to Tesco\"). With your permission, Ghabga reads those alerts — only from the apps you tick below — and records the transaction, the same way it does with bank SMS."),
                        style = MaterialTheme.typography.bodySmall, color = G.colors.muted)
                    Spacer(Modifier.height(10.dp))
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Icon(if (active) Icons.Rounded.Visibility else Icons.Rounded.Block, null, Modifier.size(16.dp), tint = if (active) G.colors.positive else G.colors.muted)
                        Spacer(Modifier.width(6.dp))
                        Text(
                            when {
                                active -> trn(s.bankApps.size, "On · {0} app", "On · {0} apps") + if (fromApps > 0) trn(fromApps, " · {0} transaction recorded", " · {0} transactions recorded") else ""
                                s.readBankNotifs && !granted -> tr("Waiting for Android permission")
                                s.readBankNotifs -> tr("On, but no apps chosen")
                                else -> tr("Off")
                            },
                            style = MaterialTheme.typography.labelLarge, color = if (active) G.colors.positive else G.colors.muted,
                        )
                    }
                }
            }
            item {
                SectionHeader(tr("What Ghabga will and won't do"))
                GCard {
                    Bullet(Icons.Rounded.Visibility, tr("Reads notifications only from the apps you tick. Every other app's notifications are dropped the moment they arrive, unread."))
                    Bullet(Icons.Rounded.AccountBalance, tr("Keeps only transactions: amount, shop or person, account and time. OTPs, offers, chats and notices are ignored."))
                    Bullet(Icons.Rounded.SwapHoriz, tr("If the bank also sends an SMS for the same payment, it's recorded once, not twice."))
                    Bullet(Icons.Rounded.Block, tr("Never taps, replies to or dismisses a notification."))
                    Bullet(Icons.Rounded.CloudOff, tr("Stays on this phone, in Ghabga's encrypted storage. No internet. Nothing is shared or sold."))
                }
            }
            item { SectionHeader(tr("Choose apps"), if (list != null && !showAll) tr("Show all apps") else null, { showAll = true }) }
            when {
                list == null -> item { Text(tr("Looking for apps on this phone…"), style = MaterialTheme.typography.bodySmall, color = G.colors.muted) }
                else -> {
                    val shown = list.filter { a ->
                        (showAll || a.suggested || a.pkg in s.bankApps) && (query.isBlank() || a.label.contains(query.trim(), ignoreCase = true))
                    }.sortedWith(compareByDescending<PhoneApp> { it.pkg in s.bankApps }.thenByDescending { it.suggested }.thenBy { it.label.lowercase() })
                    if (showAll) item {
                        OutlinedTextField(query, { query = it.take(40) }, Modifier.fillMaxWidth().padding(bottom = 8.dp), singleLine = true,
                            leadingIcon = { Icon(Icons.Rounded.Search, null) }, placeholder = { Text(tr("Search apps")) })
                    }
                    if (shown.isEmpty()) item {
                        Text(if (showAll) tr("No app matches.") else tr("No banking apps spotted. Tap \"Show all apps\" to pick yours."),
                            style = MaterialTheme.typography.bodySmall, color = G.colors.muted)
                    }
                    item {
                        if (shown.isNotEmpty()) GCard(padding = PaddingValues(4.dp)) {
                            shown.forEach { a -> AppRow(a, a.pkg in s.bankApps) { on -> toggle(a.pkg, on) } }
                        }
                    }
                    if (chosenMissing.isNotEmpty()) item {
                        Spacer(Modifier.height(8.dp))
                        TextButton(onClick = { vm.updateSettings { st -> st.copy(bankApps = st.bankApps - chosenMissing.toSet()) } }) {
                            Text(trn(chosenMissing.size, "Forget {0} uninstalled app", "Forget {0} uninstalled apps"))
                        }
                    }
                }
            }
        }
        Surface(tonalElevation = 3.dp) {
            Column(Modifier.fillMaxWidth().navigationBarsPadding().padding(16.dp)) {
                if (!(s.readBankNotifs && granted)) {
                    Button(
                        onClick = { vm.updateSettings { it.copy(readBankNotifs = true) }; if (!granted) openSystem() },
                        enabled = s.bankApps.isNotEmpty(), modifier = Modifier.fillMaxWidth().height(52.dp),
                    ) {
                        Icon(Icons.Rounded.NotificationsActive, null); Spacer(Modifier.width(8.dp))
                        Text(if (s.bankApps.isEmpty()) tr("Tick at least one app") else if (granted) tr("I agree — turn on") else tr("I agree — allow notification access"))
                    }
                    if (!granted && s.bankApps.isNotEmpty()) Text(
                        tr("On the next screen, switch on \"Ghabga\". If Android says the setting is restricted, open App info → ⋮ → Allow restricted settings, then try again."),
                        style = MaterialTheme.typography.bodySmall, color = G.colors.muted, modifier = Modifier.padding(top = 8.dp),
                    )
                } else {
                    OutlinedButton(onClick = {
                        vm.updateSettings { it.copy(readBankNotifs = false) }
                        if (!s.readOrders) openSystem()
                    }, Modifier.fillMaxWidth()) { Text(if (s.readOrders) tr("Turn off bank-app alerts") else tr("Turn off (and revoke in Android settings)")) }
                }
            }
        }
    }
}

@Composable
private fun AppRow(a: PhoneApp, checked: Boolean, onChange: (Boolean) -> Unit) {
    val context = LocalContext.current
    val icon by produceState<ImageBitmap?>(null, a.pkg) {
        value = withContext(Dispatchers.IO) {
            runCatching { context.packageManager.getApplicationIcon(a.pkg).toBitmap(96, 96).asImageBitmap() }.getOrNull()
        }
    }
    Row(
        Modifier.fillMaxWidth().padding(horizontal = 8.dp, vertical = 2.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Box(Modifier.size(36.dp), contentAlignment = Alignment.Center) {
            icon?.let { Image(it, null, Modifier.size(32.dp)) }
        }
        Spacer(Modifier.width(12.dp))
        Column(Modifier.weight(1f)) {
            Text(a.label, style = MaterialTheme.typography.bodyLarge)
            if (a.suggested) Text(tr("Looks like a banking or payment app"), style = MaterialTheme.typography.labelSmall, color = G.colors.muted)
        }
        Checkbox(checked, onChange)
    }
}
