package com.ghabga.app.ui.screens

import com.ghabga.app.i18n.trn
import com.ghabga.app.i18n.tr
import com.ghabga.app.ui.components.popIn

import androidx.compose.material.icons.rounded.ShoppingBag

import androidx.compose.material.icons.rounded.LocalGroceryStore

import androidx.compose.material.icons.rounded.Fastfood

import androidx.compose.material.icons.rounded.Kitchen

import android.graphics.BitmapFactory
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.PickVisualMediaRequest
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.Image
import androidx.compose.foundation.clickable
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.AttachFile
import androidx.compose.material.icons.rounded.CallSplit
import androidx.compose.material.icons.rounded.Close
import androidx.compose.material.icons.rounded.DeleteOutline
import androidx.compose.material.icons.rounded.Sms
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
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
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.navigation.NavHostController
import com.ghabga.app.data.Txn
import com.ghabga.app.model.Direction
import com.ghabga.app.model.Money
import com.ghabga.app.model.TxnKind
import com.ghabga.app.model.TxnSource
import com.ghabga.app.ui.AppViewModel
import com.ghabga.app.data.ApplyScope
import com.ghabga.app.ui.components.AccountField
import com.ghabga.app.ui.components.ApplyScopeDialog
import com.ghabga.app.ui.components.CategorySheet
import androidx.compose.foundation.layout.Box
import androidx.compose.runtime.rememberCoroutineScope
import kotlinx.coroutines.launch
import com.ghabga.app.ui.components.CategoryBadge
import com.ghabga.app.ui.components.CategoryField
import com.ghabga.app.ui.components.DateField
import com.ghabga.app.ui.components.GCard
import com.ghabga.app.ui.components.KeyValue
import com.ghabga.app.ui.components.Label
import com.ghabga.app.ui.components.Pill
import com.ghabga.app.ui.components.Tag
import com.ghabga.app.ui.components.TopBar
import com.ghabga.app.ui.components.amountColor
import com.ghabga.app.ui.components.signedAmount
import com.ghabga.app.ui.theme.G
import java.io.File

@OptIn(ExperimentalLayoutApi::class)
@Composable
fun TxnDetailScreen(vm: AppViewModel, nav: NavHostController, id: Long) {
    val txn by vm.observeTxn(id).collectAsState(initial = null)
    val categories by vm.categories.collectAsState()
    val accounts by vm.accounts.collectAsState()
    val splits by vm.splitsFor(id).collectAsState(initial = emptyList())
    val original = txn ?: run { TopBar(tr("Transaction"), onBack = { nav.popBackStack() }); return }

    var edit by remember(original.id) { mutableStateOf(original) }
    LaunchedEffect(original.attachmentPath) { edit = edit.copy(attachmentPath = original.attachmentPath) }
    var tagInput by remember { mutableStateOf("") }
    var showSms by remember { mutableStateOf(false) }
    var confirmDelete by remember { mutableStateOf(false) }
    val cat = categories.firstOrNull { it.id == edit.categoryId }
    val dirty = edit != original

    val picker = rememberLauncherForActivityResult(ActivityResultContracts.PickVisualMedia()) { uri -> uri?.let { vm.attach(id, it) } }
    val scope = rememberCoroutineScope()
    var askScope by remember { mutableStateOf<Pair<Txn, Int>?>(null) }
    var pickCategory by remember { mutableStateOf(false) }

    fun save() {
        val withTags = if (tagInput.isNotBlank()) edit.copy(tags = Txn.normaliseTags(edit.tagList + tagInput.split(',', ' '))) else edit
        val catChanged = withTags.categoryId != original.categoryId || withTags.kind != original.kind
        if (!catChanged || withTags.merchant == null) { vm.saveTxn(withTags, ApplyScope.ONLY_THIS); nav.popBackStack(); return }
        scope.launch {
            val n = vm.similarCount(withTags)
            if (n == 0) { vm.saveTxn(withTags, ApplyScope.THIS_AND_FUTURE); nav.popBackStack() } else askScope = withTags to n
        }
    }

    Column(Modifier.fillMaxSize()) {
        TopBar(tr("Details"), onBack = { nav.popBackStack() }) {
            IconButton(onClick = { confirmDelete = true }) { Icon(Icons.Rounded.DeleteOutline, tr("Delete transaction")) }
        }
        Column(Modifier.weight(1f).verticalScroll(rememberScrollState()).padding(horizontal = 16.dp)) {
            // header
            Column(Modifier.fillMaxWidth().padding(vertical = 12.dp), horizontalAlignment = Alignment.CenterHorizontally) {
                Box(Modifier.clip(MaterialTheme.shapes.large).clickable(onClickLabel = tr("Change category")) { pickCategory = true }) { CategoryBadge(cat, 60.dp) }
                Spacer(Modifier.height(10.dp))
                Text(edit.merchant ?: cat?.label ?: tr("Transaction"), style = MaterialTheme.typography.titleMedium)
                Text(signedAmount(edit), style = MaterialTheme.typography.displaySmall, color = amountColor(edit))
                Text(
                    listOf(edit.kind.label, edit.channel.label, when (edit.source) { TxnSource.SMS -> tr("From SMS"); TxnSource.LEARNED -> tr("Learned pattern"); TxnSource.MANUAL -> tr("Added manually"); TxnSource.NOTIFICATION -> tr("From banking app") })
                        .joinToString(" · "),
                    style = MaterialTheme.typography.bodySmall, color = G.colors.muted,
                )
            }

            if (original.needsReview) GCard(color = MaterialTheme.colorScheme.primaryContainer) {
                Text(tr("Auto-categorised as {0}. Is that right?", cat?.label), style = MaterialTheme.typography.titleSmall)
                Spacer(Modifier.height(8.dp))
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    Button(onClick = { vm.confirm(id); nav.popBackStack() }) { Text(tr("Yes, looks right")) }
                    Text(tr("…or pick another below"), style = MaterialTheme.typography.bodySmall, modifier = Modifier.align(Alignment.CenterVertically))
                }
            }

            Label(tr("Category"))
            CategoryField(vm, cat, if (edit.direction == Direction.CREDIT) com.ghabga.app.data.CategoryGroup.INCOME else com.ghabga.app.data.CategoryGroup.EXPENSE) { edit = edit.copy(categoryId = it.id) }
            if (edit.merchant != null && edit.categoryId != original.categoryId)
                Text(tr("When you save, Ghabga will ask whether to apply this to other {0} transactions.", edit.merchant), style = MaterialTheme.typography.bodySmall,
                    color = G.colors.muted, modifier = Modifier.padding(top = 4.dp))

            Label(tr("Type"))
            Row(Modifier.horizontalScroll(rememberScrollState()), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                TxnKind.entries.forEach { k -> Pill(k.label, edit.kind == k) { edit = edit.copy(kind = k) } }
            }
            Text(
                when (edit.kind) {
                    TxnKind.TRANSFER -> tr("Contra entries move money between your own accounts and don't count as spending or income.")
                    TxnKind.INVESTMENT -> tr("Investments are tracked separately from spending.")
                    TxnKind.REFUND -> tr("Refunds and cashback offset spending.")
                    else -> ""
                },
                style = MaterialTheme.typography.bodySmall, color = G.colors.muted, modifier = Modifier.padding(top = 4.dp),
            )

            Label(tr("Details"))
            OutlinedTextField(edit.merchant ?: "", { edit = edit.copy(merchant = it.ifBlank { null }) }, Modifier.fillMaxWidth(), label = { Text(tr("Merchant / payee")) }, singleLine = true)
            Spacer(Modifier.height(8.dp))
            AccountField(accounts.filter { it.type != com.ghabga.app.model.AccountType.DEBIT_CARD || it.id == edit.accountId }, accounts.firstOrNull { it.id == edit.accountId }) { edit = edit.copy(accountId = it.id) }
            if (original.foreignCurrency != null) GCard(color = MaterialTheme.colorScheme.tertiaryContainer, modifier = Modifier.padding(vertical = 6.dp)) {
                Text(if (original.foreignCurrency == "INTL") tr("International transaction") else tr("Spent in {0}", original.foreignCurrency), style = MaterialTheme.typography.titleSmall)
                Text(
                    (original.foreignAmount?.let { "${original.foreignCurrency} ${Money.toPlainString(it)} · " } ?: "") +
                        tr("≈ {0} at an approximate rate. Your card statement will show the exact rupee amount and any forex markup.", Money.format(original.amountPaise)),
                    style = MaterialTheme.typography.bodySmall,
                )
            }
            DateField(edit.timestamp) { edit = edit.copy(timestamp = it) }
            Spacer(Modifier.height(4.dp))
            OutlinedTextField(edit.note, { edit = edit.copy(note = it) }, Modifier.fillMaxWidth(), label = { Text(tr("Note")) }, minLines = 2)

            Label(tr("Tags"))
            if (edit.tagList.isNotEmpty()) FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                edit.tagList.forEach { t ->
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Tag(t)
                        Icon(Icons.Rounded.Close, tr("Remove tag {0}", t), Modifier.size(18.dp).clip(CircleShape)
                            .clickable { edit = edit.copy(tags = Txn.normaliseTags(edit.tagList - t)) }.padding(2.dp), tint = G.colors.muted)
                    }
                }
            }
            OutlinedTextField(
                tagInput, { v ->
                    if (v.endsWith(",") || v.endsWith(" ")) {
                        edit = edit.copy(tags = Txn.normaliseTags(edit.tagList + v.trim(',', ' '))); tagInput = ""
                    } else tagInput = v
                },
                Modifier.fillMaxWidth().padding(top = 6.dp), label = { Text(tr("Add tag (e.g. goa-trip, office)")) }, singleLine = true,
            )

            Row(Modifier.fillMaxWidth().padding(top = 12.dp), verticalAlignment = Alignment.CenterVertically) {
                Column(Modifier.weight(1f)) {
                    Text(tr("Exclude from analysis"), style = MaterialTheme.typography.bodyLarge)
                    Text(tr("For reimbursable or one-off spends"), style = MaterialTheme.typography.bodySmall, color = G.colors.muted)
                }
                Switch(edit.excluded, { edit = edit.copy(excluded = it) })
            }

            Label(tr("Receipt"))
            val path = original.attachmentPath
            if (path != null && File(path).exists()) {
                val bmp = remember(path) { runCatching { BitmapFactory.decodeFile(path, BitmapFactory.Options().apply { inSampleSize = 4 }) }.getOrNull() }
                if (bmp != null) Image(bmp.asImageBitmap(), tr("Receipt"), Modifier.fillMaxWidth().heightIn(max = 260.dp).clip(MaterialTheme.shapes.medium), contentScale = ContentScale.Crop)
                TextButton(onClick = { vm.removeAttachment(id) }) { Text(tr("Remove receipt")) }
            } else {
                OutlinedButton(onClick = { picker.launch(PickVisualMediaRequest(ActivityResultContracts.PickVisualMedia.ImageOnly)) }) {
                    Icon(Icons.Rounded.AttachFile, null); Spacer(Modifier.width(6.dp)); Text(tr("Attach receipt photo"))
                }
            }

            val order by vm.observeOrderForTxn(id).collectAsState(initial = null)
            order?.let { o ->
                Label(tr("What was ordered"))
                GCard(color = G.colors.cardAlt) {
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Icon(when (o.kind) { "FOOD" -> Icons.Rounded.Fastfood; "GROCERY" -> Icons.Rounded.LocalGroceryStore; else -> Icons.Rounded.ShoppingBag }, null,
                            tint = MaterialTheme.colorScheme.primary, modifier = Modifier.popIn())
                        Spacer(Modifier.width(10.dp))
                        Column {
                            Text(listOfNotNull(o.appName, o.store).joinToString(" · "), style = MaterialTheme.typography.titleSmall)
                            o.items?.let { Text(it, style = MaterialTheme.typography.bodyMedium) }
                            if (o.status.isNotBlank()) Text(o.status, style = MaterialTheme.typography.labelSmall, color = G.colors.muted)
                        }
                    }
                }
            }

            if (edit.direction == Direction.DEBIT) {
                Label(tr("Split"))
                GCard(onClick = { nav.navigate("split/$id") }) {
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Icon(Icons.Rounded.CallSplit, null, tint = MaterialTheme.colorScheme.primary)
                        Spacer(Modifier.width(10.dp))
                        if (splits.isEmpty()) Text(tr("Split this expense with friends"), style = MaterialTheme.typography.bodyLarge)
                        else {
                            val owed = splits.filter { !it.settled }.sumOf { it.sharePaise }
                            Column {
                                Text(trn(splits.size, "Split with {0} person", "Split with {0} people"), style = MaterialTheme.typography.bodyLarge)
                                Text(if (owed > 0) tr("{0} still owed to you", Money.format(owed)) else tr("All settled"), style = MaterialTheme.typography.bodySmall, color = G.colors.muted)
                            }
                        }
                    }
                }
                val appliances by vm.appliances.collectAsState()
                val owned = appliances.firstOrNull { it.txnId == id }
                if (owned != null || edit.amountPaise >= 2_000_00) {
                    Spacer(Modifier.height(8.dp))
                    GCard(onClick = { nav.navigate(if (owned != null) "appliance/${owned.id}" else "appliance_edit?txn=$id") }) {
                        Row(verticalAlignment = Alignment.CenterVertically) {
                            Icon(Icons.Rounded.Kitchen, null, tint = MaterialTheme.colorScheme.primary)
                            Spacer(Modifier.width(10.dp))
                            Text(if (owned != null) tr("{0} · in warranty locker", owned.name) else tr("Bought an appliance? Add to warranty locker"), style = MaterialTheme.typography.bodyLarge)
                        }
                    }
                }
            }

            if (original.smsBody != null || original.reference != null) {
                Label(tr("Source"))
                GCard {
                    original.reference?.let { KeyValue(tr("Reference"), it) }
                    original.smsSender?.let { KeyValue(tr("Sender"), it) }
                    if (original.smsBody != null) {
                        TextButton(onClick = { showSms = !showSms }) { Icon(Icons.Rounded.Sms, null); Spacer(Modifier.width(6.dp)); Text(if (showSms) tr("Hide original SMS") else tr("Show original SMS")) }
                        if (showSms) Text(original.smsBody!!, style = MaterialTheme.typography.bodySmall, color = G.colors.muted)
                    }
                }
            }
            Spacer(Modifier.height(24.dp))
        }
        if (dirty || tagInput.isNotBlank()) Button(onClick = ::save, Modifier.fillMaxWidth().navigationBarsPadding().padding(16.dp).height(54.dp)) { Text(tr("Save changes")) }
    }

    askScope?.let { (t, n) ->
        ApplyScopeDialog(t, n, categories.firstOrNull { it.id == t.categoryId }, onDone = { askScope = null }) { vm.saveTxn(t, it); nav.popBackStack() }
    }
    if (pickCategory) com.ghabga.app.ui.components.CategoryPicker(vm, edit.categoryId,
        if (edit.direction == Direction.CREDIT) com.ghabga.app.data.CategoryGroup.INCOME else com.ghabga.app.data.CategoryGroup.EXPENSE,
        onPick = { edit = edit.copy(categoryId = it.id); pickCategory = false }, onDismiss = { pickCategory = false })

    if (confirmDelete) AlertDialog(
        onDismissRequest = { confirmDelete = false },
        title = { Text(tr("Delete transaction?")) },
        text = { Text(tr("This removes it from all totals. It won't be re-imported from SMS unless you delete all SMS data and rescan."), textAlign = TextAlign.Start) },
        confirmButton = { TextButton(onClick = { vm.deleteTxn(id); confirmDelete = false; nav.popBackStack() }) { Text(tr("Delete"), color = MaterialTheme.colorScheme.error) } },
        dismissButton = { TextButton(onClick = { confirmDelete = false }) { Text(tr("Cancel")) } },
    )
}
