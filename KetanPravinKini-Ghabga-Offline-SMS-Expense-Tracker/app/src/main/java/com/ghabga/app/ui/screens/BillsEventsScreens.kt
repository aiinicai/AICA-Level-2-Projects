package com.ghabga.app.ui.screens

import com.ghabga.app.i18n.tr
import androidx.compose.animation.core.animateFloat

import com.ghabga.app.ui.components.popIn

import com.ghabga.app.ui.components.bouncyClick

import com.ghabga.app.ui.components.appear

import com.ghabga.app.ui.components.ChipRow

import androidx.compose.foundation.layout.size

import androidx.compose.ui.draw.clip

import androidx.compose.foundation.background

import androidx.compose.foundation.clickable

import androidx.compose.ui.unit.sp

import androidx.compose.runtime.saveable.rememberSaveable

import androidx.compose.material3.OutlinedButton

import androidx.compose.material3.Switch

import androidx.compose.material.icons.rounded.Sms

import androidx.compose.material.icons.rounded.Lightbulb

import androidx.compose.material.icons.rounded.NotificationsOff

import androidx.compose.material.icons.rounded.NotificationsActive

import androidx.compose.material.icons.rounded.ContentCopy

import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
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
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.Add
import androidx.compose.material.icons.rounded.CheckCircle
import androidx.compose.material.icons.rounded.Close
import androidx.compose.material.icons.rounded.EventAvailable
import androidx.compose.material.icons.rounded.ReceiptLong
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.FilledTonalButton
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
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
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.navigation.NavHostController
import com.ghabga.app.data.Bill
import com.ghabga.app.data.TripEvent
import com.ghabga.app.model.BillType
import com.ghabga.app.model.EventType
import com.ghabga.app.model.Money
import com.ghabga.app.model.TxnSource
import com.ghabga.app.ui.AppViewModel
import com.ghabga.app.ui.components.DateField
import com.ghabga.app.ui.components.EmptyState
import com.ghabga.app.ui.components.GCard
import com.ghabga.app.ui.components.IconBadge
import com.ghabga.app.ui.components.MoneyField
import com.ghabga.app.ui.components.Pill
import com.ghabga.app.ui.components.SectionHeader
import com.ghabga.app.ui.components.TopBar
import com.ghabga.app.ui.icons.IconLibrary
import com.ghabga.app.ui.theme.G
import com.ghabga.app.util.Time
import java.util.concurrent.TimeUnit

@Composable
fun BillsScreen(vm: AppViewModel, nav: NavHostController) {
    val bills by vm.bills.collectAsState()
    var editing by remember { mutableStateOf<Bill?>(null) }
    var adding by remember { mutableStateOf(false) }
    val now = System.currentTimeMillis()
    val week = now + TimeUnit.DAYS.toMillis(7)
    val pending = bills.filter { !it.paid }
    val overdue = pending.filter { (it.dueDate ?: Long.MAX_VALUE) < Time.startOf(java.time.LocalDate.now()) }
    val soon = pending.filter { it !in overdue && (it.dueDate ?: Long.MAX_VALUE) <= week }
    val later = pending - overdue.toSet() - soon.toSet()
    val paid = bills.filter { it.paid }.sortedByDescending { it.paidAt ?: 0 }.take(20)

    Column(Modifier.fillMaxSize()) {
        TopBar(tr("Bills & dues"), onBack = { nav.popBackStack() }) { IconButton(onClick = { adding = true }) { Icon(Icons.Rounded.Add, tr("Add bill")) } }
        LazyColumn(contentPadding = PaddingValues(start = 16.dp, end = 16.dp, bottom = 40.dp)) {
            if (bills.isEmpty()) item {
                EmptyState(Icons.Rounded.ReceiptLong, tr("No bills yet"),
                    tr("Credit card statements and electricity, DTH, gas, mobile and Wi-Fi bills are picked up from SMS. You can also add one."))
            }
            item {
                if (pending.isNotEmpty()) GCard(color = G.colors.hero) {
                    Text(tr("Due in the next 7 days"), style = MaterialTheme.typography.labelLarge, color = G.colors.onHero.copy(alpha = 0.75f))
                    Text(Money.format((overdue + soon).sumOf { it.amountPaise ?: 0 }, decimals = false), style = MaterialTheme.typography.headlineMedium, color = G.colors.onHero)
                    Text(tr("{0} bills · reminders {1} days before", overdue.size + soon.size, vm.settings.collectAsState().value.billReminderDays),
                        style = MaterialTheme.typography.bodySmall, color = G.colors.onHero.copy(alpha = 0.75f))
                }
            }
            listOf(tr("Overdue") to overdue, tr("Due this week") to soon, tr("Later") to later).forEach { (title, list) ->
                if (list.isNotEmpty()) {
                    item { SectionHeader(title) }
                    list.forEach { b -> item(key = b.id) { BillCard(b, onPaid = { vm.saveBill(b.copy(paid = true, paidAt = System.currentTimeMillis())) }, onEdit = { editing = b }) } }
                }
            }
            if (paid.isNotEmpty()) {
                item { SectionHeader(tr("Paid")) }
                paid.forEach { b -> item(key = "p${b.id}") { BillCard(b, onPaid = null, onEdit = { editing = b }) } }
            }
        }
    }
    if (adding) BillDialog(null, { adding = false }, { vm.saveBill(it); adding = false }, null)
    editing?.let { b -> BillDialog(b, { editing = null }, { vm.saveBill(it); editing = null }, { vm.deleteBill(b); editing = null }) }
}

@Composable
private fun BillCard(b: Bill, onPaid: (() -> Unit)?, onEdit: () -> Unit) {
    val urgent = b.dueDate?.let { Time.daysUntil(it) <= 2 } == true && !b.paid
    GCard(Modifier.padding(bottom = 8.dp), onClick = onEdit) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            IconBadge(IconLibrary.bill(b.type), if (urgent) MaterialTheme.colorScheme.error else MaterialTheme.colorScheme.primary, 42.dp)
            Spacer(Modifier.width(12.dp))
            Column(Modifier.weight(1f)) {
                Text(b.provider + (b.last4?.let { " ••$it" } ?: ""), style = MaterialTheme.typography.titleSmall, maxLines = 1, overflow = TextOverflow.Ellipsis)
                Text(
                    if (b.paid) (b.paidAt?.let { tr("Paid {0}", Time.short(it)) } ?: b.note.ifBlank { tr("Paid") }) else b.dueDate?.let { Time.relativeDue(it) } ?: b.type.label,
                    style = MaterialTheme.typography.bodySmall, color = if (urgent) MaterialTheme.colorScheme.error else G.colors.muted,
                )
            }
            Column(horizontalAlignment = Alignment.End) {
                Text(b.amountPaise?.let { Money.format(it) } ?: "—", style = MaterialTheme.typography.titleSmall)
                b.minDuePaise?.let { Text(tr("Min {0}", Money.format(it, decimals = false)), style = MaterialTheme.typography.labelSmall, color = G.colors.muted) }
            }
        }
        if (onPaid != null) {
            Spacer(Modifier.height(10.dp))
            FilledTonalButton(onClick = onPaid, Modifier.fillMaxWidth()) { Icon(Icons.Rounded.CheckCircle, null); Spacer(Modifier.width(6.dp)); Text(tr("Mark as paid")) }
        }
    }
}

@Composable
private fun BillDialog(existing: Bill?, onDismiss: () -> Unit, onSave: (Bill) -> Unit, onDelete: (() -> Unit)?) {
    var type by remember { mutableStateOf(existing?.type ?: BillType.ELECTRICITY) }
    var provider by remember { mutableStateOf(existing?.provider ?: "") }
    var amount by remember { mutableStateOf(existing?.amountPaise?.let { Money.toPlainString(it) } ?: "") }
    var due by remember { mutableStateOf(existing?.dueDate ?: (System.currentTimeMillis() + TimeUnit.DAYS.toMillis(7))) }
    var paid by remember { mutableStateOf(existing?.paid ?: false) }
    AlertDialog(
        onDismissRequest = onDismiss,
        title = { Text(if (existing == null) tr("Add bill") else tr("Edit bill")) },
        text = {
            Column(Modifier.verticalScroll(rememberScrollState())) {
                Row(Modifier.horizontalScroll(rememberScrollState()), horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                    BillType.entries.forEach { t -> Pill(t.label, t == type, IconLibrary.bill(t)) { type = t } }
                }
                Spacer(Modifier.height(8.dp))
                OutlinedTextField(provider, { provider = it }, label = { Text(tr("Provider (e.g. BESCOM, Airtel)")) }, singleLine = true, modifier = Modifier.fillMaxWidth())
                Spacer(Modifier.height(6.dp))
                MoneyField(amount, { amount = it }, tr("Amount"))
                DateField(due) { due = it }
                if (existing != null) Row(verticalAlignment = Alignment.CenterVertically) {
                    Text(tr("Paid"), Modifier.weight(1f)); androidx.compose.material3.Switch(paid, { paid = it })
                }
            }
        },
        confirmButton = {
            Button(enabled = provider.isNotBlank(), onClick = {
                val base = existing ?: Bill(type = type, provider = provider, source = TxnSource.MANUAL)
                onSave(base.copy(type = type, provider = provider.trim(), amountPaise = Money.parse(amount), dueDate = due, paid = paid,
                    paidAt = if (paid) existing?.paidAt ?: System.currentTimeMillis() else null))
            }) { Text(tr("Save")) }
        },
        dismissButton = {
            Row {
                if (onDelete != null) TextButton(onClick = onDelete) { Text(tr("Delete"), color = MaterialTheme.colorScheme.error) }
                TextButton(onClick = onDismiss) { Text(tr("Cancel")) }
            }
        },
    )
}

// =========================================================================== events

@Composable
fun EventsScreen(vm: AppViewModel, nav: NavHostController) {
    val events by vm.events.collectAsState()
    val settings by vm.settings.collectAsState()
    var adding by remember { mutableStateOf(false) }
    var message by remember { mutableStateOf<TripEvent?>(null) }
    val now = System.currentTimeMillis() - TimeUnit.HOURS.toMillis(3)
    val upcoming = events.filter { (it.eventTime ?: Long.MAX_VALUE) >= now }
    val past = events.filter { (it.eventTime ?: Long.MAX_VALUE) < now }.reversed()

    Column(Modifier.fillMaxSize()) {
        TopBar(tr("Trips & bookings"), onBack = { nav.popBackStack() }) { IconButton(onClick = { adding = true }) { Icon(Icons.Rounded.Add, tr("Add booking")) } }
        LazyColumn(contentPadding = PaddingValues(start = 16.dp, end = 16.dp, bottom = 40.dp)) {
            if (events.isEmpty()) item {
                EmptyState(Icons.Rounded.EventAvailable, tr("No bookings yet"), tr("Train tickets, flights, cabs, movies and events are organised here automatically from confirmation SMS."))
            }
            if (upcoming.isNotEmpty()) {
                item {
                    SectionHeader(tr("Upcoming"))
                    TripReminderBar(settings.notifyEvents, settings.tripHoursBefore, settings.tripCheckin,
                        onDayBefore = { v -> vm.updateSettings { it.copy(notifyEvents = v) }; com.ghabga.app.notify.TripReminders.rescheduleAll(vm.getApplication()) },
                        onHours = { h -> vm.updateSettings { it.copy(tripHoursBefore = h) }; com.ghabga.app.notify.TripReminders.rescheduleAll(vm.getApplication()) },
                        onCheckin = { v -> vm.updateSettings { it.copy(tripCheckin = v) }; com.ghabga.app.notify.TripReminders.rescheduleAll(vm.getApplication()) })
                    Spacer(Modifier.height(10.dp))
                }
                upcoming.forEachIndexed { i, e ->
                    item(key = e.id) {
                        EventCard(e, index = i, remindersOn = settings.notifyEvents, onCopy = vm::copy, onMessage = { message = e },
                            onMute = { vm.saveEvent(e.copy(remindMuted = !e.remindMuted)) }, modifier = Modifier.animateItem()) { vm.saveEvent(e.copy(dismissed = true)) }
                    }
                }
            }
            if (past.isNotEmpty()) {
                item { SectionHeader(tr("Past")) }
                past.forEachIndexed { i, e ->
                    item(key = e.id) {
                        EventCard(e, index = i, past = true, remindersOn = false, onCopy = vm::copy, onMessage = { message = e }, onMute = {}, modifier = Modifier.animateItem()) { vm.saveEvent(e.copy(dismissed = true)) }
                    }
                }
            }
        }
    }
    if (adding) EventDialog({ adding = false }) { vm.saveEvent(it); adding = false }
    message?.let { e -> TripMessageDialog(e, vm::copy) { message = null } }
}

@Composable
private fun TripReminderBar(dayBefore: Boolean, hours: Int, checkin: Boolean, onDayBefore: (Boolean) -> Unit, onHours: (Int) -> Unit, onCheckin: (Boolean) -> Unit) {
    GCard(color = G.colors.cardAlt, padding = PaddingValues(12.dp)) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Icon(Icons.Rounded.NotificationsActive, null, tint = MaterialTheme.colorScheme.primary, modifier = Modifier.size(20.dp))
            Spacer(Modifier.width(8.dp))
            Text(tr("Trip reminders"), style = MaterialTheme.typography.titleSmall, modifier = Modifier.weight(1f))
            Switch(dayBefore, onDayBefore)
        }
        androidx.compose.animation.AnimatedVisibility(dayBefore) {
            Column {
                Text(tr("Evening before, plus:"), style = MaterialTheme.typography.labelMedium, color = G.colors.muted)
                val opts = listOf(0, 1, 2, 3, 6)
                ChipRow(opts.map { if (it == 0) tr("No extra") else tr("{0}h before", it) }, opts.indexOf(hours).coerceAtLeast(0), { onHours(opts[it]) }, Modifier.padding(vertical = 6.dp))
                Row(Modifier.fillMaxWidth().clickable { onCheckin(!checkin) }, verticalAlignment = Alignment.CenterVertically) {
                    androidx.compose.material3.Checkbox(checkin, onCheckin)
                    Text(tr("Flight web check-in reminder (24 h before)"), style = MaterialTheme.typography.bodySmall)
                }
            }
        }
    }
}

private fun tripTip(type: EventType): String = when (type) {
    EventType.TRAIN -> tr("Chart is usually prepared about 4 hours before departure. Carry a photo ID matching the ticket.")
    EventType.FLIGHT -> tr("Web check-in opens 24–48 h before. Reach the airport 2 h early (3 h for international).")
    EventType.BUS -> tr("Reach the boarding point 15 minutes early and keep the operator's number handy.")
    EventType.CAB -> tr("Match the vehicle number before you get in, and share the trip with family.")
    EventType.MOVIE -> tr("Arrive 15 minutes early — the booking ID is all you need at the counter.")
    EventType.EVENT -> tr("Check the gate and entry time, and keep the ticket QR offline.")
    EventType.HOTEL -> tr("Check-in is usually from noon to 2 pm. Carry a government photo ID for every guest.")
}

@Composable
private fun EventCard(
    e: TripEvent, index: Int, past: Boolean = false, remindersOn: Boolean, onCopy: (String, String) -> Unit, onMessage: () -> Unit, onMute: () -> Unit,
    modifier: Modifier = Modifier, onDismiss: () -> Unit,
) {
    var open by rememberSaveable(e.id) { mutableStateOf(!past && index == 0) }
    // Labels ("PNR", "Booking ID") are stored in English and shown in the app language.
    val rawDetails = remember(e.details) { com.ghabga.app.sms.TripDetails.decode(e.details) }
    val details = rawDetails.map { (k, v) -> tr(k) to v }
    val primary = com.ghabga.app.sms.TripDetails.primary(rawDetails, e.reference)?.let { (k, v) -> tr(k) to v }
    GCard(modifier.padding(bottom = 10.dp).appear(index), color = if (past) G.colors.cardAlt else G.colors.card, onClick = { open = !open }) {
        Row(verticalAlignment = Alignment.Top) {
            IconBadge(IconLibrary.event(e.type), MaterialTheme.colorScheme.primary, 48.dp, filled = !past)
            Spacer(Modifier.width(12.dp))
            Column(Modifier.weight(1f)) {
                Text(e.title, style = MaterialTheme.typography.titleSmall)
                e.subtitle?.let { Text(it, style = MaterialTheme.typography.bodyMedium) }
                Spacer(Modifier.height(4.dp))
                Text(e.eventTime?.let { Time.full(it) } ?: tr("Date not found in SMS"), style = MaterialTheme.typography.labelLarge,
                    color = if (past) G.colors.muted else MaterialTheme.colorScheme.primary)
            }
            if (!past) IconButton(onClick = onMute) {
                Icon(if (e.remindMuted || !remindersOn) Icons.Rounded.NotificationsOff else Icons.Rounded.NotificationsActive,
                    if (e.remindMuted) tr("Turn on reminders for this trip") else tr("Mute reminders for this trip"),
                    tint = if (e.remindMuted || !remindersOn) G.colors.muted else MaterialTheme.colorScheme.primary)
            }
            IconButton(onClick = onDismiss) { Icon(Icons.Rounded.Close, tr("Remove booking"), tint = G.colors.muted) }
        }
        if (!past) e.eventTime?.let {
            val d = Time.daysUntil(it)
            if (d in 0..30) {
                val pulse = androidx.compose.animation.core.rememberInfiniteTransition(label = "soon")
                val a by pulse.animateFloat(0.55f, 1f, androidx.compose.animation.core.infiniteRepeatable(androidx.compose.animation.core.tween(800), androidx.compose.animation.core.RepeatMode.Reverse), label = "a")
                Text(if (d == 0L) tr("● Today") else if (d == 1L) tr("● Tomorrow") else tr("In {0} days", d), style = MaterialTheme.typography.labelMedium,
                    color = MaterialTheme.colorScheme.primary.copy(alpha = if (d <= 1) a else 1f), modifier = Modifier.padding(start = 60.dp, top = 4.dp))
            }
        }
        primary?.let { (label, value) ->
            Spacer(Modifier.height(10.dp))
            Row(
                Modifier.fillMaxWidth().clip(MaterialTheme.shapes.medium).background(MaterialTheme.colorScheme.primaryContainer)
                    .bouncyClick { onCopy(label, value) }.padding(horizontal = 14.dp, vertical = 10.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Column(Modifier.weight(1f)) {
                    Text(label, style = MaterialTheme.typography.labelSmall, color = MaterialTheme.colorScheme.onPrimaryContainer.copy(alpha = 0.7f))
                    Text(value, style = MaterialTheme.typography.titleLarge.copy(fontFamily = androidx.compose.ui.text.font.FontFamily.Monospace, letterSpacing = 2.sp),
                        color = MaterialTheme.colorScheme.onPrimaryContainer)
                }
                Icon(Icons.Rounded.ContentCopy, tr("Copy {0}", label), tint = MaterialTheme.colorScheme.onPrimaryContainer)
            }
        }
        androidx.compose.animation.AnimatedVisibility(open, enter = androidx.compose.animation.expandVertically() + androidx.compose.animation.fadeIn(),
            exit = androidx.compose.animation.shrinkVertically() + androidx.compose.animation.fadeOut()) {
            Column {
                val rest = details.filter { it != primary }
                if (rest.isNotEmpty()) {
                    Spacer(Modifier.height(10.dp))
                    rest.chunked(2).forEach { pair ->
                        Row(Modifier.fillMaxWidth().padding(bottom = 8.dp), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                            pair.forEachIndexed { j, (k, v) ->
                                Column(
                                    Modifier.weight(1f).popIn(j * 60).clip(MaterialTheme.shapes.small).background(MaterialTheme.colorScheme.surfaceContainerHigh)
                                        .bouncyClick { onCopy(k, v) }.padding(horizontal = 10.dp, vertical = 8.dp),
                                ) {
                                    Text(k, style = MaterialTheme.typography.labelSmall, color = G.colors.muted)
                                    Row(verticalAlignment = Alignment.CenterVertically) {
                                        Text(v, style = MaterialTheme.typography.bodyMedium, modifier = Modifier.weight(1f), maxLines = 2)
                                        Icon(Icons.Rounded.ContentCopy, tr("Copy {0}", k), Modifier.size(14.dp), tint = G.colors.muted)
                                    }
                                }
                            }
                            if (pair.size == 1) Spacer(Modifier.weight(1f))
                        }
                    }
                }
                if (!past) Row(Modifier.padding(top = 4.dp), verticalAlignment = Alignment.Top) {
                    Icon(Icons.Rounded.Lightbulb, null, Modifier.size(16.dp), tint = G.colors.warning)
                    Spacer(Modifier.width(6.dp))
                    Text(tripTip(e.type), style = MaterialTheme.typography.bodySmall, color = G.colors.muted)
                }
                Row(Modifier.padding(top = 8.dp), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    if (e.smsBody != null) OutlinedButton(onClick = onMessage) { Icon(Icons.Rounded.Sms, null, Modifier.size(16.dp)); Spacer(Modifier.width(6.dp)); Text(tr("Message")) }
                    OutlinedButton(onClick = { onCopy(tr("Booking details"), shareText(e, details)) }) {
                        Icon(Icons.Rounded.ContentCopy, null, Modifier.size(16.dp)); Spacer(Modifier.width(6.dp)); Text(tr("Copy all"))
                    }
                }
            }
        }
    }
}

private fun shareText(e: TripEvent, details: List<Pair<String, String>>) = buildString {
    append(e.title)
    e.subtitle?.let { append("\n").append(it) }
    e.eventTime?.let { append("\n").append(Time.full(it)) }
    details.forEach { (k, v) -> append("\n").append(k).append(": ").append(v) }
    if (details.none { it.second == e.reference }) e.reference?.let { append(tr("\nRef: ")).append(it) }
}

@Composable
private fun TripMessageDialog(e: TripEvent, onCopy: (String, String) -> Unit, onDismiss: () -> Unit) {
    val context = androidx.compose.ui.platform.LocalContext.current
    AlertDialog(
        onDismissRequest = onDismiss,
        title = { Text(e.title) },
        text = {
            Column(Modifier.verticalScroll(rememberScrollState())) {
                Text(tr("Original message · press and hold to select part of it"), style = MaterialTheme.typography.labelSmall, color = G.colors.muted)
                Spacer(Modifier.height(8.dp))
                androidx.compose.foundation.text.selection.SelectionContainer {
                    Text(e.smsBody ?: "", style = MaterialTheme.typography.bodyMedium,
                        modifier = Modifier.clip(MaterialTheme.shapes.small).background(MaterialTheme.colorScheme.surfaceContainerHigh).padding(12.dp))
                }
            }
        },
        confirmButton = { TextButton(onClick = { onCopy(tr("Message"), e.smsBody ?: ""); onDismiss() }) { Text(tr("Copy message")) } },
        dismissButton = {
            TextButton(onClick = { com.ghabga.app.util.Share.any(context, e.smsBody ?: ""); onDismiss() }) { Text(tr("Share")) }
        },
    )
}

@Composable
private fun EventDialog(onDismiss: () -> Unit, onSave: (TripEvent) -> Unit) {
    var type by remember { mutableStateOf(EventType.TRAIN) }
    var title by remember { mutableStateOf("") }
    var subtitle by remember { mutableStateOf("") }
    var ref by remember { mutableStateOf("") }
    var time by remember { mutableStateOf(System.currentTimeMillis() + TimeUnit.DAYS.toMillis(3)) }
    AlertDialog(
        onDismissRequest = onDismiss,
        title = { Text(tr("Add booking")) },
        text = {
            Column(Modifier.verticalScroll(rememberScrollState())) {
                Row(Modifier.horizontalScroll(rememberScrollState()), horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                    EventType.entries.forEach { t -> Pill(t.label, t == type, IconLibrary.event(t)) { type = t } }
                }
                Spacer(Modifier.height(8.dp))
                OutlinedTextField(title, { title = it }, label = { Text(tr("Title (e.g. Train 12608)")) }, singleLine = true, modifier = Modifier.fillMaxWidth())
                OutlinedTextField(subtitle, { subtitle = it }, label = { Text(tr("Details (e.g. SBC → MAS)")) }, singleLine = true, modifier = Modifier.fillMaxWidth())
                OutlinedTextField(ref, { ref = it }, label = { Text(tr("PNR / booking ID")) }, singleLine = true, modifier = Modifier.fillMaxWidth())
                DateField(time) { time = it }
            }
        },
        confirmButton = {
            Button(enabled = title.isNotBlank(), onClick = {
                onSave(TripEvent(type = type, title = title.trim(), subtitle = subtitle.trim().ifBlank { null }, reference = ref.trim().ifBlank { null }, eventTime = time, source = TxnSource.MANUAL))
            }) { Text(tr("Save")) }
        },
        dismissButton = { TextButton(onClick = onDismiss) { Text(tr("Cancel")) } },
    )
}
