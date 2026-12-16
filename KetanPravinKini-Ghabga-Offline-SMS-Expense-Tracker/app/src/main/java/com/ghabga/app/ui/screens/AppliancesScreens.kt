package com.ghabga.app.ui.screens

import com.ghabga.app.i18n.trn
import com.ghabga.app.i18n.tr
import android.graphics.BitmapFactory
import android.net.Uri
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.PickVisualMediaRequest
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.Add
import androidx.compose.material.icons.rounded.AutoAwesome
import androidx.compose.material.icons.rounded.Call
import androidx.compose.material.icons.rounded.CameraAlt
import androidx.compose.material.icons.rounded.DeleteOutline
import androidx.compose.material.icons.rounded.DocumentScanner
import androidx.compose.material.icons.rounded.Edit
import androidx.compose.material.icons.rounded.Image
import androidx.compose.material.icons.rounded.SupportAgent
import androidx.compose.material.icons.rounded.Verified
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.FilledTonalButton
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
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
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.navigation.NavHostController
import com.ghabga.app.data.Appliance
import com.ghabga.app.model.ApplianceType
import com.ghabga.app.model.Money
import com.ghabga.app.ui.Analytics
import com.ghabga.app.ui.AppViewModel
import com.ghabga.app.ui.components.ApplianceArt
import com.ghabga.app.ui.components.DateField
import com.ghabga.app.ui.components.EmptyState
import com.ghabga.app.ui.components.GCard
import com.ghabga.app.ui.components.KeyValue
import com.ghabga.app.ui.components.Label
import com.ghabga.app.ui.components.MoneyField
import com.ghabga.app.ui.components.Pill
import com.ghabga.app.ui.components.ProgressBar
import com.ghabga.app.ui.components.SectionHeader
import com.ghabga.app.ui.components.TopBar
import com.ghabga.app.ui.theme.G
import com.ghabga.app.util.InvoiceData
import com.ghabga.app.util.Share
import com.ghabga.app.util.Time
import com.ghabga.app.util.newCaptureUri
import kotlinx.coroutines.launch
import java.io.File

private fun warrantyText(a: Appliance): Pair<String, Boolean> {
    val left = Time.daysUntil(a.warrantyEnds)
    return when {
        a.warrantyMonths == 0 -> tr("No warranty recorded") to false
        left < 0 -> tr("Warranty ended {0}", Time.shortWithYear(a.warrantyEnds)) to false
        left <= 60 -> tr("Warranty ends in {0} days", left) to true
        left < 365 -> tr("{0} months of warranty left", left / 30) to true
        else -> tr("Covered till {0}", Time.shortWithYear(a.warrantyEnds)) to true
    }
}

@Composable
fun AppliancesScreen(vm: AppViewModel, nav: NavHostController) {
    val list by vm.appliances.collectAsState()
    val txns by vm.txns.collectAsState()
    val cats by vm.categoryMap.collectAsState()
    var addMenu by remember { mutableStateOf(false) }
    val suggestions = remember(txns, list, cats) { Analytics.applianceCandidates(txns, cats, list.mapNotNull { it.txnId }.toSet()) }
    val active = list.count { Time.daysUntil(it.warrantyEnds) >= 0 && it.warrantyMonths > 0 }
    val soon = list.count { Time.daysUntil(it.warrantyEnds) in 0..60 }

    Column(Modifier.fillMaxSize()) {
        TopBar(tr("Warranty locker"), onBack = { nav.popBackStack() }) { IconButton(onClick = { addMenu = true }) { Icon(Icons.Rounded.Add, tr("Add appliance")) } }
        LazyColumn(contentPadding = PaddingValues(start = 16.dp, end = 16.dp, bottom = 40.dp)) {
            item {
                GCard(color = G.colors.hero) {
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Column(Modifier.weight(1f)) {
                            Text(trn(list.size, "{0} item · {1} under warranty", "{0} items · {1} under warranty", active), style = MaterialTheme.typography.titleMedium, color = G.colors.onHero)
                            Text(if (soon > 0) tr("{0} warranty ending within 60 days", soon) else tr("Invoices, warranty dates and service numbers — all in one place."),
                                style = MaterialTheme.typography.bodySmall, color = G.colors.onHero.copy(alpha = 0.8f))
                        }
                        ApplianceArt(ApplianceType.WASHING_MACHINE, tr("Front load"), Modifier.size(84.dp))
                    }
                    Spacer(Modifier.height(10.dp))
                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        FilledTonalButton(onClick = { nav.navigate("appliance_edit?id=0&txn=0&scan=true") }) { Icon(Icons.Rounded.DocumentScanner, null); Spacer(Modifier.width(6.dp)); Text(tr("Scan invoice")) }
                        OutlinedButton(onClick = { nav.navigate("appliance_edit?id=0&txn=0&scan=false") }) { Text(tr("Add manually"), color = G.colors.onHero) }
                    }
                }
            }
            if (suggestions.isNotEmpty()) item {
                SectionHeader(tr("Recent purchases"))
                GCard(padding = PaddingValues(horizontal = 12.dp, vertical = 6.dp)) {
                    suggestions.take(3).forEach { t ->
                        Row(Modifier.fillMaxWidth().clickable { nav.navigate("appliance_edit?id=0&txn=${t.id}&scan=false") }.padding(vertical = 8.dp), verticalAlignment = Alignment.CenterVertically) {
                            Icon(Icons.Rounded.AutoAwesome, null, tint = MaterialTheme.colorScheme.primary)
                            Spacer(Modifier.width(10.dp))
                            Column(Modifier.weight(1f)) {
                                Text(tr("{0} at {1}", Money.format(t.amountPaise, decimals = false), t.merchant ?: tr("a store")), style = MaterialTheme.typography.titleSmall)
                                Text(tr("{0} · bought an appliance? Add its warranty", Time.short(t.timestamp)), style = MaterialTheme.typography.bodySmall, color = G.colors.muted)
                            }
                            Text(tr("Add"), color = MaterialTheme.colorScheme.primary, style = MaterialTheme.typography.labelLarge)
                        }
                    }
                }
            }
            if (list.isEmpty()) item {
                EmptyState(Icons.Rounded.Verified, tr("Nothing in the locker yet"), tr("Snap the invoice when you buy a TV, washing machine or phone. Ghabga reads the store, warranty and customer-care number for you."))
            }
            items(list, key = { it.id }) { a -> ApplianceCard(a) { nav.navigate("appliance/${a.id}") } }
        }
    }
    if (addMenu) AlertDialog(
        onDismissRequest = { addMenu = false },
        title = { Text(tr("Add to warranty locker")) },
        text = { Text(tr("Scan the invoice to fill the details automatically, or type them in.")) },
        confirmButton = { TextButton(onClick = { addMenu = false; nav.navigate("appliance_edit?id=0&txn=0&scan=true") }) { Text(tr("Scan invoice")) } },
        dismissButton = { TextButton(onClick = { addMenu = false; nav.navigate("appliance_edit?id=0&txn=0&scan=false") }) { Text(tr("Add manually")) } },
    )
}

@Composable
private fun ApplianceCard(a: Appliance, onClick: () -> Unit) {
    val (w, ok) = warrantyText(a)
    GCard(Modifier.padding(top = 10.dp), onClick = onClick) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Box(Modifier.size(104.dp).clip(MaterialTheme.shapes.large).background(G.colors.cardAlt), contentAlignment = Alignment.Center) {
                ApplianceArt(a.type, a.variant, Modifier.size(96.dp))
            }
            Spacer(Modifier.width(14.dp))
            Column(Modifier.weight(1f)) {
                Text(a.name, style = MaterialTheme.typography.titleMedium, maxLines = 1, overflow = TextOverflow.Ellipsis)
                Text(listOfNotNull(a.brand, a.variant?.let { tr(it) } ?: a.type.label).joinToString(" · "), style = MaterialTheme.typography.bodySmall, color = G.colors.muted, maxLines = 1)
                Spacer(Modifier.height(8.dp))
                val total = a.warrantyMonths * 30f
                val left = Time.daysUntil(a.warrantyEnds).toFloat()
                if (a.warrantyMonths > 0) ProgressBar((left / total).coerceIn(0f, 1f), height = 6.dp, color = if (left < 60) MaterialTheme.colorScheme.error else null)
                Spacer(Modifier.height(4.dp))
                Text(w, style = MaterialTheme.typography.labelMedium, color = if (ok) G.colors.positive else G.colors.muted)
                a.extraWarranty?.let { Text("+ $it", style = MaterialTheme.typography.labelSmall, color = G.colors.muted) }
            }
        }
    }
}

@Composable
fun ApplianceDetailScreen(vm: AppViewModel, nav: NavHostController, id: Long) {
    val context = LocalContext.current
    val a by vm.observeAppliance(id).collectAsState(initial = null)
    val app = a ?: run { TopBar(tr("Appliance"), onBack = { nav.popBackStack() }); return }
    var confirmDelete by remember { mutableStateOf(false) }
    var showInvoice by remember { mutableStateOf(false) }
    val (w, ok) = warrantyText(app)

    Column(Modifier.fillMaxSize()) {
        TopBar(app.name, onBack = { nav.popBackStack() }) {
            IconButton(onClick = { nav.navigate("appliance_edit?id=$id&txn=0&scan=false") }) { Icon(Icons.Rounded.Edit, tr("Edit")) }
            IconButton(onClick = { confirmDelete = true }) { Icon(Icons.Rounded.DeleteOutline, tr("Delete")) }
        }
        Column(Modifier.weight(1f).verticalScroll(rememberScrollState()).padding(horizontal = 16.dp)) {
            Box(Modifier.fillMaxWidth().height(240.dp).clip(MaterialTheme.shapes.extraLarge).background(G.colors.cardAlt), contentAlignment = Alignment.Center) {
                ApplianceArt(app.type, app.variant, Modifier.size(220.dp))
                app.variant?.let { Text(tr(it), Modifier.align(Alignment.BottomCenter).padding(10.dp), style = MaterialTheme.typography.labelLarge, color = G.colors.muted) }
            }
            Spacer(Modifier.height(12.dp))
            GCard(color = if (ok) MaterialTheme.colorScheme.primaryContainer else MaterialTheme.colorScheme.surfaceContainerHigh) {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Icon(Icons.Rounded.Verified, null, tint = if (ok) MaterialTheme.colorScheme.primary else G.colors.muted)
                    Spacer(Modifier.width(10.dp))
                    Column(Modifier.weight(1f)) {
                        Text(w, style = MaterialTheme.typography.titleSmall)
                        Text(tr("{0} months from {1}", app.warrantyMonths, Time.shortWithYear(app.purchaseDate)) + (app.extraWarranty?.let { " · + $it" } ?: ""), style = MaterialTheme.typography.bodySmall)
                    }
                }
            }
            if (app.customerCare != null || app.storePhone != null) {
                Spacer(Modifier.height(10.dp))
                Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                    app.customerCare?.let { cc -> FilledTonalButton(onClick = { Share.dial(context, cc) }, Modifier.weight(1f)) { Icon(Icons.Rounded.SupportAgent, null); Spacer(Modifier.width(6.dp)); Text(tr("Customer care")) } }
                    app.storePhone?.let { sp -> FilledTonalButton(onClick = { Share.dial(context, sp) }, Modifier.weight(1f)) { Icon(Icons.Rounded.Call, null); Spacer(Modifier.width(6.dp)); Text(tr("Call store")) } }
                }
            }
            Label(tr("Product"))
            GCard {
                KeyValue(tr("Type"), app.type.label)
                app.brand?.let { KeyValue(tr("Brand"), it) }
                app.model?.let { KeyValue(tr("Model"), it) }
                app.serial?.let { KeyValue(tr("Serial / IMEI"), it) }
                app.pricePaise?.let { KeyValue(tr("Price"), Money.format(it)) }
                KeyValue(tr("Purchased"), Time.shortWithYear(app.purchaseDate))
            }
            Label(tr("Store & service"))
            GCard {
                KeyValue(tr("Store"), app.storeName ?: "—")
                app.storePhone?.let { KeyValue(tr("Store phone"), it) }
                app.storeAddress?.let { KeyValue(tr("Address"), it) }
                app.customerCare?.let { KeyValue(tr("Customer care"), it) }
                app.invoiceNo?.let { KeyValue(tr("Invoice no."), it) }
            }
            app.invoicePath?.takeIf { File(it).exists() }?.let { path ->
                Label(tr("Invoice"))
                val bmp = remember(path) { runCatching { BitmapFactory.decodeFile(path, BitmapFactory.Options().apply { inSampleSize = 4 }) }.getOrNull() }
                if (bmp != null) Image(bmp.asImageBitmap(), tr("Invoice"), Modifier.fillMaxWidth().heightIn(max = 300.dp).clip(MaterialTheme.shapes.medium).clickable { showInvoice = true }, contentScale = ContentScale.Crop)
            }
            if (app.txnId != null) TextButton(onClick = { nav.navigate("txn/${app.txnId}") }) { Text(tr("View the payment")) }
            if (app.note.isNotBlank()) { Label(tr("Note")); Text(app.note, style = MaterialTheme.typography.bodyMedium) }
            Spacer(Modifier.height(30.dp))
        }
    }
    if (showInvoice) app.invoicePath?.let { path ->
        val full = remember(path) { runCatching { BitmapFactory.decodeFile(path, BitmapFactory.Options().apply { inSampleSize = 2 }) }.getOrNull() }
        AlertDialog(onDismissRequest = { showInvoice = false }, confirmButton = { TextButton(onClick = { showInvoice = false }) { Text(tr("Close")) } },
            text = { if (full != null) Image(full.asImageBitmap(), tr("Invoice"), Modifier.fillMaxWidth().verticalScroll(rememberScrollState()), contentScale = ContentScale.FillWidth) })
    }
    if (confirmDelete) AlertDialog(
        onDismissRequest = { confirmDelete = false },
        title = { Text(tr("Remove {0}?", app.name)) },
        text = { Text(tr("Its invoice photo is deleted from this phone. The payment transaction stays.")) },
        confirmButton = { TextButton(onClick = { vm.deleteAppliance(app); confirmDelete = false; nav.popBackStack() }) { Text(tr("Remove"), color = MaterialTheme.colorScheme.error) } },
        dismissButton = { TextButton(onClick = { confirmDelete = false }) { Text(tr("Cancel")) } },
    )
}

@Composable
fun ApplianceEditScreen(vm: AppViewModel, nav: NavHostController, id: Long, txnId: Long, startScan: Boolean) {
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    val existing by vm.observeAppliance(id).collectAsState(initial = null)
    val txns by vm.txns.collectAsState()
    val busy by vm.busy.collectAsState()
    val linked = remember(txns, txnId) { txns.firstOrNull { it.id == txnId } }
    var loaded by rememberSaveable { mutableStateOf(false) }

    var type by rememberSaveable { mutableStateOf(ApplianceType.WASHING_MACHINE) }
    var variant by rememberSaveable { mutableStateOf<String?>(null) }
    var name by rememberSaveable { mutableStateOf("") }
    var brand by rememberSaveable { mutableStateOf("") }
    var model by rememberSaveable { mutableStateOf("") }
    var serial by rememberSaveable { mutableStateOf("") }
    var date by rememberSaveable { mutableStateOf(System.currentTimeMillis()) }
    var price by rememberSaveable { mutableStateOf("") }
    var months by rememberSaveable { mutableStateOf(12) }
    var extra by rememberSaveable { mutableStateOf("") }
    var store by rememberSaveable { mutableStateOf("") }
    var storePhone by rememberSaveable { mutableStateOf("") }
    var address by rememberSaveable { mutableStateOf("") }
    var care by rememberSaveable { mutableStateOf("") }
    var invoiceNo by rememberSaveable { mutableStateOf("") }
    var invoicePath by rememberSaveable { mutableStateOf<String?>(null) }
    var note by rememberSaveable { mutableStateOf("") }
    var scanMsg by remember { mutableStateOf<String?>(null) }
    var captureUri by rememberSaveable { mutableStateOf<String?>(null) }

    if (!loaded) {
        existing?.let { a ->
            type = a.type; variant = a.variant; name = a.name; brand = a.brand ?: ""; model = a.model ?: ""; serial = a.serial ?: ""; date = a.purchaseDate
            price = a.pricePaise?.let { Money.toPlainString(it) } ?: ""; months = a.warrantyMonths; extra = a.extraWarranty ?: ""; store = a.storeName ?: ""
            storePhone = a.storePhone ?: ""; address = a.storeAddress ?: ""; care = a.customerCare ?: ""; invoiceNo = a.invoiceNo ?: ""; invoicePath = a.invoicePath; note = a.note
            loaded = true
        }
        if (id == 0L) {
            linked?.let { t -> date = t.timestamp; price = Money.toPlainString(t.amountPaise); store = t.merchant ?: "" }
            loaded = true
        }
    }

    fun apply(d: InvoiceData) {
        d.applianceType?.let { type = it }
        d.variant?.let { variant = it }
        d.brand?.let { brand = it }
        d.model?.let { model = it }
        d.serial?.let { serial = it }
        d.totalPaise?.let { if (price.isBlank()) price = Money.toPlainString(it) }
        d.date?.let { date = Time.startOf(it) + 12 * 3_600_000 }
        d.warrantyMonths?.let { months = it }
        d.extraWarranty?.let { extra = it }
        d.merchant?.let { if (store.isBlank()) store = it }
        d.storePhone?.let { storePhone = it }
        d.address?.let { address = it }
        d.customerCare?.let { care = it }
        d.invoiceNo?.let { invoiceNo = it }
        if (name.isBlank()) name = listOfNotNull(d.brand, d.variant, (d.applianceType ?: type).label).joinToString(" ")
        val found = listOfNotNull(d.applianceType?.let { "type" }, d.brand?.let { "brand" }, d.totalPaise?.let { "price" }, d.warrantyMonths?.let { "warranty" },
            d.storePhone?.let { tr("store phone") }, d.customerCare?.let { tr("customer care") }, d.model?.let { "model" })
        scanMsg = if (found.isEmpty()) tr("Couldn't read much from that photo — fill in the details below.") else tr("Filled in: {0}. Please check them.", found.joinToString(", "))
    }

    fun handleImage(uri: Uri) = scope.launch {
        invoicePath?.let { File(it).delete() }
        invoicePath = vm.saveImage(uri, "appliances", "invoice")
        vm.scanInvoice(uri)?.let(::apply) ?: run { scanMsg = tr("Couldn't read text from that photo — fill in the details below.") }
    }
    val camera = rememberLauncherForActivityResult(ActivityResultContracts.TakePicture()) { ok -> if (ok) captureUri?.let { handleImage(Uri.parse(it)) } }
    val gallery = rememberLauncherForActivityResult(ActivityResultContracts.PickVisualMedia()) { uri -> uri?.let { handleImage(it) } }
    fun shoot() { val u = newCaptureUri(context); captureUri = u.toString(); camera.launch(u) }
    var autoScanDone by rememberSaveable { mutableStateOf(false) }
    androidx.compose.runtime.LaunchedEffect(Unit) { if (startScan && !autoScanDone) { autoScanDone = true; shoot() } }
    // Opened from a transaction that already has an invoice photo → reuse and read it.
    val attached = linked?.attachmentPath
    androidx.compose.runtime.LaunchedEffect(attached) {
        if (id == 0L && !startScan && !autoScanDone && attached != null && invoicePath == null && !attached.endsWith(".pdf", true)) {
            autoScanDone = true
            handleImage(Uri.fromFile(File(attached)))
        }
    }

    Column(Modifier.fillMaxSize().imePadding()) {
        TopBar(if (id == 0L) tr("Add appliance") else tr("Edit appliance"), onBack = { nav.popBackStack() })
        Column(Modifier.weight(1f).verticalScroll(rememberScrollState()).padding(horizontal = 16.dp)) {
            GCard(color = G.colors.cardAlt) {
                Text(tr("Invoice"), style = MaterialTheme.typography.titleSmall)
                Text(tr("Ghabga reads the store, price, warranty, model and service numbers on the phone itself."), style = MaterialTheme.typography.bodySmall, color = G.colors.muted)
                Spacer(Modifier.height(8.dp))
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    FilledTonalButton(onClick = ::shoot) { Icon(Icons.Rounded.CameraAlt, null); Spacer(Modifier.width(6.dp)); Text(tr("Take photo")) }
                    OutlinedButton(onClick = { gallery.launch(PickVisualMediaRequest(ActivityResultContracts.PickVisualMedia.ImageOnly)) }) { Icon(Icons.Rounded.Image, null); Spacer(Modifier.width(6.dp)); Text(tr("Gallery")) }
                }
                if (busy != null) { Spacer(Modifier.height(8.dp)); LinearProgressIndicator(Modifier.fillMaxWidth()); Text(busy!!, style = MaterialTheme.typography.bodySmall) }
                scanMsg?.let { Text(it, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.primary, modifier = Modifier.padding(top = 6.dp)) }
                invoicePath?.takeIf { File(it).exists() }?.let { p ->
                    val bmp = remember(p) { runCatching { BitmapFactory.decodeFile(p, BitmapFactory.Options().apply { inSampleSize = 8 }) }.getOrNull() }
                    if (bmp != null) Image(bmp.asImageBitmap(), tr("Invoice"), Modifier.padding(top = 8.dp).fillMaxWidth().height(140.dp).clip(MaterialTheme.shapes.medium), contentScale = ContentScale.Crop)
                }
            }

            Label(tr("What is it?"))
            Row(Modifier.horizontalScroll(rememberScrollState()), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                ApplianceType.entries.forEach { t ->
                    val sel = t == type
                    Column(
                        Modifier.width(84.dp).clip(MaterialTheme.shapes.medium)
                            .background(if (sel) MaterialTheme.colorScheme.primaryContainer else Color.Transparent)
                            .border(1.dp, if (sel) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.outlineVariant, MaterialTheme.shapes.medium)
                            .clickable { if (type != t) { type = t; variant = null } }.padding(6.dp),
                        horizontalAlignment = Alignment.CenterHorizontally,
                    ) {
                        ApplianceArt(t, if (t == type) variant else null, Modifier.size(64.dp), animate = sel)
                        Text(t.label, style = MaterialTheme.typography.labelSmall, maxLines = 2, textAlign = TextAlign.Center)
                    }
                }
            }
            if (type.variants.isNotEmpty()) {
                Spacer(Modifier.height(8.dp))
                Row(Modifier.horizontalScroll(rememberScrollState()), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    type.variants.forEach { v -> Pill(tr(v), variant == v) { variant = if (variant == v) null else v } }
                }
                Box(Modifier.fillMaxWidth().padding(top = 8.dp), contentAlignment = Alignment.Center) { ApplianceArt(type, variant, Modifier.size(150.dp)) }
            }

            Label(tr("Details"))
            OutlinedTextField(name, { name = it }, Modifier.fillMaxWidth(), label = { Text(tr("Name (e.g. Living room TV)")) }, singleLine = true)
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                OutlinedTextField(brand, { brand = it }, Modifier.weight(1f), label = { Text(tr("Brand")) }, singleLine = true)
                OutlinedTextField(model, { model = it }, Modifier.weight(1f), label = { Text(tr("Model")) }, singleLine = true)
            }
            OutlinedTextField(serial, { serial = it }, Modifier.fillMaxWidth(), label = { Text(tr("Serial no. / IMEI")) }, singleLine = true)
            DateField(date) { date = it }
            MoneyField(price, { price = it }, tr("Price paid"))

            Label(tr("Warranty"))
            Row(Modifier.horizontalScroll(rememberScrollState()), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                listOf(6, 12, 24, 36, 60, 120).forEach { m -> Pill(if (m < 12) tr("{0} months", m) else tr("{0} yr", m / 12), months == m) { months = m } }
            }
            OutlinedTextField(months.toString(), { v -> v.filter(Char::isDigit).take(3).toIntOrNull()?.let { months = it } }, Modifier.fillMaxWidth().padding(top = 6.dp),
                label = { Text(tr("Warranty (months)")) }, singleLine = true, keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Number))
            OutlinedTextField(extra, { extra = it }, Modifier.fillMaxWidth(), label = { Text(tr("Extra warranty (e.g. 10 years on motor)")) }, singleLine = true)

            Label(tr("Store & service"))
            OutlinedTextField(store, { store = it }, Modifier.fillMaxWidth(), label = { Text(tr("Store")) }, singleLine = true)
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                OutlinedTextField(storePhone, { storePhone = it.filter { c -> c.isDigit() || c in "+- " }.take(16) }, Modifier.weight(1f), label = { Text(tr("Store phone")) }, singleLine = true,
                    keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Phone))
                OutlinedTextField(care, { care = it.filter { c -> c.isDigit() || c in "+- " }.take(16) }, Modifier.weight(1f), label = { Text(tr("Customer care")) }, singleLine = true,
                    keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Phone))
            }
            OutlinedTextField(address, { address = it }, Modifier.fillMaxWidth(), label = { Text(tr("Store address")) })
            OutlinedTextField(invoiceNo, { invoiceNo = it }, Modifier.fillMaxWidth(), label = { Text(tr("Invoice no.")) }, singleLine = true)
            OutlinedTextField(note, { note = it }, Modifier.fillMaxWidth(), label = { Text(tr("Note (e.g. AMC, installation date)")) }, minLines = 2)
            Spacer(Modifier.height(24.dp))
        }
        Button(
            enabled = name.isNotBlank() || brand.isNotBlank(),
            onClick = {
                val base = existing ?: Appliance(type = type, name = "", purchaseDate = date)
                vm.saveAppliance(base.copy(
                    type = type, variant = variant, name = name.trim().ifBlank { listOf(brand, type.label).joinToString(" ").trim() }, brand = brand.trim().ifBlank { null },
                    model = model.trim().ifBlank { null }, serial = serial.trim().ifBlank { null }, purchaseDate = date, pricePaise = Money.parse(price), warrantyMonths = months,
                    extraWarranty = extra.trim().ifBlank { null }, storeName = store.trim().ifBlank { null }, storePhone = storePhone.trim().ifBlank { null },
                    storeAddress = address.trim().ifBlank { null }, customerCare = care.trim().ifBlank { null }, invoiceNo = invoiceNo.trim().ifBlank { null },
                    invoicePath = invoicePath, txnId = base.txnId ?: linked?.id, note = note.trim(),
                )) { newId -> nav.popBackStack(); if (id == 0L) nav.navigate("appliance/$newId") }
            },
            modifier = Modifier.fillMaxWidth().navigationBarsPadding().padding(16.dp).height(54.dp),
        ) { Text(tr("Save")) }
    }
}
