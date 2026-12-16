package com.ghabga.app.ui.screens

import com.ghabga.app.i18n.trn
import com.ghabga.app.i18n.tr
import androidx.compose.material.icons.rounded.ContentCopy

import com.ghabga.app.ui.goTab

import com.ghabga.app.ui.components.appear
import com.ghabga.app.ui.components.shine
import com.ghabga.app.ui.components.tiltOnTouch
import com.ghabga.app.ui.components.bouncyClick
import com.ghabga.app.ui.components.popIn

import androidx.compose.animation.core.animateFloat

import androidx.compose.material.icons.rounded.Close

import androidx.compose.material.icons.rounded.AutoStories

import androidx.compose.foundation.layout.offset

import androidx.compose.runtime.setValue

import androidx.compose.runtime.mutableStateOf

import androidx.compose.runtime.saveable.rememberSaveable

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.rounded.KeyboardArrowRight
import androidx.compose.material.icons.rounded.AddCard
import androidx.compose.material.icons.rounded.CallSplit
import androidx.compose.material.icons.rounded.Lightbulb
import androidx.compose.material.icons.rounded.NotificationsNone
import androidx.compose.material.icons.rounded.Payments
import androidx.compose.material.icons.rounded.Search
import androidx.compose.material.icons.rounded.Sms
import androidx.compose.material.icons.rounded.Tune
import androidx.compose.material.icons.rounded.Visibility
import androidx.compose.material.icons.rounded.VisibilityOff
import androidx.compose.material.icons.automirrored.rounded.TrendingDown
import androidx.compose.material.icons.automirrored.rounded.TrendingUp
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.remember
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.navigation.NavHostController
import com.ghabga.app.model.Money
import com.ghabga.app.ui.Analytics
import com.ghabga.app.ui.AppViewModel
import com.ghabga.app.ui.MoneyFlow
import com.ghabga.app.ui.Tip
import com.ghabga.app.ui.components.BigAmount
import com.ghabga.app.ui.components.Donut
import com.ghabga.app.ui.components.GCard
import com.ghabga.app.ui.components.IconBadge
import com.ghabga.app.ui.components.LegendItem
import com.ghabga.app.ui.components.ProgressBar
import com.ghabga.app.ui.components.SectionHeader
import com.ghabga.app.ui.components.TxnRow
import com.ghabga.app.ui.icons.IconLibrary
import com.ghabga.app.ui.theme.G
import com.ghabga.app.util.Time
import java.time.LocalTime
import java.time.YearMonth

@Composable
fun HomeScreen(vm: AppViewModel, nav: NavHostController) {
    val changer = com.ghabga.app.ui.components.rememberCategoryChanger(vm)
    val settings by vm.settings.collectAsState()
    val txns by vm.txns.collectAsState()
    val accounts by vm.accounts.collectAsState()
    val cats by vm.categoryMap.collectAsState()
    val bills by vm.bills.collectAsState()
    val events by vm.events.collectAsState()
    val acctMap = remember(accounts) { accounts.associateBy { it.id } }

    val month = remember { Time.month() }
    val totals = remember(txns) { Analytics.totals(txns, month) }
    val netWorth = remember(accounts) { accounts.filter { it.includeInTotal }.sumOf { it.balancePaise ?: 0 } }
    val byCat = remember(txns, cats) { Analytics.byCategory(txns, month, MoneyFlow.SPENDING, cats) }
    val review = remember(txns) { txns.count { it.needsReview } }
    val upcomingBills = remember(bills) { bills.filter { !it.paid }.take(3) }
    val now = System.currentTimeMillis()
    val upcomingEvents = remember(events) { events.filter { (it.eventTime ?: Long.MAX_VALUE) > now - 3_600_000 }.take(2) }
    val tip = remember(txns, cats, settings.overallBudgetPaise) { Analytics.tips(txns, cats, settings.overallBudgetPaise).firstOrNull() }
    val hidden = settings.hideBalances
    val appliances by vm.appliances.collectAsState()
    var dismissedSuggestion by rememberSaveable { mutableStateOf(0L) }
    val suggestion = remember(txns, cats, appliances, dismissedSuggestion) {
        Analytics.applianceCandidates(txns, cats, appliances.mapNotNull { it.txnId }.toSet()).firstOrNull { it.id != dismissedSuggestion }
    }
    val storyReady = settings.monthlyStory && txns.isNotEmpty() && settings.lastStoryKey != Analytics.storyKey(settings.storyDay)
    val storyLabel = remember(settings.storyDay, storyReady) { if (storyReady) Analytics.story(emptyList(), emptyMap(), settings.storyDay).label else "" }

    LazyColumn(Modifier.fillMaxSize(), contentPadding = PaddingValues(start = 16.dp, end = 16.dp, bottom = 110.dp)) {
        item {
            Row(Modifier.fillMaxWidth().statusBarsPadding().padding(vertical = 12.dp), verticalAlignment = Alignment.CenterVertically) {
                val initials = settings.userName.split(" ").filter { it.isNotBlank() }.take(2).joinToString("") { it.first().uppercase() }.ifBlank { "G" }
                if (settings.photoPath != null || settings.gender.isNotBlank()) ProfileAvatar(settings.photoPath, settings.userName, 44.dp, Modifier.bouncyClick { nav.navigate("more") }, settings.gender, settings.avatarStyle, settings.avatarTone)
                else Box(
                    Modifier.size(44.dp).clip(CircleShape).background(MaterialTheme.colorScheme.primary).clickable { nav.navigate("more") },
                    contentAlignment = Alignment.Center,
                ) { Text(initials, color = MaterialTheme.colorScheme.onPrimary, style = MaterialTheme.typography.titleSmall) }
                Spacer(Modifier.width(12.dp))
                Column(Modifier.weight(1f)) {
                    val h = LocalTime.now().hour
                    Text(when { h < 12 -> tr("Good morning"); h < 17 -> tr("Good afternoon"); else -> tr("Good evening") }, style = MaterialTheme.typography.bodySmall, color = G.colors.muted)
                    Text(settings.userName.ifBlank { tr("Welcome") }, style = MaterialTheme.typography.titleMedium)
                    if (settings.salaryDay > 0) {
                        val today = java.time.LocalDate.now()
                        fun payOn(m: java.time.YearMonth) = m.atDay(settings.salaryDay.coerceAtMost(m.lengthOfMonth()))
                        val next = payOn(java.time.YearMonth.from(today)).let { if (it.isBefore(today)) payOn(java.time.YearMonth.from(today).plusMonths(1)) else it }
                        val days = java.time.temporal.ChronoUnit.DAYS.between(today, next)
                        Text(
                            (if (days == 0L) tr("Payday today") else trn((days).toInt(), "Payday in {0} day", "Payday in {0} days")) + (settings.employer.ifBlank { null }?.let { " · $it" } ?: ""),
                            style = MaterialTheme.typography.labelSmall, color = G.colors.positive, maxLines = 1,
                        )
                    }
                }
                IconButton(onClick = { nav.goTab("activity") }) { Icon(Icons.Rounded.Search, tr("Search transactions")) }
                IconButton(onClick = { nav.navigate("bills") }) { Icon(Icons.Rounded.NotificationsNone, tr("Bills and dues")) }
            }
        }

        // ---------- hero balance card
        item {
            Column(
                Modifier.fillMaxWidth().appear().tiltOnTouch(MaterialTheme.shapes.extraLarge, 9f).clip(MaterialTheme.shapes.extraLarge)
                    .background(Brush.linearGradient(listOf(G.colors.hero, G.colors.heroDeep)))
                    .shine()
                    .clickable { nav.goTab("accounts") }.padding(20.dp),
            ) {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Text(tr("Net balance"), style = MaterialTheme.typography.labelLarge, color = Color.White.copy(alpha = 0.8f))
                    Icon(
                        if (hidden) Icons.Rounded.VisibilityOff else Icons.Rounded.Visibility, tr("Toggle balance visibility"),
                        Modifier.padding(start = 6.dp).size(18.dp).clickable { vm.updateSettings { it.copy(hideBalances = !it.hideBalances) } },
                        tint = Color.White.copy(alpha = 0.8f),
                    )
                    Spacer(Modifier.weight(1f))
                    Text(tr("{0} accounts", accounts.size), style = MaterialTheme.typography.labelMedium, color = Color.White.copy(alpha = 0.7f))
                }
                Spacer(Modifier.height(6.dp))
                BigAmount(netWorth, Color.White, 38, hidden)
                Spacer(Modifier.height(16.dp))
                Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                    HeroStat(tr("Income this month"), totals.income, Icons.AutoMirrored.Rounded.TrendingUp, hidden, Modifier.weight(1f))
                    HeroStat(tr("Spent this month"), totals.spent, Icons.AutoMirrored.Rounded.TrendingDown, hidden, Modifier.weight(1f))
                }
            }
        }

        // ---------- quick actions
        item {
            Row(Modifier.fillMaxWidth().padding(top = 18.dp), horizontalArrangement = Arrangement.SpaceBetween) {
                QuickAction(Icons.Rounded.Payments, tr("Add cash")) { nav.navigate("add") }
                QuickAction(Icons.Rounded.Sms, tr("Missed SMS")) { nav.navigate("report") }
                QuickAction(Icons.Rounded.CallSplit, tr("Splits")) { nav.navigate("splits") }
                QuickAction(Icons.Rounded.Tune, tr("Budgets")) { nav.navigate("budgets") }
            }
        }

        if (review > 0) item {
            Spacer(Modifier.height(16.dp))
            GCard(color = MaterialTheme.colorScheme.primaryContainer, onClick = { nav.navigate("activity?q=:review") }) {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    IconBadge(Icons.Rounded.AddCard, MaterialTheme.colorScheme.primary, 38.dp, filled = true)
                    Spacer(Modifier.width(12.dp))
                    Column(Modifier.weight(1f)) {
                        Text(trn(review, "{0} new spend to review", "{0} new spends to review"), style = MaterialTheme.typography.titleSmall)
                        Text(tr("Confirm categories once — Ghabga remembers each merchant."), style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onPrimaryContainer.copy(alpha = 0.8f))
                    }
                    Icon(Icons.AutoMirrored.Rounded.KeyboardArrowRight, null)
                }
            }
        }

        if (storyReady) item {
            Spacer(Modifier.height(16.dp))
            StoryTeaser(storyLabel) { nav.navigate("story") }
        }

        suggestion?.let { t ->
            item {
                Spacer(Modifier.height(16.dp))
                GCard(onClick = { nav.navigate("appliance_edit?txn=${t.id}") }) {
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        com.ghabga.app.ui.components.ApplianceArt(com.ghabga.app.model.ApplianceType.TV, tr("43 inch"), Modifier.size(52.dp))
                        Spacer(Modifier.width(12.dp))
                        Column(Modifier.weight(1f)) {
                            Text(tr("Bought an appliance at {0}?", t.merchant ?: tr("a store")), style = MaterialTheme.typography.titleSmall)
                            Text(tr("{0} on {1} — add it to your warranty locker with the invoice.", Money.format(t.amountPaise, decimals = false), Time.short(t.timestamp)), style = MaterialTheme.typography.bodySmall, color = G.colors.muted)
                        }
                        IconButton(onClick = { dismissedSuggestion = t.id }) { Icon(Icons.Rounded.Close, tr("Not an appliance"), tint = G.colors.muted) }
                    }
                }
            }
        }

        // ---------- budget
        item {
            SectionHeader(tr("Monthly budget"), tr("Manage"), { nav.navigate("budgets") })
            val budget = settings.overallBudgetPaise
            GCard(onClick = { nav.navigate("budgets") }) {
                if (budget == null || budget == 0L) {
                    Text(tr("Set a monthly budget"), style = MaterialTheme.typography.titleSmall)
                    Text(tr("Get pacing tips and a warning before you overspend."), style = MaterialTheme.typography.bodySmall, color = G.colors.muted)
                } else {
                    val ym = YearMonth.now()
                    val daysLeft = ym.lengthOfMonth() - java.time.LocalDate.now().dayOfMonth + 1
                    Row(verticalAlignment = Alignment.Bottom) {
                        Text(Money.format(totals.spent, decimals = false), style = MaterialTheme.typography.headlineSmall)
                        Text(tr(" of {0}", Money.format(budget, decimals = false)), style = MaterialTheme.typography.bodyMedium, color = G.colors.muted, modifier = Modifier.padding(bottom = 3.dp))
                        Spacer(Modifier.weight(1f))
                        Text("${(totals.spent * 100 / budget)}%", style = MaterialTheme.typography.titleSmall)
                    }
                    Spacer(Modifier.height(10.dp))
                    ProgressBar(totals.spent.toFloat() / budget, height = 10.dp)
                    Spacer(Modifier.height(8.dp))
                    val left = budget - totals.spent
                    Text(
                        if (left >= 0) tr("{0} left · about {1}/day for {2} days", Money.format(left, decimals = false), Money.format(left / daysLeft, decimals = false), daysLeft)
                        else tr("Over by {0}", Money.format(-left, decimals = false)),
                        style = MaterialTheme.typography.bodySmall, color = if (left >= 0) G.colors.muted else MaterialTheme.colorScheme.error,
                    )
                }
            }
        }

        // ---------- spending overview
        if (byCat.isNotEmpty()) item {
            SectionHeader(tr("Spending overview"), tr("Insights"), { nav.goTab("insights") })
            GCard {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    val top = byCat.take(5)
                    val rest = byCat.drop(5).sumOf { it.second }
                    val segs = top.map { Color(it.first.colorArgb) to it.second } + if (rest > 0) listOf(G.colors.muted to rest) else emptyList()
                    Donut(segs, Modifier.size(128.dp), stroke = 16.dp) {
                        Column(horizontalAlignment = Alignment.CenterHorizontally) {
                            Text(Money.compact(totals.spent), style = MaterialTheme.typography.titleMedium)
                            Text(tr("spent"), style = MaterialTheme.typography.labelSmall, color = G.colors.muted)
                        }
                    }
                    Spacer(Modifier.width(16.dp))
                    Column(Modifier.weight(1f)) {
                        top.forEach { (c, v) -> LegendItem(Color(c.colorArgb), c.label, "${v * 100 / totals.spent.coerceAtLeast(1)}%") }
                        if (rest > 0) LegendItem(G.colors.muted, tr("Other"), "${rest * 100 / totals.spent.coerceAtLeast(1)}%")
                    }
                }
            }
        }

        // ---------- upcoming bills
        if (upcomingBills.isNotEmpty()) item {
            SectionHeader(tr("Upcoming bills & dues"), tr("View all"), { nav.navigate("bills") })
            GCard(padding = PaddingValues(horizontal = 12.dp, vertical = 6.dp)) {
                upcomingBills.forEach { b ->
                    Row(Modifier.fillMaxWidth().clickable { nav.navigate("bills") }.padding(vertical = 10.dp), verticalAlignment = Alignment.CenterVertically) {
                        IconBadge(IconLibrary.bill(b.type), MaterialTheme.colorScheme.primary, 38.dp)
                        Spacer(Modifier.width(12.dp))
                        Column(Modifier.weight(1f)) {
                            Text(b.provider + if (b.last4 != null) " ••${b.last4}" else "", style = MaterialTheme.typography.titleSmall, maxLines = 1, overflow = TextOverflow.Ellipsis)
                            val due = b.dueDate?.let { Time.relativeDue(it) } ?: tr("No due date")
                            val urgent = b.dueDate?.let { Time.daysUntil(it) <= 2 } == true
                            Text(due, style = MaterialTheme.typography.bodySmall, color = if (urgent) MaterialTheme.colorScheme.error else G.colors.muted)
                        }
                        Text(b.amountPaise?.let { Money.format(it, decimals = false) } ?: "—", style = MaterialTheme.typography.titleSmall)
                    }
                }
            }
        }

        // ---------- trips & events
        if (upcomingEvents.isNotEmpty()) item {
            SectionHeader(tr("Trips & bookings"), tr("View all"), { nav.navigate("events") })
            Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                upcomingEvents.forEach { e ->
                    GCard(Modifier.weight(1f), color = G.colors.cardAlt, onClick = { nav.navigate("events") }) {
                        IconBadge(IconLibrary.event(e.type), MaterialTheme.colorScheme.primary, 36.dp)
                        Spacer(Modifier.height(10.dp))
                        Text(e.title, style = MaterialTheme.typography.titleSmall, maxLines = 1, overflow = TextOverflow.Ellipsis)
                        Text(e.subtitle ?: e.type.label, style = MaterialTheme.typography.bodySmall, color = G.colors.muted, maxLines = 1, overflow = TextOverflow.Ellipsis)
                        Spacer(Modifier.height(6.dp))
                        Text(e.eventTime?.let { Time.dayHeader(it) } ?: tr("Date TBC"), style = MaterialTheme.typography.labelMedium, color = MaterialTheme.colorScheme.primary)
                        com.ghabga.app.sms.TripDetails.primary(com.ghabga.app.sms.TripDetails.decode(e.details), e.reference)?.let { (en, value) -> val label = tr(en)
                            Spacer(Modifier.height(6.dp))
                            Row(
                                Modifier.clip(CircleShape).background(MaterialTheme.colorScheme.primaryContainer).bouncyClick { vm.copy(label, value) }.padding(horizontal = 10.dp, vertical = 4.dp),
                                verticalAlignment = Alignment.CenterVertically,
                            ) {
                                Text("$label $value", style = MaterialTheme.typography.labelSmall, color = MaterialTheme.colorScheme.onPrimaryContainer, maxLines = 1)
                                Spacer(Modifier.width(4.dp))
                                Icon(Icons.Rounded.ContentCopy, tr("Copy {0}", label), Modifier.size(12.dp), tint = MaterialTheme.colorScheme.onPrimaryContainer)
                            }
                        }
                    }
                }
                if (upcomingEvents.size == 1) Spacer(Modifier.weight(1f))
            }
        }

        // ---------- tip
        if (tip != null) item {
            Spacer(Modifier.height(16.dp))
            TipCard(tip) { nav.goTab("insights") }
        }

        // ---------- recent
        item { SectionHeader(tr("Recent transactions"), tr("See all"), { nav.goTab("activity") }) }
        if (txns.isEmpty()) item {
            GCard {
                Text(tr("No transactions yet"), style = MaterialTheme.typography.titleSmall)
                Text(tr("New bank SMS will appear here automatically. Tap + to add a cash spend."), style = MaterialTheme.typography.bodySmall, color = G.colors.muted)
            }
        } else item {
            GCard(padding = PaddingValues(horizontal = 8.dp, vertical = 4.dp)) {
                txns.take(6).forEach { t -> TxnRow(t, cats[t.categoryId], acctMap[t.accountId], onClick = { nav.navigate("txn/${t.id}") }, onIconClick = { changer.open(t) }) }
            }
        }
    }
}

@Composable
private fun HeroStat(label: String, value: Long, icon: ImageVector, hidden: Boolean, modifier: Modifier) {
    Row(modifier.clip(MaterialTheme.shapes.medium).background(Color.White.copy(alpha = 0.1f)).padding(10.dp), verticalAlignment = Alignment.CenterVertically) {
        Box(Modifier.size(30.dp).clip(CircleShape).background(Color.White.copy(alpha = 0.14f)), contentAlignment = Alignment.Center) {
            Icon(icon, null, Modifier.size(16.dp), tint = Color.White)
        }
        Spacer(Modifier.width(8.dp))
        Column(Modifier.weight(1f)) {
            com.ghabga.app.ui.components.FitText(label, MaterialTheme.typography.labelSmall, Color.White.copy(alpha = 0.7f))
            com.ghabga.app.ui.components.FitText(if (hidden) Money.hidden() else Money.format(com.ghabga.app.ui.components.animatedPaise(value), decimals = false),
                MaterialTheme.typography.titleSmall, Color.White)
        }
    }
}

@Composable
private fun QuickAction(icon: ImageVector, label: String, onClick: () -> Unit) {
    Column(Modifier.clip(MaterialTheme.shapes.medium).bouncyClick(onClick = onClick).padding(4.dp), horizontalAlignment = Alignment.CenterHorizontally) {
        Box(Modifier.popIn().size(56.dp).clip(CircleShape).background(MaterialTheme.colorScheme.surfaceContainerLowest), contentAlignment = Alignment.Center) {
            Icon(icon, null, tint = MaterialTheme.colorScheme.primary)
        }
        Spacer(Modifier.height(6.dp))
        Text(label, style = MaterialTheme.typography.labelMedium)
    }
}

@Composable
fun TipCard(tip: Tip, onClick: (() -> Unit)? = null) {
    val tint = when (tip.tone) {
        Tip.Tone.GOOD -> G.colors.positive
        Tip.Tone.WARN -> G.colors.warning
        Tip.Tone.BAD -> MaterialTheme.colorScheme.error
        Tip.Tone.INFO -> MaterialTheme.colorScheme.primary
    }
    GCard(color = tint.copy(alpha = 0.1f), onClick = onClick) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            IconBadge(Icons.Rounded.Lightbulb, tint, 38.dp)
            Spacer(Modifier.width(12.dp))
            Column(Modifier.weight(1f)) {
                Text(tip.title, style = MaterialTheme.typography.titleSmall)
                Text(tip.detail, style = MaterialTheme.typography.bodySmall, color = G.colors.muted)
            }
            if (onClick != null) Icon(Icons.AutoMirrored.Rounded.KeyboardArrowRight, null, tint = G.colors.muted)
        }
    }
}

/** Pulsing, shimmering teaser that opens the monthly money story. */
@Composable
private fun StoryTeaser(label: String, onClick: () -> Unit) {
    val t = androidx.compose.animation.core.rememberInfiniteTransition(label = "story")
    val shift by t.animateFloat(0f, 1f, androidx.compose.animation.core.infiniteRepeatable(androidx.compose.animation.core.tween(2600), androidx.compose.animation.core.RepeatMode.Reverse), label = "shift")
    val bob by t.animateFloat(-3f, 3f, androidx.compose.animation.core.infiniteRepeatable(androidx.compose.animation.core.tween(900), androidx.compose.animation.core.RepeatMode.Reverse), label = "bob")
    Row(
        Modifier.fillMaxWidth().clip(MaterialTheme.shapes.extraLarge)
            .background(Brush.linearGradient(listOf(Color(0xFF1F5A43), Color(0xFF0E3326), Color(0xFF3A7D44)), start = androidx.compose.ui.geometry.Offset(800f * shift, 0f), end = androidx.compose.ui.geometry.Offset(800f * shift + 600f, 400f)))
            .clickable(onClick = onClick).padding(18.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Icon(Icons.Rounded.AutoStories, null, tint = Color(0xFFB5E36B), modifier = Modifier.size(36.dp).offset(y = bob.dp))
        Spacer(Modifier.width(14.dp))
        Column(Modifier.weight(1f)) {
            Text(tr("Your {0} money story is ready", label), style = MaterialTheme.typography.titleSmall, color = Color.White)
            Text(tr("Income, spending habits and trends — in 30 seconds"), style = MaterialTheme.typography.bodySmall, color = Color.White.copy(alpha = 0.75f))
        }
        Icon(Icons.AutoMirrored.Rounded.KeyboardArrowRight, null, tint = Color.White)
    }
}
