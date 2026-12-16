package com.ghabga.app.ui.screens

import com.ghabga.app.i18n.lc
import com.ghabga.app.i18n.tr
import androidx.compose.animation.core.animateFloat
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.material.icons.rounded.AutoAwesome
import androidx.compose.material.icons.rounded.AccountBalance
import androidx.compose.material.icons.rounded.WorkspacePremium
import com.ghabga.app.ui.components.idleWiggle
import com.ghabga.app.ui.components.popIn

import androidx.compose.material.icons.rounded.Fastfood

import androidx.compose.foundation.layout.Box

import androidx.compose.ui.draw.clip

import androidx.compose.foundation.background

import androidx.compose.material.icons.rounded.AutoStories

import androidx.compose.foundation.clickable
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
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.rounded.KeyboardArrowLeft
import androidx.compose.material.icons.automirrored.rounded.KeyboardArrowRight
import androidx.compose.material.icons.automirrored.rounded.TrendingDown
import androidx.compose.material.icons.automirrored.rounded.TrendingUp
import androidx.compose.material.icons.rounded.Insights
import androidx.compose.material.icons.rounded.Sell
import androidx.compose.material.icons.rounded.Storefront
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.navigation.NavHostController
import com.ghabga.app.model.Money
import com.ghabga.app.ui.Analytics
import com.ghabga.app.ui.AppViewModel
import com.ghabga.app.ui.MoneyFlow
import com.ghabga.app.ui.components.BarChart
import com.ghabga.app.ui.components.CategoryBadge
import com.ghabga.app.ui.components.ChipRow
import com.ghabga.app.ui.components.Donut
import com.ghabga.app.ui.components.EmptyState
import com.ghabga.app.ui.components.GCard
import com.ghabga.app.ui.components.IconBadge
import com.ghabga.app.ui.components.LegendItem
import com.ghabga.app.ui.components.PillTabs
import com.ghabga.app.ui.components.ProgressBar
import com.ghabga.app.ui.components.SectionHeader
import com.ghabga.app.ui.components.Tag
import com.ghabga.app.ui.components.TopBar
import com.ghabga.app.ui.theme.G
import com.ghabga.app.util.Period
import com.ghabga.app.util.Time

@Composable
fun InsightsScreen(vm: AppViewModel, nav: NavHostController) {
    val txns by vm.txns.collectAsState()
    val cats by vm.categoryMap.collectAsState()
    val settings by vm.settings.collectAsState()
    var periodIdx by rememberSaveable { mutableIntStateOf(2) }
    var flowIdx by rememberSaveable { mutableIntStateOf(0) }
    var offset by rememberSaveable { mutableIntStateOf(0) }
    val period = Period.entries[periodIdx]
    val flow = MoneyFlow.entries[flowIdx]
    val range = remember(period, offset) { Time.period(period, offset) }
    val prev = remember(period, offset) { Time.period(period, offset + 1) }

    val byCat = remember(txns, cats, range, flow) { Analytics.byCategory(txns, range, flow, cats) }
    val total = byCat.sumOf { it.second }
    val prevTotal = remember(txns, cats, prev, flow) { Analytics.byCategory(txns, prev, flow, cats).sumOf { it.second } }
    val trendCount = if (period == Period.DAY) 7 else 6
    val trend = remember(txns, period, flow) { Analytics.trend(txns, period, flow, trendCount) }
    var selectedBar by remember(period, flow) { mutableStateOf(trendCount - 1) }
    val merchants = remember(txns, range) { Analytics.byMerchant(txns, range) }
    val tags = remember(txns, range) { Analytics.byTag(txns, range) }
    val tips = remember(txns, cats, settings.overallBudgetPaise) { Analytics.tips(txns, cats, settings.overallBudgetPaise) }
    val food = remember(txns, cats) { Analytics.foodHabits(txns, cats) }
    val orders by vm.orders.collectAsState()
    val orderHabits = remember(orders) { Analytics.orderHabits(orders) }

    val health by vm.health.collectAsState()
    val memberships by vm.memberships.collectAsState()
    androidx.compose.foundation.layout.Box(Modifier.fillMaxSize()) {
    LazyColumn(Modifier.fillMaxSize(), contentPadding = PaddingValues(start = 16.dp, end = 16.dp, bottom = 170.dp)) {
        item {
            TopBar(tr("Insights"))
            PillTabs(Period.entries.map { it.label }, periodIdx, { periodIdx = it; offset = 0 })
            Spacer(Modifier.height(10.dp))
            ChipRow(MoneyFlow.entries.map { it.label }, flowIdx, { flowIdx = it })
        }
        item {
            Spacer(Modifier.height(12.dp))
            GCard {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Text(tr("Your {0}", flow.label.lc()), style = MaterialTheme.typography.titleMedium, modifier = Modifier.weight(1f))
                    IconButton(onClick = { offset++ }) { Icon(Icons.AutoMirrored.Rounded.KeyboardArrowLeft, tr("Previous period")) }
                    Text(Time.periodLabel(period, offset), style = MaterialTheme.typography.labelLarge)
                    IconButton(onClick = { if (offset > 0) offset-- }, enabled = offset > 0) { Icon(Icons.AutoMirrored.Rounded.KeyboardArrowRight, tr("Next period")) }
                }
                if (total == 0L) {
                    EmptyState(Icons.Rounded.Insights, tr("No {0} here", flow.label.lc()), tr("Try another period or tab."))
                } else {
                    val top = byCat.take(6)
                    val rest = byCat.drop(6).sumOf { it.second }
                    Donut(
                        top.map { Color(it.first.colorArgb) to it.second } + if (rest > 0) listOf(G.colors.muted to rest) else emptyList(),
                        Modifier.fillMaxWidth().height(210.dp).padding(vertical = 12.dp), stroke = 24.dp,
                    ) {
                        Column(horizontalAlignment = Alignment.CenterHorizontally) {
                            Text(Money.format(total, decimals = false), style = MaterialTheme.typography.headlineSmall)
                            Text(tr("Total {0}", flow.label.lc()), style = MaterialTheme.typography.labelSmall, color = G.colors.muted)
                        }
                    }
                    top.chunked(2).forEach { row ->
                        Row(horizontalArrangement = Arrangement.spacedBy(16.dp)) {
                            row.forEach { (c, v) -> LegendItem(Color(c.colorArgb), c.label, "${v * 100 / total}%", Modifier.weight(1f)) }
                            if (row.size == 1) Spacer(Modifier.weight(1f))
                        }
                    }
                }
            }
        }
        // vs previous
        if (total > 0 || prevTotal > 0) item {
            Spacer(Modifier.height(12.dp))
            val diff = total - prevTotal
            val pct = if (prevTotal > 0) (kotlin.math.abs(diff) * 100 / prevTotal) else 100
            val up = diff >= 0
            val good = if (flow == MoneyFlow.SPENDING) !up else up
            GCard(color = (if (good) G.colors.positive else G.colors.warning).copy(alpha = 0.1f)) {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    IconBadge(if (up) Icons.AutoMirrored.Rounded.TrendingUp else Icons.AutoMirrored.Rounded.TrendingDown, if (good) G.colors.positive else G.colors.warning, 38.dp)
                    Spacer(Modifier.width(12.dp))
                    Column {
                        Text(tr(if (up) "Up {0}% vs previous {1}" else "Down {0}% vs previous {1}", pct, period.label.lc()), style = MaterialTheme.typography.titleSmall)
                        Text("${Money.format(prevTotal, decimals = false)} → ${Money.format(total, decimals = false)}", style = MaterialTheme.typography.bodySmall, color = G.colors.muted)
                    }
                }
            }
        }
        item {
            SectionHeader(tr("{0} trend", flow.label))
            GCard {
                BarChart(trend, selectedBar, onSelect = { selectedBar = it })
                Text(
                    "${trend.getOrNull(selectedBar)?.first ?: ""}: ${Money.format(trend.getOrNull(selectedBar)?.second ?: 0, decimals = false)} · average ${Money.format(trend.sumOf { it.second } / trend.size.coerceAtLeast(1), decimals = false)}",
                    style = MaterialTheme.typography.bodySmall, color = G.colors.muted, modifier = Modifier.padding(top = 8.dp),
                )
            }
        }
        if (byCat.isNotEmpty()) item {
            SectionHeader(tr("By category"))
            GCard(padding = PaddingValues(horizontal = 12.dp, vertical = 6.dp)) {
                byCat.forEach { (c, v) ->
                    Row(Modifier.fillMaxWidth().clickable { nav.navigate("activity?cat=${c.id}") }.padding(vertical = 10.dp), verticalAlignment = Alignment.CenterVertically) {
                        CategoryBadge(c, 38.dp)
                        Spacer(Modifier.width(12.dp))
                        Column(Modifier.weight(1f)) {
                            Row {
                                Text(c.label, style = MaterialTheme.typography.titleSmall, modifier = Modifier.weight(1f), maxLines = 1, overflow = TextOverflow.Ellipsis)
                                Text(Money.format(v, decimals = false), style = MaterialTheme.typography.titleSmall)
                            }
                            Spacer(Modifier.height(6.dp))
                            val cap = c.monthlyBudgetPaise
                            if (flow == MoneyFlow.SPENDING && period == com.ghabga.app.util.Period.MONTH && cap != null && cap > 0) {
                                ProgressBar(v.toFloat() / cap, height = 6.dp)
                                Text(tr("{0}% of {1} cap", v * 100 / cap, Money.format(cap, decimals = false)), style = MaterialTheme.typography.labelSmall, color = G.colors.muted, modifier = Modifier.padding(top = 2.dp))
                            } else ProgressBar(v.toFloat() / total, height = 6.dp, color = Color(c.colorArgb))
                        }
                    }
                }
            }
        }
        if (flow == MoneyFlow.SPENDING && merchants.isNotEmpty()) item {
            SectionHeader(tr("Top merchants"))
            GCard(padding = PaddingValues(horizontal = 12.dp, vertical = 6.dp)) {
                merchants.forEach { (m, v) ->
                    Row(Modifier.fillMaxWidth().clickable { nav.navigate("activity?q=" + android.net.Uri.encode(m)) }.padding(vertical = 10.dp), verticalAlignment = Alignment.CenterVertically) {
                        IconBadge(Icons.Rounded.Storefront, MaterialTheme.colorScheme.primary, 34.dp)
                        Spacer(Modifier.width(12.dp))
                        Text(m, style = MaterialTheme.typography.bodyLarge, modifier = Modifier.weight(1f), maxLines = 1, overflow = TextOverflow.Ellipsis)
                        Text(Money.format(v, decimals = false), style = MaterialTheme.typography.titleSmall)
                    }
                }
            }
        }
        if (flow == MoneyFlow.SPENDING && tags.isNotEmpty()) item {
            SectionHeader(tr("By tag (trips, events, purposes)"))
            GCard(padding = PaddingValues(horizontal = 12.dp, vertical = 6.dp)) {
                tags.forEach { (t, v) ->
                    Row(Modifier.fillMaxWidth().clickable { nav.navigate("activity?q=" + android.net.Uri.encode("#" + t)) }.padding(vertical = 10.dp), verticalAlignment = Alignment.CenterVertically) {
                        Icon(Icons.Rounded.Sell, null, Modifier.size(18.dp), tint = MaterialTheme.colorScheme.primary)
                        Spacer(Modifier.width(10.dp))
                        Tag(t)
                        Spacer(Modifier.weight(1f))
                        Text(Money.format(v, decimals = false), style = MaterialTheme.typography.titleSmall)
                    }
                }
            }
        }
        if (flow == MoneyFlow.SPENDING && food != null) item {
            SectionHeader(tr("Food habits · last 90 days"))
            FoodHabitsCard(food) { nav.navigate("activity?q=" + android.net.Uri.encode(it)) }
        }
        if (flow == MoneyFlow.SPENDING) item {
            if (settings.readOrders && orderHabits != null) {
                SectionHeader(tr("What you order"), tr("Manage"), { nav.navigate("order_access") })
                OrderHabitsCard(orderHabits)
            } else {
                Spacer(Modifier.height(12.dp))
                GCard(color = MaterialTheme.colorScheme.primaryContainer, onClick = { nav.navigate("order_access") }) {
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Icon(Icons.Rounded.Fastfood, null, tint = MaterialTheme.colorScheme.onPrimaryContainer, modifier = Modifier.popIn())
                        Spacer(Modifier.width(12.dp))
                        Column(Modifier.weight(1f)) {
                            Text(tr("See what you order, not just what you pay"), style = MaterialTheme.typography.titleSmall)
                            Text(if (settings.readOrders) tr("Waiting for your first order notification from Swiggy, Zomato, Blinkit, Amazon…")
                                else tr("Allow Ghabga to read order notifications from Swiggy, Zomato, Blinkit, Amazon, Flipkart, Meesho…"),
                                style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onPrimaryContainer.copy(alpha = 0.8f))
                        }
                    }
                }
            }
        }
        item {
            SectionHeader(tr("Memberships: cost vs benefit"), tr("Open"), { nav.navigate("value") })
            GCard(onClick = { nav.navigate("value") }) {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Icon(Icons.Rounded.WorkspacePremium, null, tint = MaterialTheme.colorScheme.primary, modifier = Modifier.idleWiggle(3))
                    Spacer(Modifier.width(12.dp))
                    Column(Modifier.weight(1f)) {
                        Text(if (memberships.isEmpty()) tr("Is Swiggy One / Zomato Gold / Uber One worth it?") else tr("{0} memberships found", memberships.distinctBy { it.plan + it.name }.size),
                            style = MaterialTheme.typography.titleSmall)
                        Text(tr("Cost over 1–12 months vs what you actually saved, plus Uber Black vs Go"), style = MaterialTheme.typography.bodySmall, color = G.colors.muted)
                    }
                }
            }
        }
        if (health.isNotEmpty()) item {
            SectionHeader(tr("Bank account health"), tr("See all"), { nav.navigate("health") })
            GCard(onClick = { nav.navigate("health") }) {
                health.take(3).forEach { h ->
                    Row(Modifier.padding(vertical = 4.dp), verticalAlignment = Alignment.CenterVertically) {
                        Icon(Icons.Rounded.AccountBalance, null, tint = if (h.status.severity >= 4) MaterialTheme.colorScheme.error else G.colors.muted, modifier = Modifier.size(20.dp))
                        Spacer(Modifier.width(10.dp))
                        Text(h.title, style = MaterialTheme.typography.bodyMedium, modifier = Modifier.weight(1f), maxLines = 1)
                        Text(h.status.label, style = MaterialTheme.typography.labelMedium, color = if (h.status.severity >= 4) MaterialTheme.colorScheme.error else G.colors.muted)
                    }
                }
            }
        }
        if (settings.monthlyStory) item {
            Spacer(Modifier.height(12.dp))
            GCard(onClick = { nav.navigate("story") }) {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Icon(Icons.Rounded.AutoStories, null, tint = MaterialTheme.colorScheme.primary)
                    Spacer(Modifier.width(12.dp))
                    Column(Modifier.weight(1f)) {
                        Text(tr("Monthly money story"), style = MaterialTheme.typography.titleSmall)
                        Text(tr("Your last cycle, animated"), style = MaterialTheme.typography.bodySmall, color = G.colors.muted)
                    }
                }
            }
        }
        if (tips.isNotEmpty()) {
            item { SectionHeader(tr("Tips for you")) }
            tips.forEach { t -> item { TipCard(t); Spacer(Modifier.height(8.dp)) } }
        }
    }
        QuickSummaryFab(Modifier.align(Alignment.BottomEnd).padding(end = 16.dp, bottom = 100.dp)) { nav.navigate("summary") }
    }
}

/** Floating "Quick summary" button with a breathing glow and a sparkle that wiggles. */
@Composable
private fun QuickSummaryFab(modifier: Modifier, onClick: () -> Unit) {
    val reduce = com.ghabga.app.ui.theme.LocalReduceMotion.current
    val t = androidx.compose.animation.core.rememberInfiniteTransition(label = "fab")
    val glow by t.animateFloat(0f, 1f, androidx.compose.animation.core.infiniteRepeatable(androidx.compose.animation.core.tween(1600), androidx.compose.animation.core.RepeatMode.Reverse), label = "glow")
    val g = if (reduce) 0f else glow
    androidx.compose.foundation.layout.Box(modifier, contentAlignment = Alignment.Center) {
        androidx.compose.foundation.layout.Box(
            Modifier.matchParentSize().graphicsLayer { scaleX = 1f + 0.12f * g; scaleY = 1f + 0.25f * g; alpha = 0.45f * (1f - g) }
                .clip(androidx.compose.foundation.shape.CircleShape).background(G.colors.accent),
        )
        androidx.compose.material3.ExtendedFloatingActionButton(
            onClick = onClick, containerColor = G.colors.hero, contentColor = androidx.compose.ui.graphics.Color.White,
            modifier = Modifier.popIn(),
            icon = { Icon(Icons.Rounded.AutoAwesome, null, modifier = Modifier.idleWiggle(11)) },
            text = { Text(tr("Quick summary")) },
        )
    }
}


@Composable
private fun FoodHabitsCard(f: Analytics.FoodHabits, onPlace: (String) -> Unit) {
    GCard {
        Row(Modifier.fillMaxWidth()) {
            FoodStat(tr("Orders"), "${f.orders}", Modifier.weight(1f))
            FoodStat(tr("Per week"), "%.1f".format(f.perWeek), Modifier.weight(1f))
            FoodStat(tr("Avg order"), Money.format(f.avgOrder, decimals = false), Modifier.weight(1f))
            FoodStat(tr("Delivery"), "${f.deliveryShare}%", Modifier.weight(1f))
        }
        Spacer(Modifier.height(14.dp))
        Text(tr("When you eat out / order in"), style = MaterialTheme.typography.labelMedium, color = G.colors.muted)
        val max = f.slots.maxOf { it.second }.coerceAtLeast(1)
        val grow = remember { androidx.compose.animation.core.Animatable(0f) }
        androidx.compose.runtime.LaunchedEffect(f) { grow.snapTo(0f); grow.animateTo(1f, androidx.compose.animation.core.tween(900)) }
        Row(Modifier.fillMaxWidth().height(110.dp).padding(top = 8.dp), horizontalArrangement = Arrangement.spacedBy(10.dp), verticalAlignment = Alignment.Bottom) {
            f.slots.forEach { (name, n) ->
                Column(Modifier.weight(1f), horizontalAlignment = Alignment.CenterHorizontally) {
                    Text("$n", style = MaterialTheme.typography.labelSmall)
                    Box(
                        Modifier.fillMaxWidth().height((70f * n / max * grow.value).coerceAtLeast(3f).dp).clip(MaterialTheme.shapes.small)
                            .background(if (name == f.peakSlot) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.primary.copy(alpha = 0.3f)),
                    )
                    Text(name.substringBefore(' '), style = MaterialTheme.typography.labelSmall, color = G.colors.muted, maxLines = 1)
                }
            }
        }
        if (f.topPlaces.isNotEmpty()) {
            Spacer(Modifier.height(12.dp))
            Text(tr("Favourite places"), style = MaterialTheme.typography.labelMedium, color = G.colors.muted)
            f.topPlaces.take(3).forEach { (m, v) ->
                Row(Modifier.fillMaxWidth().clickable { onPlace(m) }.padding(vertical = 6.dp), verticalAlignment = Alignment.CenterVertically) {
                    Text(m, style = MaterialTheme.typography.bodyMedium, modifier = Modifier.weight(1f), maxLines = 1)
                    Text(Money.format(v, decimals = false), style = MaterialTheme.typography.titleSmall)
                }
            }
        }
        Spacer(Modifier.height(10.dp))
        Text(f.insight, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.primary)
        Text(tr("Based on food payments in your SMS. Ghabga can't see what was ordered inside other apps."), style = MaterialTheme.typography.labelSmall, color = G.colors.muted, modifier = Modifier.padding(top = 6.dp))
    }
}

@Composable
private fun FoodStat(label: String, value: String, modifier: Modifier) {
    Column(modifier) {
        Text(value, style = MaterialTheme.typography.titleMedium, maxLines = 1)
        Text(label, style = MaterialTheme.typography.labelSmall, color = G.colors.muted)
    }
}

@Composable
private fun OrderHabitsCard(h: Analytics.OrderHabits) {
    GCard {
        Row(Modifier.fillMaxWidth()) {
            FoodStat(tr("Orders"), "${h.total}", Modifier.weight(1f))
            h.byKind.take(3).forEach { (k, n) ->
                FoodStat(when (k) { "FOOD" -> tr("Food"); "GROCERY" -> tr("Grocery"); else -> tr("Shopping") }, "$n", Modifier.weight(1f))
            }
        }
        if (h.topDishes.isNotEmpty()) {
            Spacer(Modifier.height(12.dp))
            Text(tr("Favourite dishes"), style = MaterialTheme.typography.labelMedium, color = G.colors.muted)
            val max = h.topDishes.maxOf { it.second }.coerceAtLeast(1)
            h.topDishes.forEachIndexed { i, (d, n) ->
                val grow = remember { androidx.compose.animation.core.Animatable(0f) }
                androidx.compose.runtime.LaunchedEffect(h) { kotlinx.coroutines.delay(i * 90L); grow.animateTo(n.toFloat() / max, androidx.compose.animation.core.tween(700)) }
                Row(Modifier.fillMaxWidth().padding(vertical = 4.dp), verticalAlignment = Alignment.CenterVertically) {
                    Text(d, style = MaterialTheme.typography.bodyMedium, modifier = Modifier.width(130.dp), maxLines = 1)
                    Box(Modifier.weight(1f).height(10.dp).clip(MaterialTheme.shapes.small).background(G.colors.track)) {
                        Box(Modifier.fillMaxWidth(grow.value.coerceIn(0.02f, 1f)).height(10.dp).clip(MaterialTheme.shapes.small).background(MaterialTheme.colorScheme.primary))
                    }
                    Text("  ×$n", style = MaterialTheme.typography.labelMedium)
                }
            }
        }
        if (h.topStores.isNotEmpty()) {
            Spacer(Modifier.height(10.dp))
            Text(tr("Most ordered from"), style = MaterialTheme.typography.labelMedium, color = G.colors.muted)
            Text(h.topStores.joinToString(" · ") { "${it.first} (${it.second})" }, style = MaterialTheme.typography.bodyMedium)
        }
        if (h.recentItems.isNotEmpty()) {
            Spacer(Modifier.height(10.dp))
            Text(tr("Recent grocery & shopping"), style = MaterialTheme.typography.labelMedium, color = G.colors.muted)
            h.recentItems.forEach { Text("• $it", style = MaterialTheme.typography.bodySmall, maxLines = 1) }
        }
        h.peakHour?.let {
            Spacer(Modifier.height(8.dp))
            val label = java.time.LocalTime.of(it, 0).format(java.time.format.DateTimeFormatter.ofPattern("h a"))
            Text(tr("You order most around {0}", label), style = MaterialTheme.typography.labelLarge, color = MaterialTheme.colorScheme.primary)
        }
        Spacer(Modifier.height(6.dp))
        Text(h.insight, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.primary)
    }
}
