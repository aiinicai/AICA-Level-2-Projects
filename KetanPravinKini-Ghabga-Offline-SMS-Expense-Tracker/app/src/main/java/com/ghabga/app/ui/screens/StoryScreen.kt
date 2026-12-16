package com.ghabga.app.ui.screens

import com.ghabga.app.i18n.tr
import com.ghabga.app.ui.goTab

import androidx.compose.animation.AnimatedContent
import androidx.compose.animation.core.Animatable
import androidx.compose.animation.core.FastOutSlowInEasing
import androidx.compose.animation.core.LinearEasing
import androidx.compose.animation.core.Spring
import androidx.compose.animation.core.spring
import androidx.compose.animation.core.tween
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.animation.slideInHorizontally
import androidx.compose.animation.togetherWith
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.Close
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.navigation.NavHostController
import com.ghabga.app.model.Money
import com.ghabga.app.ui.Analytics
import com.ghabga.app.ui.AppViewModel
import com.ghabga.app.ui.components.JarIllustration
import com.ghabga.app.ui.components.WalletIllustration
import com.ghabga.app.ui.theme.ForestDeep
import com.ghabga.app.ui.theme.Lime
import com.ghabga.app.util.Time
import kotlinx.coroutines.delay

private val Bg1 = Color(0xFF0E3326)
private val Bg2 = Color(0xFF1F5A43)
private val Soft = Color.White.copy(alpha = 0.72f)

@Composable
fun StoryScreen(vm: AppViewModel, nav: NavHostController) {
    val txns by vm.txns.collectAsState()
    val cats by vm.categoryMap.collectAsState()
    val settings by vm.settings.collectAsState()
    val cycleDay = settings.storyDay
    val story = remember(txns, cats, cycleDay) { Analytics.story(txns, cats, cycleDay) }
    val pages = 7
    var page by remember { mutableIntStateOf(0) }
    val progress = remember { Animatable(0f) }
    LaunchedEffect(Unit) { vm.updateSettings { it.copy(lastStoryKey = Analytics.storyKey(cycleDay)) } }
    LaunchedEffect(page) {
        progress.snapTo(0f)
        progress.animateTo(1f, tween(6500, easing = LinearEasing))
        if (page < pages - 1) page++
    }
    fun close() { nav.popBackStack() }

    Box(
        Modifier.fillMaxSize().background(Brush.verticalGradient(listOf(Bg2, Bg1)))
            .pointerInput(Unit) { detectTapGestures { o -> if (o.x < size.width * 0.3f) { if (page > 0) page-- } else if (page < pages - 1) page++ } },
    ) {
        Column(Modifier.fillMaxSize().statusBarsPadding().navigationBarsPadding()) {
            Row(Modifier.fillMaxWidth().padding(horizontal = 12.dp, vertical = 8.dp), horizontalArrangement = Arrangement.spacedBy(4.dp)) {
                repeat(pages) { i ->
                    Box(Modifier.weight(1f).height(3.dp).clip(CircleShape).background(Color.White.copy(alpha = 0.25f))) {
                        val f = when { i < page -> 1f; i == page -> progress.value; else -> 0f }
                        Box(Modifier.fillMaxHeight().fillMaxWidth(f).background(Color.White))
                    }
                }
            }
            Row(Modifier.fillMaxWidth().padding(horizontal = 12.dp), verticalAlignment = Alignment.CenterVertically) {
                Text(tr("Your {0} money story", story.label), color = Soft, style = MaterialTheme.typography.labelLarge, modifier = Modifier.weight(1f))
                IconButton(onClick = ::close) { Icon(Icons.Rounded.Close, tr("Close"), tint = Color.White) }
            }
            AnimatedContent(page, Modifier.weight(1f), transitionSpec = { (slideInHorizontally { it / 3 } + fadeIn()) togetherWith fadeOut() }, label = "story") { p ->
                Column(Modifier.fillMaxSize().padding(24.dp), verticalArrangement = Arrangement.Center) {
                    when (p) {
                        0 -> Intro(story)
                        1 -> InOut(story)
                        2 -> Savings(story)
                        3 -> Categories(story)
                        4 -> Highlights(story)
                        5 -> Habits(story)
                        else -> Outro(story, onInsights = { nav.goTab("insights") }, onDone = ::close)
                    }
                }
            }
        }
    }
}

@Composable
private fun countUp(target: Long, ms: Int = 1400): Long {
    val a = remember(target) { Animatable(0f) }
    LaunchedEffect(target) { a.animateTo(1f, tween(ms, easing = FastOutSlowInEasing)) }
    return (target * a.value).toLong()
}

@Composable
private fun grow(delayMs: Int = 0): Float {
    val a = remember { Animatable(0f) }
    LaunchedEffect(Unit) { delay(delayMs.toLong()); a.animateTo(1f, spring(dampingRatio = Spring.DampingRatioMediumBouncy, stiffness = Spring.StiffnessLow)) }
    return a.value
}

@Composable private fun Big(text: String) = Text(text, color = Color.White, fontSize = 44.sp, fontWeight = FontWeight.Bold, lineHeight = 48.sp)
@Composable private fun Head(text: String) = Text(text, color = Color.White, style = MaterialTheme.typography.headlineSmall, fontWeight = FontWeight.SemiBold)
@Composable private fun Sub(text: String) = Text(text, color = Soft, style = MaterialTheme.typography.bodyLarge)

@Composable
private fun Intro(s: Analytics.Story) {
    Box(Modifier.fillMaxWidth().height(200.dp), contentAlignment = Alignment.Center) { WalletIllustration(Modifier.size(200.dp)) }
    Spacer(Modifier.height(24.dp))
    Head(tr("{0}, wrapped", s.label))
    Spacer(Modifier.height(8.dp))
    Big(tr("{0} spends", countUp(s.txnCount.toLong(), 1000)))
    Sub(tr("Ghabga tracked every one of them from your SMS. Here's what they say about your money."))
}

@Composable
private fun InOut(s: Analytics.Story) {
    Head(tr("Money in vs money out"))
    Spacer(Modifier.height(20.dp))
    val max = maxOf(s.income, s.spent, 1L).toFloat()
    val g = grow(200)
    listOf(Triple(tr("Earned"), s.income, Lime), Triple(tr("Spent"), s.spent, Color(0xFFFFB547)), Triple(tr("Invested"), s.invested, Color(0xFF9FD3F0))).forEach { (label, v, c) ->
        Text(label, color = Soft, style = MaterialTheme.typography.labelLarge)
        Row(verticalAlignment = Alignment.CenterVertically) {
            Box(Modifier.height(28.dp).fillMaxWidth((v / max * 0.75f * g).coerceIn(0.02f, 0.75f)).clip(RoundedCornerShape(8.dp)).background(c))
            Spacer(Modifier.width(10.dp))
            Text(Money.compact(countUp(v)), color = Color.White, style = MaterialTheme.typography.titleMedium)
        }
        Spacer(Modifier.height(14.dp))
    }
    val diff = s.spent - s.prevSpent
    if (s.prevSpent > 0) Sub(if (diff > 0) tr("You spent {0} more than the month before.", Money.format(diff, decimals = false)) else tr("You spent {0} less than the month before. 👏", Money.format(-diff, decimals = false)))
}

@Composable
private fun Savings(s: Analytics.Story) {
    Head(tr("Savings rate"))
    Spacer(Modifier.height(20.dp))
    val target = s.savingsRate.coerceIn(-100, 100)
    val a = remember { Animatable(0f) }
    LaunchedEffect(Unit) { a.animateTo(1f, tween(1600, easing = FastOutSlowInEasing)) }
    Box(Modifier.fillMaxWidth(), contentAlignment = Alignment.Center) {
        Canvas(Modifier.size(220.dp)) {
            val st = size.minDimension * 0.09f
            drawArc(Color.White.copy(alpha = 0.15f), -90f, 360f, false, Offset(st / 2, st / 2), Size(size.width - st, size.height - st), style = Stroke(st))
            drawArc(Brush.sweepGradient(listOf(Lime, Color(0xFF2E9461), Lime)), -90f, 360f * (target.coerceAtLeast(0) / 100f) * a.value, false,
                Offset(st / 2, st / 2), Size(size.width - st, size.height - st), style = Stroke(st, cap = StrokeCap.Round))
        }
        Column(horizontalAlignment = Alignment.CenterHorizontally) {
            Big("${(target * a.value).toInt()}%")
            Text(tr("of income kept"), color = Soft)
        }
    }
    Spacer(Modifier.height(20.dp))
    Sub(when {
        s.income == 0L -> tr("No income SMS this cycle — add your salary account to see your savings rate.")
        target >= 30 -> tr("Excellent! You're saving well above the 20% rule of thumb.")
        target >= 20 -> tr("Right on the 20% rule of thumb. Nice and steady.")
        target >= 0 -> tr("Below 20%. Setting up a SIP right after salary day makes saving automatic.")
        else -> tr("You spent more than you earned. Check the biggest categories on the next page.")
    })
}

@Composable
private fun Categories(s: Analytics.Story) {
    Head(tr("Where it went"))
    Spacer(Modifier.height(18.dp))
    val total = s.topCategories.sumOf { it.second }.coerceAtLeast(1)
    val a = remember { Animatable(0f) }
    LaunchedEffect(Unit) { a.animateTo(1f, tween(1400, easing = FastOutSlowInEasing)) }
    Row(verticalAlignment = Alignment.CenterVertically) {
        Canvas(Modifier.size(150.dp)) {
            var start = -90f
            val st = size.minDimension * 0.18f
            s.topCategories.forEach { (c, v) ->
                val sweep = 360f * v / total * a.value
                drawArc(Color(c.colorArgb), start, sweep, false, Offset(st / 2, st / 2), Size(size.width - st, size.height - st), style = Stroke(st))
                start += sweep
            }
        }
        Spacer(Modifier.width(18.dp))
        Column {
            s.topCategories.forEachIndexed { i, (c, v) ->
                val g = grow(i * 150)
                Row(Modifier.padding(vertical = 4.dp).fillMaxWidth(g.coerceIn(0.01f, 1f)), verticalAlignment = Alignment.CenterVertically) {
                    Box(Modifier.size(10.dp).clip(CircleShape).background(Color(c.colorArgb)))
                    Spacer(Modifier.width(8.dp))
                    Text(c.label, color = Color.White, style = MaterialTheme.typography.bodyMedium, maxLines = 1, modifier = Modifier.weight(1f))
                    Text("${v * 100 / total}%", color = Soft, style = MaterialTheme.typography.labelLarge)
                }
            }
        }
    }
    Spacer(Modifier.height(18.dp))
    s.topCategories.firstOrNull()?.let { (c, v) -> Sub(tr("{0} took the biggest bite: {1}.", c.label, Money.format(v, decimals = false))) }
}

@Composable
private fun Highlights(s: Analytics.Story) {
    Head(tr("Highlights"))
    Spacer(Modifier.height(18.dp))
    val g = grow()
    Column(Modifier.fillMaxWidth()) {
        s.biggest?.let { b ->
            Card(tr("Biggest spend"), Money.format(b.amountPaise, decimals = false), "${b.merchant ?: "—"} · ${Time.short(b.timestamp)}", g)
        }
        s.topMerchant?.let { (m, v) -> Card(tr("Favourite place"), m, tr("{0} across the month", Money.format(v, decimals = false)), grow(250)) }
        s.busiestDay?.let { (d, v) -> Card(tr("Big-spend day"), if (com.ghabga.app.i18n.L10n.current.tag == "en") "${d}s" else d, tr("{0} spent on {1}s", Money.format(v, decimals = false), d), grow(500)) }
    }
}

@Composable
private fun Card(label: String, value: String, sub: String, scale: Float) {
    Column(
        Modifier.fillMaxWidth().padding(vertical = 6.dp).clip(RoundedCornerShape(20.dp)).background(Color.White.copy(alpha = 0.1f * scale + 0.02f))
            .padding(16.dp),
    ) {
        Text(label, color = Soft, style = MaterialTheme.typography.labelLarge)
        Text(value, color = Color.White, style = MaterialTheme.typography.titleLarge, fontWeight = FontWeight.Bold, maxLines = 1)
        Text(sub, color = Soft, style = MaterialTheme.typography.bodySmall)
    }
}

@Composable
private fun Habits(s: Analytics.Story) {
    Head(tr("Your habits"))
    Spacer(Modifier.height(18.dp))
    val f = s.food
    if (f != null) {
        Text(tr("Food: {0} orders · peak at {1}", f.orders, f.peakSlot.lowercase()), color = Color.White, style = MaterialTheme.typography.titleMedium)
        Spacer(Modifier.height(10.dp))
        val max = f.slots.maxOf { it.second }.coerceAtLeast(1)
        Row(Modifier.fillMaxWidth().height(130.dp), horizontalArrangement = Arrangement.spacedBy(10.dp), verticalAlignment = Alignment.Bottom) {
            f.slots.forEachIndexed { i, (n, c) ->
                val g = grow(i * 120)
                Column(Modifier.weight(1f), horizontalAlignment = Alignment.CenterHorizontally) {
                    Text("$c", color = Color.White, style = MaterialTheme.typography.labelSmall)
                    Box(Modifier.fillMaxWidth().height((90f * c / max * g).coerceAtLeast(3f).dp).clip(RoundedCornerShape(6.dp)).background(if (n == f.peakSlot) Lime else Color.White.copy(alpha = 0.35f)))
                    Text(n.substringBefore(' '), color = Soft, style = MaterialTheme.typography.labelSmall, textAlign = TextAlign.Center)
                }
            }
        }
        Spacer(Modifier.height(12.dp))
        Sub(f.insight)
    } else Sub(tr("Not enough food spends to spot a pattern this month."))
    Spacer(Modifier.height(14.dp))
    Sub(tr("{0}% of your spending happened on weekends.", s.weekendShare))
    Spacer(Modifier.height(18.dp))
    Text(tr("6-month trend"), color = Soft, style = MaterialTheme.typography.labelLarge)
    val max = s.trend.maxOfOrNull { it.second }?.coerceAtLeast(1) ?: 1
    Row(Modifier.fillMaxWidth().height(90.dp).padding(top = 6.dp), horizontalArrangement = Arrangement.spacedBy(8.dp), verticalAlignment = Alignment.Bottom) {
        s.trend.forEachIndexed { i, (m, v) ->
            val g = grow(300 + i * 100)
            Column(Modifier.weight(1f), horizontalAlignment = Alignment.CenterHorizontally) {
                Box(Modifier.fillMaxWidth().height((64f * v / max * g).coerceAtLeast(3f).dp).clip(RoundedCornerShape(5.dp)).background(if (i == s.trend.lastIndex) Color(0xFFFFB547) else Color.White.copy(alpha = 0.3f)))
                Text(m, color = Soft, style = MaterialTheme.typography.labelSmall)
            }
        }
    }
}

@Composable
private fun Outro(s: Analytics.Story, onInsights: () -> Unit, onDone: () -> Unit) {
    Box(Modifier.fillMaxWidth().height(180.dp), contentAlignment = Alignment.Center) { JarIllustration(Modifier.size(180.dp)) }
    Spacer(Modifier.height(18.dp))
    Head(tr("Next month"))
    Spacer(Modifier.height(8.dp))
    val top = s.topCategories.firstOrNull()
    Sub(
        if (top != null) tr("Trim {0} by 10% and you'd keep about {1} more. Small changes, every month.", top.first.label, Money.format(top.second / 10, decimals = false))
        else tr("Keep Ghabga tracking — your next story will be even richer."),
    )
    Spacer(Modifier.height(24.dp))
    Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
        Button(onClick = onDone, colors = ButtonDefaults.buttonColors(containerColor = Lime, contentColor = ForestDeep)) { Text(tr("Done")) }
        OutlinedButton(onClick = onInsights) { Text(tr("See insights"), color = Color.White) }
    }
}
