package com.ghabga.app.ui.screens

import com.ghabga.app.i18n.tr
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.rememberScrollState
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.AutoFixHigh
import androidx.compose.material.icons.rounded.DeleteOutline
import androidx.compose.material.icons.rounded.MarkEmailRead
import androidx.compose.material3.Button
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.navigation.NavHostController
import com.ghabga.app.model.AccountType
import com.ghabga.app.model.Direction
import com.ghabga.app.model.TxnKind
import com.ghabga.app.sms.InboxScanner
import com.ghabga.app.sms.InboxSms
import com.ghabga.app.sms.Institutions
import com.ghabga.app.ui.AppViewModel
import com.ghabga.app.ui.components.AccountField
import com.ghabga.app.ui.components.CategoryField
import com.ghabga.app.ui.components.EmptyState
import com.ghabga.app.ui.components.GCard
import com.ghabga.app.ui.components.Label
import com.ghabga.app.ui.components.MoneyField
import com.ghabga.app.ui.components.Pill
import com.ghabga.app.ui.components.PillTabs
import com.ghabga.app.ui.components.SectionHeader
import com.ghabga.app.ui.components.TopBar
import com.ghabga.app.ui.theme.G
import com.ghabga.app.util.Time

@Composable
fun ReportSmsScreen(vm: AppViewModel, nav: NavHostController) {
    val context = LocalContext.current
    val patterns by vm.patterns.collectAsState()
    var candidates by remember { mutableStateOf<List<InboxSms>?>(null) }
    var selected by remember { mutableStateOf<InboxSms?>(null) }
    var pasted by remember { mutableStateOf("") }
    var pastedSender by remember { mutableStateOf("") }
    val hasSms = InboxScanner.hasPermission(context)
    LaunchedEffect(Unit) { candidates = if (hasSms) vm.unrecognisedSms() else emptyList() }

    val sel = selected
    if (sel != null) { ReportForm(vm, sel, onDone = { selected = null; nav.popBackStack() }, onCancel = { selected = null }); return }

    Column(Modifier.fillMaxSize().imePadding()) {
        TopBar(tr("Report a missed SMS"), onBack = { nav.popBackStack() })
        LazyColumn(contentPadding = PaddingValues(start = 16.dp, end = 16.dp, bottom = 40.dp)) {
            item {
                GCard(color = MaterialTheme.colorScheme.primaryContainer) {
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Icon(Icons.Rounded.AutoFixHigh, null, tint = MaterialTheme.colorScheme.onPrimaryContainer)
                        Spacer(Modifier.width(10.dp))
                        Text(tr("Teach Ghabga a new message format. Point out the amount once and similar messages from that sender will be detected automatically — learning happens on your phone."),
                            style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onPrimaryContainer)
                    }
                }
            }
            item {
                SectionHeader(tr("Paste a message"))
                OutlinedTextField(pastedSender, { pastedSender = it }, Modifier.fillMaxWidth(), label = { Text(tr("Sender (e.g. VM-HDFCBK)")) }, singleLine = true)
                Spacer(Modifier.height(6.dp))
                OutlinedTextField(pasted, { pasted = it }, Modifier.fillMaxWidth(), label = { Text(tr("SMS text")) }, minLines = 3)
                Button(onClick = { selected = InboxSms(pastedSender.trim(), pasted.trim(), System.currentTimeMillis()) }, enabled = pasted.length > 10, modifier = Modifier.padding(top = 8.dp)) { Text(tr("Continue")) }
            }
            item { SectionHeader(tr("Unrecognised messages")) }
            when {
                !hasSms -> item { Text(tr("Grant SMS access in Settings to pick from your inbox."), style = MaterialTheme.typography.bodySmall, color = G.colors.muted) }
                candidates == null -> item { CircularProgressIndicator(Modifier.padding(16.dp)) }
                candidates!!.isEmpty() -> item { EmptyState(Icons.Rounded.MarkEmailRead, tr("Nothing missed"), tr("Every money-looking message in the last 60 days was understood.")) }
                else -> candidates!!.forEach { m ->
                    item {
                        GCard(Modifier.padding(bottom = 8.dp), onClick = { selected = m }) {
                            Row { Text(m.sender, style = MaterialTheme.typography.labelLarge, modifier = Modifier.weight(1f)); Text(Time.short(m.timestamp), style = MaterialTheme.typography.labelSmall, color = G.colors.muted) }
                            Text(m.body, style = MaterialTheme.typography.bodySmall, maxLines = 3, overflow = TextOverflow.Ellipsis, color = G.colors.muted)
                        }
                    }
                }
            }
            if (patterns.isNotEmpty()) {
                item { SectionHeader(tr("Learned patterns")) }
                patterns.forEach { p ->
                    item(key = "p${p.id}") {
                        GCard(Modifier.padding(bottom = 8.dp)) {
                            Row(verticalAlignment = Alignment.CenterVertically) {
                                Column(Modifier.weight(1f)) {
                                    Text(tr("{0} · used {1}×", p.senderCore.ifBlank { tr("Any sender") }, p.hits), style = MaterialTheme.typography.titleSmall)
                                    Text(p.sample, style = MaterialTheme.typography.bodySmall, color = G.colors.muted, maxLines = 2, overflow = TextOverflow.Ellipsis)
                                }
                                IconButton(onClick = { vm.deletePattern(p) }) { Icon(Icons.Rounded.DeleteOutline, tr("Forget pattern")) }
                            }
                        }
                    }
                }
            }
        }
    }
}

@Composable
private fun ReportForm(vm: AppViewModel, sms: InboxSms, onDone: () -> Unit, onCancel: () -> Unit) {
    val categories by vm.categories.collectAsState()
    val accounts by vm.accounts.collectAsState()
    // Pre-fill with the first decimal-looking number in the message.
    val guess = remember(sms) { Regex("[0-9][0-9,]*\\.[0-9]{1,2}|[0-9][0-9,]{2,}").find(sms.body)?.value ?: "" }
    var amount by remember { mutableStateOf(guess) }
    var merchant by remember { mutableStateOf("") }
    var direction by remember { mutableStateOf(Direction.DEBIT) }
    var kind by remember { mutableStateOf(TxnKind.EXPENSE) }
    var catId by remember { mutableStateOf(categories.firstOrNull { it.key == "misc" }?.id ?: -1L) }
    val inst = remember(sms) { Institutions.resolve(sms.sender, sms.body)?.name }
    var acctId by remember { mutableStateOf(accounts.firstOrNull { inst != null && it.institution == inst }?.id ?: accounts.firstOrNull { it.type == AccountType.CASH }?.id ?: -1L) }

    Column(Modifier.fillMaxSize().imePadding()) {
        TopBar(tr("What does this message say?"), onBack = onCancel)
        LazyColumn(contentPadding = PaddingValues(start = 16.dp, end = 16.dp, bottom = 40.dp)) {
            item {
                GCard(color = G.colors.cardAlt) {
                    Text(sms.sender.ifBlank { tr("Pasted message") }, style = MaterialTheme.typography.labelLarge)
                    Spacer(Modifier.height(4.dp))
                    Text(sms.body, style = MaterialTheme.typography.bodyMedium)
                }
                Label(tr("Amount (exactly as it appears)"))
                MoneyField(amount, { amount = it }, tr("Amount"))
                Spacer(Modifier.height(6.dp))
                OutlinedTextField(merchant, { merchant = it }, Modifier.fillMaxWidth(), label = { Text(tr("Merchant text from the SMS (optional)")) }, singleLine = true,
                    supportingText = { Text(tr("Copy it exactly — it becomes a variable in the learned pattern.")) })
                Label(tr("Direction"))
                PillTabs(listOf(tr("Money out"), tr("Money in")), if (direction == Direction.DEBIT) 0 else 1, {
                    direction = if (it == 0) Direction.DEBIT else Direction.CREDIT
                    kind = if (it == 0) TxnKind.EXPENSE else TxnKind.INCOME
                })
                Label(tr("Type"))
                Row(Modifier.horizontalScroll(rememberScrollState()), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    TxnKind.entries.forEach { k -> Pill(k.label, k == kind) { kind = k } }
                }
                Label(tr("Category & account"))
                CategoryField(vm, categories.firstOrNull { it.id == catId }, if (direction == Direction.CREDIT) com.ghabga.app.data.CategoryGroup.INCOME else com.ghabga.app.data.CategoryGroup.EXPENSE) { catId = it.id }
                AccountField(accounts, accounts.firstOrNull { it.id == acctId }) { acctId = it.id }
                Spacer(Modifier.height(16.dp))
                Button(
                    onClick = { vm.reportSms(sms.sender, sms.body, sms.timestamp, amount, merchant.ifBlank { null }, direction, kind, catId, acctId, onDone) },
                    enabled = amount.isNotBlank() && catId > 0 && acctId > 0, modifier = Modifier.fillMaxWidth().height(52.dp),
                ) { Text(tr("Save & learn")) }
                TextButton(onClick = onCancel, Modifier.fillMaxWidth()) { Text(tr("Cancel")) }
            }
        }
    }
}
