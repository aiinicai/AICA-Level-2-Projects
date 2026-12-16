package com.ghabga.app.ui.components

import androidx.compose.animation.core.Animatable
import androidx.compose.animation.core.FastOutSlowInEasing
import androidx.compose.animation.core.Spring
import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.animation.core.spring
import androidx.compose.animation.core.animateFloat
import androidx.compose.animation.togetherWith
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.layout.offset
import androidx.compose.foundation.layout.size
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.drawWithContent
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.animation.core.tween
import androidx.compose.foundation.LocalIndication
import androidx.compose.foundation.clickable
import androidx.compose.foundation.interaction.MutableInteractionSource
import androidx.compose.foundation.interaction.collectIsPressedAsState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.remember
import androidx.compose.ui.Modifier
import androidx.compose.ui.composed
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.unit.dp
import com.ghabga.app.ui.theme.LocalReduceMotion
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch

/** Tiles rise and fade in when they first appear; [index] staggers a list so cards cascade in. */
fun Modifier.appear(index: Int = 0): Modifier = composed {
    if (LocalReduceMotion.current) return@composed this
    val p = remember { Animatable(0f) }
    LaunchedEffect(Unit) {
        delay((index.coerceIn(0, 8) * 45).toLong())
        p.animateTo(1f, tween(420, easing = FastOutSlowInEasing))
    }
    val dy = with(androidx.compose.ui.platform.LocalDensity.current) { 18.dp.toPx() }
    graphicsLayer {
        alpha = p.value
        translationY = (1f - p.value) * dy
        val s = 0.96f + 0.04f * p.value
        scaleX = s; scaleY = s
    }
}

/** Icons pop in with a little overshoot. */
fun Modifier.popIn(delayMs: Int = 0): Modifier = composed {
    if (LocalReduceMotion.current) return@composed this
    val p = remember { Animatable(0.4f) }
    LaunchedEffect(Unit) { delay(delayMs.toLong()); p.animateTo(1f, spring(dampingRatio = Spring.DampingRatioMediumBouncy, stiffness = Spring.StiffnessMediumLow)) }
    graphicsLayer { scaleX = p.value; scaleY = p.value; alpha = ((p.value - 0.4f) / 0.6f).coerceIn(0f, 1f) }
}

/** Clickable that squishes on press and springs back. */
fun Modifier.bouncyClick(enabled: Boolean = true, onClick: () -> Unit): Modifier = composed {
    val interaction = remember { MutableInteractionSource() }
    val pressed by interaction.collectIsPressedAsState()
    val reduce = LocalReduceMotion.current
    val scale by animateFloatAsState(if (pressed && !reduce) 0.95f else 1f, spring(dampingRatio = Spring.DampingRatioMediumBouncy, stiffness = Spring.StiffnessMedium), label = "press")
    graphicsLayer { scaleX = scale; scaleY = scale }.clickable(interaction, LocalIndication.current, enabled = enabled, onClick = onClick)
}

/** Counts a money value up from its previous value (0 on first show). */
@Composable
fun animatedPaise(target: Long, ms: Int = 900): Long {
    if (LocalReduceMotion.current) return target
    val a = remember { Animatable(0f) }
    val from = remember { longArrayOf(0L) }
    val to = remember { longArrayOf(0L) }
    LaunchedEffect(target) {
        from[0] = from[0] + ((to[0] - from[0]) * a.value).toLong()
        to[0] = target
        a.snapTo(0f)
        launch { a.animateTo(1f, tween(ms, easing = FastOutSlowInEasing)) }
    }
    return from[0] + ((to[0] - from[0]) * a.value).toLong()
}

// ------------------------------------------------------------------ touch tilt, float, wiggle, shine

/**
 * Tilts toward the finger in 3D while pressed, with a soft glare where you touch, then springs back with a wobble.
 * Observes touches without consuming them, so clicks and scrolling keep working.
 */
fun Modifier.tiltOnTouch(shape: androidx.compose.ui.graphics.Shape = androidx.compose.ui.graphics.RectangleShape, maxDeg: Float = 8f, glare: Boolean = true): Modifier = composed {
    if (LocalReduceMotion.current) return@composed this
    var pressed by remember { mutableStateOf(false) }
    var norm by remember { mutableStateOf(androidx.compose.ui.geometry.Offset.Zero) }
    var touch by remember { mutableStateOf(androidx.compose.ui.geometry.Offset.Zero) }
    val soft = spring<Float>(dampingRatio = 0.42f, stiffness = Spring.StiffnessLow)
    val rx by animateFloatAsState(if (pressed) -norm.y * maxDeg else 0f, if (pressed) spring(stiffness = Spring.StiffnessMediumLow) else soft, label = "rx")
    val ry by animateFloatAsState(if (pressed) norm.x * maxDeg else 0f, if (pressed) spring(stiffness = Spring.StiffnessMediumLow) else soft, label = "ry")
    val p by animateFloatAsState(if (pressed) 1f else 0f, tween(if (pressed) 120 else 320), label = "glare")
    this.pointerInput(Unit) {
        awaitPointerEventScope {
            while (true) {
                val e = awaitPointerEvent(androidx.compose.ui.input.pointer.PointerEventPass.Initial)
                val c = e.changes.firstOrNull() ?: continue
                if (c.pressed && size.width > 0 && size.height > 0) {
                    touch = c.position
                    norm = androidx.compose.ui.geometry.Offset(
                        ((c.position.x / size.width) - 0.5f).coerceIn(-0.5f, 0.5f) * 2f,
                        ((c.position.y / size.height) - 0.5f).coerceIn(-0.5f, 0.5f) * 2f,
                    )
                    pressed = true
                } else pressed = false
            }
        }
    }.graphicsLayer {
        rotationX = rx; rotationY = ry
        cameraDistance = 14f * density
        val s = 1f - 0.025f * p
        scaleX = s; scaleY = s
        this.shape = shape; clip = true
    }.drawWithContent {
        drawContent()
        if (glare && p > 0.01f) drawRect(
            androidx.compose.ui.graphics.Brush.radialGradient(
                listOf(androidx.compose.ui.graphics.Color.White.copy(alpha = 0.28f * p), androidx.compose.ui.graphics.Color.Transparent),
                center = touch, radius = size.maxDimension * 0.65f,
            ),
        )
    }
}

/** Gentle idle bobbing and swaying, phase-shifted by [index] so a grid of tiles moves like it's floating. */
fun Modifier.floating(index: Int = 0, amplitude: androidx.compose.ui.unit.Dp = 3.dp): Modifier = composed {
    if (LocalReduceMotion.current) return@composed this
    val t = androidx.compose.animation.core.rememberInfiniteTransition(label = "float")
    val ph by t.animateFloat(0f, (2 * Math.PI).toFloat(), androidx.compose.animation.core.infiniteRepeatable(tween(3400 + (index % 5) * 230, easing = androidx.compose.animation.core.LinearEasing)), label = "ph")
    val a = with(androidx.compose.ui.platform.LocalDensity.current) { amplitude.toPx() }
    graphicsLayer {
        translationY = kotlin.math.sin(ph + index * 0.9f) * a
        rotationZ = kotlin.math.sin(ph * 0.5f + index) * 0.5f
    }
}

/** Icons give a quick wiggle every few seconds. */
fun Modifier.idleWiggle(seed: Int = 0): Modifier = composed {
    if (LocalReduceMotion.current) return@composed this
    val t = androidx.compose.animation.core.rememberInfiniteTransition(label = "wiggle")
    val p by t.animateFloat(0f, 1f, androidx.compose.animation.core.infiniteRepeatable(tween(5600 + (kotlin.math.abs(seed) % 7) * 450, easing = androidx.compose.animation.core.LinearEasing)), label = "w")
    graphicsLayer {
        val w = ((p - 0.86f) / 0.1f).coerceIn(0f, 1f)
        rotationZ = if (w in 0.001f..0.999f) kotlin.math.sin(w * 6 * Math.PI.toFloat()) * 11f * (1f - w) else 0f
        val s = if (w in 0.001f..0.999f) 1f + 0.08f * kotlin.math.sin(w * Math.PI.toFloat()) else 1f
        scaleX = s; scaleY = s
    }
}

/** A diagonal light sweep that crosses the surface every few seconds (hero cards). */
fun Modifier.shine(periodMs: Int = 4600, alpha: Float = 0.16f): Modifier = composed {
    if (LocalReduceMotion.current) return@composed this
    val t = androidx.compose.animation.core.rememberInfiniteTransition(label = "shine")
    val p by t.animateFloat(-1f, 2.2f, androidx.compose.animation.core.infiniteRepeatable(tween(periodMs, easing = androidx.compose.animation.core.LinearEasing)), label = "s")
    drawWithContent {
        drawContent()
        if (p in -0.4f..1.4f) {
            val w = size.width
            val x = p * w
            drawRect(
                androidx.compose.ui.graphics.Brush.linearGradient(
                    listOf(androidx.compose.ui.graphics.Color.Transparent, androidx.compose.ui.graphics.Color.White.copy(alpha = alpha), androidx.compose.ui.graphics.Color.Transparent),
                    start = androidx.compose.ui.geometry.Offset(x - w * 0.3f, 0f), end = androidx.compose.ui.geometry.Offset(x + w * 0.05f, size.height),
                ),
            )
        }
    }
}

// ------------------------------------------------------------------ flip tile, rolling digits, step indicator

/** A tile that flips over in 3D when tapped to reveal more on its back. */
@Composable
fun FlipTile(
    modifier: Modifier = Modifier,
    front: @Composable androidx.compose.foundation.layout.BoxScope.() -> Unit,
    back: @Composable androidx.compose.foundation.layout.BoxScope.() -> Unit,
) {
    var flipped by androidx.compose.runtime.saveable.rememberSaveable { mutableStateOf(false) }
    val reduce = LocalReduceMotion.current
    val rot by animateFloatAsState(if (flipped) 180f else 0f, if (reduce) tween(0) else spring(dampingRatio = 0.62f, stiffness = 110f), label = "flip")
    androidx.compose.foundation.layout.Box(
        modifier.graphicsLayer { rotationY = rot; cameraDistance = 18f * density }
            .clickable(remember { MutableInteractionSource() }, null) { flipped = !flipped },
    ) {
        if (rot <= 90f) androidx.compose.foundation.layout.Box(Modifier.matchParentSize(), content = front)
        else androidx.compose.foundation.layout.Box(Modifier.matchParentSize().graphicsLayer { rotationY = 180f }, content = back)
    }
}

/** Odometer-style text: each digit rolls into place (from 0 on first show), staggered left to right. */
@Composable
fun RollingText(text: String, style: androidx.compose.ui.text.TextStyle, color: androidx.compose.ui.graphics.Color, modifier: Modifier = Modifier, delayMs: Long = 150) {
    val reduce = LocalReduceMotion.current
    var shown by remember { mutableStateOf(if (reduce) text else text.map { if (it.isDigit()) '0' else it }.joinToString("")) }
    LaunchedEffect(text) { if (!reduce) delay(delayMs); shown = text }
    androidx.compose.foundation.layout.Row(modifier) {
        shown.forEachIndexed { i, ch ->
            androidx.compose.runtime.key(shown.length - i) {
                androidx.compose.animation.AnimatedContent(
                    ch,
                    transitionSpec = {
                        val d = 380 + i * 55
                        (androidx.compose.animation.slideInVertically(tween(d)) { it } + androidx.compose.animation.fadeIn(tween(d)))
                            .togetherWith(androidx.compose.animation.slideOutVertically(tween(d)) { -it } + androidx.compose.animation.fadeOut(tween(d)))
                            .using(androidx.compose.animation.SizeTransform(clip = true))
                    },
                    label = "digit",
                ) { c -> androidx.compose.material3.Text(c.toString(), style = style, color = color, maxLines = 1, softWrap = false) }
            }
        }
    }
}

/** "1 2 3 4 5 6" step indicator: a pill slides to the active step, which grows. */
@Composable
fun StepIndicator(count: Int, current: Int, color: androidx.compose.ui.graphics.Color, onSelect: (Int) -> Unit, modifier: Modifier = Modifier) {
    val dotSize = 30.dp
    val gap = 10.dp
    val x by androidx.compose.animation.core.animateDpAsState((dotSize + gap) * current, spring(dampingRatio = 0.6f, stiffness = Spring.StiffnessMediumLow), label = "pill")
    androidx.compose.foundation.layout.Box(modifier) {
        androidx.compose.foundation.layout.Box(
            Modifier.offset { androidx.compose.ui.unit.IntOffset(x.roundToPx(), 0) }.size(dotSize)
                .androidx_clipCircle().background(color),
        )
        androidx.compose.foundation.layout.Row(horizontalArrangement = androidx.compose.foundation.layout.Arrangement.spacedBy(gap)) {
            repeat(count) { i ->
                val sel = i == current
                val sc by animateFloatAsState(if (sel) 1.12f else 1f, spring(dampingRatio = 0.5f), label = "sc")
                androidx.compose.foundation.layout.Box(
                    Modifier.size(dotSize).graphicsLayer { scaleX = sc; scaleY = sc }.androidx_clipCircle()
                        .border(1.dp, color.copy(alpha = if (sel) 0f else 0.5f), androidx.compose.foundation.shape.CircleShape)
                        .clickable { onSelect(i) },
                    contentAlignment = androidx.compose.ui.Alignment.Center,
                ) {
                    androidx.compose.material3.Text("${i + 1}", style = androidx.compose.material3.MaterialTheme.typography.labelLarge,
                        color = if (sel) androidx.compose.ui.graphics.Color.White else color)
                }
            }
        }
    }
}

private fun Modifier.androidx_clipCircle(): Modifier = this.clip(androidx.compose.foundation.shape.CircleShape)
