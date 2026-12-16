package com.ghabga.app.ui.screens

import com.ghabga.app.i18n.tr
import com.ghabga.app.i18n.trn
import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.animation.core.tween
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.AccountBalance
import androidx.compose.material.icons.rounded.Add
import androidx.compose.material.icons.rounded.CheckCircle
import androidx.compose.material.icons.rounded.LocalTaxi
import androidx.compose.material.icons.rounded.NotificationsActive
import androidx.compose.material.icons.rounded.Shield
import androidx.compose.material.icons.rounded.WorkspacePremium
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.DatePicker
import androidx.compose.material3.DatePickerDialog
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.FilterChip
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.rememberDatePickerState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableLongStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.unit.dp
import androidx.navigation.NavHostController
import com.ghabga.app.data.Membership
import com.ghabga.app.model.Money
import com.ghabga.app.sms.Institutions
import com.ghabga.app.ui.AccountHealth
import com.ghabga.app.ui.AppViewModel
import com.ghabga.app.ui.MembershipPlans
import com.ghabga.app.ui.MembershipValue
import com.ghabga.app.ui.components.BrandMark
import com.ghabga.app.ui.components.ChipRow
import com.ghabga.app.ui.components.GCard
import com.ghabga.app.ui.components.IconBadge
import com.ghabga.app.ui.components.RollingText
import com.ghabga.app.ui.components.SectionHeader
import com.ghabga.app.ui.components.SettingRow
import com.ghabga.app.ui.components.TopBar
import com.ghabga.app.ui.theme.G
import com.ghabga.app.util.Range
import com.ghabga.app.util.Time
import java.util.concurrent.TimeUnit

private val DAY = TimeUnit.DAYS.toMillis(1)

@Composable
private fun verdictColor(v: MembershipValue.Verdict) = when (v) {
    MembershipValue.Verdict.WORTH -> G.colors.positive
    MembershipValue.Verdict.BREAK_EVEN -> Color(0xFFE0A100)
    MembershipValue.Verdict.NOT_WORTH -> MaterialTheme.colorScheme.error
    MembershipValue.Verdict.UNMEASURED -> G.colors.muted
}

/** Memberships (Swiggy One, Zomato Gold, Uber One, Prime, OTT…): cost in a period vs benefit, plus app and ride usage. */
@Composable
fun ValueScreen(vm: AppViewModel, nav: NavHostController) {
    val txns by vm.txns.collectAsState()
    val orders by vm.orders.collectAsState()
    val memberships by vm.memberships.collectAsState()
    val settings by vm.settings.collectAsState()
    var periodIdx by rememberSaveable { mutableIntStateOf(1) }
    val months = listOf(1, 3, 6, 12)[periodIdx]
    val now = remember { System.currentTimeMillis() }
    val range = remember(periodIdx) { Range(now - months * 30L * DAY, now) }
    val results = remember(memberships, txns, orders, periodIdx) { MembershipValue.evaluate(memberships, txns, orders, range, now) }
    val usage = remember(txns, periodIdx) { MembershipValue.appUsage(txns, range) }
    val rides = remember(orders, periodIdx) { MembershipValue.rides(orders, range) }
    var editing by remember { mutableStateOf<Membership?>(null) }
    var adding by remember { mutableStateOf(false) }
    val hidden = settings.hideBalances
    fun amt(v: Long) = if (hidden) Money.hidden() else Money.format(v, decimals = false)

    LazyColumn(Modifier.fillMaxSize(), contentPadding = PaddingValues(start = 16.dp, end = 16.dp, bottom = 40.dp)) {
        item {
            TopBar(tr("Memberships & value"), onBack = { nav.popBackStack() }) { IconButton(onClick = { adding = true }) { Icon(Icons.Rounded.Add, tr("Add membership")) } }
            ChipRow(listOf(tr("1 month"), tr("3 months"), tr("6 months"), tr("12 months")), periodIdx, { periodIdx = it })
            Spacer(Modifier.height(10.dp))
        }
        item {
            val cost = results.sumOf { it.cost }
            val benefit = results.sumOf { it.benefit ?: 0 }
            GCard {
                Text(trn(months, "In the last {0} month", "In the last {0} months"), style = MaterialTheme.typography.labelLarge, color = G.colors.muted)
                Row(Modifier.padding(top = 6.dp)) {
                    Column(Modifier.weight(1f)) {
                        Text(tr("Membership cost"), style = MaterialTheme.typography.bodySmall, color = G.colors.muted)
                        RollingText(amt(cost), MaterialTheme.typography.headlineSmall.copy(fontWeight = FontWeight.Bold), MaterialTheme.colorScheme.onSurface)
                    }
                    Column(Modifier.weight(1f), horizontalAlignment = Alignment.End) {
                        Text(tr("Benefit (measurable)"), style = MaterialTheme.typography.bodySmall, color = G.colors.muted)
                        RollingText(amt(benefit), MaterialTheme.typography.headlineSmall.copy(fontWeight = FontWeight.Bold), G.colors.positive)
                    }
                }
                Spacer(Modifier.height(10.dp))
                CostBenefitBar(cost, benefit)
                Text(
                    if (results.isEmpty()) tr("No memberships found yet. Ghabga spots them in bank SMS (Netflix, Prime, Swiggy One…) and app notifications, or add one with +.")
                    else tr("{0} worth it · {1} not worth it · {2} streaming / unmeasured", results.count { it.verdict == MembershipValue.Verdict.WORTH }, results.count { it.verdict == MembershipValue.Verdict.NOT_WORTH }, results.count { it.verdict == MembershipValue.Verdict.UNMEASURED }),
                    style = MaterialTheme.typography.bodySmall, color = G.colors.muted, modifier = Modifier.padding(top = 8.dp),
                )
            }
        }
        if (results.isNotEmpty()) item { SectionHeader(tr("Your memberships")) }
        items(results, key = { it.plan.key + it.name }) { r ->
            MembershipCard(r, ::amt, onEdit = { editing = r.memberships.first() }, onRemove = { vm.deleteMembership(r.memberships.first()) })
            Spacer(Modifier.height(10.dp))
        }
        if (results.isEmpty()) item {
            OutlinedButton(onClick = { adding = true }, modifier = Modifier.fillMaxWidth().padding(top = 10.dp)) { Icon(Icons.Rounded.Add, null); Spacer(Modifier.width(6.dp)); Text(tr("Add Swiggy One, Zomato Gold, Prime…")) }
        }

        if (usage.isNotEmpty()) {
            item { SectionHeader(tr("Delivery, shopping & ride apps")) }
            item {
                GCard(padding = PaddingValues(vertical = 6.dp, horizontal = 14.dp)) {
                    usage.forEach { u ->
                        Row(Modifier.fillMaxWidth().padding(vertical = 8.dp), verticalAlignment = Alignment.CenterVertically) {
                            Column(Modifier.weight(1f)) {
                                Text(u.name, style = MaterialTheme.typography.titleSmall)
                                Text(tr("{0} orders · avg {1} · {2}/month", u.orders, amt(u.avg), "%.1f".format(u.orders.toFloat() / months)), style = MaterialTheme.typography.bodySmall, color = G.colors.muted)
                            }
                            Text(amt(u.spend), style = MaterialTheme.typography.titleSmall)
                        }
                    }
                    Text(tr("A membership that saves ≈{0} an order pays for a {1} plan after 9 orders in its period.", com.ghabga.app.model.Money.format(35_00, decimals = false), com.ghabga.app.model.Money.format(299_00, decimals = false)),
                        style = MaterialTheme.typography.bodySmall, color = G.colors.muted, modifier = Modifier.padding(vertical = 6.dp))
                }
            }
        }

        item { SectionHeader(tr("Rides: premium vs standard")) }
        item {
            GCard {
                if (rides == null) {
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        IconBadge(Icons.Rounded.LocalTaxi, MaterialTheme.colorScheme.primary)
                        Spacer(Modifier.width(12.dp))
                        Text(tr("Allow ride insights to see Uber Black / Premier vs Go, and what premium rides cost you."), style = MaterialTheme.typography.bodySmall, modifier = Modifier.weight(1f))
                    }
                    TextButton(onClick = { nav.navigate("order_access") }) { Text(tr("Set up order & ride insights")) }
                } else {
                    Text(tr("{0} rides · {1}", rides.rides, amt(rides.spend)), style = MaterialTheme.typography.titleMedium)
                    if (rides.premiumRides > 0) {
                        Text(tr("{0} premium rides (Black / Premier / XL) cost {1}.", rides.premiumRides, amt(rides.premiumSpend)), style = MaterialTheme.typography.bodyMedium, modifier = Modifier.padding(top = 4.dp))
                        Text(tr("Taking the standard option instead would have saved about {0} (estimate from typical fare gaps).", amt(rides.potentialSaving)),
                            style = MaterialTheme.typography.bodySmall, color = G.colors.positive, modifier = Modifier.padding(top = 2.dp))
                    }
                    Spacer(Modifier.height(6.dp))
                    rides.byType.take(5).forEach { (k, v) -> Row(Modifier.padding(vertical = 2.dp)) { Text(k, style = MaterialTheme.typography.bodySmall, modifier = Modifier.weight(1f)); Text(amt(v), style = MaterialTheme.typography.bodySmall) } }
                }
            }
        }
        item {
            SectionHeader(tr("How benefit is worked out"))
            GCard {
                Text(tr("• If the app's notification says \"you saved ₹X\", that figure is used.\n• Otherwise: orders in the period × typical saving per order (shown on each card, editable), or % back on rides for Uber One.\n• Streaming and storage plans have no measurable saving, so they show cost only.\n• Cost is the share of the membership price that falls inside the period."),
                    style = MaterialTheme.typography.bodySmall, color = G.colors.muted)
            }
        }
    }

    if (adding || editing != null) {
        MembershipDialog(editing, onDismiss = { adding = false; editing = null }) { m -> vm.saveMembership(m); adding = false; editing = null }
    }
}

@Composable
private fun CostBenefitBar(cost: Long, benefit: Long) {
    val max = maxOf(cost, benefit, 1L).toFloat()
    val c by animateFloatAsState(cost / max, tween(900), label = "c")
    val b by animateFloatAsState(benefit / max, tween(1100), label = "b")
    Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
        Box(Modifier.fillMaxWidth().height(10.dp).clip(CircleShape).background(MaterialTheme.colorScheme.surfaceVariant)) {
            Box(Modifier.fillMaxWidth(c.coerceIn(0.02f, 1f)).fillMaxHeight().clip(CircleShape).background(MaterialTheme.colorScheme.error.copy(alpha = 0.8f)))
        }
        Box(Modifier.fillMaxWidth().height(10.dp).clip(CircleShape).background(MaterialTheme.colorScheme.surfaceVariant)) {
            Box(Modifier.fillMaxWidth(b.coerceIn(0.02f, 1f)).fillMaxHeight().clip(CircleShape).background(G.colors.positive))
        }
    }
}

@Composable
private fun MembershipCard(r: MembershipValue.Result, amt: (Long) -> String, onEdit: () -> Unit, onRemove: () -> Unit) {
    val vc = verdictColor(r.verdict)
    GCard(onClick = onEdit) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            IconBadge(Icons.Rounded.WorkspacePremium, vc)
            Spacer(Modifier.width(12.dp))
            Column(Modifier.weight(1f)) {
                Text(r.name, style = MaterialTheme.typography.titleMedium)
                Text(tr("Paid {0} · {1} falls in this period", amt(r.paid), amt(r.cost)), style = MaterialTheme.typography.bodySmall, color = G.colors.muted)
            }
            Text(r.verdict.label, style = MaterialTheme.typography.labelMedium, color = vc,
                modifier = Modifier.clip(CircleShape).background(vc.copy(alpha = 0.14f)).padding(horizontal = 10.dp, vertical = 4.dp))
        }
        Spacer(Modifier.height(10.dp))
        if (r.benefit != null) {
            CostBenefitBar(r.cost, r.benefit)
            Spacer(Modifier.height(8.dp))
            Text(tr(if (r.plan.key == "uber_one") "{0} rides · {1} spent" else "{0} orders · {1} spent", r.orders, amt(r.usageSpend)), style = MaterialTheme.typography.bodyMedium)
            Text(
                tr("Benefit ≈ {0} ", amt(r.benefit)) + (if (r.stated) tr("(\"you saved\" amounts from the app's notifications)") else "(" + tr(r.plan.basis) + ")"),
                style = MaterialTheme.typography.bodySmall, color = G.colors.muted,
            )
            r.net?.let { n -> Text(if (n >= 0) tr("Net gain {0}", amt(n)) else tr("Net loss {0}", amt(-n)), style = MaterialTheme.typography.labelLarge, color = if (n >= 0) G.colors.positive else MaterialTheme.colorScheme.error, modifier = Modifier.padding(top = 4.dp)) }
            r.breakEvenOrders?.let { Text(tr("Break-even needs {0} orders in the period; you made {1}.", it, r.orders), style = MaterialTheme.typography.bodySmall, color = G.colors.muted) }
        } else {
            Text(tr(r.plan.basis) + tr(". Ask yourself: did you use it enough to be worth {0}?", amt(r.cost)), style = MaterialTheme.typography.bodySmall, color = G.colors.muted)
        }
        Text(tr("Active until {0}", Time.shortWithYear(r.activeUntil)), style = MaterialTheme.typography.bodySmall, color = G.colors.muted, modifier = Modifier.padding(top = 4.dp))
        Row(horizontalArrangement = Arrangement.End, modifier = Modifier.fillMaxWidth()) {
            TextButton(onClick = onRemove) { Text(tr("Not a membership"), color = MaterialTheme.colorScheme.error) }
            TextButton(onClick = onEdit) { Text(tr("Edit")) }
        }
    }
}

@OptIn(ExperimentalMaterial3Api::class, ExperimentalLayoutApi::class)
@Composable
private fun MembershipDialog(existing: Membership?, onDismiss: () -> Unit, onSave: (Membership) -> Unit) {
    var plan by remember { mutableStateOf(existing?.plan ?: "swiggy_one") }
    var name by remember { mutableStateOf(existing?.name ?: "") }
    var price by remember { mutableStateOf(existing?.pricePaise?.let { Money.toPlainString(it) } ?: "") }
    var start by remember { mutableLongStateOf(existing?.startAt ?: System.currentTimeMillis()) }
    var months by remember { mutableIntStateOf(existing?.months ?: 1) }
    var perOrder by remember { mutableStateOf(existing?.benefitPerOrderPaise?.let { Money.toPlainString(it) } ?: "") }
    var picking by remember { mutableStateOf(false) }
    val p = MembershipPlans.get(plan)
    AlertDialog(
        onDismissRequest = onDismiss,
        title = { Text(if (existing == null) tr("Add membership") else tr("Edit membership")) },
        text = {
            LazyColumn {
                item {
                    FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                        MembershipPlans.all.forEach { pl -> FilterChip(plan == pl.key, { plan = pl.key }, label = { Text(pl.name) }) }
                    }
                    if (plan == "other") OutlinedTextField(name, { name = it.take(40) }, label = { Text(tr("Name")) }, singleLine = true, modifier = Modifier.fillMaxWidth())
                    OutlinedTextField(price, { v -> price = v.filter { it.isDigit() || it == '.' }.take(9) }, label = { Text(tr("Price paid (₹)")) }, singleLine = true,
                        keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Decimal), modifier = Modifier.fillMaxWidth().padding(top = 6.dp))
                    TextButton(onClick = { picking = true }) { Text(tr("Started {0}  ›", Time.shortWithYear(start))) }
                    Text(tr("Covers"), style = MaterialTheme.typography.labelMedium, color = G.colors.muted)
                    Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                        listOf(1, 3, 6, 12).forEach { m -> FilterChip(months == m, { months = m }, label = { Text(if (m == 12) tr("1 year") else "$m mo") }) }
                    }
                    if (p.model != MembershipPlans.Model.NONE) {
                        OutlinedTextField(perOrder, { v -> perOrder = v.filter { it.isDigit() || it == '.' }.take(6) },
                            label = { Text(if (p.model == MembershipPlans.Model.PERCENT) tr("% back on spend") else tr("Saving per order (₹)")) },
                            placeholder = { Text(if (p.model == MembershipPlans.Model.PERCENT) "${p.defaultBenefit}" else Money.toPlainString(p.defaultBenefit)) },
                            singleLine = true, keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Decimal), modifier = Modifier.fillMaxWidth().padding(top = 6.dp))
                        Text(tr(p.basis), style = MaterialTheme.typography.bodySmall, color = G.colors.muted)
                    }
                }
            }
        },
        confirmButton = {
            val paise = Money.parse(price)
            Button(enabled = paise != null && paise > 0 && (plan != "other" || name.isNotBlank()), onClick = {
                val benefit = perOrder.takeIf { it.isNotBlank() }?.let { if (p.model == MembershipPlans.Model.PERCENT) it.toDoubleOrNull()?.toLong() else Money.parse(it) }
                onSave((existing ?: Membership(plan = plan, name = p.name, pricePaise = 0, startAt = start)).copy(
                    plan = plan, name = if (plan == "other") name.trim() else p.name, pricePaise = paise!!, startAt = start, months = months,
                    benefitPerOrderPaise = benefit, hidden = false,
                ))
            }) { Text(tr("Save")) }
        },
        dismissButton = { TextButton(onClick = onDismiss) { Text(tr("Cancel")) } },
    )
    if (picking) {
        val state = rememberDatePickerState(initialSelectedDateMillis = start)
        DatePickerDialog(onDismissRequest = { picking = false }, confirmButton = {
            TextButton(onClick = { state.selectedDateMillis?.let { start = it }; picking = false }) { Text(tr("OK")) }
        }) { DatePicker(state) }
    }
}

// ------------------------------------------------------------------ account health

@Composable
fun HealthScreen(vm: AppViewModel, nav: NavHostController) {
    val items by vm.health.collectAsState()
    val settings by vm.settings.collectAsState()
    LazyColumn(Modifier.fillMaxSize(), contentPadding = PaddingValues(start = 16.dp, end = 16.dp, bottom = 40.dp)) {
        item {
            TopBar(tr("Bank account health"), onBack = { nav.popBackStack() })
            GCard {
                Text(tr("Ghabga reads your banks' service messages (dormant / inoperative notices, re-KYC reminders, minimum-balance charges) and flags accounts where the only activity is interest, charges or notices."),
                    style = MaterialTheme.typography.bodySmall, color = G.colors.muted)
                SettingRow(Icons.Rounded.NotificationsActive, tr("Alert me"), tr("Instantly for dormant / KYC notices, and a monthly check"),
                    trailing = { Switch(settings.healthAlerts, { v -> vm.updateSettings { it.copy(healthAlerts = v) } }) },
                    onClick = { vm.updateSettings { it.copy(healthAlerts = !it.healthAlerts) } })
            }
        }
        if (items.isEmpty()) item {
            Spacer(Modifier.height(12.dp))
            GCard {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    IconBadge(Icons.Rounded.CheckCircle, G.colors.positive)
                    Spacer(Modifier.width(12.dp))
                    Text(tr("All your bank accounts look active. No dormant, KYC or charge alerts."), style = MaterialTheme.typography.bodyMedium)
                }
            }
        }
        if (items.isNotEmpty()) item { SectionHeader(tr("Needs attention ({0})", items.size)) }
        items(items, key = { it.key }) { h ->
            HealthCard(h, onOpen = h.accountId?.let { id -> { nav.navigate("account/$id") } }, onDone = { vm.dismissHealth(h) })
            Spacer(Modifier.height(10.dp))
        }
        item {
            SectionHeader(tr("Stay safe"))
            GCard {
                Row {
                    Icon(Icons.Rounded.Shield, null, tint = MaterialTheme.colorScheme.primary)
                    Spacer(Modifier.width(10.dp))
                    Text(tr("\"Your account will be blocked, update KYC now\" messages with links are a common scam. Ghabga only trusts KYC notices from your bank's verified sender ID, and never shows their links. Update KYC in the bank's own app, net banking or branch."),
                        style = MaterialTheme.typography.bodySmall)
                }
            }
        }
    }
}

@Composable
private fun HealthCard(h: AccountHealth.Item, onOpen: (() -> Unit)?, onDone: () -> Unit) {
    val color = when (h.status.severity) { 5 -> MaterialTheme.colorScheme.error; 4, 3 -> Color(0xFFE0A100); else -> G.colors.muted }
    GCard(onClick = onOpen) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            val brand = Institutions.brand(h.institution)
            if (brand != null) BrandMark(brand.short, Color(brand.color), Color(brand.onColor), 40.dp) else IconBadge(Icons.Rounded.AccountBalance, color)
            Spacer(Modifier.width(12.dp))
            Column(Modifier.weight(1f)) {
                Text(h.title, style = MaterialTheme.typography.titleMedium)
                Text(h.lastActiveAt?.let { tr("Last transaction by you: {0}", Time.shortWithYear(it)) } ?: tr("No transaction by you seen"), style = MaterialTheme.typography.bodySmall, color = G.colors.muted)
            }
        }
        Spacer(Modifier.height(8.dp))
        Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
            h.flags.forEach { f ->
                Text(f.label, style = MaterialTheme.typography.labelMedium, color = color,
                    modifier = Modifier.clip(CircleShape).background(color.copy(alpha = 0.13f)).padding(horizontal = 10.dp, vertical = 3.dp))
            }
        }
        Text(h.detail, style = MaterialTheme.typography.bodyMedium, modifier = Modifier.padding(top = 8.dp))
        Text(h.advice, style = MaterialTheme.typography.bodySmall, color = G.colors.muted, modifier = Modifier.padding(top = 4.dp))
        Row(horizontalArrangement = Arrangement.End, modifier = Modifier.fillMaxWidth()) {
            TextButton(onClick = onDone) { Text(tr("Done / ignore")) }
            if (onOpen != null) TextButton(onClick = onOpen) { Text(tr("Open account")) }
        }
    }
}
