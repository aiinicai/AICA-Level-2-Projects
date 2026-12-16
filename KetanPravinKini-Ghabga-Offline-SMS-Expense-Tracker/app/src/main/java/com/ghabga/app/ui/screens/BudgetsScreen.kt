package com.ghabga.app.ui.screens

import com.ghabga.app.i18n.tr
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.MaterialTheme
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
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.PathEffect
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.navigation.NavHostController
import com.ghabga.app.data.Category
import com.ghabga.app.data.CategoryGroup
import com.ghabga.app.model.Money
import com.ghabga.app.ui.Analytics
import com.ghabga.app.ui.AppViewModel
import com.ghabga.app.ui.MoneyFlow
import com.ghabga.app.ui.components.CategoryBadge
import com.ghabga.app.ui.components.GCard
import com.ghabga.app.ui.components.MoneyField
import com.ghabga.app.ui.components.ProgressBar
import com.ghabga.app.ui.components.SectionHeader
import com.ghabga.app.ui.components.TopBar
import com.ghabga.app.ui.theme.G
import com.ghabga.app.util.Time
import java.time.LocalDate
import java.time.YearMonth

@Composable
fun BudgetsScreen(vm: AppViewModel, nav: NavHostController) {
    val settings by vm.settings.collectAsState()
    val txns by vm.txns.collectAsState()
    val categories by vm.categories.collectAsState()
    val cats by vm.categoryMap.collectAsState()
    val month = remember { Time.month() }
    val spent = remember(txns) { Analytics.totals(txns, month).spent }
    val byCat = remember(txns, cats) { Analytics.byCategory(txns, month, MoneyFlow.SPENDING, cats).associate { it.first.id to it.second } }
    val cumulative = remember(txns) { Analytics.dailyCumulative(txns) }
    var editOverall by remember { mutableStateOf(false) }
    var editCat by remember { mutableStateOf<Category?>(null) }
    val expenseCats = categories.filter { it.group == CategoryGroup.EXPENSE }
    val capped = expenseCats.filter { (it.monthlyBudgetPaise ?: 0) > 0 }.sortedByDescending { (byCat[it.id] ?: 0) * 100 / it.monthlyBudgetPaise!! }
    val uncapped = expenseCats.filter { (it.monthlyBudgetPaise ?: 0) == 0L }.sortedByDescending { byCat[it.id] ?: 0 }
    val ym = YearMonth.now()
    val day = LocalDate.now().dayOfMonth

    Column(Modifier.fillMaxSize()) {
        TopBar(tr("Budgets"), onBack = { nav.popBackStack() })
        LazyColumn(contentPadding = PaddingValues(start = 16.dp, end = 16.dp, bottom = 40.dp)) {
            item {
                val budget = settings.overallBudgetPaise ?: 0
                GCard(onClick = { editOverall = true }) {
                    Text(tr("Monthly budget · {0}", ym.month.name.lowercase().replaceFirstChar { it.uppercase() }), style = MaterialTheme.typography.labelLarge, color = G.colors.muted)
                    if (budget <= 0) {
                        Text(tr("Not set"), style = MaterialTheme.typography.headlineSmall)
                        Text(tr("Tap to set an overall monthly spending limit."), style = MaterialTheme.typography.bodySmall, color = G.colors.muted)
                    } else {
                        Row(verticalAlignment = Alignment.Bottom) {
                            Text(Money.format(spent, decimals = false), style = MaterialTheme.typography.headlineMedium)
                            Text(" / ${Money.format(budget, decimals = false)}", style = MaterialTheme.typography.bodyLarge, color = G.colors.muted, modifier = Modifier.padding(bottom = 4.dp))
                        }
                        Spacer(Modifier.height(10.dp))
                        ProgressBar(spent.toFloat() / budget, height = 12.dp)
                        Spacer(Modifier.height(10.dp))
                        val ideal = budget * day / ym.lengthOfMonth()
                        Text(
                            if (spent <= ideal) tr("{0} under where you'd ideally be by today.", Money.format(ideal - spent, decimals = false))
                            else tr("{0} ahead of pace — slow down a little.", Money.format(spent - ideal, decimals = false)),
                            style = MaterialTheme.typography.bodySmall, color = if (spent <= ideal) G.colors.positive else G.colors.warning,
                        )
                        Spacer(Modifier.height(12.dp))
                        PaceChart(cumulative, budget, ym.lengthOfMonth())
                    }
                }
            }
            if (capped.isNotEmpty()) {
                item { SectionHeader(tr("Category caps")) }
                capped.forEach { c -> item(key = c.id) { CapRow(c, byCat[c.id] ?: 0) { editCat = c } } }
            }
            item {
                SectionHeader(tr("Add a cap"))
                Text(tr("Tap a category to limit how much goes there each month."), style = MaterialTheme.typography.bodySmall, color = G.colors.muted)
                Spacer(Modifier.height(8.dp))
            }
            uncapped.forEach { c ->
                item(key = "u${c.id}") {
                    Row(Modifier.fillMaxWidth().clickable { editCat = c }.padding(vertical = 8.dp), verticalAlignment = Alignment.CenterVertically) {
                        CategoryBadge(c, 36.dp)
                        Spacer(Modifier.width(12.dp))
                        Text(c.label, Modifier.weight(1f), style = MaterialTheme.typography.bodyLarge)
                        Text(byCat[c.id]?.let { Money.format(it, decimals = false) + tr(" this month") } ?: "", style = MaterialTheme.typography.bodySmall, color = G.colors.muted)
                    }
                }
            }
        }
    }

    if (editOverall) AmountDialog(tr("Monthly budget"), settings.overallBudgetPaise, onDismiss = { editOverall = false }) { v ->
        vm.updateSettings { it.copy(overallBudgetPaise = v) }; editOverall = false
    }
    editCat?.let { c ->
        AmountDialog(tr("{0} cap", c.label), c.monthlyBudgetPaise, onDismiss = { editCat = null }) { v -> vm.setCategoryBudget(c, v); editCat = null }
    }
}

@Composable
private fun CapRow(c: Category, spent: Long, onClick: () -> Unit) {
    val cap = c.monthlyBudgetPaise!!
    GCard(Modifier.padding(bottom = 8.dp), onClick = onClick) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            CategoryBadge(c, 38.dp)
            Spacer(Modifier.width(12.dp))
            Column(Modifier.weight(1f)) {
                Row {
                    Text(c.label, style = MaterialTheme.typography.titleSmall, modifier = Modifier.weight(1f), maxLines = 1, overflow = TextOverflow.Ellipsis)
                    Text("${spent * 100 / cap}%", style = MaterialTheme.typography.titleSmall)
                }
                Spacer(Modifier.height(6.dp))
                ProgressBar(spent.toFloat() / cap)
                Spacer(Modifier.height(4.dp))
                Text(
                    tr("{0} of {1} · ", Money.format(spent, decimals = false), Money.format(cap, decimals = false)) +
                        if (spent <= cap) tr("{0} left", Money.format(cap - spent, decimals = false)) else tr("{0} over", Money.format(spent - cap, decimals = false)),
                    style = MaterialTheme.typography.bodySmall, color = if (spent > cap) MaterialTheme.colorScheme.error else G.colors.muted,
                )
            }
        }
    }
}

/** Cumulative spend line against the straight "ideal pace" diagonal. */
@Composable
private fun PaceChart(cumulative: List<Long>, budget: Long, days: Int) {
    val line = MaterialTheme.colorScheme.primary
    val ideal = G.colors.muted
    val over = MaterialTheme.colorScheme.error
    Canvas(Modifier.fillMaxWidth().height(110.dp)) {
        val maxY = maxOf(budget, cumulative.lastOrNull() ?: 0L).toFloat() * 1.05f
        fun x(d: Int) = size.width * d / days
        fun y(v: Long) = size.height - size.height * (v / maxY)
        drawLine(ideal, Offset(0f, size.height), Offset(size.width, y(budget)), 2f, pathEffect = PathEffect.dashPathEffect(floatArrayOf(10f, 8f)))
        drawLine(over.copy(alpha = 0.3f), Offset(0f, y(budget)), Offset(size.width, y(budget)), 2f)
        if (cumulative.isNotEmpty()) {
            val p = Path().apply {
                moveTo(0f, size.height)
                cumulative.forEachIndexed { i, v -> lineTo(x(i + 1), y(v)) }
            }
            drawPath(p, line, style = Stroke(5f, cap = StrokeCap.Round))
            drawCircle(line, 7f, Offset(x(cumulative.size), y(cumulative.last())))
        }
    }
    Row(Modifier.fillMaxWidth()) {
        Text(tr("Day 1"), style = MaterialTheme.typography.labelSmall, color = G.colors.muted, modifier = Modifier.weight(1f))
        Text(tr("— spent   - - ideal pace"), style = MaterialTheme.typography.labelSmall, color = G.colors.muted)
    }
}

@Composable
fun AmountDialog(title: String, current: Long?, onDismiss: () -> Unit, onSave: (Long?) -> Unit) {
    var text by remember { mutableStateOf(current?.let { Money.toPlainString(it) } ?: "") }
    AlertDialog(
        onDismissRequest = onDismiss,
        title = { Text(title) },
        text = { MoneyField(text, { text = it }, tr("Amount per month")) },
        confirmButton = { Button(onClick = { onSave(Money.parse(text)?.takeIf { it > 0 }) }) { Text(tr("Save")) } },
        dismissButton = {
            Row {
                if (current != null) TextButton(onClick = { onSave(null) }) { Text(tr("Remove"), color = MaterialTheme.colorScheme.error) }
                TextButton(onClick = onDismiss) { Text(tr("Cancel")) }
            }
        },
    )
}
