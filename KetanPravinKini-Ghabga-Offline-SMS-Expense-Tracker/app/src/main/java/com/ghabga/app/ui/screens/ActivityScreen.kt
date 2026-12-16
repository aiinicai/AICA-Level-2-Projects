package com.ghabga.app.ui.screens

import com.ghabga.app.i18n.tr
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.Close
import androidx.compose.material.icons.rounded.ReceiptLong
import androidx.compose.material.icons.rounded.Search
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.OutlinedTextFieldDefaults
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import androidx.navigation.NavHostController
import com.ghabga.app.data.Txn
import com.ghabga.app.model.Direction
import com.ghabga.app.model.Money
import com.ghabga.app.model.TxnKind
import com.ghabga.app.ui.AppViewModel
import com.ghabga.app.ui.components.ChipRow
import com.ghabga.app.ui.components.EmptyState
import com.ghabga.app.ui.components.TopBar
import com.ghabga.app.ui.components.TxnRow
import com.ghabga.app.ui.theme.G
import com.ghabga.app.util.Time

private val filters get() = listOf(tr("All"), tr("Money out"), tr("Money in"), tr("To review"), tr("Contra"), tr("Investments"), tr("Excluded"))

@Composable
fun ActivityScreen(vm: AppViewModel, nav: NavHostController, initialQuery: String, catFilter: Long, acctFilter: Long, pushed: Boolean = false) {
    val changer = com.ghabga.app.ui.components.rememberCategoryChanger(vm)
    val txns by vm.txns.collectAsState()
    val cats by vm.categoryMap.collectAsState()
    val accounts by vm.accounts.collectAsState()
    val acctMap = remember(accounts) { accounts.associateBy { it.id } }
    var query by rememberSaveable { mutableStateOf(if (initialQuery == ":review") "" else initialQuery) }
    var filter by rememberSaveable { mutableIntStateOf(if (initialQuery == ":review") 3 else 0) }

    val list = remember(txns, query, filter, cats, catFilter, acctFilter) {
        val q = query.trim().lowercase()
        txns.filter { t ->
            (catFilter < 0 || t.categoryId == catFilter) && (acctFilter < 0 || t.accountId == acctFilter) &&
                when (filter) {
                    1 -> t.direction == Direction.DEBIT
                    2 -> t.direction == Direction.CREDIT
                    3 -> t.needsReview
                    4 -> t.kind == TxnKind.TRANSFER
                    5 -> t.kind == TxnKind.INVESTMENT
                    6 -> t.excluded
                    else -> true
                } && (q.isEmpty() || matches(t, q, cats[t.categoryId]?.label, acctMap[t.accountId]?.name))
        }
    }
    val grouped = remember(list) { list.groupBy { Time.date(it.timestamp) }.toList() }
    val title = when {
        catFilter >= 0 -> cats[catFilter]?.label ?: tr("Category")
        acctFilter >= 0 -> acctMap[acctFilter]?.name ?: tr("Account")
        else -> tr("Activity")
    }

    Column(Modifier.fillMaxSize()) {
        TopBar(title, onBack = if (pushed || catFilter >= 0 || acctFilter >= 0) ({ nav.popBackStack() }) else null)
        OutlinedTextField(
            query, { query = it }, Modifier.fillMaxWidth().padding(horizontal = 16.dp),
            placeholder = { Text(tr("Search merchant, note, #tag or amount")) },
            leadingIcon = { Icon(Icons.Rounded.Search, null) },
            trailingIcon = { if (query.isNotEmpty()) IconButton(onClick = { query = "" }) { Icon(Icons.Rounded.Close, tr("Clear search")) } },
            singleLine = true, shape = CircleShape,
            colors = OutlinedTextFieldDefaults.colors(
                unfocusedContainerColor = MaterialTheme.colorScheme.surfaceContainerLowest, focusedContainerColor = MaterialTheme.colorScheme.surfaceContainerLowest,
                unfocusedBorderColor = MaterialTheme.colorScheme.outlineVariant,
            ),
        )
        ChipRow(filters, filter, { filter = it }, Modifier.padding(start = 16.dp, end = 16.dp, top = 12.dp))
        Row(Modifier.fillMaxWidth().padding(horizontal = 20.dp, vertical = 10.dp)) {
            Text(tr("{0} transactions", list.size), style = MaterialTheme.typography.labelMedium, color = G.colors.muted, modifier = Modifier.weight(1f))
            val net = list.filter { it.kind != TxnKind.TRANSFER }.sumOf { it.signedPaise }
            Text(tr("Net {0}", (if (net >= 0) "+" else "") + Money.format(net)), style = MaterialTheme.typography.labelMedium, color = if (net >= 0) G.colors.positive else G.colors.muted)
        }
        if (list.isEmpty()) {
            EmptyState(Icons.Rounded.ReceiptLong, tr("Nothing here"), if (query.isNotBlank()) tr("No transactions match “{0}”.", query) else tr("Transactions from SMS and manual entries appear here."))
        } else LazyColumn(contentPadding = PaddingValues(start = 12.dp, end = 12.dp, bottom = 110.dp)) {
            grouped.forEach { (day, items) ->
                item(key = "h$day") {
                    Row(Modifier.fillMaxWidth().padding(start = 8.dp, end = 8.dp, top = 14.dp, bottom = 2.dp)) {
                        Text(Time.dayHeader(Time.startOf(day)), style = MaterialTheme.typography.labelLarge, color = G.colors.muted, modifier = Modifier.weight(1f))
                        val spent = items.filter { it.direction == Direction.DEBIT && it.kind == TxnKind.EXPENSE }.sumOf { it.amountPaise }
                        if (spent > 0) Text("- ${Money.format(spent, decimals = false)}", style = MaterialTheme.typography.labelMedium, color = G.colors.muted)
                    }
                }
                items(items, key = { it.id }) { t ->
                    TxnRow(t, cats[t.categoryId], acctMap[t.accountId], onClick = { nav.navigate("txn/${t.id}") }, showDate = false, onIconClick = { changer.open(t) }, modifier = Modifier.animateItem())
                }
            }
        }
    }
}

private fun matches(t: Txn, q: String, catName: String?, acctName: String?): Boolean {
    if (q.startsWith("#")) return t.tagList.any { it.contains(q.drop(1)) }
    val amount = Money.parse(q)
    if (amount != null && q.any { it.isDigit() } && (t.amountPaise == amount || Money.toPlainString(t.amountPaise).startsWith(q))) return true
    return (t.merchant?.lowercase()?.contains(q) == true) || t.note.lowercase().contains(q) || t.tags.contains(q) ||
        (catName?.lowercase()?.contains(q) == true) || (acctName?.lowercase()?.contains(q) == true) ||
        (t.reference?.lowercase()?.contains(q) == true)
}
