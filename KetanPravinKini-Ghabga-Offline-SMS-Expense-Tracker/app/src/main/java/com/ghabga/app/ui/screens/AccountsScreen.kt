package com.ghabga.app.ui.screens

import com.ghabga.app.i18n.trn
import com.ghabga.app.i18n.tr
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.material.icons.automirrored.rounded.KeyboardArrowRight
import androidx.compose.foundation.lazy.items
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.pager.HorizontalPager
import androidx.compose.foundation.pager.rememberPagerState
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.Add
import androidx.compose.material.icons.rounded.AutoAwesome
import androidx.compose.material.icons.rounded.Contactless
import androidx.compose.material.icons.rounded.DeleteOutline
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.ui.graphics.lerp
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.sp
import com.ghabga.app.sms.Institutions
import com.ghabga.app.ui.CardCycle
import com.ghabga.app.ui.CycleInfo
import com.ghabga.app.ui.components.BrandBadge
import com.ghabga.app.ui.components.BrandMark
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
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
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.navigation.NavHostController
import com.ghabga.app.data.Account
import com.ghabga.app.data.Bill
import com.ghabga.app.model.AccountType
import com.ghabga.app.model.Money
import com.ghabga.app.ui.Analytics
import com.ghabga.app.ui.AppViewModel
import com.ghabga.app.ui.components.GCard
import com.ghabga.app.ui.components.IconBadge
import com.ghabga.app.ui.components.KeyValue
import com.ghabga.app.ui.components.MoneyField
import com.ghabga.app.ui.components.Pill
import com.ghabga.app.ui.components.ProgressBar
import com.ghabga.app.ui.components.SectionHeader
import com.ghabga.app.ui.components.TopBar
import com.ghabga.app.ui.components.TxnRow
import com.ghabga.app.ui.icons.IconLibrary
import com.ghabga.app.ui.theme.G
import com.ghabga.app.util.Time

private val cardGradients = listOf(
    listOf(Color(0xFF2B6E52), Color(0xFF0E3326)),
    listOf(Color(0xFF3A4E7A), Color(0xFF1A2340)),
    listOf(Color(0xFF7A4A2B), Color(0xFF3A1F10)),
    listOf(Color(0xFF5A3A7A), Color(0xFF26163A)),
    listOf(Color(0xFF2B6A7A), Color(0xFF0E2E36)),
    listOf(Color(0xFF3B3B3B), Color(0xFF121212)),
)

@Composable
fun AccountsScreen(vm: AppViewModel, nav: NavHostController) {
    val accounts by vm.accounts.collectAsState()
    val bills by vm.bills.collectAsState()
    val settings by vm.settings.collectAsState()
    var adding by remember { mutableStateOf(false) }
    val cards = accounts.filter { it.type == AccountType.CREDIT_CARD }
    val debitCards = accounts.filter { it.type == AccountType.DEBIT_CARD }
    val others = accounts.filter { it.type != AccountType.CREDIT_CARD && it.type != AccountType.DEBIT_CARD }
    val assets = others.filter { it.includeInTotal }.sumOf { it.balancePaise ?: 0 }
    // Unpaid bills with an amount (card statements are already in the card balance).
    val unpaidBills = bills.filter { !it.paid && it.type != com.ghabga.app.model.BillType.CREDIT_CARD && (it.amountPaise ?: 0) > 0 }
    // Same rule as the breakdown sheet, so the tile and the sheet always agree.
    val owed = owedCards(accounts).sumOf { cardOwed(it) } + unpaidBills.sumOf { it.amountPaise ?: 0 }
    val hidden = settings.hideBalances
    val health by vm.health.collectAsState()
    var breakdown by remember { mutableStateOf<String?>(null) }

    LazyColumn(Modifier.fillMaxSize(), contentPadding = PaddingValues(start = 16.dp, end = 16.dp, bottom = 110.dp)) {
        item {
            TopBar(tr("Accounts")) { IconButton(onClick = { adding = true }) { Icon(Icons.Rounded.Add, tr("Add account")) } }
            Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                Summary(tr("You have"), assets, hidden, Modifier.weight(1f)) { breakdown = "have" }
                Summary(tr("You owe"), owed, hidden, Modifier.weight(1f)) { breakdown = "owe" }
                Summary(tr("Net"), assets - owed, hidden, Modifier.weight(1f)) { breakdown = "net" }
            }
        }
        if (cards.isNotEmpty()) item {
            SectionHeader(tr("Credit cards"))
            val pager = rememberPagerState { cards.size }
            HorizontalPager(pager, contentPadding = PaddingValues(end = if (cards.size > 1) 28.dp else 0.dp), pageSpacing = 12.dp) { i ->
                val c = cards[i]
                CardVisual(c, bills.firstOrNull { !it.paid && (it.accountId == c.id || (it.last4 == c.last4 && it.last4 != null)) }, hidden, i) { nav.navigate("account/${c.id}") }
            }
            if (cards.size > 1) Row(Modifier.fillMaxWidth().padding(top = 10.dp), horizontalArrangement = Arrangement.Center) {
                cards.indices.forEach { i ->
                    Box(Modifier.padding(horizontal = 3.dp).size(if (i == pager.currentPage) 18.dp else 6.dp, 6.dp).clip(CircleShape)
                        .background(if (i == pager.currentPage) MaterialTheme.colorScheme.primary else G.colors.track))
                }
            }
        }
        AccountType.entries.filter { it != AccountType.CREDIT_CARD && it != AccountType.DEBIT_CARD }.forEach { type ->
            val list = others.filter { it.type == type }
            if (list.isNotEmpty()) item {
                SectionHeader(when (type) { AccountType.BANK -> tr("Bank accounts & debit cards"); AccountType.WALLET -> tr("Wallets"); AccountType.MEAL_CARD -> tr("Meal cards"); AccountType.CASH -> tr("Cash"); else -> tr("Investments") })
                GCard(padding = PaddingValues(horizontal = 12.dp, vertical = 4.dp)) {
                    list.forEach { a ->
                        AccountRow(a, hidden, health.firstOrNull { it.accountId == a.id }?.status) { nav.navigate("account/${a.id}") }
                        debitCards.filter { it.parentAccountId == a.id }.forEach { d -> DebitCardRow(d) { nav.navigate("account/${d.id}") } }
                    }
                }
            }
        }
        val orphanCards = debitCards.filter { d -> others.none { it.id == d.parentAccountId } }
        if (orphanCards.isNotEmpty()) item {
            SectionHeader(tr("Debit cards (not linked)"))
            GCard(padding = PaddingValues(horizontal = 12.dp, vertical = 4.dp)) {
                orphanCards.forEach { d -> AccountRow(d, hidden) { nav.navigate("account/${d.id}") } }
                Text(tr("Open a card and use Edit to link it to its bank account."), style = MaterialTheme.typography.bodySmall, color = G.colors.muted, modifier = Modifier.padding(vertical = 6.dp))
            }
        }
        item {
            Spacer(Modifier.height(14.dp))
            Row(verticalAlignment = Alignment.CenterVertically) {
                Icon(Icons.Rounded.AutoAwesome, null, Modifier.size(16.dp), tint = G.colors.muted)
                Spacer(Modifier.width(6.dp))
                Text(tr("Accounts are created automatically the first time an SMS mentions them."), style = MaterialTheme.typography.bodySmall, color = G.colors.muted)
            }
            if (settings.blockedAccounts.isNotEmpty()) TextButton(onClick = { vm.restoreAccountDetection() }) {
                Text(trn(settings.blockedAccounts.size, "{0} removed account · detect again", "{0} removed accounts · detect again"))
            }
        }
    }
    breakdown?.let { w ->
        BreakdownSheet(w, accounts, unpaidBills, hidden, onAccount = { breakdown = null; nav.navigate("account/$it") }, onBills = { breakdown = null; nav.navigate("bills") }) { breakdown = null }
    }
    if (adding) AccountDialog(null, accounts, onDismiss = { adding = false }) { vm.saveAccount(it); adding = false }
}

@Composable
private fun Summary(label: String, v: Long, hidden: Boolean, modifier: Modifier, onClick: () -> Unit) {
    GCard(modifier, padding = PaddingValues(12.dp), onClick = onClick) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Text(label, style = MaterialTheme.typography.labelMedium, color = G.colors.muted, modifier = Modifier.weight(1f), maxLines = 1)
            Icon(Icons.AutoMirrored.Rounded.KeyboardArrowRight, tr("See breakdown"), Modifier.size(16.dp), tint = G.colors.muted)
        }
        Text(if (hidden) Money.hidden() else Money.compact(v), style = MaterialTheme.typography.titleMedium, maxLines = 1)
    }
}

/** Cards counted in "You owe": included in totals and actually owing something. */
private fun owedCards(accounts: List<Account>) = accounts.filter { it.type == AccountType.CREDIT_CARD && it.includeInTotal && cardOwed(it) > 0 }
private fun cardOwed(a: Account) = maxOf(0L, -(a.balancePaise ?: 0))

/** Where "You have / You owe / Net" come from: every account, card and unpaid bill that adds up to the figure. */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
private fun BreakdownSheet(
    which: String, accounts: List<Account>, unpaid: List<Bill>, hidden: Boolean,
    onAccount: (Long) -> Unit, onBills: () -> Unit, onDismiss: () -> Unit,
) {
    val have = accounts.filter { it.type != AccountType.CREDIT_CARD && it.type != AccountType.DEBIT_CARD && it.includeInTotal && (it.balancePaise ?: 0) != 0L }
        .sortedByDescending { it.balancePaise ?: 0 }
    val cards = owedCards(accounts).sortedByDescending { cardOwed(it) }
    val notCounted = accounts.filter { !it.includeInTotal && it.type != AccountType.DEBIT_CARD }
    val haveSum = have.sumOf { it.balancePaise ?: 0 }
    val oweSum = cards.sumOf { cardOwed(it) } + unpaid.sumOf { it.amountPaise ?: 0 }
    fun amt(v: Long) = if (hidden) Money.hidden() else Money.format(v)
    ModalBottomSheet(onDismissRequest = onDismiss) {
        LazyColumn(contentPadding = PaddingValues(start = 20.dp, end = 20.dp, bottom = 32.dp)) {
            item {
                Text(when (which) { "have" -> tr("What you have"); "owe" -> tr("What you owe"); else -> tr("Your net worth") }, style = MaterialTheme.typography.titleLarge)
                Text(when (which) {
                    "have" -> tr("Balances of your bank accounts, wallets, cash and meal cards, from the latest SMS or your edits.")
                    "owe" -> tr("Credit card outstanding plus unpaid bills. Card statements are already inside the card balance.")
                    else -> tr("What you have minus what you owe.")
                }, style = MaterialTheme.typography.bodySmall, color = G.colors.muted, modifier = Modifier.padding(top = 4.dp, bottom = 12.dp))
            }
            if (which != "owe") {
                item { SectionHeader(tr("You have · {0}", amt(haveSum))) }
                items(have, key = { "h${it.id}" }) { a -> BreakdownRow(a, amt(a.balancePaise ?: 0), a.balanceUpdatedAt?.let { tr("Updated {0}", Time.short(it)) } ?: a.type.label) { onAccount(a.id) } }
                if (have.isEmpty()) item { Text(tr("No balances yet. They appear when an SMS shows the balance, or you can set one on the account."), style = MaterialTheme.typography.bodySmall, color = G.colors.muted) }
            }
            if (which != "have") {
                item { SectionHeader(tr("You owe · {0}", amt(oweSum))) }
                items(cards, key = { "c${it.id}" }) { a ->
                    BreakdownRow(a, amt(cardOwed(a)), if (a.creditLimitPaise != null && a.availableLimitPaise != null) tr("Outstanding (limit − available)")
                        else tr("Spends since last payment, from SMS")) { onAccount(a.id) }
                }
                if (cards.any { it.creditLimitPaise == null }) item {
                    Text(tr("Card figures are worked out from spend and payment SMS. For the exact outstanding, open the card, tap Edit and enter its credit limit — the bank's \"available limit\" SMS then gives the precise amount."),
                        style = MaterialTheme.typography.bodySmall, color = G.colors.muted, modifier = Modifier.padding(vertical = 6.dp))
                }
                items(unpaid, key = { "b${it.id}" }) { b ->
                    Row(Modifier.fillMaxWidth().clip(MaterialTheme.shapes.medium).clickable(onClick = onBills).padding(vertical = 8.dp), verticalAlignment = Alignment.CenterVertically) {
                        IconBadge(com.ghabga.app.ui.icons.IconLibrary.bill(b.type), MaterialTheme.colorScheme.error, 40.dp)
                        Spacer(Modifier.width(12.dp))
                        Column(Modifier.weight(1f)) {
                            Text(b.provider, style = MaterialTheme.typography.titleSmall, maxLines = 1)
                            Text(tr("Unpaid bill") + (b.dueDate?.let { tr(" · due {0}", Time.relativeDue(it)) } ?: ""), style = MaterialTheme.typography.bodySmall, color = G.colors.muted)
                        }
                        Text(amt(b.amountPaise ?: 0), style = MaterialTheme.typography.titleSmall)
                    }
                }
                if (cards.isEmpty() && unpaid.isEmpty()) item { Text(tr("Nothing owed: no card outstanding and no unpaid bills."), style = MaterialTheme.typography.bodySmall, color = G.colors.muted) }
            }
            if (which == "net") item {
                HorizontalDivider(Modifier.padding(vertical = 12.dp))
                Row { Text(tr("Net"), style = MaterialTheme.typography.titleMedium, modifier = Modifier.weight(1f)); Text(amt(haveSum - oweSum), style = MaterialTheme.typography.titleMedium) }
            }
            if (notCounted.isNotEmpty()) {
                item { SectionHeader(tr("Not counted (turned off on the account)")) }
                items(notCounted, key = { "n${it.id}" }) { a -> BreakdownRow(a, a.balancePaise?.let { amt(it) } ?: "—", tr("Excluded from totals")) { onAccount(a.id) } }
            }
        }
    }
}

@Composable
private fun BreakdownRow(a: Account, amount: String, sub: String, onClick: () -> Unit) {
    Row(Modifier.fillMaxWidth().clip(MaterialTheme.shapes.medium).clickable(onClick = onClick).padding(vertical = 8.dp), verticalAlignment = Alignment.CenterVertically) {
        BrandBadge(a, 40.dp)
        Spacer(Modifier.width(12.dp))
        Column(Modifier.weight(1f)) {
            Text(a.name, style = MaterialTheme.typography.titleSmall, maxLines = 1, overflow = TextOverflow.Ellipsis)
            Text(sub, style = MaterialTheme.typography.bodySmall, color = G.colors.muted)
        }
        Text(amount, style = MaterialTheme.typography.titleSmall, maxLines = 1, softWrap = false, modifier = Modifier.padding(start = 8.dp))
    }
}

@Composable
fun CardVisual(a: Account, bill: Bill?, hidden: Boolean, index: Int, onClick: () -> Unit) {
    val brand = Institutions.brand(a.institution)
    val g = brand?.let { listOf(Color(it.color).copy(alpha = 1f), lerp(Color(it.color), Color.Black, 0.55f)) } ?: cardGradients[(a.colorIndex + index) % cardGradients.size]
    BoxWithConstraints(
        Modifier.fillMaxWidth().aspectRatio(1.586f).clip(MaterialTheme.shapes.extraLarge)
            .background(Brush.linearGradient(g)).clickable(onClick = onClick),
    ) {
        val w = maxWidth
        val pad = (w.value * 0.06f).dp
        Canvas(Modifier.fillMaxSize()) {
            drawCircle(Color.White.copy(alpha = 0.07f), size.width * 0.55f, Offset(size.width * 0.95f, size.height * 0.05f))
            drawCircle(Color.White.copy(alpha = 0.05f), size.width * 0.35f, Offset(size.width * 0.75f, size.height * 1.05f))
        }
        Column(Modifier.fillMaxSize().padding(pad)) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                if (brand != null) BrandMark(brand.short, Color.White.copy(alpha = 0.95f), Color(brand.color), 30.dp, 30.dp + (brand.short.length.coerceAtMost(9) * 5).dp)
                else Text(a.institution, style = MaterialTheme.typography.titleSmall, color = Color.White, maxLines = 1, overflow = TextOverflow.Ellipsis)
                Spacer(Modifier.weight(1f))
                Text(if (a.type == AccountType.DEBIT_CARD) tr("Debit") else tr("Credit"), style = MaterialTheme.typography.labelMedium, color = Color.White.copy(alpha = 0.8f))
            }
            Spacer(Modifier.height(pad * 0.6f))
            Row(verticalAlignment = Alignment.CenterVertically) {
                Box(Modifier.size(w * 0.11f, w * 0.08f).clip(MaterialTheme.shapes.extraSmall).background(Brush.linearGradient(listOf(Color(0xFFE9C46A), Color(0xFFB98B2E)))))
                Spacer(Modifier.width(8.dp))
                Icon(Icons.Rounded.Contactless, null, Modifier.size(w * 0.07f), tint = Color.White.copy(alpha = 0.8f))
            }
            Spacer(Modifier.weight(1f))
            // Card number: always one line, scaled to the card width so it never gets cut.
            Text(
                "••••  ••••  ••••  ${a.last4.ifBlank { "····" }}",
                color = Color.White, maxLines = 1, softWrap = false,
                // dp-based: ignores the system font scale so all four groups always fit on the card.
                fontSize = with(androidx.compose.ui.platform.LocalDensity.current) { (w.value * 0.058f).coerceIn(13f, 22f).dp.toSp() },
                letterSpacing = with(androidx.compose.ui.platform.LocalDensity.current) { (w.value * 0.002f).dp.toSp() },
                fontFamily = FontFamily.Monospace,
            )
            Spacer(Modifier.height(pad * 0.5f))
            Row(verticalAlignment = Alignment.Bottom) {
                Column(Modifier.weight(1f)) {
                    Text(tr("Outstanding"), style = MaterialTheme.typography.labelSmall, color = Color.White.copy(alpha = 0.7f))
                    Text(if (hidden) Money.hidden() else Money.format(-(a.balancePaise ?: 0), decimals = false), style = MaterialTheme.typography.titleSmall, color = Color.White, maxLines = 1)
                }
                Column(horizontalAlignment = Alignment.End) {
                    if (bill?.dueDate != null) {
                        Text(Time.relativeDue(bill.dueDate), style = MaterialTheme.typography.labelSmall, color = Color.White.copy(alpha = 0.75f), maxLines = 1)
                        Text(bill.amountPaise?.let { Money.format(it, decimals = false) } ?: "", style = MaterialTheme.typography.titleSmall, color = Color.White, maxLines = 1)
                    } else if (a.availableLimitPaise != null) {
                        Text(tr("Available"), style = MaterialTheme.typography.labelSmall, color = Color.White.copy(alpha = 0.7f))
                        Text(if (hidden) Money.hidden() else Money.format(a.availableLimitPaise, decimals = false), style = MaterialTheme.typography.titleSmall, color = Color.White, maxLines = 1)
                    } else a.network?.let { Text(it.uppercase(), style = MaterialTheme.typography.titleSmall, color = Color.White.copy(alpha = 0.9f), fontWeight = FontWeight.Bold) }
                }
            }
            val limit = a.creditLimitPaise
            if (limit != null && limit > 0) {
                Spacer(Modifier.height(6.dp))
                ProgressBar((-(a.balancePaise ?: 0)).toFloat() / limit, height = 4.dp, color = Color(0xFFB5E36B))
            }
        }
    }
}

@Composable
private fun DebitCardRow(d: Account, onClick: () -> Unit) {
    Row(Modifier.fillMaxWidth().clip(MaterialTheme.shapes.medium).clickable(onClick = onClick).padding(start = 52.dp, top = 2.dp, bottom = 8.dp), verticalAlignment = Alignment.CenterVertically) {
        Icon(IconLibrary.account(AccountType.DEBIT_CARD), null, Modifier.size(18.dp), tint = G.colors.muted)
        Spacer(Modifier.width(8.dp))
        Text(tr("Debit card ••{0}", d.last4.ifBlank { "··" }) + (d.network?.let { " · $it" } ?: ""), style = MaterialTheme.typography.bodySmall, color = G.colors.muted, modifier = Modifier.weight(1f))
        Text(tr("linked"), style = MaterialTheme.typography.labelSmall, color = G.colors.positive)
    }
}

@Composable
private fun AccountRow(a: Account, hidden: Boolean, health: com.ghabga.app.ui.AccountHealth.Status? = null, onClick: () -> Unit) {
    Row(Modifier.fillMaxWidth().clip(MaterialTheme.shapes.medium).clickable(onClick = onClick).padding(vertical = 10.dp), verticalAlignment = Alignment.CenterVertically) {
        BrandBadge(a, 40.dp)
        Spacer(Modifier.width(12.dp))
        Column(Modifier.weight(1f)) {
            // Keep "••1234" visible: only the bank name shortens when space runs out.
            val m = Regex("^(.*?)\\s*(••\\s?\\w{2,6})$").find(a.name)
            Row(verticalAlignment = Alignment.CenterVertically) {
                Text(m?.groupValues?.get(1) ?: a.name, style = MaterialTheme.typography.titleSmall, maxLines = 1, overflow = TextOverflow.Ellipsis, modifier = Modifier.weight(1f, fill = false))
                if (m != null) Text(" " + m.groupValues[2], style = MaterialTheme.typography.titleSmall, maxLines = 1, softWrap = false)
            }
            Row(verticalAlignment = Alignment.CenterVertically) {
                if (health != null) {
                    val hc = if (health.severity >= 4) MaterialTheme.colorScheme.error else if (health.severity >= 2) Color(0xFFE0A100) else G.colors.muted
                    Text(health.label, style = MaterialTheme.typography.labelSmall, color = hc, maxLines = 1,
                        modifier = Modifier.padding(end = 6.dp).clip(CircleShape).background(hc.copy(alpha = 0.13f)).padding(horizontal = 6.dp, vertical = 1.dp))
                }
                Text(
                    a.balanceUpdatedAt?.let { tr("Updated {0}", Time.short(it)) } ?: if (a.autoCreated) tr("Detected from SMS") else a.type.label,
                    style = MaterialTheme.typography.bodySmall, color = G.colors.muted, maxLines = 1,
                )
            }
        }
        if (a.type != AccountType.DEBIT_CARD) Text(
            if (hidden) Money.hidden() else a.balancePaise?.let { Money.format(it) } ?: "—",
            style = MaterialTheme.typography.titleSmall, color = if (!a.includeInTotal) G.colors.muted else MaterialTheme.colorScheme.onSurface,
            maxLines = 1, softWrap = false, modifier = Modifier.padding(start = 8.dp),
        )
    }
}

@Composable
fun AccountDetailScreen(vm: AppViewModel, nav: NavHostController, id: Long) {
    val accounts by vm.accounts.collectAsState()
    val txns by vm.txns.collectAsState()
    val bills by vm.bills.collectAsState()
    val cats by vm.categoryMap.collectAsState()
    val settings by vm.settings.collectAsState()
    val changer = com.ghabga.app.ui.components.rememberCategoryChanger(vm)
    val a = accounts.firstOrNull { it.id == id } ?: run { TopBar(tr("Account"), onBack = { nav.popBackStack() }); return }
    var editing by remember { mutableStateOf(false) }
    var merging by remember { mutableStateOf(false) }
    var confirmArchive by remember { mutableStateOf(false) }
    var confirmDelete by remember { mutableStateOf(false) }
    val children = accounts.filter { it.parentAccountId == id }
    val ids = remember(children, id) { setOf(id) + children.map { it.id } }
    val list = remember(txns, ids) { txns.filter { it.accountId in ids } }
    val month = remember { Time.month() }
    val spent = remember(list) { Analytics.totals(list, month).spent }
    val cardBills = remember(bills, a) { bills.filter { it.accountId == a.id || (a.type == AccountType.CREDIT_CARD && it.last4 != null && it.last4 == a.last4) } }
    val cycle = remember(a, list, cardBills) { if (a.type == AccountType.CREDIT_CARD) CardCycle.compute(a, list, cardBills) else null }
    val parent = a.parentAccountId?.let { p -> accounts.firstOrNull { it.id == p } }

    Column(Modifier.fillMaxSize()) {
        TopBar(a.name, onBack = { nav.popBackStack() }) { TextButton(onClick = { editing = true }) { Text(tr("Edit")) } }
        LazyColumn(contentPadding = PaddingValues(start = 16.dp, end = 16.dp, bottom = 40.dp)) {
            item {
                if (a.type == AccountType.CREDIT_CARD || a.type == AccountType.DEBIT_CARD) CardVisual(a, cardBills.firstOrNull { !it.paid }, settings.hideBalances, 0) {}
                else GCard(color = G.colors.hero) {
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        BrandBadge(a, 36.dp); Spacer(Modifier.width(10.dp))
                        Text(a.type.label, style = MaterialTheme.typography.labelLarge, color = Color.White.copy(alpha = 0.75f))
                    }
                    Spacer(Modifier.height(8.dp))
                    Text(a.balancePaise?.let { Money.format(it) } ?: tr("Balance unknown"), style = MaterialTheme.typography.headlineMedium, color = Color.White)
                    Text(a.balanceUpdatedAt?.let { tr("As reported by {0} on {1}", a.institution, Time.full(it)) } ?: tr("Set the balance via Edit, or it will update from the next SMS that includes one."),
                        style = MaterialTheme.typography.bodySmall, color = Color.White.copy(alpha = 0.75f))
                }
            }
            if (a.type == AccountType.DEBIT_CARD) item {
                Spacer(Modifier.height(10.dp))
                GCard(color = MaterialTheme.colorScheme.primaryContainer, onClick = { parent?.let { nav.navigate("account/${it.id}") } ?: run { editing = true } }) {
                    Text(if (parent != null) tr("Linked to {0}", parent.name) else tr("Not linked to a bank account"), style = MaterialTheme.typography.titleSmall)
                    Text(if (parent != null) tr("Spends on this card come out of that account's balance — they're counted once.") else tr("Tap to choose the bank account this card draws from."),
                        style = MaterialTheme.typography.bodySmall)
                }
            }
            cycle?.let { c -> item { CycleCard(c, a) { editing = true } } }
            if (a.type == AccountType.CREDIT_CARD && cycle == null) item {
                Spacer(Modifier.height(10.dp))
                GCard(onClick = { editing = true }) {
                    Text(tr("Set your billing cycle"), style = MaterialTheme.typography.titleSmall)
                    Text(tr("Ghabga learns it from the statement SMS. You can also enter the statement and due days to get cycle insights now."),
                        style = MaterialTheme.typography.bodySmall, color = G.colors.muted)
                }
            }
            item {
                Spacer(Modifier.height(10.dp))
                GCard {
                    KeyValue(tr("Institution"), a.institution)
                    if (a.last4.isNotEmpty()) KeyValue(tr("Number"), "•••• ${a.last4}")
                    a.network?.let { KeyValue(tr("Network"), it) }
                    KeyValue(tr("Spent this month"), Money.format(spent))
                    a.creditLimitPaise?.let { KeyValue(tr("Credit limit"), Money.format(it)) }
                    a.availableLimitPaise?.let { KeyValue(tr("Available limit"), Money.format(it)) }
                    a.statementDay?.let { KeyValue(tr("Statement day"), tr("{0} of every month", it)) }
                    a.dueDay?.let { KeyValue(tr("Payment due day"), tr("{0} of every month", it)) }
                    if (a.type != AccountType.DEBIT_CARD) KeyValue(tr("Counts towards net balance"), if (a.includeInTotal) tr("Yes") else tr("No"))
                }
                if (children.isNotEmpty()) {
                    SectionHeader(tr("Debit cards on this account"))
                    GCard(padding = PaddingValues(horizontal = 12.dp, vertical = 4.dp)) { children.forEach { d -> DebitCardRow(d) { nav.navigate("account/${d.id}") } } }
                }
                Row(Modifier.padding(top = 10.dp), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    OutlinedButton(onClick = { nav.navigate("activity?acct=$id") }) { Text(tr("All {0} transactions", list.size)) }
                    if (accounts.size > 1) OutlinedButton(onClick = { merging = true }) { Text(tr("Merge into…")) }
                }
            }
            if (a.type == AccountType.CREDIT_CARD && cardBills.isNotEmpty()) item {
                SectionHeader(tr("Statements"))
                GCard(padding = PaddingValues(horizontal = 12.dp, vertical = 4.dp)) {
                    cardBills.take(6).forEach { b ->
                        Row(Modifier.fillMaxWidth().padding(vertical = 8.dp), verticalAlignment = Alignment.CenterVertically) {
                            Column(Modifier.weight(1f)) {
                                Text(b.dueDate?.let { tr("Due {0}", Time.shortWithYear(it)) } ?: tr("Statement"), style = MaterialTheme.typography.titleSmall)
                                Text(if (b.paid) (b.paidAt?.let { tr("Paid {0}", Time.short(it)) } ?: tr("Closed")) else tr("Open") + (b.minDuePaise?.let { tr(" · min {0}", Money.format(it, decimals = false)) } ?: ""),
                                    style = MaterialTheme.typography.bodySmall, color = if (b.paid) G.colors.positive else G.colors.muted)
                            }
                            Text(b.amountPaise?.let { Money.format(it, decimals = false) } ?: "—", style = MaterialTheme.typography.titleSmall)
                        }
                    }
                }
            }
            item { SectionHeader(tr("Recent")) }
            list.take(25).forEach { t -> item(key = t.id) { TxnRow(t, cats[t.categoryId], null, onClick = { nav.navigate("txn/${t.id}") }, onIconClick = { changer.open(t) }) } }
            if (a.type != AccountType.CASH) item {
                Row(Modifier.padding(top = 12.dp)) {
                    TextButton(onClick = { confirmArchive = true }) { Text(tr("Hide")) }
                    TextButton(onClick = { confirmDelete = true }) { Icon(Icons.Rounded.DeleteOutline, null, tint = MaterialTheme.colorScheme.error); Spacer(Modifier.width(4.dp)); Text(tr("Delete account"), color = MaterialTheme.colorScheme.error) }
                }
            }
        }
    }
    if (editing) AccountDialog(a, accounts, onDismiss = { editing = false }) { vm.saveAccount(it); editing = false }
    if (merging) {
        AlertDialog(
            onDismissRequest = { merging = false },
            title = { Text(tr("Merge {0} into…", a.name)) },
            text = {
                Column(Modifier.verticalScroll(rememberScrollState())) {
                    Text(tr("Use this if the same account was detected twice. All transactions move to the account you pick."), style = MaterialTheme.typography.bodySmall)
                    accounts.filter { it.id != a.id }.forEach { o ->
                        Row(Modifier.fillMaxWidth().clickable { vm.mergeAccounts(a, o); merging = false; nav.popBackStack() }.padding(vertical = 10.dp), verticalAlignment = Alignment.CenterVertically) {
                            BrandBadge(o, 30.dp); Spacer(Modifier.width(10.dp)); Text(o.name)
                        }
                    }
                }
            },
            confirmButton = {}, dismissButton = { TextButton(onClick = { merging = false }) { Text(tr("Cancel")) } },
        )
    }
    if (confirmArchive) AlertDialog(
        onDismissRequest = { confirmArchive = false },
        title = { Text(tr("Hide {0}?", a.name)) },
        text = { Text(tr("Its transactions stay in your history. New SMS for this account will still be recorded.")) },
        confirmButton = { TextButton(onClick = { vm.archiveAccount(a); confirmArchive = false; nav.popBackStack() }) { Text(tr("Hide")) } },
        dismissButton = { TextButton(onClick = { confirmArchive = false }) { Text(tr("Cancel")) } },
    )
    if (confirmDelete) AlertDialog(
        onDismissRequest = { confirmDelete = false },
        title = { Text(tr("Delete {0}?", a.name)) },
        text = {
            Text(tr("The account is removed. Its {0} transactions stay as expenses, income or transfers, just not linked to any account.", list.size) +
                if (a.autoCreated) tr(" Future SMS for this account won't create it again (you can undo that on the Accounts screen).") else "")
        },
        confirmButton = { TextButton(onClick = { vm.deleteAccount(a); confirmDelete = false; nav.popBackStack() }) { Text(tr("Delete"), color = MaterialTheme.colorScheme.error) } },
        dismissButton = { TextButton(onClick = { confirmDelete = false }) { Text(tr("Cancel")) } },
    )
}

@Composable
private fun CycleCard(c: CycleInfo, a: Account, onEdit: () -> Unit) {
    Spacer(Modifier.height(10.dp))
    GCard {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Text(tr("Billing cycle"), style = MaterialTheme.typography.titleSmall, modifier = Modifier.weight(1f))
            TextButton(onClick = onEdit) { Text(tr("Change")) }
        }
        Text("${Time.fmt("d MMM").format(c.start)} – ${Time.fmt("d MMM").format(c.statementDate)}" + (c.nextDue?.let { tr(" · due {0}", Time.fmt("d MMM").format(it)) } ?: ""),
            style = MaterialTheme.typography.bodyMedium)
        Spacer(Modifier.height(8.dp))
        val total = java.time.temporal.ChronoUnit.DAYS.between(c.start, c.statementDate).toFloat().coerceAtLeast(1f)
        ProgressBar(1f - c.daysLeft / total, height = 8.dp)
        Spacer(Modifier.height(10.dp))
        Row {
            Column(Modifier.weight(1f)) {
                Text(tr("This cycle"), style = MaterialTheme.typography.labelSmall, color = G.colors.muted)
                Text(Money.format(c.spentThisCycle, decimals = false), style = MaterialTheme.typography.titleMedium)
            }
            Column(Modifier.weight(1f)) {
                Text(tr("Last cycle (SMS)"), style = MaterialTheme.typography.labelSmall, color = G.colors.muted)
                Text(Money.format(c.lastTracked, decimals = false), style = MaterialTheme.typography.titleMedium)
            }
            Column(Modifier.weight(1f)) {
                Text(tr("Last statement"), style = MaterialTheme.typography.labelSmall, color = G.colors.muted)
                Text(c.lastStatement?.amountPaise?.let { Money.format(it, decimals = false) } ?: "—", style = MaterialTheme.typography.titleMedium)
            }
        }
        Spacer(Modifier.height(10.dp))
        c.insights.forEach { tip ->
            Row(Modifier.padding(vertical = 3.dp)) {
                Icon(Icons.Rounded.AutoAwesome, null, Modifier.size(15.dp).padding(top = 2.dp), tint = MaterialTheme.colorScheme.primary)
                Spacer(Modifier.width(8.dp))
                Text(tip, style = MaterialTheme.typography.bodySmall)
            }
        }
    }
}

@Composable
fun AccountDialog(existing: Account?, all: List<Account> = emptyList(), onDismiss: () -> Unit, onSave: (Account) -> Unit) {
    var name by remember { mutableStateOf(existing?.name ?: "") }
    var institution by remember { mutableStateOf(existing?.institution ?: "") }
    var type by remember { mutableStateOf(existing?.type ?: AccountType.BANK) }
    var last4 by remember { mutableStateOf(existing?.last4 ?: "") }
    var balance by remember { mutableStateOf(existing?.balancePaise?.let { Money.toPlainString(if (it < 0 && type == AccountType.CREDIT_CARD) -it else it) } ?: "") }
    var limit by remember { mutableStateOf(existing?.creditLimitPaise?.let { Money.toPlainString(it) } ?: "") }
    var include by remember { mutableStateOf(existing?.includeInTotal ?: true) }
    var statementDay by remember { mutableStateOf(existing?.statementDay?.toString() ?: "") }
    var dueDay by remember { mutableStateOf(existing?.dueDay?.toString() ?: "") }
    var parentId by remember { mutableStateOf(existing?.parentAccountId) }
    var typeMenu by remember { mutableStateOf(false) }
    var parentMenu by remember { mutableStateOf(false) }
    val banks = all.filter { it.type == AccountType.BANK }

    AlertDialog(
        onDismissRequest = onDismiss,
        title = { Text(if (existing == null) tr("Add account") else tr("Edit account")) },
        text = {
            Column(Modifier.verticalScroll(rememberScrollState())) {
                OutlinedTextField(name, { name = it }, label = { Text(tr("Name")) }, singleLine = true, modifier = Modifier.fillMaxWidth())
                Spacer(Modifier.height(6.dp))
                OutlinedTextField(institution, { institution = it }, label = { Text(tr("Bank / provider")) }, singleLine = true, modifier = Modifier.fillMaxWidth())
                Spacer(Modifier.height(6.dp))
                Box {
                    Pill(type.label, true) { if (existing == null) typeMenu = true }
                    DropdownMenu(typeMenu, { typeMenu = false }) {
                        AccountType.entries.forEach { t -> DropdownMenuItem({ Text(t.label) }, { type = t; typeMenu = false }, leadingIcon = { Icon(IconLibrary.account(t), null) }) }
                    }
                }
                Spacer(Modifier.height(6.dp))
                OutlinedTextField(last4, { last4 = it.filter(Char::isDigit).take(4) }, label = { Text(tr("Last 4 digits (optional)")) }, singleLine = true,
                    keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Number), modifier = Modifier.fillMaxWidth())
                if (type == AccountType.DEBIT_CARD) {
                    Spacer(Modifier.height(8.dp))
                    Text(tr("Draws from"), style = MaterialTheme.typography.labelMedium, color = G.colors.muted)
                    Box {
                        Pill(banks.firstOrNull { it.id == parentId }?.name ?: tr("Choose bank account"), parentId != null) { parentMenu = true }
                        DropdownMenu(parentMenu, { parentMenu = false }) {
                            banks.forEach { b -> DropdownMenuItem({ Text(b.name) }, { parentId = b.id; parentMenu = false }, leadingIcon = { BrandBadge(b, 26.dp) }) }
                        }
                    }
                } else {
                    Spacer(Modifier.height(6.dp))
                    MoneyField(balance, { balance = it }, if (type == AccountType.CREDIT_CARD) tr("Amount outstanding") else tr("Current balance"))
                }
                if (type == AccountType.CREDIT_CARD) {
                    Spacer(Modifier.height(6.dp)); MoneyField(limit, { limit = it }, tr("Credit limit"))
                    Spacer(Modifier.height(6.dp))
                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        OutlinedTextField(statementDay, { v -> statementDay = v.filter(Char::isDigit).take(2) }, Modifier.weight(1f), label = { Text(tr("Statement day")) },
                            singleLine = true, keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Number))
                        OutlinedTextField(dueDay, { v -> dueDay = v.filter(Char::isDigit).take(2) }, Modifier.weight(1f), label = { Text(tr("Due day")) },
                            singleLine = true, keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Number))
                    }
                    Text(tr("Day of the month, 1–31. Detected automatically from statement SMS."), style = MaterialTheme.typography.bodySmall, color = G.colors.muted)
                }
                if (type != AccountType.DEBIT_CARD) Row(verticalAlignment = Alignment.CenterVertically, modifier = Modifier.padding(top = 8.dp)) {
                    Text(tr("Count in net balance"), Modifier.weight(1f))
                    Switch(include, { include = it })
                }
            }
        },
        confirmButton = {
            Button(enabled = name.isNotBlank(), onClick = {
                val bal = Money.parse(balance)?.let { if (type == AccountType.CREDIT_CARD) -kotlin.math.abs(it) else it }
                val base = existing ?: Account(name = name, institution = institution.ifBlank { name }, type = type)
                onSave(base.copy(
                    name = name.trim(), institution = institution.trim().ifBlank { name.trim() }, type = type, last4 = last4,
                    balancePaise = if (type == AccountType.DEBIT_CARD) null else bal, creditLimitPaise = Money.parse(limit),
                    includeInTotal = include && type != AccountType.DEBIT_CARD,
                    balanceUpdatedAt = if (bal != existing?.balancePaise) System.currentTimeMillis() else existing?.balanceUpdatedAt,
                    statementDay = statementDay.toIntOrNull()?.takeIf { it in 1..31 }, dueDay = dueDay.toIntOrNull()?.takeIf { it in 1..31 },
                    parentAccountId = if (type == AccountType.DEBIT_CARD) parentId else null,
                ))
            }) { Text(tr("Save")) }
        },
        dismissButton = { TextButton(onClick = onDismiss) { Text(tr("Cancel")) } },
        modifier = Modifier.navigationBarsPadding(),
    )
}
