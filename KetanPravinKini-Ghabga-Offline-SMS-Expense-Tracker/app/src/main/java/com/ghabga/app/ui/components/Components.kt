package com.ghabga.app.ui.components

import com.ghabga.app.i18n.tr
import androidx.compose.ui.draw.drawWithContent
import androidx.compose.runtime.setValue

import androidx.compose.animation.animateColorAsState
import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.animation.core.tween
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxScope
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ColumnScope
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.RowScope
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.rounded.ArrowBack
import androidx.compose.material.icons.automirrored.rounded.KeyboardArrowRight
import androidx.compose.material.icons.rounded.Attachment
import androidx.compose.material.icons.rounded.CallSplit
import androidx.compose.material.icons.rounded.Sms
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.SpanStyle
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.buildAnnotatedString
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.text.withStyle
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.ghabga.app.data.Account
import com.ghabga.app.data.Category
import com.ghabga.app.data.Txn
import com.ghabga.app.model.Direction
import com.ghabga.app.model.Money
import com.ghabga.app.model.TxnKind
import com.ghabga.app.ui.icons.IconLibrary
import com.ghabga.app.ui.theme.G
import com.ghabga.app.util.Time

// ------------------------------------------------------------------ layout

@Composable
fun TopBar(title: String, onBack: (() -> Unit)? = null, actions: @Composable RowScope.() -> Unit = {}) {
    Row(
        Modifier.fillMaxWidth().statusBarsPadding().padding(horizontal = 8.dp, vertical = 6.dp).height(48.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        if (onBack != null) IconButton(onClick = onBack) { Icon(Icons.AutoMirrored.Rounded.ArrowBack, tr("Back")) }
        else Spacer(Modifier.width(12.dp))
        Text(title, style = MaterialTheme.typography.titleLarge, modifier = Modifier.weight(1f).padding(start = 4.dp), maxLines = 1, overflow = TextOverflow.Ellipsis)
        actions()
    }
}

@Composable
fun GCard(
    modifier: Modifier = Modifier,
    color: Color = G.colors.card,
    onClick: (() -> Unit)? = null,
    padding: PaddingValues = PaddingValues(16.dp),
    content: @Composable ColumnScope.() -> Unit,
) {
    Surface(
        modifier = modifier.appear().fillMaxWidth().tiltOnTouch(MaterialTheme.shapes.large, maxDeg = if (onClick != null) 8f else 4f)
            .clip(MaterialTheme.shapes.large).let { if (onClick != null) it.bouncyClick(onClick = onClick) else it },
        color = color, shape = MaterialTheme.shapes.large,
    ) { Column(Modifier.padding(padding), content = content) }
}

@Composable
fun SectionHeader(title: String, action: String? = null, onAction: (() -> Unit)? = null, modifier: Modifier = Modifier) {
    Row(modifier.fillMaxWidth().padding(top = 18.dp, bottom = 8.dp), verticalAlignment = Alignment.CenterVertically) {
        Text(title, style = MaterialTheme.typography.titleMedium, modifier = Modifier.weight(1f))
        if (action != null && onAction != null) {
            Row(Modifier.clip(CircleShape).clickable(onClick = onAction).padding(horizontal = 8.dp, vertical = 4.dp), verticalAlignment = Alignment.CenterVertically) {
                Text(action, style = MaterialTheme.typography.labelMedium, color = G.colors.muted)
                Icon(Icons.AutoMirrored.Rounded.KeyboardArrowRight, null, Modifier.size(16.dp), tint = G.colors.muted)
            }
        }
    }
}

@Composable
fun IconBadge(icon: ImageVector, tint: Color, size: Dp = 42.dp, filled: Boolean = false, contentDescription: String? = null) {
    val bg by animateColorAsState(if (filled) tint else tint.copy(alpha = 0.14f), label = "badge")
    Box(
        Modifier.popIn().idleWiggle(icon.name.hashCode()).size(size).clip(RoundedCornerShape(size * 0.32f)).background(bg),
        contentAlignment = Alignment.Center,
    ) {
        androidx.compose.animation.Crossfade(icon, label = "icon") { ic -> Icon(ic, contentDescription, tint = if (filled) Color.White else tint, modifier = Modifier.size(size * 0.5f)) }
    }
}

@Composable
fun CategoryBadge(c: Category?, size: Dp = 42.dp) =
    IconBadge(IconLibrary.get(c?.iconKey), c?.let { Color(it.colorArgb) } ?: G.colors.muted, size, contentDescription = c?.label)

// ------------------------------------------------------------------ money

@Composable
fun amountColor(t: Txn): Color = when {
    t.kind == TxnKind.TRANSFER -> G.colors.muted
    t.direction == Direction.CREDIT -> G.colors.positive
    else -> MaterialTheme.colorScheme.onSurface
}

fun signedAmount(t: Txn): String = (if (t.direction == Direction.CREDIT) "+ " else "- ") + Money.format(t.amountPaise)

/** Big "₹ 12,480.50" with small paise, like the reference balance card. */
@Composable
fun BigAmount(paise: Long, color: Color, size: Int = 38, hidden: Boolean = false, modifier: Modifier = Modifier) {
    @Suppress("NAME_SHADOWING") val paise = animatedPaise(paise)
    val r = Money.region
    val text = if (hidden) buildAnnotatedString { append(Money.hidden()) } else buildAnnotatedString {
        if (paise < 0) append("-")
        if (r.prefix.isNotBlank()) withStyle(SpanStyle(fontSize = (size * 0.7).sp, fontWeight = FontWeight.Medium)) { append(r.prefix) }
        append(Money.rupeesPart(paise))
        if (r.fraction > 0) withStyle(SpanStyle(fontSize = (size * 0.5).sp, fontWeight = FontWeight.Medium)) { append(r.decimalSep + Money.paisePart(paise)) }
        if (r.suffix.isNotBlank()) withStyle(SpanStyle(fontSize = (size * 0.7).sp, fontWeight = FontWeight.Medium)) { append(r.suffix) }
    }
    Text(text, style = MaterialTheme.typography.displayMedium.copy(fontSize = size.sp, lineHeight = (size * 1.15).sp), color = color, modifier = modifier)
}

// ------------------------------------------------------------------ rows

@Composable
fun TxnRow(t: Txn, cat: Category?, account: Account?, onClick: () -> Unit, showDate: Boolean = true, onIconClick: (() -> Unit)? = null, modifier: Modifier = Modifier) {
    Row(
        modifier.fillMaxWidth().clip(MaterialTheme.shapes.medium).clickable(onClick = onClick).padding(horizontal = 4.dp, vertical = 10.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Box(Modifier.clip(RoundedCornerShape(14.dp)).then(if (onIconClick != null) Modifier.clickable(onClickLabel = tr("Change category"), onClick = onIconClick) else Modifier)) {
            CategoryBadge(cat)
        }
        Spacer(Modifier.width(12.dp))
        Column(Modifier.weight(1f)) {
            Text(t.merchant ?: cat?.label ?: tr("Transaction"), style = MaterialTheme.typography.titleSmall, maxLines = 1, overflow = TextOverflow.Ellipsis)
            Row(verticalAlignment = Alignment.CenterVertically) {
                Text(
                    listOfNotNull(cat?.label, account?.name ?: if (t.accountId == 0L) tr("No account") else null, t.foreignCurrency?.let { if (it == "INTL") tr("Intl") else it }).joinToString(" · "),
                    style = MaterialTheme.typography.bodySmall, color = G.colors.muted, maxLines = 1, overflow = TextOverflow.Ellipsis,
                    modifier = Modifier.weight(1f, fill = false),
                )
                if (t.attachmentPath != null) Icon(Icons.Rounded.Attachment, tr("Has attachment"), Modifier.padding(start = 4.dp).size(13.dp), tint = G.colors.muted)
                if (t.smsBody != null) Icon(Icons.Rounded.Sms, tr("From SMS"), Modifier.padding(start = 4.dp).size(12.dp), tint = G.colors.muted)
            }
        }
        Spacer(Modifier.width(8.dp))
        Column(horizontalAlignment = Alignment.End) {
            Text(signedAmount(t), style = MaterialTheme.typography.titleSmall, color = amountColor(t))
            val sub = when {
                t.needsReview -> tr("Review")
                t.kind == TxnKind.TRANSFER -> tr("Contra")
                t.kind == TxnKind.INVESTMENT -> tr("Invested")
                t.excluded -> tr("Excluded")
                showDate -> Time.short(t.timestamp)
                else -> Time.timeOf(t.timestamp)
            }
            Text(sub, style = MaterialTheme.typography.labelSmall, color = if (t.needsReview) MaterialTheme.colorScheme.primary else G.colors.muted)
        }
    }
}

@Composable
/** Note: `onClick` is deliberately the LAST parameter so a trailing lambda is always the click handler. */
fun SettingRow(icon: ImageVector, title: String, subtitle: String? = null, trailing: (@Composable () -> Unit)? = null, onClick: (() -> Unit)? = null) {
    Row(
        Modifier.fillMaxWidth().clip(MaterialTheme.shapes.medium).let { if (onClick != null) it.clickable(onClick = onClick) else it }
            .padding(horizontal = 12.dp, vertical = 12.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Icon(icon, null, tint = MaterialTheme.colorScheme.onSurfaceVariant, modifier = Modifier.size(22.dp))
        Spacer(Modifier.width(14.dp))
        Column(Modifier.weight(1f)) {
            Text(title, style = MaterialTheme.typography.bodyLarge)
            if (subtitle != null) Text(subtitle, style = MaterialTheme.typography.bodySmall, color = G.colors.muted)
        }
        if (trailing != null) trailing()
        else if (onClick != null) Icon(Icons.AutoMirrored.Rounded.KeyboardArrowRight, null, tint = G.colors.muted)
    }
}

@Composable
fun Divider() = HorizontalDivider(color = MaterialTheme.colorScheme.outlineVariant, thickness = 0.8.dp)

@Composable
fun KeyValue(key: String, value: String, valueColor: Color = MaterialTheme.colorScheme.onSurface) {
    Row(Modifier.fillMaxWidth().padding(vertical = 10.dp)) {
        Text(key, style = MaterialTheme.typography.bodyMedium, color = G.colors.muted, modifier = Modifier.weight(1f))
        Text(value, style = MaterialTheme.typography.bodyMedium, color = valueColor)
    }
}

// ------------------------------------------------------------------ progress & charts

@Composable
fun ProgressBar(fraction: Float, modifier: Modifier = Modifier, height: Dp = 8.dp, color: Color? = null) {
    val f by animateFloatAsState(fraction.coerceIn(0f, 1f), tween(700), label = "progress")
    val c = color ?: when {
        fraction >= 1f -> MaterialTheme.colorScheme.error
        fraction >= 0.8f -> G.colors.warning
        else -> MaterialTheme.colorScheme.primary
    }
    val track = G.colors.track
    Canvas(modifier.fillMaxWidth().height(height).semantics { contentDescription = tr("{0} percent", (fraction * 100).toInt()) }) {
        val r = CornerRadius(size.height / 2, size.height / 2)
        drawRoundRect(track, cornerRadius = r)
        if (f > 0f) drawRoundRect(c, size = Size(maxOf(size.height, size.width * f), size.height), cornerRadius = r)
    }
}

/** Segmented ring with gaps and rounded ends, as in the reference analytics screens. */
@Composable
fun Donut(segments: List<Pair<Color, Long>>, modifier: Modifier = Modifier, stroke: Dp = 22.dp, center: @Composable BoxScope.() -> Unit = {}) {
    val total = segments.sumOf { it.second }.coerceAtLeast(1)
    val anim by animateFloatAsState(1f, tween(900), label = "donut")
    val track = G.colors.track
    Box(modifier, contentAlignment = Alignment.Center) {
        Canvas(Modifier.matchParentSizeCompat()) {
            val sw = stroke.toPx()
            val d = minOf(size.width, size.height) - sw
            val topLeft = Offset((size.width - d) / 2, (size.height - d) / 2)
            if (segments.isEmpty() || segments.all { it.second == 0L }) {
                drawArc(track, 0f, 360f, false, topLeft, Size(d, d), style = Stroke(sw))
                return@Canvas
            }
            val gap = if (segments.size > 1) 7f else 0f
            var start = -90f
            for ((c, v) in segments) {
                val sweep = 360f * v / total * anim
                val draw = (sweep - gap).coerceAtLeast(0.8f)
                drawArc(c, start + gap / 2, draw, false, topLeft, Size(d, d), style = Stroke(sw, cap = StrokeCap.Round))
                start += sweep
            }
        }
        center()
    }
}

private fun Modifier.matchParentSizeCompat() = this.then(Modifier.fillMaxWidth().fillMaxHeight())

/** Vertical bars; the [highlight] bar is drawn dark with its value in a pill above. */
@Composable
fun BarChart(data: List<Pair<String, Long>>, highlight: Int, modifier: Modifier = Modifier, onSelect: (Int) -> Unit = {}) {
    val max = (data.maxOfOrNull { it.second } ?: 0L).coerceAtLeast(1)
    val light = MaterialTheme.colorScheme.primary.copy(alpha = 0.28f)
    val dark = MaterialTheme.colorScheme.primary
    Column(modifier) {
        Row(Modifier.fillMaxWidth().height(170.dp), verticalAlignment = Alignment.Bottom, horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            data.forEachIndexed { i, (_, v) ->
                val frac by animateFloatAsState(v.toFloat() / max, tween(600), label = "bar")
                val col by animateColorAsState(if (i == highlight) dark else light, label = "barc")
                Column(Modifier.weight(1f).fillMaxHeight().clickable { onSelect(i) }, horizontalAlignment = Alignment.CenterHorizontally, verticalArrangement = Arrangement.Bottom) {
                    if (i == highlight) {
                        Text(
                            Money.compact(v), style = MaterialTheme.typography.labelSmall, color = MaterialTheme.colorScheme.onPrimary,
                            modifier = Modifier.clip(CircleShape).background(dark).padding(horizontal = 6.dp, vertical = 2.dp), maxLines = 1,
                        )
                        Spacer(Modifier.height(4.dp))
                    }
                    Box(Modifier.fillMaxWidth().fillMaxHeight((frac * 0.82f).coerceAtLeast(0.02f)).clip(RoundedCornerShape(8.dp)).background(col))
                }
            }
        }
        Row(Modifier.fillMaxWidth().padding(top = 6.dp), horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            data.forEachIndexed { i, (label, _) ->
                Text(label, Modifier.weight(1f), style = MaterialTheme.typography.labelSmall, color = if (i == highlight) MaterialTheme.colorScheme.onSurface else G.colors.muted,
                    textAlign = androidx.compose.ui.text.style.TextAlign.Center, maxLines = 1)
            }
        }
    }
}

@Composable
fun LegendItem(color: Color, label: String, value: String, modifier: Modifier = Modifier) {
    Row(modifier.padding(vertical = 4.dp), verticalAlignment = Alignment.CenterVertically) {
        Box(Modifier.size(9.dp).clip(CircleShape).background(color))
        Spacer(Modifier.width(8.dp))
        Text(label, style = MaterialTheme.typography.bodySmall, modifier = Modifier.weight(1f), maxLines = 1, overflow = TextOverflow.Ellipsis)
        Text(value, style = MaterialTheme.typography.labelMedium)
    }
}

// ------------------------------------------------------------------ selectors

/** Pill tab row (Spending / Income / ...) with the selected pill filled. */
@Composable
fun PillTabs(options: List<String>, selected: Int, onSelect: (Int) -> Unit, modifier: Modifier = Modifier) {
    Row(modifier.fillMaxWidth().clip(CircleShape).background(MaterialTheme.colorScheme.surfaceContainerHigh).padding(4.dp)) {
        options.forEachIndexed { i, label ->
            val sel = i == selected
            val bg by animateColorAsState(if (sel) MaterialTheme.colorScheme.primary else Color.Transparent, label = "tab")
            Box(
                Modifier.weight(1f).clip(CircleShape).background(bg).clickable { onSelect(i) }.padding(vertical = 9.dp),
                contentAlignment = Alignment.Center,
            ) {
                Text(label, style = MaterialTheme.typography.labelLarge, color = if (sel) MaterialTheme.colorScheme.onPrimary else MaterialTheme.colorScheme.onSurfaceVariant, maxLines = 1)
            }
        }
    }
}

@Composable
fun ChipRow(options: List<String>, selected: Int, onSelect: (Int) -> Unit, modifier: Modifier = Modifier) {
    Row(modifier.horizontalScroll(rememberScrollState()), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        options.forEachIndexed { i, o -> Pill(o, i == selected) { onSelect(i) } }
    }
}

@Composable
fun Pill(label: String, selected: Boolean, leading: ImageVector? = null, onClick: () -> Unit) {
    val bg = if (selected) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.surfaceContainerLowest
    val fg = if (selected) MaterialTheme.colorScheme.onPrimary else MaterialTheme.colorScheme.onSurface
    Row(
        Modifier.clip(CircleShape).background(bg)
            .border(1.dp, if (selected) Color.Transparent else MaterialTheme.colorScheme.outlineVariant, CircleShape)
            .clickable(onClick = onClick).padding(horizontal = 14.dp, vertical = 8.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        if (leading != null) { Icon(leading, null, Modifier.size(16.dp), tint = fg); Spacer(Modifier.width(6.dp)) }
        Text(label, style = MaterialTheme.typography.labelLarge, color = fg, maxLines = 1)
    }
}

@Composable
fun EmptyState(icon: ImageVector, title: String, text: String, modifier: Modifier = Modifier, action: @Composable (() -> Unit)? = null) {
    Column(modifier.fillMaxWidth().padding(vertical = 36.dp, horizontal = 24.dp), horizontalAlignment = Alignment.CenterHorizontally) {
        IconBadge(icon, MaterialTheme.colorScheme.primary, 60.dp)
        Spacer(Modifier.height(14.dp))
        Text(title, style = MaterialTheme.typography.titleMedium)
        Spacer(Modifier.height(4.dp))
        Text(text, style = MaterialTheme.typography.bodyMedium, color = G.colors.muted, textAlign = androidx.compose.ui.text.style.TextAlign.Center)
        if (action != null) { Spacer(Modifier.height(16.dp)); action() }
    }
}

@Composable
fun Tag(text: String, color: Color = MaterialTheme.colorScheme.primary) {
    Text(
        "#$text", style = MaterialTheme.typography.labelMedium, color = color,
        modifier = Modifier.clip(CircleShape).background(color.copy(alpha = 0.12f)).padding(horizontal = 10.dp, vertical = 4.dp),
    )
}

@Composable
fun SplitIcon() = Icon(Icons.Rounded.CallSplit, null)

@Composable
fun Label(text: String, modifier: Modifier = Modifier) =
    Text(text.uppercase(), style = MaterialTheme.typography.labelSmall.copy(letterSpacing = 1.sp), color = G.colors.muted, modifier = modifier.padding(top = 14.dp, bottom = 6.dp))

val smallMuted: TextStyle @Composable get() = MaterialTheme.typography.bodySmall.copy(color = G.colors.muted)

/** Single-line text that shrinks (down to 60%) instead of being cut off — for large font / display-size settings. */
@Composable
fun FitText(text: String, style: androidx.compose.ui.text.TextStyle, color: Color, modifier: Modifier = Modifier) {
    var scale by androidx.compose.runtime.remember(text, style) { androidx.compose.runtime.mutableFloatStateOf(1f) }
    var ready by androidx.compose.runtime.remember(text, style) { androidx.compose.runtime.mutableStateOf(false) }
    Text(
        text, modifier = modifier.drawWithContent { if (ready) drawContent() },
        style = style.copy(fontSize = style.fontSize * scale, lineHeight = style.lineHeight * scale), color = color,
        maxLines = 1, softWrap = false,
        onTextLayout = { r -> if (r.didOverflowWidth && scale > 0.6f) scale -= 0.07f else ready = true },
    )
}
