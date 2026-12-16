package com.ghabga.app.ui.screens

import com.ghabga.app.i18n.tr
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.rounded.CallSplit
import androidx.compose.material.icons.automirrored.rounded.Send
import androidx.compose.material.icons.rounded.Contacts
import androidx.compose.material.icons.rounded.DeleteOutline
import androidx.compose.material.icons.rounded.PersonAdd
import androidx.compose.material.icons.rounded.RemoveCircleOutline
import androidx.compose.material.icons.rounded.Sms
import androidx.compose.material.icons.rounded.Share
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.Checkbox
import androidx.compose.material3.FilledTonalButton
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateListOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.unit.dp
import androidx.navigation.NavHostController
import com.ghabga.app.data.Split
import com.ghabga.app.data.SplitMessage
import com.ghabga.app.data.SplitShareInput
import com.ghabga.app.model.Money
import com.ghabga.app.ui.AppViewModel
import com.ghabga.app.ui.components.EmptyState
import com.ghabga.app.ui.components.GCard
import com.ghabga.app.ui.components.PillTabs
import com.ghabga.app.ui.components.SectionHeader
import com.ghabga.app.ui.components.TopBar
import com.ghabga.app.ui.theme.G
import com.ghabga.app.util.PickPhoneContact
import com.ghabga.app.util.Share
import com.ghabga.app.util.Time

private class ShareRow(name: String, amount: String, phone: String?) {
    var name by mutableStateOf(name)
    var amount by mutableStateOf(amount)
    var phone by mutableStateOf(phone)
}

@Composable
fun SplitScreen(vm: AppViewModel, nav: NavHostController, id: Long) {
    val txn by vm.observeTxn(id).collectAsState(initial = null)
    val existing by vm.splitsFor(id).collectAsState(initial = emptyList())
    val t = txn ?: return
    val people = remember { mutableStateListOf<ShareRow>() }
    var includeMe by remember { mutableStateOf(true) }
    var equal by remember { mutableStateOf(true) }
    var loaded by remember { mutableStateOf(false) }
    var pickFor by remember { mutableStateOf<ShareRow?>(null) }
    val ctx = LocalContext.current
    val contactPicker = rememberLauncherForActivityResult(PickPhoneContact()) { uri ->
        val r = uri?.let { PickPhoneContact.read(ctx, it) }
        if (r != null) {
            val row = pickFor ?: ShareRow("", "", null).also { people.add(it) }
            row.name = r.first; row.phone = r.second
        }
        pickFor = null
    }
    LaunchedEffect(existing) {
        if (!loaded) {
            existing.forEach { people.add(ShareRow(it.person, Money.toPlainString(it.sharePaise), it.phone)) }
            if (people.isEmpty()) people.add(ShareRow("", "", null))
            if (existing.isNotEmpty()) equal = false
            loaded = true
        }
    }
    val named = people.filter { it.name.isNotBlank() }
    val heads = named.size + if (includeMe) 1 else 0
    val equalShare = if (heads > 0) t.amountPaise / heads else 0
    val shares = people.map { p -> SplitShareInput(p.name, if (equal) equalShare else Money.parse(p.amount) ?: 0, p.phone) }
    val assigned = shares.filter { it.name.isNotBlank() }.sumOf { it.paise }
    val mine = t.amountPaise - assigned

    Column(Modifier.fillMaxSize().imePadding()) {
        TopBar(tr("Split expense"), onBack = { nav.popBackStack() })
        Column(Modifier.weight(1f).verticalScroll(rememberScrollState()).padding(horizontal = 16.dp)) {
            GCard(color = G.colors.hero) {
                Text(t.merchant ?: tr("Expense"), style = MaterialTheme.typography.labelLarge, color = G.colors.onHero.copy(alpha = 0.75f))
                Text(Money.format(t.amountPaise), style = MaterialTheme.typography.headlineMedium, color = G.colors.onHero)
                Text(Time.full(t.timestamp), style = MaterialTheme.typography.bodySmall, color = G.colors.onHero.copy(alpha = 0.75f))
            }
            Spacer(Modifier.height(14.dp))
            PillTabs(listOf(tr("Split equally"), tr("Custom amounts")), if (equal) 0 else 1, { equal = it == 0 })
            Row(Modifier.fillMaxWidth().padding(top = 8.dp), verticalAlignment = Alignment.CenterVertically) {
                Text(tr("Include my share"), Modifier.weight(1f))
                Switch(includeMe, { includeMe = it })
            }
            SectionHeader(tr("People"))
            people.forEachIndexed { i, p ->
                Row(Modifier.fillMaxWidth().padding(vertical = 4.dp), verticalAlignment = Alignment.CenterVertically) {
                    OutlinedTextField(p.name, { p.name = it }, Modifier.weight(1.4f), label = { Text(tr("Name")) }, singleLine = true,
                        supportingText = p.phone?.takeIf { it.isNotBlank() }?.let { { Text(it) } },
                        trailingIcon = { IconButton(onClick = { pickFor = p; contactPicker.launch(Unit) }) { Icon(Icons.Rounded.Contacts, tr("Pick from contacts")) } })
                    Spacer(Modifier.width(8.dp))
                    if (equal) Text(if (p.name.isBlank()) "—" else Money.format(equalShare), Modifier.weight(1f), style = MaterialTheme.typography.titleSmall)
                    else OutlinedTextField(p.amount, { v -> p.amount = v.filter { it.isDigit() || it == '.' } }, Modifier.weight(1f), label = { Text("₹") }, singleLine = true,
                        keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Decimal))
                    IconButton(onClick = { people.removeAt(i) }) { Icon(Icons.Rounded.RemoveCircleOutline, tr("Remove person"), tint = G.colors.muted) }
                }
            }
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                OutlinedButton(onClick = { pickFor = null; contactPicker.launch(Unit) }) { Icon(Icons.Rounded.Contacts, null); Spacer(Modifier.width(6.dp)); Text(tr("From contacts")) }
                OutlinedButton(onClick = { people.add(ShareRow("", "", null)) }) { Icon(Icons.Rounded.PersonAdd, null); Spacer(Modifier.width(6.dp)); Text(tr("Type a name")) }
            }
            Text(tr("Ghabga only sees the contact you pick — not your address book."), style = MaterialTheme.typography.bodySmall, color = G.colors.muted, modifier = Modifier.padding(top = 4.dp))
            Spacer(Modifier.height(16.dp))
            GCard {
                Row { Text(tr("Others owe you"), Modifier.weight(1f)); Text(Money.format(assigned), style = MaterialTheme.typography.titleSmall) }
                Spacer(Modifier.height(6.dp))
                Row { Text(tr("Your share"), Modifier.weight(1f)); Text(Money.format(mine), style = MaterialTheme.typography.titleSmall, color = if (mine < 0) MaterialTheme.colorScheme.error else MaterialTheme.colorScheme.onSurface) }
                if (mine < 0) Text(tr("Shares add up to more than the bill."), style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.error)
            }
            Spacer(Modifier.height(24.dp))
        }
        Button(
            onClick = { vm.saveSplits(id, shares); nav.popBackStack(); nav.navigate("splits") },
            enabled = mine >= 0 && shares.any { it.name.isNotBlank() && it.paise > 0 },
            modifier = Modifier.fillMaxWidth().navigationBarsPadding().padding(16.dp).height(54.dp),
        ) { Text(tr("Save & send requests")) }
    }
}

@Composable
fun SplitsScreen(vm: AppViewModel, nav: NavHostController) {
    val context = LocalContext.current
    val splits by vm.splits.collectAsState()
    val txns by vm.txns.collectAsState()
    val settings by vm.settings.collectAsState()
    val txnMap = remember(txns) { txns.associateBy { it.id } }
    val theyOwe = splits.filter { !it.iOwe }
    val iOwe = splits.filter { it.iOwe }
    val byPerson = remember(theyOwe) { theyOwe.groupBy { it.person.trim().lowercase() }.values.map { it.first().person to it }.sortedByDescending { p -> p.second.filter { !it.settled }.sumOf { it.sharePaise } } }
    val owedToMe = theyOwe.filter { !it.settled }.sumOf { it.sharePaise }
    val owedByMe = iOwe.filter { !it.settled }.sumOf { it.sharePaise }
    var sendFor by remember { mutableStateOf<Pair<String, List<Split>>?>(null) }
    var payFor by remember { mutableStateOf<Split?>(null) }
    val me = settings.userName.ifBlank { tr("your friend") }

    Column(Modifier.fillMaxSize()) {
        TopBar(tr("Splits"), onBack = { nav.popBackStack() })
        LazyColumn(contentPadding = PaddingValues(start = 16.dp, end = 16.dp, bottom = 40.dp)) {
            item {
                Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                    GCard(Modifier.weight(1f), color = G.colors.hero) {
                        Text(tr("Owed to you"), style = MaterialTheme.typography.labelLarge, color = G.colors.onHero.copy(alpha = 0.75f))
                        Text(Money.format(owedToMe, decimals = false), style = MaterialTheme.typography.headlineSmall, color = G.colors.onHero)
                    }
                    GCard(Modifier.weight(1f)) {
                        Text(tr("You owe"), style = MaterialTheme.typography.labelLarge, color = G.colors.muted)
                        Text(Money.format(owedByMe, decimals = false), style = MaterialTheme.typography.headlineSmall, color = if (owedByMe > 0) MaterialTheme.colorScheme.error else MaterialTheme.colorScheme.onSurface)
                    }
                }
                Text(tr("Open any expense and tap “Split”. Friends who use Ghabga can share your message into their app — it adds the amount for them, and sends you a “paid” note back."),
                    style = MaterialTheme.typography.bodySmall, color = G.colors.muted, modifier = Modifier.padding(top = 8.dp))
            }
            if (splits.isEmpty()) item { EmptyState(Icons.AutoMirrored.Rounded.CallSplit, tr("No shared expenses"), tr("Split a dinner, trip or rent payment and keep track of who has paid you back.")) }
            byPerson.forEach { (person, list) ->
                item(key = "p_$person") {
                    val due = list.filter { !it.settled }.sumOf { it.sharePaise }
                    SectionHeader("$person · ${if (due > 0) Money.format(due, decimals = false) + " due" else "settled"}")
                    GCard(padding = PaddingValues(horizontal = 8.dp, vertical = 4.dp)) {
                        list.forEach { s ->
                            val t = txnMap[s.txnId]
                            Row(Modifier.fillMaxWidth().clickable { nav.navigate("txn/${s.txnId}") }.padding(vertical = 4.dp), verticalAlignment = Alignment.CenterVertically) {
                                Checkbox(s.settled, { vm.settleSplit(s, it) })
                                Column(Modifier.weight(1f)) {
                                    Text(t?.merchant ?: s.title ?: tr("Expense"), style = MaterialTheme.typography.titleSmall)
                                    Text((t?.let { Time.short(it.timestamp) } ?: "") + if (s.settled) tr(" · paid back") else "", style = MaterialTheme.typography.bodySmall, color = G.colors.muted)
                                }
                                Text(Money.format(s.sharePaise), style = MaterialTheme.typography.titleSmall, color = if (s.settled) G.colors.muted else MaterialTheme.colorScheme.onSurface)
                                Spacer(Modifier.width(8.dp))
                            }
                        }
                        if (due > 0) Row(Modifier.padding(8.dp), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                            FilledTonalButton(onClick = { sendFor = person to list.filter { !it.settled } }) { Icon(Icons.AutoMirrored.Rounded.Send, null, Modifier.size(18.dp)); Spacer(Modifier.width(6.dp)); Text(tr("Request / remind")) }
                        }
                    }
                }
            }
            if (iOwe.isNotEmpty()) {
                item { SectionHeader(tr("You owe")) }
                iOwe.forEach { s ->
                    item(key = "o_${s.id}") {
                        GCard(Modifier.padding(bottom = 8.dp)) {
                            Row(verticalAlignment = Alignment.CenterVertically) {
                                Column(Modifier.weight(1f)) {
                                    Text("${s.person} · ${s.title ?: tr("Shared expense")}", style = MaterialTheme.typography.titleSmall)
                                    Text(Time.short(s.createdAt) + if (s.settled) tr(" · you paid") else "", style = MaterialTheme.typography.bodySmall, color = G.colors.muted)
                                }
                                Text(Money.format(s.sharePaise), style = MaterialTheme.typography.titleSmall, color = if (s.settled) G.colors.muted else MaterialTheme.colorScheme.error)
                            }
                            Row(horizontalArrangement = Arrangement.spacedBy(8.dp), modifier = Modifier.padding(top = 6.dp)) {
                                if (!s.settled) FilledTonalButton(onClick = { payFor = s }) { Text(tr("I've paid")) }
                                IconButton(onClick = { vm.deleteSplit(s) }) { Icon(Icons.Rounded.DeleteOutline, tr("Remove"), tint = G.colors.muted) }
                            }
                        }
                    }
                }
            }
        }
    }

    sendFor?.let { (person, open) ->
        val total = open.sumOf { it.sharePaise }
        val first = open.first()
        val title = if (open.size == 1) (txnMap[first.txnId]?.merchant ?: first.title ?: tr("our expense")) else tr("{0} shared expenses", open.size)
        val msg = SplitMessage(SplitMessage.Kind.REQUEST, first.token ?: java.util.UUID.randomUUID().toString().take(12), me, null, title, total,
            txnMap[first.txnId]?.timestamp ?: System.currentTimeMillis())
        val text = SplitMessage.requestText(person, title, total, msg.date, msg)
        val phone = open.firstNotNullOfOrNull { it.phone }
        AlertDialog(
            onDismissRequest = { sendFor = null },
            title = { Text(tr("Ask {0} for {1}", person, Money.format(total, decimals = false))) },
            text = { Text(text, style = MaterialTheme.typography.bodySmall) },
            confirmButton = {
                Column(horizontalAlignment = Alignment.End) {
                    TextButton(onClick = { Share.whatsApp(context, phone, text); sendFor = null }) { Icon(Icons.AutoMirrored.Rounded.Send, null); Spacer(Modifier.width(6.dp)); Text(tr("WhatsApp")) }
                    TextButton(onClick = { Share.sms(context, phone, text); sendFor = null }) { Icon(Icons.Rounded.Sms, null); Spacer(Modifier.width(6.dp)); Text("SMS") }
                    TextButton(onClick = { Share.any(context, text); sendFor = null }) { Icon(Icons.Rounded.Share, null); Spacer(Modifier.width(6.dp)); Text(tr("Other app")) }
                }
            },
            dismissButton = { TextButton(onClick = { sendFor = null }) { Text(tr("Cancel")) } },
        )
    }
    payFor?.let { s ->
        val reply = SplitMessage(SplitMessage.Kind.PAID, s.token ?: "unknown00", me, null, s.title ?: tr("Shared expense"), s.sharePaise, System.currentTimeMillis())
        val text = SplitMessage.paidText(s.person, s.title ?: tr("Shared expense"), s.sharePaise, reply)
        AlertDialog(
            onDismissRequest = { payFor = null },
            title = { Text(tr("Paid {0}?", s.person)) },
            text = { Text(tr("Mark {0} as paid. Let {1} know so their Ghabga settles it too.", Money.format(s.sharePaise), s.person)) },
            confirmButton = {
                Column(horizontalAlignment = Alignment.End) {
                    TextButton(onClick = { vm.settleSplit(s, true); Share.whatsApp(context, s.phone, text); payFor = null }) { Text(tr("Mark paid & tell on WhatsApp")) }
                    TextButton(onClick = { vm.settleSplit(s, true); Share.any(context, text); payFor = null }) { Text(tr("Mark paid & share")) }
                    TextButton(onClick = { vm.settleSplit(s, true); payFor = null }) { Text(tr("Just mark paid")) }
                }
            },
            dismissButton = { TextButton(onClick = { payFor = null }) { Text(tr("Cancel")) } },
        )
    }
}
