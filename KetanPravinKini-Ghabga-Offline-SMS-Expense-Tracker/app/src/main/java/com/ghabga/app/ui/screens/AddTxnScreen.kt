package com.ghabga.app.ui.screens

import com.ghabga.app.i18n.tr
import android.net.Uri
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.PickVisualMediaRequest
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.width
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.CameraAlt
import androidx.compose.material.icons.rounded.DocumentScanner
import androidx.compose.material.icons.rounded.Image
import androidx.compose.material3.Checkbox
import androidx.compose.material3.FilledTonalButton
import androidx.compose.material3.Icon
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.OutlinedButton
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.ui.platform.LocalContext
import com.ghabga.app.sms.Categorizer
import com.ghabga.app.ui.components.GCard
import com.ghabga.app.util.Time
import com.ghabga.app.util.newCaptureUri
import kotlinx.coroutines.launch
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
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
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.focus.FocusRequester
import androidx.compose.ui.focus.focusRequester
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.navigation.NavHostController
import com.ghabga.app.data.CategoryGroup
import com.ghabga.app.data.Txn
import com.ghabga.app.model.AccountType
import com.ghabga.app.model.Channel
import com.ghabga.app.model.Direction
import com.ghabga.app.model.Money
import com.ghabga.app.model.TxnKind
import com.ghabga.app.model.TxnSource
import com.ghabga.app.ui.AppViewModel
import com.ghabga.app.ui.components.AccountField
import com.ghabga.app.ui.components.CategoryCell
import com.ghabga.app.ui.components.DateField
import com.ghabga.app.ui.components.Label
import com.ghabga.app.ui.components.PillTabs
import com.ghabga.app.ui.components.TopBar
import com.ghabga.app.ui.theme.G

@Composable
fun AddTxnScreen(vm: AppViewModel, nav: NavHostController, startIncome: Boolean) {
    val categories by vm.categories.collectAsState()
    val accounts by vm.accounts.collectAsState()
    var income by rememberSaveable { mutableStateOf(startIncome) }
    var amount by rememberSaveable { mutableStateOf("") }
    var merchant by rememberSaveable { mutableStateOf("") }
    var note by rememberSaveable { mutableStateOf("") }
    var tags by rememberSaveable { mutableStateOf("") }
    var catId by rememberSaveable { mutableStateOf(-1L) }
    var acctId by rememberSaveable { mutableStateOf(-1L) }
    var ts by rememberSaveable { mutableStateOf(System.currentTimeMillis()) }
    var showAll by remember { mutableStateOf(false) }
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    val busy by vm.busy.collectAsState()
    var invoiceUri by rememberSaveable { mutableStateOf<String?>(null) }
    var captureUri by rememberSaveable { mutableStateOf<String?>(null) }
    var scanMsg by remember { mutableStateOf<String?>(null) }
    var appliance by rememberSaveable { mutableStateOf(false) }
    var applianceLabel by rememberSaveable { mutableStateOf("") }

    fun handleInvoice(uri: Uri) = scope.launch {
        invoiceUri = uri.toString()
        val d = vm.scanInvoice(uri)
        if (d == null) { scanMsg = tr("Couldn't read text from that photo. The photo is attached; fill in the rest."); return@launch }
        val found = mutableListOf<String>()
        d.totalPaise?.let { amount = Money.toPlainString(it); found += "amount" }
        d.merchant?.let { if (merchant.isBlank()) { merchant = it; found += "store" } }
        d.date?.let { ts = Time.startOf(it) + 12 * 3_600_000; found += "date" }
        d.invoiceNo?.let { if (!note.contains(it)) note = (note.trim() + tr(" Invoice {0}", it)).trim(); found += tr("invoice no.") }
        income = false
        if (d.applianceType != null) {
            appliance = true
            applianceLabel = listOfNotNull(d.brand, d.variant, d.applianceType.label).joinToString(" ")
            categories.firstOrNull { it.key == "electronics" }?.let { catId = it.id }
        } else if (catId < 0) {
            val k = Categorizer.guess(d.merchant, d.merchant ?: "", TxnKind.EXPENSE)
            if (k != "misc") categories.firstOrNull { it.key == k }?.let { catId = it.id }
        }
        scanMsg = if (found.isEmpty()) tr("Couldn't find the total. The photo is attached; fill in the rest.") else tr("Read {0} from the invoice. Please check.", found.joinToString(", "))
    }
    val camera = rememberLauncherForActivityResult(ActivityResultContracts.TakePicture()) { ok -> if (ok) captureUri?.let { handleInvoice(Uri.parse(it)) } }
    val gallery = rememberLauncherForActivityResult(ActivityResultContracts.PickVisualMedia()) { uri -> uri?.let { handleInvoice(it) } }
    val focus = remember { FocusRequester() }
    var creatingCat by remember { mutableStateOf(false) }
    var editingCat by remember { mutableStateOf<com.ghabga.app.data.Category?>(null) }
    val catScope = androidx.compose.runtime.rememberCoroutineScope()
    LaunchedEffect(Unit) { runCatching { focus.requestFocus() } }

    val group = if (income) CategoryGroup.INCOME else CategoryGroup.EXPENSE
    val visible = categories.filter { it.group == group }
    val account = accounts.firstOrNull { it.id == acctId } ?: accounts.firstOrNull { it.type == AccountType.CASH } ?: accounts.firstOrNull()
    val paise = Money.parse(amount)

    Column(Modifier.fillMaxSize().imePadding()) {
        TopBar(tr("Add transaction"), onBack = { nav.popBackStack() })
        Column(Modifier.weight(1f).verticalScroll(rememberScrollState()).padding(horizontal = 16.dp)) {
            PillTabs(listOf(tr("Expense"), tr("Income")), if (income) 1 else 0, { income = it == 1; catId = -1 })
            Spacer(Modifier.height(20.dp))
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.Center, verticalAlignment = Alignment.CenterVertically) {
                Text(Money.symbol, style = MaterialTheme.typography.displaySmall, color = G.colors.muted)
                BasicTextField(
                    amount, { v -> if (v.count { it == '.' } <= 1 && v.length <= 12) amount = v.filter { it.isDigit() || it == '.' } },
                    Modifier.focusRequester(focus).padding(start = 6.dp),
                    textStyle = MaterialTheme.typography.displayLarge.copy(color = MaterialTheme.colorScheme.onSurface, textAlign = TextAlign.Start, fontSize = 48.sp),
                    keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Decimal),
                    singleLine = true, cursorBrush = SolidColor(MaterialTheme.colorScheme.primary),
                    decorationBox = { inner -> Box { if (amount.isEmpty()) Text("0", style = MaterialTheme.typography.displayLarge.copy(fontSize = 48.sp), color = G.colors.muted.copy(alpha = 0.5f)); inner() } },
                )
            }
            Text(tr("Cash spends and anything SMS doesn't cover"), style = MaterialTheme.typography.bodySmall, color = G.colors.muted,
                modifier = Modifier.fillMaxWidth(), textAlign = TextAlign.Center)
            Spacer(Modifier.height(12.dp))
            GCard(color = G.colors.cardAlt, padding = PaddingValues(12.dp)) {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Icon(Icons.Rounded.DocumentScanner, null, tint = MaterialTheme.colorScheme.primary)
                    Spacer(Modifier.width(10.dp))
                    Column(Modifier.weight(1f)) {
                        Text(if (invoiceUri == null) tr("Have a bill or invoice?") else tr("Invoice attached"), style = MaterialTheme.typography.titleSmall)
                        Text(tr("Snap it and Ghabga fills in the details, on this phone."), style = MaterialTheme.typography.bodySmall, color = G.colors.muted)
                    }
                }
                Row(Modifier.padding(top = 8.dp), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    FilledTonalButton(onClick = { val u = newCaptureUri(context); captureUri = u.toString(); camera.launch(u) }, enabled = busy == null) {
                        Icon(Icons.Rounded.CameraAlt, null); Spacer(Modifier.width(6.dp)); Text(tr("Scan"))
                    }
                    OutlinedButton(onClick = { gallery.launch(PickVisualMediaRequest(ActivityResultContracts.PickVisualMedia.ImageOnly)) }, enabled = busy == null) {
                        Icon(Icons.Rounded.Image, null); Spacer(Modifier.width(6.dp)); Text(tr("Gallery"))
                    }
                    if (invoiceUri != null) TextButton(onClick = { invoiceUri = null; scanMsg = null; appliance = false }) { Text(tr("Remove")) }
                }
                if (busy != null) LinearProgressIndicator(Modifier.fillMaxWidth().padding(top = 8.dp))
                scanMsg?.let { Text(it, style = MaterialTheme.typography.bodySmall, color = G.colors.positive, modifier = Modifier.padding(top = 6.dp)) }
                if (invoiceUri != null) Row(Modifier.padding(top = 4.dp).clickable { appliance = !appliance }, verticalAlignment = Alignment.CenterVertically) {
                    Checkbox(appliance, { appliance = it })
                    Text(if (applianceLabel.isNotBlank()) tr("Add {0} to warranty locker", applianceLabel) else tr("This is an appliance — add to warranty locker"), style = MaterialTheme.typography.bodyMedium)
                }
            }

            Label(tr("Category"))
            val shown = if (showAll) visible else visible.take(11)
            // null = the "+ New" tile, always last.
            (shown + listOf<com.ghabga.app.data.Category?>(null)).chunked(4).forEach { row ->
                Row(Modifier.fillMaxWidth()) {
                    row.forEach { c ->
                        Box(Modifier.weight(1f)) {
                            if (c == null) com.ghabga.app.ui.components.NewCategoryCell { creatingCat = true }
                            else CategoryCell(c, c.id == catId, onLongClick = { editingCat = c }) { catId = c.id }
                        }
                    }
                    repeat(4 - row.size) { Spacer(Modifier.weight(1f)) }
                }
            }
            Row(verticalAlignment = Alignment.CenterVertically) {
                Text(tr("Long-press a category to rename it or change its icon"), style = MaterialTheme.typography.bodySmall, color = G.colors.muted, modifier = Modifier.weight(1f))
                if (visible.size > 11) TextButton(onClick = { showAll = !showAll }) { Text(if (showAll) tr("Show fewer") else tr("All categories")) }
            }
            if (creatingCat) com.ghabga.app.ui.screens.CategoryEditor(null, categories, onDismiss = { creatingCat = false }, onSave = { c ->
                catScope.launch { val id = vm.createCategory(c); creatingCat = false; if (c.group == group) { catId = id; showAll = true } }
            }, onDelete = null, defaultGroup = group)
            editingCat?.let { c -> com.ghabga.app.ui.screens.CategoryEditor(c, categories, onDismiss = { editingCat = null }, onSave = { vm.saveCategory(it); editingCat = null }, onDelete = null) }

            Label(tr("Details"))
            OutlinedTextField(merchant, { merchant = it }, Modifier.fillMaxWidth(), label = { Text(if (income) tr("From (optional)") else tr("Paid to (optional)")) }, singleLine = true)
            Spacer(Modifier.height(6.dp))
            AccountField(accounts, account) { acctId = it.id }
            DateField(ts) { ts = it }
            Spacer(Modifier.height(4.dp))
            OutlinedTextField(note, { note = it }, Modifier.fillMaxWidth(), label = { Text(tr("Note (optional)")) })
            Spacer(Modifier.height(6.dp))
            OutlinedTextField(tags, { tags = it }, Modifier.fillMaxWidth(), label = { Text(tr("Tags, comma separated (e.g. goa-trip)")) }, singleLine = true)
            Spacer(Modifier.height(24.dp))
        }
        val ready = paise != null && paise > 0 && catId > 0 && account != null
        Button(
            onClick = {
                val cat = categories.first { it.id == catId }
                val goAppliance = appliance && !income
                vm.addTxn(
                    Txn(
                        accountId = account!!.id, amountPaise = paise!!, direction = if (income) Direction.CREDIT else Direction.DEBIT,
                        kind = when (cat.key) { "transfer", "cash" -> TxnKind.TRANSFER; "investment" -> TxnKind.INVESTMENT; else -> if (income) TxnKind.INCOME else TxnKind.EXPENSE },
                        channel = if (account.type == AccountType.CASH) Channel.CASH else Channel.OTHER,
                        merchant = merchant.trim().ifBlank { null }, merchantKey = null, categoryId = catId, note = note.trim(),
                        tags = Txn.normaliseTags(tags.split(',')), timestamp = ts, source = TxnSource.MANUAL,
                    ),
                    invoiceUri?.let(Uri::parse),
                ) { id ->
                    vm.toast(tr("Saved {0}", Money.format(paise)))
                    nav.popBackStack()
                    if (goAppliance) nav.navigate("appliance_edit?txn=$id")
                }
            },
            enabled = ready,
            modifier = Modifier.fillMaxWidth().navigationBarsPadding().padding(16.dp).height(54.dp),
        ) { Text(if (catId < 0) tr("Pick a category") else tr("Save")) }
    }
}
