package com.ghabga.app.ui.screens

import com.ghabga.app.i18n.tr
import com.ghabga.app.i18n.trn
import android.Manifest
import android.content.Intent
import android.os.Build
import android.provider.Settings as AndroidSettings
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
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
import androidx.compose.material.icons.rounded.Block
import androidx.compose.material.icons.rounded.LocalTaxi
import androidx.compose.material.icons.rounded.CloudOff
import androidx.compose.material.icons.rounded.DeleteSweep
import androidx.compose.material.icons.rounded.Fingerprint
import androidx.compose.material.icons.rounded.Lock
import androidx.compose.material.icons.rounded.LocalGroceryStore
import androidx.compose.material.icons.rounded.NotificationsActive
import androidx.compose.material.icons.rounded.Restaurant
import androidx.compose.material.icons.rounded.Shield
import androidx.compose.material.icons.rounded.ShoppingBag
import androidx.compose.material.icons.rounded.SimCard
import androidx.compose.material.icons.rounded.Visibility
import androidx.compose.material3.Button
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import androidx.lifecycle.compose.LifecycleResumeEffect
import androidx.navigation.NavHostController
import com.ghabga.app.notify.OrderListener
import com.ghabga.app.security.SimBinding
import com.ghabga.app.security.Unlock
import com.ghabga.app.security.findActivity
import com.ghabga.app.sms.OrderParser
import com.ghabga.app.ui.AppViewModel
import com.ghabga.app.ui.components.GCard
import com.ghabga.app.ui.components.IconBadge
import com.ghabga.app.ui.components.SectionHeader
import com.ghabga.app.ui.components.SettingRow
import com.ghabga.app.ui.components.TopBar
import com.ghabga.app.ui.components.appear
import com.ghabga.app.ui.components.popIn
import com.ghabga.app.ui.theme.G
import com.ghabga.app.util.Time

@Composable
fun SecurityScreen(vm: AppViewModel, nav: NavHostController) {
    val context = LocalContext.current
    val s by vm.settings.collectAsState()
    val phoneLauncher = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) { ok ->
        if (!ok) { vm.toast(tr("Phone permission is needed to notice a SIM change")); return@rememberLauncherForActivityResult }
        val n = SimBinding.bindNow(context, vm.repo.prefs)
        vm.toast(if (n > 0) trn(n, "Ghabga is bound to this SIM", "Ghabga is bound to these {0} SIMs") else tr("No SIM found in this phone"))
    }

    Column(Modifier.fillMaxSize()) {
        TopBar(tr("Security"), onBack = { nav.popBackStack() })
        LazyColumn(contentPadding = PaddingValues(start = 16.dp, end = 16.dp, bottom = 40.dp)) {
            item {
                GCard {
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        IconBadge(Icons.Rounded.Shield, MaterialTheme.colorScheme.primary, 52.dp, filled = true)
                        Spacer(Modifier.width(12.dp))
                        Column(Modifier.weight(1f)) {
                            Text(tr("Protect your money data"), style = MaterialTheme.typography.titleMedium)
                            Text(tr("If your phone is lost or someone swaps the SIM, Ghabga stays locked."), style = MaterialTheme.typography.bodySmall, color = G.colors.muted)
                        }
                    }
                }
            }
            item {
                SectionHeader(tr("App lock"))
                GCard(padding = PaddingValues(4.dp)) {
                    SettingRow(Icons.Rounded.Fingerprint, tr("Lock with fingerprint, face or PIN"), tr("Asked when you open Ghabga, and after a minute away"),
                        trailing = { Switch(s.appLock, { v -> toggleAppLock(context, vm, v) }) }, onClick = { toggleAppLock(context, vm, !s.appLock) })
                }
            }
            item {
                SectionHeader(tr("SIM binding"))
                GCard(padding = PaddingValues(4.dp)) {
                    SettingRow(Icons.Rounded.SimCard, tr("Bind Ghabga to my SIM"),
                        when {
                            !s.simBinding -> tr("Locks Ghabga and pauses auto-backup if the SIM is removed or changed")
                            s.simLocked -> tr("SIM changed — verify to continue")
                            else -> tr("On · bound to {0} SIM(s)", s.boundSim?.split(',')?.size ?: 0)
                        },
                        trailing = { Switch(s.simBinding, { v -> if (v) phoneLauncher.launch(Manifest.permission.READ_PHONE_STATE) else vm.updateSettings { it.copy(simBinding = false, boundSim = null, simLocked = false) } }) },
                        onClick = { if (!s.simBinding) phoneLauncher.launch(Manifest.permission.READ_PHONE_STATE) })
                    if (s.simBinding) SettingRow(Icons.Rounded.SimCard, tr("Re-bind to the SIM(s) in this phone now"), tr("Use after you change your SIM yourself")) {
                        val act = context.findActivity()
                        if (act != null && Unlock.available(context)) Unlock.prompt(act, tr("Re-bind SIM"), tr("Verify it's you"), onSuccess = {
                            val n = SimBinding.bindNow(context, vm.repo.prefs); vm.toast(tr("Bound to {0} SIM(s)", n))
                        }) else { val n = SimBinding.bindNow(context, vm.repo.prefs); vm.toast(tr("Bound to {0} SIM(s)", n)) }
                    }
                }
                Column(Modifier.padding(8.dp)) {
                    Bullet(Icons.Rounded.Lock, tr("Only salted one-way fingerprints of your SIM are kept — never your phone number or SIM serial."))
                    Bullet(Icons.Rounded.CloudOff, tr("Your encrypted Google Drive backup can't be restored without your backup password, and auto-backup stops while the SIM is changed."))
                    Bullet(Icons.Rounded.SimCard, tr("Dual SIM: Ghabga locks only if none of the bound SIMs is present."))
                }
            }
        }
    }
}

private fun toggleAppLock(context: android.content.Context, vm: AppViewModel, on: Boolean) {
    if (!on) { vm.updateSettings { it.copy(appLock = false) }; return }
    val act = context.findActivity() ?: return
    if (!Unlock.available(context)) { vm.toast(tr("Set up a screen lock (PIN, pattern or fingerprint) in Android settings first")); return }
    Unlock.prompt(act, tr("Turn on App lock"), tr("Confirm it's you"), onSuccess = { vm.updateSettings { it.copy(appLock = true) }; vm.toast(tr("App lock is on")) })
}

@Composable
internal fun Bullet(icon: ImageVector, text: String) {
    Row(Modifier.padding(vertical = 4.dp), verticalAlignment = Alignment.Top) {
        Icon(icon, null, Modifier.size(16.dp), tint = G.colors.positive)
        Spacer(Modifier.width(10.dp))
        Text(text, style = MaterialTheme.typography.bodySmall, color = G.colors.muted)
    }
}

/** Consent + control screen for reading order notifications from food / grocery / shopping apps. */
@Composable
fun OrderAccessScreen(vm: AppViewModel, nav: NavHostController) {
    val context = LocalContext.current
    val s by vm.settings.collectAsState()
    val orders by vm.orders.collectAsState()
    var granted by remember { mutableStateOf(OrderListener.isEnabled(context)) }
    var confirmDelete by remember { mutableStateOf(false) }
    LifecycleResumeEffect(Unit) { granted = OrderListener.isEnabled(context); onPauseOrDispose { } }

    fun openSystem() {
        val i = if (Build.VERSION.SDK_INT >= 30) Intent(AndroidSettings.ACTION_NOTIFICATION_LISTENER_DETAIL_SETTINGS)
            .putExtra(AndroidSettings.EXTRA_NOTIFICATION_LISTENER_COMPONENT_NAME, OrderListener.component(context).flattenToString())
        else Intent(AndroidSettings.ACTION_NOTIFICATION_LISTENER_SETTINGS)
        runCatching { context.startActivity(i) }.onFailure { runCatching { context.startActivity(Intent(AndroidSettings.ACTION_NOTIFICATION_LISTENER_SETTINGS)) } }
    }
    val active = s.readOrders && granted

    Column(Modifier.fillMaxSize()) {
        TopBar(tr("Order insights"), onBack = { nav.popBackStack() })
        LazyColumn(contentPadding = PaddingValues(start = 16.dp, end = 16.dp, bottom = 40.dp)) {
            item {
                GCard {
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        listOf(Icons.Rounded.Restaurant, Icons.Rounded.LocalGroceryStore, Icons.Rounded.ShoppingBag).forEachIndexed { i, ic ->
                            Spacer(Modifier.width(if (i == 0) 0.dp else 6.dp))
                            androidx.compose.foundation.layout.Box(Modifier.popIn(i * 120)) { IconBadge(ic, MaterialTheme.colorScheme.primary, 44.dp, filled = i == 0) }
                        }
                    }
                    Spacer(Modifier.height(12.dp))
                    Text(tr("Know what you order, not just what you pay"), style = MaterialTheme.typography.titleMedium)
                    Text(tr("Your bank SMS only says \"₹452 to Swiggy\". With your permission, Ghabga reads the order notifications from these apps to learn the restaurant, dishes or items — so it can show your food habits, favourite dishes, grocery runs and shopping patterns."),
                        style = MaterialTheme.typography.bodySmall, color = G.colors.muted)
                    Spacer(Modifier.height(10.dp))
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Icon(if (active) Icons.Rounded.Visibility else Icons.Rounded.Block, null, Modifier.size(16.dp), tint = if (active) G.colors.positive else G.colors.muted)
                        Spacer(Modifier.width(6.dp))
                        Text(
                            when {
                                active -> trn(orders.size, "On · {0} order noted", "On · {0} orders noted")
                                s.readOrders && !granted -> tr("Waiting for Android permission")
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
                    Bullet(Icons.Rounded.Visibility, tr("Reads only notifications from the apps you leave switched on below. Every other app's notifications are ignored the moment they arrive."))
                    Bullet(Icons.Rounded.ShoppingBag, tr("Keeps only order details: store, items, amount and status, matched to your payment."))
                    Bullet(Icons.Rounded.Block, tr("Never reads chats, OTPs or offers, and never acts on notifications."))
                    Bullet(Icons.Rounded.CloudOff, tr("Stays on this phone. No internet. Delete the history any time."))
                }
            }
            item {
                Spacer(Modifier.height(14.dp))
                if (!active) Button(onClick = { vm.updateSettings { it.copy(readOrders = true) }; if (!granted) openSystem() }, Modifier.fillMaxWidth().height(52.dp)) {
                    Icon(Icons.Rounded.NotificationsActive, null); Spacer(Modifier.width(8.dp))
                    Text(if (granted) tr("Turn on order insights") else tr("I agree — allow notification access"))
                }
                else OutlinedButton(onClick = { vm.updateSettings { it.copy(readOrders = false) }; if (!s.readBankNotifs) openSystem() }, Modifier.fillMaxWidth()) {
                    Text(if (s.readBankNotifs) tr("Turn off order insights") else tr("Turn off (and revoke in Android settings)"))
                }
                if (!granted) Text(
                    tr("On the next screen, switch on \"Ghabga\". If Android says the setting is restricted, open App info → ⋮ → Allow restricted settings, then try again."),
                    style = MaterialTheme.typography.bodySmall, color = G.colors.muted, modifier = Modifier.padding(top = 8.dp),
                )
            }
            item { SectionHeader(tr("Apps")) }
            item {
                GCard(padding = PaddingValues(4.dp)) {
                    OrderParser.apps.forEach { a ->
                        val on = a.pkg !in s.orderApps
                        SettingRow(
                            when (a.kind) { "FOOD" -> Icons.Rounded.Restaurant; "GROCERY" -> Icons.Rounded.LocalGroceryStore; "RIDE" -> Icons.Rounded.LocalTaxi; else -> Icons.Rounded.ShoppingBag },
                            a.name, when (a.kind) { "FOOD" -> tr("Food delivery"); "GROCERY" -> tr("Groceries & quick commerce"); "RIDE" -> tr("Rides (ride type and fare)"); else -> tr("Shopping") },
                            trailing = { Switch(on, { v -> vm.updateSettings { st -> st.copy(orderApps = if (v) st.orderApps - a.pkg else st.orderApps + a.pkg) } }) },
                            onClick = { vm.updateSettings { st -> st.copy(orderApps = if (on) st.orderApps + a.pkg else st.orderApps - a.pkg) } },
                        )
                    }
                }
            }
            if (orders.isNotEmpty()) {
                item { SectionHeader(tr("Recently noted"), tr("Delete history"), { confirmDelete = true }) }
                orders.take(15).forEachIndexed { i, o ->
                    item(key = "o${o.id}") {
                        GCard(Modifier.padding(bottom = 8.dp).appear(i)) {
                            Text(listOfNotNull(o.appName, o.store).joinToString(" · "), style = MaterialTheme.typography.titleSmall)
                            o.items?.let { Text(it, style = MaterialTheme.typography.bodyMedium) }
                            Text(listOfNotNull(o.status.ifBlank { null }, o.amountPaise?.let { com.ghabga.app.model.Money.format(it, decimals = false) }, Time.full(o.updatedAt),
                                if (o.txnId != null) tr("matched to payment") else null).joinToString(" · "), style = MaterialTheme.typography.labelSmall, color = G.colors.muted)
                        }
                    }
                }
            }
        }
    }
    if (confirmDelete) androidx.compose.material3.AlertDialog(
        onDismissRequest = { confirmDelete = false },
        title = { Text(tr("Delete order history?")) }, text = { Text(tr("All noted orders are removed from this phone. Your transactions stay.")) },
        confirmButton = { androidx.compose.material3.TextButton(onClick = { vm.deleteOrderHistory(); confirmDelete = false }) { Text(tr("Delete"), color = MaterialTheme.colorScheme.error) } },
        dismissButton = { androidx.compose.material3.TextButton(onClick = { confirmDelete = false }) { Text(tr("Cancel")) } },
    )
}

@Suppress("unused") private val keepIcons = listOf(Icons.Rounded.DeleteSweep)
