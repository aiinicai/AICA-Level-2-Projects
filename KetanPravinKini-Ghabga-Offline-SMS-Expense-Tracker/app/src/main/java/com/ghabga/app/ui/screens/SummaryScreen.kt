package com.ghabga.app.ui.screens

import com.ghabga.app.i18n.tr
import androidx.compose.animation.core.LinearEasing
import androidx.compose.animation.core.RepeatMode
import androidx.compose.animation.core.animateFloat
import androidx.compose.animation.core.infiniteRepeatable
import androidx.compose.animation.core.rememberInfiniteTransition
import androidx.compose.animation.core.tween
import androidx.compose.foundation.background
import androidx.compose.foundation.basicMarquee
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxScope
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.pager.HorizontalPager
import androidx.compose.foundation.pager.rememberPagerState
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.AccountBalance
import androidx.compose.material.icons.rounded.AutoAwesome
import androidx.compose.material.icons.rounded.Close
import androidx.compose.material.icons.rounded.EmojiEvents
import androidx.compose.material.icons.rounded.Fastfood
import androidx.compose.material.icons.rounded.Insights
import androidx.compose.material.icons.rounded.ReceiptLong
import androidx.compose.material.icons.rounded.Savings
import androidx.compose.material.icons.rounded.TrendingDown
import androidx.compose.material.icons.rounded.TrendingUp
import androidx.compose.material.icons.rounded.WorkspacePremium
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.remember
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.navigation.NavHostController
import com.ghabga.app.model.Money
import com.ghabga.app.ui.AppViewModel
import com.ghabga.app.ui.MembershipValue
import com.ghabga.app.ui.Summary
import com.ghabga.app.ui.Tip
import com.ghabga.app.ui.components.FlipTile
import com.ghabga.app.ui.components.RollingText
import com.ghabga.app.ui.components.StepIndicator
import com.ghabga.app.ui.components.appear
import com.ghabga.app.ui.components.floating
import com.ghabga.app.ui.components.idleWiggle
import com.ghabga.app.ui.components.shine
import com.ghabga.app.ui.components.tiltOnTouch
import com.ghabga.app.ui.goTab
import com.ghabga.app.ui.theme.G
import com.ghabga.app.ui.theme.LocalReduceMotion
import com.ghabga.app.util.Time
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import androidx.compose.foundation.clickable

/** Quick summary: last 7 days as flip tiles, a ticker of where the money went, and numbered tips. */
@Composable
fun SummaryScreen(vm: AppViewModel, nav: NavHostController) {
    val txns by vm.txns.collectAsState()
    val cats by vm.categoryMap.collectAsState()
    val bills by vm.bills.collectAsState()
    val orders by vm.orders.collectAsState()
    val health by vm.health.collectAsState()
    val memberships by vm.memberships.collectAsState()
    val settings by vm.settings.collectAsState()
    val sum = remember(txns, cats, bills, orders, health, memberships) {
        Summary.build(txns, cats, bills, orders, health, memberships, settings.overallBudgetPaise)
    }
    LaunchedEffect(Unit) { vm.markSummarySeen() }
    val hidden = settings.hideBalances
    fun amt(v: Long) = if (hidden) Money.hidden() else Money.format(v, decimals = false)

    // Slowly drifting backdrop
    val t = rememberInfiniteTransition(label = "bg")
    val drift by t.animateFloat(0f, 1f, infiniteRepeatable(tween(9000, easing = LinearEasing), RepeatMode.Reverse), label = "drift")
    val hero = G.colors.hero
    val deep = G.colors.heroDeep
    val accent = G.colors.accent

    Box(
        Modifier.fillMaxSize().background(
            Brush.linearGradient(listOf(deep, hero, deep), start = androidx.compose.ui.geometry.Offset(0f, 1200f * drift), end = androidx.compose.ui.geometry.Offset(1400f, 2400f - 1200f * drift)),
        ),
    ) {
        Column(Modifier.fillMaxSize().statusBarsPadding().navigationBarsPadding().verticalScroll(rememberScrollState()).padding(horizontal = 16.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically, modifier = Modifier.padding(top = 8.dp)) {
                Column(Modifier.weight(1f)) {
                    Text(tr("Your week at a glance"), style = MaterialTheme.typography.headlineSmall, color = Color.White, fontWeight = FontWeight.SemiBold)
                    Text(tr("{0} – {1} · tap a tile to flip it", Time.short(sum.range.from), Time.short(sum.range.to)), style = MaterialTheme.typography.bodySmall, color = Color.White.copy(alpha = 0.7f))
                }
                IconButton(onClick = { nav.popBackStack() }) { Icon(Icons.Rounded.Close, tr("Close"), tint = Color.White) }
            }
            Spacer(Modifier.height(14.dp))

            // Hero: spent in 7 days with a rolling odometer and change vs last week
            Column(
                Modifier.fillMaxWidth().appear(0).tiltOnTouch(RoundedCornerShape(28.dp), 9f).clip(RoundedCornerShape(28.dp))
                    .background(Color.White.copy(alpha = 0.10f)).shine().padding(20.dp),
            ) {
                Text(tr("Spent in the last 7 days"), style = MaterialTheme.typography.labelLarge, color = Color.White.copy(alpha = 0.8f))
                RollingText(amt(sum.spent), MaterialTheme.typography.displaySmall.copy(fontWeight = FontWeight.Bold), Color.White, Modifier.padding(vertical = 4.dp))
                sum.change?.let { c ->
                    val up = c > 0
                    Row(verticalAlignment = Alignment.CenterVertically, modifier = Modifier.clip(CircleShape).background((if (up) Color(0xFFFF8A80) else Color(0xFFB9F6CA)).copy(alpha = 0.22f)).padding(horizontal = 10.dp, vertical = 4.dp)) {
                        Icon(if (up) Icons.Rounded.TrendingUp else Icons.Rounded.TrendingDown, null, Modifier.size(16.dp).idleWiggle(c), tint = Color.White)
                        Spacer(Modifier.width(4.dp))
                        Text(tr("{0}% vs previous 7 days", (if (up) "+" else "") + c), style = MaterialTheme.typography.labelMedium, color = Color.White)
                    }
                }
                Text(tr("About {0} a day · {1} transactions", amt(sum.dailyAvg), sum.txnCount), style = MaterialTheme.typography.bodySmall, color = Color.White.copy(alpha = 0.7f), modifier = Modifier.padding(top = 8.dp))
            }

            // Ticker of where the money went
            if (sum.topMerchants.isNotEmpty()) {
                Spacer(Modifier.height(12.dp))
                Text(
                    sum.topMerchants.joinToString("     •     ") { (m, v) -> "$m  ${amt(v)}" },
                    style = MaterialTheme.typography.labelLarge, color = Color.White.copy(alpha = 0.85f), maxLines = 1,
                    modifier = Modifier.fillMaxWidth().clip(CircleShape).background(Color.Black.copy(alpha = 0.18f)).padding(vertical = 8.dp)
                        .basicMarquee(iterations = Int.MAX_VALUE, velocity = 40.dp),
                )
            }

            Spacer(Modifier.height(14.dp))
            val tiles = buildTiles(sum, ::amt, onHealth = { nav.navigate("health") }, onValue = { nav.navigate("value") }, onBills = { nav.navigate("bills") })
            tiles.chunked(2).forEachIndexed { row, pair ->
                Row(horizontalArrangement = Arrangement.spacedBy(12.dp), modifier = Modifier.padding(bottom = 12.dp)) {
                    pair.forEachIndexed { col, tile ->
                        val i = row * 2 + col
                        SummaryTile(tile, i, Modifier.weight(1f))
                    }
                    if (pair.size == 1) Spacer(Modifier.weight(1f))
                }
            }

            if (sum.tips.isNotEmpty()) {
                Spacer(Modifier.height(6.dp))
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Icon(Icons.Rounded.AutoAwesome, null, tint = accent, modifier = Modifier.idleWiggle(7))
                    Spacer(Modifier.width(6.dp))
                    Text(tr("Tips for you"), style = MaterialTheme.typography.titleMedium, color = Color.White)
                }
                Spacer(Modifier.height(10.dp))
                TipsCarousel(sum.tips)
            }

            Spacer(Modifier.height(18.dp))
            Button(
                onClick = { nav.popBackStack(); nav.goTab("insights") },
                colors = ButtonDefaults.buttonColors(containerColor = Color.White, contentColor = deep),
                modifier = Modifier.fillMaxWidth().appear(9),
            ) { Icon(Icons.Rounded.Insights, null); Spacer(Modifier.width(8.dp)); Text(tr("See full insights")) }
            Spacer(Modifier.height(24.dp))
        }
    }
}

private class TileData(
    val icon: ImageVector, val tint: Color, val label: String, val value: String, val sub: String,
    val backTitle: String, val back: List<Pair<String, String>>, val action: Pair<String, () -> Unit>? = null,
)

private fun buildTiles(s: Summary, amt: (Long) -> String, onHealth: () -> Unit, onValue: () -> Unit, onBills: () -> Unit): List<TileData> {
    val out = ArrayList<TileData>()
    out += TileData(Icons.Rounded.Savings, Color(0xFF7BE0AD), tr("Income (7 days)"), amt(s.income),
        s.savingsRate?.let { tr("Saving {0}% this month", it) } ?: tr("This month {0}", amt(s.monthIncome)),
        tr("This month"), listOf(tr("Income") to amt(s.monthIncome), tr("Spent") to amt(s.monthSpent), tr("Kept") to amt(s.monthIncome - s.monthSpent)))
    s.topCategories.firstOrNull()?.let { (c, v) ->
        out += TileData(Icons.Rounded.EmojiEvents, Color(c.colorArgb), tr("Top category"), c.label, amt(v),
            tr("Top 3 this week"), s.topCategories.map { it.first.label to amt(it.second) })
    }
    s.biggest?.let { b ->
        out += TileData(Icons.Rounded.ReceiptLong, Color(0xFFFFB74D), tr("Biggest spend"), amt(b.amountPaise), b.merchant ?: tr("Unknown"),
            tr("Details"), listOf(tr("When") to Time.short(b.timestamp), tr("Where") to (b.merchant ?: "—"), tr("Channel") to b.channel.name.lowercase().replaceFirstChar { it.uppercase() }))
    }
    out += TileData(Icons.Rounded.Fastfood, Color(0xFFFF8A65), tr("Food orders"), "${s.foodOrders}", amt(s.foodSpend),
        tr("Food this week"), listOf(tr("Orders") to "${s.foodOrders}", tr("Spent") to amt(s.foodSpend), tr("Per order") to if (s.foodOrders > 0) amt(s.foodSpend / s.foodOrders) else "—"))
    out += TileData(Icons.Rounded.ReceiptLong, Color(0xFF90CAF9), tr("Bills due soon"), "${s.upcomingBills.size}",
        if (s.upcomingBills.isEmpty()) tr("Nothing in 10 days") else amt(s.upcomingBills.sumOf { it.amountPaise ?: 0 }),
        tr("Next 10 days"), s.upcomingBills.take(3).map { it.provider to (it.dueDate?.let { d -> Time.relativeDue(d) } ?: "") }.ifEmpty { listOf(tr("All clear") to "") }, tr("Bills") to onBills)
    val issues = s.health.filter { it.status != com.ghabga.app.ui.AccountHealth.Status.QUIET }
    out += TileData(Icons.Rounded.AccountBalance, if (issues.isEmpty()) Color(0xFF7BE0AD) else Color(0xFFFFD54F), tr("Bank accounts"),
        if (issues.isEmpty()) tr("All active") else tr("{0} to check", issues.size), issues.firstOrNull()?.let { "${it.title}: ${it.status.label}" } ?: tr("No dormant / KYC alerts"),
        tr("Account health"), s.health.take(3).map { it.title to it.status.label }.ifEmpty { listOf(tr("Everything looks fine") to "") }, tr("Details") to onHealth)
    val worth = s.memberships.count { it.verdict == MembershipValue.Verdict.WORTH }
    out += TileData(Icons.Rounded.WorkspacePremium, Color(0xFFCE93D8), tr("Memberships"),
        if (s.memberships.isEmpty()) tr("None found") else tr("{0} of {1} worth it", worth, s.memberships.size), tr("Cost vs benefit, 3 months"),
        tr("Last 3 months"), s.memberships.take(3).map { it.name to it.verdict.label }.ifEmpty { listOf(tr("Add Swiggy One, Prime…") to "") }, tr("Open") to onValue)
    return out
}

@Composable
private fun SummaryTile(d: TileData, index: Int, modifier: Modifier) {
    val shape = RoundedCornerShape(22.dp)
    FlipTile(
        modifier.height(150.dp).appear(index + 1).floating(index).tiltOnTouch(shape, 10f),
        front = {
            Column(Modifier.matchParentSize().clip(shape).background(Color.White.copy(alpha = 0.12f)).padding(14.dp)) {
                Box(Modifier.size(34.dp).idleWiggle(index * 13).clip(RoundedCornerShape(11.dp)).background(d.tint.copy(alpha = 0.25f)), contentAlignment = Alignment.Center) {
                    Icon(d.icon, null, tint = d.tint, modifier = Modifier.size(20.dp))
                }
                Spacer(Modifier.weight(1f))
                Text(d.label, style = MaterialTheme.typography.labelMedium, color = Color.White.copy(alpha = 0.75f), maxLines = 1)
                RollingText(d.value, MaterialTheme.typography.titleLarge.copy(fontWeight = FontWeight.Bold), Color.White, delayMs = 250L + index * 90)
                Text(d.sub, style = MaterialTheme.typography.bodySmall, color = Color.White.copy(alpha = 0.7f), maxLines = 1, overflow = TextOverflow.Ellipsis)
            }
        },
        back = {
            Column(Modifier.matchParentSize().clip(shape).background(Color.White.copy(alpha = 0.92f)).padding(14.dp)) {
                Text(d.backTitle, style = MaterialTheme.typography.labelLarge, color = Color.Black.copy(alpha = 0.6f))
                Spacer(Modifier.height(6.dp))
                d.back.forEach { (k, v) ->
                    Row(Modifier.padding(vertical = 2.dp)) {
                        Text(k, style = MaterialTheme.typography.bodySmall, color = Color.Black.copy(alpha = 0.85f), modifier = Modifier.weight(1f), maxLines = 1, overflow = TextOverflow.Ellipsis)
                        Text(v, style = MaterialTheme.typography.bodySmall, color = Color.Black, fontWeight = FontWeight.SemiBold, maxLines = 1)
                    }
                }
                Spacer(Modifier.weight(1f))
                d.action?.let { (label, go) ->
                    Text("$label  ›", style = MaterialTheme.typography.labelLarge, color = G.colors.hero,
                        modifier = Modifier.clip(CircleShape).clickable(onClick = go).padding(vertical = 4.dp))
                }
            }
        },
    )
}


/** Numbered tip slides (01–06) that advance on their own, with a step indicator you can tap. */
@Composable
private fun TipsCarousel(tips: List<Tip>) {
    val pager = rememberPagerState { tips.size }
    val reduce = LocalReduceMotion.current
    LaunchedEffect(pager.currentPage, tips.size) {
        if (reduce || tips.size < 2) return@LaunchedEffect
        delay(5200)
        pager.animateScrollToPage((pager.currentPage + 1) % tips.size)
    }
    HorizontalPager(pager, pageSpacing = 12.dp) { page ->
        val tip = tips[page]
        val tone = when (tip.tone) { Tip.Tone.GOOD -> Color(0xFF7BE0AD); Tip.Tone.WARN -> Color(0xFFFFD54F); Tip.Tone.BAD -> Color(0xFFFF8A80); Tip.Tone.INFO -> Color(0xFF90CAF9) }
        val off = (pager.currentPage - page) + pager.currentPageOffsetFraction
        Row(
            Modifier.fillMaxWidth().height(150.dp).graphicsLayer {
                val a = kotlin.math.abs(off).coerceIn(0f, 1f)
                alpha = 1f - 0.5f * a; rotationY = off * -18f; cameraDistance = 14f * density
                val sc = 1f - 0.08f * a; scaleX = sc; scaleY = sc
            }.clip(RoundedCornerShape(24.dp)).background(Color.White.copy(alpha = 0.12f)).padding(18.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            RollingText("%02d".format(page + 1), MaterialTheme.typography.displayMedium.copy(fontWeight = FontWeight.Black, fontSize = 52.sp), tone, delayMs = 120)
            Spacer(Modifier.width(14.dp))
            Column(Modifier.weight(1f)) {
                Text(tip.title, style = MaterialTheme.typography.titleMedium, color = Color.White, maxLines = 2, overflow = TextOverflow.Ellipsis)
                Spacer(Modifier.height(4.dp))
                Text(tip.detail, style = MaterialTheme.typography.bodySmall, color = Color.White.copy(alpha = 0.8f), maxLines = 4, overflow = TextOverflow.Ellipsis)
            }
        }
    }
    Spacer(Modifier.height(12.dp))
    val scope = androidx.compose.runtime.rememberCoroutineScope()
    Box(Modifier.fillMaxWidth(), contentAlignment = Alignment.Center) {
        StepIndicator(tips.size, pager.currentPage, Color.White, onSelect = { i -> scope.launch { pager.animateScrollToPage(i) } })
    }
}
