package com.ghabga.app.ui.screens

import android.net.Uri
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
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
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.CheckCircle
import androidx.compose.material.icons.rounded.Delete
import androidx.compose.material.icons.rounded.Lock
import androidx.compose.material.icons.rounded.UploadFile
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.Checkbox
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.runtime.snapshots.SnapshotStateList
import androidx.compose.runtime.toMutableStateList
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.navigation.NavHostController
import com.ghabga.app.data.Account
import com.ghabga.app.data.Txn
import com.ghabga.app.i18n.tr
import com.ghabga.app.i18n.trn
import com.ghabga.app.model.AccountType
import com.ghabga.app.model.Direction
import com.ghabga.app.model.Money
import com.ghabga.app.statement.LineKind
import com.ghabga.app.statement.ParsedStatement
import com.ghabga.app.statement.ReadResult
import com.ghabga.app.statement.Reconciler
import com.ghabga.app.statement.Reconciliation
import com.ghabga.app.statement.StatementLine
import com.ghabga.app.statement.StatementReader
import com.ghabga.app.ui.AppViewModel
import com.ghabga.app.ui.components.AccountField
import com.ghabga.app.ui.components.GCard
import com.ghabga.app.ui.components.IconBadge
import com.ghabga.app.ui.components.KeyValue
import com.ghabga.app.ui.components.ProgressBar
import com.ghabga.app.ui.components.SectionHeader
import com.ghabga.app.ui.components.Tag
import com.ghabga.app.ui.components.TopBar
import com.ghabga.app.ui.theme.G
import com.ghabga.app.util.Time
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

/**
 * Statement check: open a bank / card statement (PDF, CSV, Excel), line it up with what Ghabga recorded from SMS, add what
 * was missed, and surface bank charges, EMIs, reversals and duplicate SMS. Nothing leaves the phone.
 */
@Composable
fun StatementScreen(vm: AppViewModel, nav: NavHostController, preview: ParsedStatement? = null) {
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    val accounts by vm.accounts.collectAsState()
    val usable = accounts.filter { !it.archived && it.type != AccountType.CASH }

    var uri by remember { mutableStateOf<Uri?>(null) }
    var reading by remember { mutableStateOf(false) }
    var askPassword by remember { mutableStateOf(false) }
    var wrongPassword by remember { mutableStateOf(false) }
    var error by remember { mutableStateOf<String?>(null) }
    var statement by remember { mutableStateOf(preview) }
    var fileName by remember { mutableStateOf(if (preview != null) "sample-statement.csv" else "") }
    var accountId by remember { mutableStateOf<Long?>(null) }
    var recon by remember { mutableStateOf<Reconciliation?>(null) }
    var refresh by remember { mutableIntStateOf(0) }

    /** Guess the account from the card / account number printed on the statement. */
    fun guess(st: ParsedStatement): Long? {
        val l4 = st.last4
        return usable.filter { l4 != null && it.last4.endsWith(l4) }
            .sortedBy { if (st.isCard == (it.type == AccountType.CREDIT_CARD)) 0 else 1 }.firstOrNull()?.id
            ?: usable.firstOrNull { if (st.isCard) it.type == AccountType.CREDIT_CARD else it.type == AccountType.BANK }?.id
    }
    // Used only by UI tests, which can't pick a file: show a ready-made statement.
    LaunchedEffect(preview, usable.size) { if (preview != null && accountId == null) accountId = guess(preview) }

    fun open(u: Uri, password: String?) {
        reading = true; error = null
        scope.launch {
            val r = withContext(Dispatchers.IO) { StatementReader.read(context, u, password) }
            reading = false
            when (r) {
                is ReadResult.Ok -> {
                    askPassword = false; wrongPassword = false
                    statement = r.statement; fileName = r.fileName
                    accountId = guess(r.statement)
                }
                ReadResult.NeedPassword -> askPassword = true
                ReadResult.WrongPassword -> { askPassword = true; wrongPassword = true }
                is ReadResult.Failed -> { askPassword = false; error = r.message }
            }
        }
    }

    val picker = rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()) { u ->
        if (u != null) { uri = u; statement = null; recon = null; open(u, null) }
    }
    fun pick() = picker.launch(arrayOf("application/pdf", "text/csv", "text/comma-separated-values", "text/plain",
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", "application/vnd.ms-excel", "text/html", "application/octet-stream"))

    LaunchedEffect(statement, accountId, refresh) {
        val st = statement; val acc = accountId
        recon = if (st == null || acc == null || st.from == null) null else {
            val txns = vm.statementTxns(acc, st.from!!, st.to!!)
            withContext(Dispatchers.Default) { Reconciler.reconcile(st.lines, txns) }
        }
    }

    val missingChecked = remember(recon) { (recon?.missing ?: emptyList()).map { true }.toMutableStateList() }
    var confirmDelete by remember { mutableStateOf<Txn?>(null) }

    LazyColumn(Modifier.fillMaxSize(), contentPadding = PaddingValues(start = 16.dp, end = 16.dp, bottom = 48.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
        item { TopBar(tr("Statement check"), onBack = { nav.popBackStack() }) }
        item {
            GCard {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    IconBadge(Icons.Rounded.UploadFile, MaterialTheme.colorScheme.primary)
                    Spacer(Modifier.width(12.dp))
                    Column(Modifier.weight(1f)) {
                        Text(tr("Check a bank or card statement"), style = MaterialTheme.typography.titleMedium)
                        Text(tr("PDF, CSV or Excel. Ghabga matches it with your SMS, adds what was missed and finds charges, EMIs, reversals and duplicates."),
                            style = MaterialTheme.typography.bodySmall, color = G.colors.muted)
                    }
                }
                Spacer(Modifier.height(12.dp))
                Button(onClick = ::pick, enabled = !reading, modifier = Modifier.fillMaxWidth().height(50.dp)) {
                    Text(if (statement == null) tr("Choose statement file") else tr("Choose another file"))
                }
                Spacer(Modifier.height(8.dp))
                Row(verticalAlignment = Alignment.Top) {
                    Icon(Icons.Rounded.Lock, null, tint = G.colors.positive, modifier = Modifier.size(16.dp).padding(top = 2.dp))
                    Spacer(Modifier.width(6.dp))
                    Text(tr("The file is read on this phone and is never uploaded or saved. A password is used once to open it and is not stored."),
                        style = MaterialTheme.typography.bodySmall, color = G.colors.muted)
                }
            }
        }
        if (reading) item { Row(Modifier.fillMaxWidth().padding(16.dp), horizontalArrangement = Arrangement.Center) { CircularProgressIndicator() } }
        error?.let { e -> item { GCard(color = G.colors.warning.copy(alpha = 0.12f)) { Text(e, style = MaterialTheme.typography.bodyMedium) } } }

        val st = statement
        if (st != null) {
            item {
                GCard {
                    Text(fileName, style = MaterialTheme.typography.titleSmall, maxLines = 1, overflow = TextOverflow.Ellipsis)
                    Text(tr("{0} – {1} · {2} lines", Time.fmt("d MMM yyyy").format(st.from), Time.fmt("d MMM yyyy").format(st.to), st.lines.size),
                        style = MaterialTheme.typography.bodySmall, color = G.colors.muted)
                    Spacer(Modifier.height(10.dp))
                    AccountField(usable, usable.firstOrNull { it.id == accountId }) { accountId = it.id }
                    if (accountId == null) Text(tr("Pick the account this statement belongs to."), style = MaterialTheme.typography.bodySmall, color = G.colors.warning)
                }
            }
        }

        val r = recon
        if (st != null && r != null) {
            item { SummaryCard(r) }
            item { InsightsCard(r) }

            if (r.missing.isNotEmpty()) {
                item { SectionHeader(tr("Missing from SMS ({0})", r.missing.size)) }
                item {
                    GCard(padding = PaddingValues(vertical = 6.dp, horizontal = 8.dp)) {
                        r.missing.forEachIndexed { i, l ->
                            Row(verticalAlignment = Alignment.CenterVertically) {
                                Checkbox(missingChecked.getOrElse(i) { true }, { v -> if (i < missingChecked.size) missingChecked[i] = v })
                                LineRow(l, Modifier.weight(1f))
                            }
                        }
                        val chosen = r.missing.filterIndexed { i, _ -> missingChecked.getOrElse(i) { true } }
                        Button(
                            onClick = { scope.launch { accountId?.let { vm.addFromStatement(it, chosen) }; refresh++ } },
                            enabled = chosen.isNotEmpty() && accountId != null,
                            modifier = Modifier.fillMaxWidth().padding(8.dp).height(48.dp),
                        ) { Text(trn(chosen.size, "Add {0} transaction to Ghabga", "Add {0} transactions to Ghabga")) }
                    }
                }
            }
            if (r.charges.isNotEmpty()) {
                item { SectionHeader(tr("Bank charges · {0}", Money.format(r.chargesTotal))) }
                item { GCard(padding = PaddingValues(12.dp)) { r.charges.forEach { LineRow(it) } } }
            }
            if (r.emis.isNotEmpty()) {
                item { SectionHeader(tr("EMIs · {0}", Money.format(r.emiTotal))) }
                item { GCard(padding = PaddingValues(12.dp)) { r.emis.forEach { LineRow(it) } } }
            }
            if (r.reversals.isNotEmpty()) {
                item { SectionHeader(tr("Reversals & refunds · {0}", Money.format(r.reversedTotal))) }
                item {
                    GCard(padding = PaddingValues(12.dp)) {
                        r.reversals.forEach { p ->
                            LineRow(p.credit)
                            p.debit?.let { d -> Text(tr("Reverses {0} on {1}", Money.format(d.amountPaise), Time.fmt("d MMM").format(d.date)),
                                style = MaterialTheme.typography.labelSmall, color = G.colors.muted, modifier = Modifier.padding(start = 4.dp, bottom = 6.dp)) }
                        }
                        // Purchase + its reversal recorded in Ghabga: keep both out of spending so neither inflates totals.
                        val ids = r.reversals.flatMap { p -> listOfNotNull(p.credit, p.debit) }
                            .mapNotNull { l -> r.matched.firstOrNull { it.first == l }?.second }.filter { !it.excluded }.map { it.id }
                        if (ids.isNotEmpty()) OutlinedButton(onClick = { scope.launch { vm.excludeTxns(ids); refresh++ } }, Modifier.fillMaxWidth().padding(top = 6.dp)) {
                            Text(tr("Keep these pairs out of spending"))
                        }
                    }
                }
            }
            if (r.unbilled.isNotEmpty()) {
                item { SectionHeader(tr("In Ghabga but not on this statement ({0})", r.unbilled.size)) }
                item {
                    GCard(padding = PaddingValues(12.dp)) {
                        Text(tr("Usually a duplicate SMS for the same charge, or a transaction that will appear on the next statement."),
                            style = MaterialTheme.typography.bodySmall, color = G.colors.muted)
                        r.unbilled.forEach { u ->
                            Row(verticalAlignment = Alignment.CenterVertically, modifier = Modifier.padding(top = 8.dp)) {
                                Column(Modifier.weight(1f)) {
                                    Text(u.txn.merchant ?: tr("Unknown"), style = MaterialTheme.typography.bodyMedium, maxLines = 1, overflow = TextOverflow.Ellipsis)
                                    Row(verticalAlignment = Alignment.CenterVertically) {
                                        Text(Time.short(u.txn.timestamp) + " · " + Money.format(u.txn.amountPaise), style = MaterialTheme.typography.labelSmall, color = G.colors.muted)
                                        if (u.likelyDuplicateOf != null) { Spacer(Modifier.width(6.dp)); Tag(tr("Likely duplicate"), G.colors.warning) }
                                    }
                                }
                                IconButton(onClick = { confirmDelete = u.txn }) { Icon(Icons.Rounded.Delete, tr("Delete")) }
                            }
                        }
                    }
                }
            }
            if (r.matched.isNotEmpty()) item {
                GCard {
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        IconBadge(Icons.Rounded.CheckCircle, G.colors.positive, 34.dp)
                        Spacer(Modifier.width(10.dp))
                        Text(trn(r.matched.size, "{0} line already matches an SMS", "{0} lines already match an SMS"), style = MaterialTheme.typography.bodyMedium)
                    }
                }
            }
        }
    }

    if (askPassword) PasswordDialog(wrongPassword, onCancel = { askPassword = false; wrongPassword = false }) { pw -> uri?.let { open(it, pw) } }
    confirmDelete?.let { t ->
        AlertDialog(
            onDismissRequest = { confirmDelete = null },
            title = { Text(tr("Delete transaction?")) },
            text = { Text(tr("{0} · {1} on {2} will be removed from all totals.", t.merchant ?: tr("Unknown"), Money.format(t.amountPaise), Time.short(t.timestamp))) },
            confirmButton = { TextButton(onClick = { scope.launch { vm.deleteTxnNow(t.id); confirmDelete = null; refresh++ } }) { Text(tr("Delete"), color = MaterialTheme.colorScheme.error) } },
            dismissButton = { TextButton(onClick = { confirmDelete = null }) { Text(tr("Cancel")) } },
        )
    }
}

@Composable
private fun SummaryCard(r: Reconciliation) {
    GCard {
        Text(tr("{0}% of this statement is already in Ghabga", r.matchedShare), style = MaterialTheme.typography.titleMedium)
        Spacer(Modifier.height(8.dp))
        ProgressBar(r.matchedShare / 100f, color = G.colors.positive)
        Spacer(Modifier.height(10.dp))
        KeyValue(tr("Money out"), Money.format(r.totalDebit))
        KeyValue(tr("Money in"), Money.format(r.totalCredit))
        KeyValue(tr("Missing from SMS"), if (r.missing.isEmpty()) tr("None") else "${r.missing.size} · ${Money.format(r.missingTotal)}")
        KeyValue(tr("Bank charges"), Money.format(r.chargesTotal), if (r.chargesTotal > 0) G.colors.warning else MaterialTheme.colorScheme.onSurface)
        if (r.emis.isNotEmpty()) KeyValue(tr("EMIs"), Money.format(r.emiTotal))
        if (r.reversals.isNotEmpty()) KeyValue(tr("Reversed / refunded"), Money.format(r.reversedTotal))
        val dups = r.unbilled.count { it.likelyDuplicateOf != null }
        if (dups > 0) KeyValue(tr("Likely duplicates"), dups.toString(), G.colors.warning)
    }
}

/** Plain-language findings, most useful first. */
@Composable
private fun InsightsCard(r: Reconciliation) {
    val tips = buildList {
        if (r.missing.isNotEmpty()) add(trn(r.missing.size, "{0} transaction ({1}) never came as an SMS. Add it so your totals are complete.",
            "{0} transactions ({1}) never came as an SMS. Add them so your totals are complete.", Money.format(r.missingTotal)))
        val dups = r.unbilled.filter { it.likelyDuplicateOf != null }
        if (dups.isNotEmpty()) add(trn(dups.size, "{0} entry looks like a second SMS for the same charge ({1}). Delete it to stop double counting.",
            "{0} entries look like second SMS for the same charge ({1}). Delete them to stop double counting.", Money.format(dups.sumOf { it.txn.amountPaise })))
        if (r.chargesTotal > 0) add(tr("You paid {0} in bank charges and tax on charges this period.", Money.format(r.chargesTotal)))
        val desc = r.charges.joinToString(" ") { it.description.lowercase() }
        if (Regex("mark[\\s-]?up|forex|cross\\s+currency|dcc").containsMatchIn(desc))
            add(tr("Foreign-currency markup found. For subscriptions billed abroad (Netflix, Claude, ChatGPT…), a zero-markup card saves this every month."))
        if (Regex("annual|joining|renewal").containsMatchIn(desc)) add(tr("An annual or joining fee was charged. Banks often waive it on request or above a yearly spend."))
        if (Regex("late|penal|finance|interest").containsMatchIn(desc)) add(tr("Late fee or interest was charged. Paying the full due by the due date avoids both."))
        if (Regex("amb|min(imum)?\\s+bal|non[\\s-]?maint").containsMatchIn(desc)) add(tr("A minimum-balance charge was applied. Keep the average balance up, or switch to a zero-balance account."))
        if (r.emis.isNotEmpty()) add(trn(r.emis.size, "{0} EMI instalment ({1}) this period.", "{0} EMI instalments ({1}) this period.", Money.format(r.emiTotal)))
        if (r.reversals.isNotEmpty()) add(tr("{0} came back as reversals or refunds. These cancel earlier spends; they are not new income.", Money.format(r.reversedTotal)))
        val interest = r.interest.sumOf { it.amountPaise }
        if (interest > 0) add(tr("Interest earned: {0}.", Money.format(interest)))
        if (isEmpty()) add(tr("Everything on this statement is already in Ghabga. Nothing to fix."))
    }
    GCard(color = MaterialTheme.colorScheme.primaryContainer.copy(alpha = 0.5f)) {
        Text(tr("What we found"), style = MaterialTheme.typography.titleSmall, fontWeight = FontWeight.SemiBold)
        tips.forEach { Text("• $it", style = MaterialTheme.typography.bodyMedium, modifier = Modifier.padding(top = 6.dp)) }
    }
}

@Composable
private fun LineRow(l: StatementLine, modifier: Modifier = Modifier) {
    val credit = l.direction == Direction.CREDIT
    Row(modifier.fillMaxWidth().padding(vertical = 5.dp, horizontal = 4.dp), verticalAlignment = Alignment.CenterVertically) {
        Column(Modifier.weight(1f)) {
            Text(l.description, style = MaterialTheme.typography.bodyMedium, maxLines = 2, overflow = TextOverflow.Ellipsis)
            Row(verticalAlignment = Alignment.CenterVertically) {
                Text(Time.fmt("d MMM").format(l.date), style = MaterialTheme.typography.labelSmall, color = G.colors.muted)
                kindLabel(l.kind)?.let { (label, color) -> Spacer(Modifier.width(6.dp)); Tag(label, color) }
            }
        }
        Text((if (credit) "+ " else "- ") + Money.format(l.amountPaise), style = MaterialTheme.typography.titleSmall,
            color = if (credit) G.colors.positive else MaterialTheme.colorScheme.onSurface)
    }
}

@Composable
private fun kindLabel(k: LineKind): Pair<String, Color>? = when (k) {
    LineKind.CHARGE -> tr("Charge") to G.colors.warning
    LineKind.EMI -> tr("EMI") to MaterialTheme.colorScheme.primary
    LineKind.REVERSAL -> tr("Reversal") to G.colors.positive
    LineKind.INTEREST -> tr("Interest") to G.colors.positive
    LineKind.PAYMENT -> tr("Payment") to MaterialTheme.colorScheme.primary
    else -> null
}

@Composable
private fun PasswordDialog(wrong: Boolean, onCancel: () -> Unit, onOpen: (String) -> Unit) {
    var pw by remember { mutableStateOf("") }
    AlertDialog(
        onDismissRequest = onCancel,
        icon = { Icon(Icons.Rounded.Lock, null) },
        title = { Text(tr("This statement is password-protected")) },
        text = {
            Column {
                Text(tr("Banks usually use your date of birth (DDMMYYYY) or part of your name and customer ID. The email with the statement says which."),
                    style = MaterialTheme.typography.bodySmall, color = G.colors.muted)
                Spacer(Modifier.height(10.dp))
                OutlinedTextField(pw, { pw = it.take(64) }, singleLine = true, label = { Text(tr("Password")) },
                    visualTransformation = PasswordVisualTransformation(), keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Password),
                    isError = wrong, supportingText = if (wrong) ({ Text(tr("That password didn't work. Try again.")) }) else null)
            }
        },
        confirmButton = { TextButton(onClick = { val p = pw; pw = ""; onOpen(p) }, enabled = pw.isNotEmpty()) { Text(tr("Open")) } },
        dismissButton = { TextButton(onClick = onCancel) { Text(tr("Cancel")) } },
    )
}
