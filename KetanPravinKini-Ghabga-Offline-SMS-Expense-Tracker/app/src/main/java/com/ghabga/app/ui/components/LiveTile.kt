package com.ghabga.app.ui.components

import com.ghabga.app.i18n.tr
import androidx.compose.animation.AnimatedVisibility
import androidx.compose.animation.core.Animatable
import androidx.compose.animation.core.LinearEasing
import androidx.compose.animation.core.RepeatMode
import androidx.compose.animation.core.Spring
import androidx.compose.animation.core.animateFloat
import androidx.compose.animation.core.infiniteRepeatable
import androidx.compose.animation.core.rememberInfiniteTransition
import androidx.compose.animation.core.spring
import androidx.compose.animation.core.tween
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.animation.scaleIn
import androidx.compose.animation.slideInVertically
import androidx.compose.animation.slideOutVertically
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.gestures.detectVerticalDragGestures
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.scale
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import com.ghabga.app.model.Direction
import com.ghabga.app.data.Txn
import com.ghabga.app.ui.AppViewModel
import com.ghabga.app.ui.theme.G
import kotlinx.coroutines.delay

/**
 * In-app animated tile that drops in from the top when a new SMS transaction is recorded.
 * Tap to open it, "Change" to re-categorise right there, swipe up to dismiss.
 */
@Composable
fun LiveTxnTiles(vm: AppViewModel, onOpen: (Long) -> Unit, modifier: Modifier = Modifier) {
    val settings by vm.settings.collectAsState()
    val cats by vm.categoryMap.collectAsState()
    val accounts by vm.accounts.collectAsState()
    val changer = rememberCategoryChanger(vm)
    var current by remember { mutableStateOf<Txn?>(null) }
    var visible by remember { mutableStateOf(false) }
    val timer = remember { Animatable(1f) }

    LaunchedEffect(Unit) {
        vm.liveTxns.collect { id ->
            if (!vm.settings.value.inAppTiles) return@collect
            val t = vm.txnNow(id) ?: return@collect
            if (visible) { visible = false; delay(250) }
            current = t
            visible = true
        }
    }
    LaunchedEffect(current, visible) {
        if (!visible) return@LaunchedEffect
        timer.snapTo(1f)
        timer.animateTo(0f, tween(6000, easing = LinearEasing))
        visible = false
    }
    if (!settings.inAppTiles) return

    AnimatedVisibility(
        visible && current != null, modifier.statusBarsPadding().padding(horizontal = 12.dp, vertical = 8.dp),
        enter = slideInVertically(spring(dampingRatio = Spring.DampingRatioMediumBouncy, stiffness = Spring.StiffnessMediumLow)) { -it * 2 } + fadeIn(),
        exit = slideOutVertically(tween(220)) { -it * 2 } + fadeOut(tween(220)),
    ) {
        val t = current ?: return@AnimatedVisibility
        val cat = cats[t.categoryId]
        val acct = accounts.firstOrNull { it.id == t.accountId }
        val pulse = rememberInfiniteTransition(label = "pulse").animateFloat(1f, 1.08f, infiniteRepeatable(tween(700), RepeatMode.Reverse), label = "p")
        Surface(
            shape = RoundedCornerShape(22.dp), tonalElevation = 6.dp, shadowElevation = 10.dp,
            color = MaterialTheme.colorScheme.surface,
            modifier = Modifier.fillMaxWidth()
                .pointerInput(Unit) { detectVerticalDragGestures { _, dy -> if (dy < -8) visible = false } }
                .clickable { visible = false; onOpen(t.id) },
        ) {
            Column {
                Row(Modifier.padding(start = 12.dp, end = 4.dp, top = 10.dp, bottom = 8.dp), verticalAlignment = Alignment.CenterVertically) {
                    AnimatedVisibility(true, enter = scaleIn(spring(dampingRatio = Spring.DampingRatioHighBouncy))) {
                        Box(Modifier.scale(pulse.value).clip(RoundedCornerShape(14.dp)).clickable { changer.open(t) }) { CategoryBadge(cat) }
                    }
                    Spacer(Modifier.width(12.dp))
                    Column(Modifier.weight(1f)) {
                        Text(
                            (if (t.direction == Direction.CREDIT) tr("Received · ") else tr("Spent · ")) + (acct?.name ?: tr("New transaction")),
                            style = MaterialTheme.typography.labelSmall, color = G.colors.muted, maxLines = 1, overflow = TextOverflow.Ellipsis,
                        )
                        Text(t.merchant ?: cat?.label ?: tr("Transaction"), style = MaterialTheme.typography.titleSmall, maxLines = 1, overflow = TextOverflow.Ellipsis)
                        Text(cat?.label ?: tr("Uncategorised"), style = MaterialTheme.typography.bodySmall, color = cat?.let { Color(it.colorArgb) } ?: G.colors.muted, maxLines = 1)
                    }
                    Column(horizontalAlignment = Alignment.End) {
                        Text(signedAmount(t), style = MaterialTheme.typography.titleMedium, color = amountColor(t))
                        TextButton(onClick = { changer.open(t) }) { Text(tr("Change")) }
                    }
                }
                Box(Modifier.fillMaxWidth().height(3.dp).background(MaterialTheme.colorScheme.surfaceVariant)) {
                    Box(Modifier.fillMaxWidth(timer.value).height(3.dp).background(cat?.let { Color(it.colorArgb) } ?: MaterialTheme.colorScheme.primary))
                }
            }
        }
    }
}
