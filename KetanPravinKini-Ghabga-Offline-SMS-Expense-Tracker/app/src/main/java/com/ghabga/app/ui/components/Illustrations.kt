package com.ghabga.app.ui.components

import androidx.compose.animation.core.RepeatMode
import androidx.compose.animation.core.animateFloat
import androidx.compose.animation.core.infiniteRepeatable
import androidx.compose.animation.core.rememberInfiniteTransition
import androidx.compose.animation.core.tween
import androidx.compose.foundation.Canvas
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.drawscope.DrawScope
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.drawscope.rotate

private val Deep = Color(0xFF0B2A1F)
private val Leather = Color(0xFF214C3A)
private val LeatherLight = Color(0xFF2F6A50)
private val Gold = Color(0xFFE9C46A)
private val GoldDark = Color(0xFFB98B2E)
private val Leaf = Color(0xFF8FD16A)
private val Glass = Color(0x33FFFFFF)

/** A soft pedestal under each illustration, like the reference 3D renders. */
private fun DrawScope.pedestal(cx: Float, y: Float, w: Float) {
    drawOval(Brush.verticalGradient(listOf(Color(0xFF1C4A38), Color(0xFF0E3326)), startY = y - w * 0.1f, endY = y + w * 0.2f),
        topLeft = Offset(cx - w / 2, y - w * 0.09f), size = Size(w, w * 0.26f))
    drawOval(Color(0xFF2A6149), topLeft = Offset(cx - w / 2, y - w * 0.12f), size = Size(w, w * 0.2f))
}

@Composable
private fun bob(): Float {
    val t = rememberInfiniteTransition(label = "bob")
    val v by t.animateFloat(0f, 1f, infiniteRepeatable(tween(2200), RepeatMode.Reverse), label = "bobv")
    return v
}

@Composable
fun WalletIllustration(modifier: Modifier = Modifier) {
    val b = bob()
    Canvas(modifier) {
        val s = size.minDimension
        val cx = size.width / 2
        val base = size.height * 0.82f
        pedestal(cx, base, s * 0.62f)
        val lift = -b * s * 0.025f
        rotate(-12f, Offset(cx, base - s * 0.3f)) {
            val w = s * 0.5f; val h = s * 0.4f
            val left = cx - w / 2; val top = base - s * 0.1f - h + lift
            // card peeking out
            drawRoundRect(Brush.linearGradient(listOf(Color(0xFF2B7D5C), Color(0xFF175A41))), Offset(left + w * 0.12f, top - h * 0.22f), Size(w * 0.62f, h * 0.55f), CornerRadius(s * 0.03f))
            drawRoundRect(Gold, Offset(left + w * 0.2f, top - h * 0.12f), Size(w * 0.13f, h * 0.1f), CornerRadius(s * 0.008f))
            // wallet body
            drawRoundRect(Brush.verticalGradient(listOf(LeatherLight, Leather, Deep), startY = top, endY = top + h), Offset(left, top), Size(w, h), CornerRadius(s * 0.06f))
            // flap
            drawRoundRect(Brush.horizontalGradient(listOf(Leather, LeatherLight)), Offset(left + w * 0.58f, top + h * 0.3f), Size(w * 0.46f, h * 0.36f), CornerRadius(s * 0.05f))
            drawCircle(Color(0xFF173F30), s * 0.022f, Offset(left + w * 0.9f, top + h * 0.48f))
            // stitching
            drawRoundRect(Color(0x33FFFFFF), Offset(left + s * 0.02f, top + s * 0.02f), Size(w - s * 0.04f, h - s * 0.04f), CornerRadius(s * 0.05f),
                style = Stroke(s * 0.004f, pathEffect = androidx.compose.ui.graphics.PathEffect.dashPathEffect(floatArrayOf(s * 0.012f, s * 0.01f))))
        }
    }
}

@Composable
fun JarIllustration(modifier: Modifier = Modifier) {
    val b = bob()
    Canvas(modifier) {
        val s = size.minDimension
        val cx = size.width / 2
        val base = size.height * 0.82f
        pedestal(cx, base, s * 0.58f)
        val w = s * 0.34f; val h = s * 0.42f
        val left = cx - w / 2; val top = base - s * 0.06f - h
        // coins inside
        for (row in 0 until 7) for (col in 0 until 4) {
            val x = left + w * 0.16f + col * w * 0.22f + (row % 2) * w * 0.1f
            val y = top + h * 0.94f - row * h * 0.11f
            if (x > left + w * 0.9f) continue
            drawOval(Brush.verticalGradient(listOf(Gold, GoldDark), startY = y - s * 0.02f, endY = y + s * 0.02f), Offset(x - s * 0.045f, y - s * 0.018f), Size(s * 0.09f, s * 0.036f))
        }
        // glass jar
        drawRoundRect(Glass, Offset(left, top), Size(w, h), CornerRadius(s * 0.06f))
        drawRoundRect(Color(0x55FFFFFF), Offset(left, top), Size(w, h), CornerRadius(s * 0.06f), style = Stroke(s * 0.008f))
        drawRoundRect(Color(0x66FFFFFF), Offset(left + w * 0.1f, top + h * 0.12f), Size(w * 0.07f, h * 0.6f), CornerRadius(s * 0.03f))
        // lid rim
        drawRoundRect(Color(0x88FFFFFF), Offset(left - w * 0.04f, top - h * 0.05f), Size(w * 1.08f, h * 0.08f), CornerRadius(s * 0.02f))
        // sprout
        val stemBase = Offset(cx, top - h * 0.02f)
        val sway = (b - 0.5f) * 6f
        rotate(sway, stemBase) {
            drawLine(Color(0xFF5FA845), stemBase, Offset(cx, top - h * 0.38f), s * 0.014f, StrokeCap.Round)
            leaf(Offset(cx, top - h * 0.3f), s * 0.16f, -35f)
            leaf(Offset(cx, top - h * 0.36f), s * 0.13f, 215f)
        }
    }
}

private fun DrawScope.leaf(at: Offset, len: Float, angle: Float) {
    rotate(angle, at) {
        val p = Path().apply {
            moveTo(at.x, at.y)
            quadraticTo(at.x + len * 0.5f, at.y - len * 0.42f, at.x + len, at.y)
            quadraticTo(at.x + len * 0.5f, at.y + len * 0.42f, at.x, at.y)
            close()
        }
        drawPath(p, Brush.linearGradient(listOf(Leaf, Color(0xFF4E9A3A)), start = at, end = Offset(at.x + len, at.y)))
    }
}

@Composable
fun ShieldIllustration(modifier: Modifier = Modifier) {
    val b = bob()
    Canvas(modifier) {
        val s = size.minDimension
        val cx = size.width / 2
        val base = size.height * 0.82f
        pedestal(cx, base, s * 0.62f)
        // card behind
        rotate(-14f, Offset(cx - s * 0.1f, base - s * 0.25f)) {
            drawRoundRect(Brush.linearGradient(listOf(Color(0xFF2B7D5C), Color(0xFF123F2E))), Offset(cx - s * 0.3f, base - s * 0.48f), Size(s * 0.36f, s * 0.42f), CornerRadius(s * 0.04f))
            drawRoundRect(Gold, Offset(cx - s * 0.25f, base - s * 0.4f), Size(s * 0.08f, s * 0.06f), CornerRadius(s * 0.008f))
        }
        val lift = -b * s * 0.02f
        val top = base - s * 0.58f + lift
        val w = s * 0.36f
        val shield = Path().apply {
            moveTo(cx + s * 0.02f, top)
            cubicTo(cx + w * 0.4f, top + s * 0.06f, cx + w * 0.62f, top + s * 0.06f, cx + w * 0.62f, top + s * 0.06f)
            lineTo(cx + w * 0.62f, top + s * 0.26f)
            cubicTo(cx + w * 0.62f, top + s * 0.42f, cx + s * 0.1f, top + s * 0.5f, cx + s * 0.02f, top + s * 0.53f)
            cubicTo(cx - s * 0.06f, top + s * 0.5f, cx - w * 0.58f, top + s * 0.42f, cx - w * 0.58f, top + s * 0.26f)
            lineTo(cx - w * 0.58f, top + s * 0.06f)
            cubicTo(cx - w * 0.58f, top + s * 0.06f, cx - w * 0.36f, top + s * 0.06f, cx + s * 0.02f, top)
            close()
        }
        drawPath(shield, Brush.linearGradient(listOf(Color(0xFFDCEBDD), Color(0xFF9FC6AE)), start = Offset(cx - w, top), end = Offset(cx + w, top + s * 0.5f)))
        drawPath(shield, Color(0x22000000), style = Stroke(s * 0.006f))
        // padlock
        val lx = cx + s * 0.02f; val ly = top + s * 0.27f
        drawArc(GoldDark, 180f, 180f, false, Offset(lx - s * 0.055f, ly - s * 0.1f), Size(s * 0.11f, s * 0.12f), style = Stroke(s * 0.022f))
        drawRoundRect(Brush.verticalGradient(listOf(Gold, GoldDark), startY = ly - s * 0.04f, endY = ly + s * 0.08f), Offset(lx - s * 0.08f, ly - s * 0.04f), Size(s * 0.16f, s * 0.12f), CornerRadius(s * 0.02f))
        drawCircle(Color(0xFF6B4E14), s * 0.014f, Offset(lx, ly + s * 0.012f))
    }
}
