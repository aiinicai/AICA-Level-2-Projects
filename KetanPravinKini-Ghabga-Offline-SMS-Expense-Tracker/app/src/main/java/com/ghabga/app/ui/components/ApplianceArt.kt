package com.ghabga.app.ui.components

import androidx.compose.animation.core.LinearEasing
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
import androidx.compose.ui.geometry.Rect
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.drawscope.DrawScope
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.drawscope.clipPath
import androidx.compose.ui.graphics.drawscope.rotate
import androidx.compose.ui.graphics.drawscope.translate
import com.ghabga.app.model.ApplianceType
import kotlin.math.PI
import kotlin.math.cos
import kotlin.math.sin

private val Body = Color(0xFFF4F6F5)
private val BodyShade = Color(0xFFDCE2DF)
private val Line = Color(0xFF2B3A33)
private val Steel = Color(0xFFB7C1BC)
private val Glass1 = Color(0xFF9FD3F0)
private val Glass2 = Color(0xFF3F7FAF)
private val Accent = Color(0xFF2E9461)
private val Warm = Color(0xFFFFB547)
private val Hot = Color(0xFFE5533D)

/**
 * Large animated, physically-specific appliance illustrations for the Warranty locker
 * (e.g. a front-load washer has a round door with a spinning drum, a 32" TV is drawn smaller than a 65").
 */
@Composable
fun ApplianceArt(type: ApplianceType, variant: String?, modifier: Modifier = Modifier, animate: Boolean = true) {
    val inf = rememberInfiniteTransition(label = "appliance")
    val spin by inf.animateFloat(0f, 1f, infiniteRepeatable(tween(2400, easing = LinearEasing)), label = "spin")
    val pulse by inf.animateFloat(0f, 1f, infiniteRepeatable(tween(1600), RepeatMode.Reverse), label = "pulse")
    val bob by inf.animateFloat(-1f, 1f, infiniteRepeatable(tween(2600), RepeatMode.Reverse), label = "bob")
    val t = if (animate) spin else 0.15f
    val p = if (animate) pulse else 0.5f
    val b = if (animate) bob else 0f
    Canvas(modifier) {
        val w = size.width; val h = size.height
        // soft floor shadow
        drawOval(Color.Black.copy(alpha = 0.10f), Offset(w * 0.18f, h * 0.9f), Size(w * 0.64f, h * 0.06f))
        translate(top = b * h * 0.012f) {
            when (type) {
                ApplianceType.WASHING_MACHINE -> washer(variant, t, p)
                ApplianceType.TV -> tv(variant, t)
                ApplianceType.REFRIGERATOR -> fridge(variant, t, p)
                ApplianceType.AC -> ac(variant, t)
                ApplianceType.MICROWAVE -> microwave(t, p)
                ApplianceType.LAPTOP -> laptop(variant, t, p)
                ApplianceType.PHONE -> phone(variant, t)
                ApplianceType.WATER_PURIFIER -> purifier(t)
                ApplianceType.GEYSER -> geyser(t, p)
                ApplianceType.FAN -> fan(variant, t)
                ApplianceType.MIXER -> mixer(t)
                ApplianceType.DISHWASHER -> dishwasher(t)
                ApplianceType.CHIMNEY -> chimney(t)
                ApplianceType.VACUUM -> vacuum(variant, t)
                ApplianceType.OTHER -> parcel(p)
            }
        }
    }
}

// ----------------------------------------------------------------------------- helpers

private fun DrawScope.box(l: Float, t: Float, r: Float, b: Float, radius: Float, fill: Brush = Brush.verticalGradient(listOf(Body, BodyShade), t, b)) {
    drawRoundRect(fill, Offset(l, t), Size(r - l, b - t), CornerRadius(radius))
    drawRoundRect(Line, Offset(l, t), Size(r - l, b - t), CornerRadius(radius), style = Stroke(size.minDimension * 0.012f))
}

private fun DrawScope.knob(c: Offset, r: Float, angle: Float = 0f) {
    drawCircle(Steel, r, c); drawCircle(Line, r, c, style = Stroke(size.minDimension * 0.008f))
    val a = angle * 2 * PI.toFloat()
    drawLine(Line, c, Offset(c.x + cos(a) * r * 0.8f, c.y + sin(a) * r * 0.8f), size.minDimension * 0.01f, StrokeCap.Round)
}

private fun DrawScope.led(c: Offset, r: Float, color: Color, on: Float) = drawCircle(color.copy(alpha = 0.35f + 0.65f * on), r, c)

private fun DrawScope.wave(rect: Rect, level: Float, phase: Float, color: Color) {
    val path = Path().apply {
        val y0 = rect.bottom - rect.height * level
        moveTo(rect.left, rect.bottom); lineTo(rect.left, y0)
        var x = rect.left
        while (x <= rect.right) { lineTo(x, y0 + sin((x - rect.left) / rect.width * 4 * PI.toFloat() + phase * 2 * PI.toFloat()) * rect.height * 0.04f); x += rect.width / 24 }
        lineTo(rect.right, rect.bottom); close()
    }
    drawPath(path, color)
}

// ----------------------------------------------------------------------------- appliances

private fun DrawScope.washer(variant: String?, t: Float, p: Float) {
    val w = size.width; val h = size.height; val s = size.minDimension
    when {
        variant?.startsWith("Top", true) == true -> {
            box(w * 0.2f, h * 0.24f, w * 0.8f, h * 0.9f, s * 0.05f)
            // back control panel
            box(w * 0.2f, h * 0.12f, w * 0.8f, h * 0.26f, s * 0.04f)
            knob(Offset(w * 0.32f, h * 0.19f), s * 0.04f, t)
            led(Offset(w * 0.6f, h * 0.19f), s * 0.015f, Accent, p); led(Offset(w * 0.66f, h * 0.19f), s * 0.015f, Warm, 1 - p)
            // glass lid seen from above (ellipse) with swirling clothes
            val lid = Rect(w * 0.28f, h * 0.3f, w * 0.72f, h * 0.48f)
            drawOval(Brush.radialGradient(listOf(Glass1, Glass2), lid.center, lid.width * 0.6f), lid.topLeft, lid.size)
            clipPath(Path().apply { addOval(lid) }) {
                for (i in 0 until 3) {
                    val a = (t + i / 3f) * 2 * PI.toFloat()
                    drawCircle(listOf(Hot, Warm, Accent)[i].copy(alpha = 0.85f), s * 0.05f, Offset(lid.center.x + cos(a) * lid.width * 0.25f, lid.center.y + sin(a) * lid.height * 0.25f))
                }
            }
            drawOval(Line, lid.topLeft, lid.size, style = Stroke(s * 0.012f))
            drawLine(Line, Offset(w * 0.32f, h * 0.6f), Offset(w * 0.68f, h * 0.6f), s * 0.01f, StrokeCap.Round)
        }
        variant?.startsWith("Semi", true) == true -> {
            box(w * 0.14f, h * 0.22f, w * 0.86f, h * 0.9f, s * 0.05f)
            for ((i, cx) in listOf(0.33f, 0.67f).withIndex()) {
                val lid = Rect(w * (cx - 0.15f), h * 0.27f, w * (cx + 0.15f), h * 0.4f)
                drawOval(Brush.radialGradient(listOf(Glass1, Glass2), lid.center, lid.width * 0.6f), lid.topLeft, lid.size)
                drawOval(Line, lid.topLeft, lid.size, style = Stroke(s * 0.01f))
                knob(Offset(w * cx, h * 0.5f), s * 0.04f, if (i == 0) t else -t * 2)
            }
            drawLine(Line, Offset(w * 0.5f, h * 0.24f), Offset(w * 0.5f, h * 0.88f), s * 0.008f)
        }
        else -> { // Front load
            box(w * 0.18f, h * 0.1f, w * 0.82f, h * 0.9f, s * 0.05f)
            drawLine(Line, Offset(w * 0.18f, h * 0.24f), Offset(w * 0.82f, h * 0.24f), s * 0.008f)
            knob(Offset(w * 0.68f, h * 0.17f), s * 0.04f, t)
            box(w * 0.26f, h * 0.14f, w * 0.44f, h * 0.2f, s * 0.01f, Brush.linearGradient(listOf(Color(0xFF1B2A23), Color(0xFF34473E))))
            led(Offset(w * 0.53f, h * 0.17f), s * 0.014f, Accent, p)
            val c = Offset(w * 0.5f, h * 0.57f)
            val r = w * 0.22f
            drawCircle(Steel, r * 1.12f, c); drawCircle(Line, r * 1.12f, c, style = Stroke(s * 0.012f))
            drawCircle(Brush.radialGradient(listOf(Glass1, Glass2), c, r), r, c)
            clipPath(Path().apply { addOval(Rect(c, r)) }) {
                wave(Rect(c.x - r, c.y - r, c.x + r, c.y + r), 0.42f, t, Color(0xFF5FA8D8).copy(alpha = 0.8f))
                rotate(t * 360f, c) {
                    for (i in 0 until 3) {
                        val a = i * 2 * PI.toFloat() / 3
                        drawCircle(listOf(Hot, Warm, Accent)[i], r * 0.24f, Offset(c.x + cos(a) * r * 0.5f, c.y + sin(a) * r * 0.5f))
                    }
                }
                drawArc(Color.White.copy(alpha = 0.35f), 200f, 60f, false, Offset(c.x - r * 0.8f, c.y - r * 0.8f), Size(r * 1.6f, r * 1.6f), style = Stroke(s * 0.02f, cap = StrokeCap.Round))
            }
            drawCircle(Line, r, c, style = Stroke(s * 0.012f))
        }
    }
}

private fun DrawScope.tv(variant: String?, t: Float) {
    val w = size.width; val h = size.height; val s = size.minDimension
    val inch = variant?.substringBefore(' ')?.toFloatOrNull() ?: 43f
    val scale = (0.5f + (inch - 32f) / (75f - 32f) * 0.46f).coerceIn(0.5f, 0.96f)
    val tvW = w * scale; val tvH = tvW * 9f / 16f
    val l = (w - tvW) / 2; val top = h * 0.78f - tvH
    // stand
    drawLine(Line, Offset(w * 0.5f - tvW * 0.3f, h * 0.88f), Offset(w * 0.5f - tvW * 0.22f, h * 0.78f), s * 0.016f, StrokeCap.Round)
    drawLine(Line, Offset(w * 0.5f + tvW * 0.3f, h * 0.88f), Offset(w * 0.5f + tvW * 0.22f, h * 0.78f), s * 0.016f, StrokeCap.Round)
    drawRoundRect(Color(0xFF151A18), Offset(l, top), Size(tvW, tvH), CornerRadius(s * 0.02f))
    val scr = Rect(l + s * 0.014f, top + s * 0.014f, l + tvW - s * 0.014f, top + tvH - s * 0.014f)
    clipPath(Path().apply { addRect(scr) }) {
        drawRect(Brush.verticalGradient(listOf(Color(0xFF3A6FD8), Color(0xFFF2A65A)), scr.top, scr.bottom), scr.topLeft, scr.size)
        val sunX = scr.left + scr.width * (0.15f + 0.7f * t)
        drawCircle(Color(0xFFFFE08A), scr.height * 0.14f, Offset(sunX, scr.top + scr.height * 0.42f))
        val hills = Path().apply {
            moveTo(scr.left, scr.bottom)
            var x = scr.left
            while (x <= scr.right + 1) { lineTo(x, scr.bottom - scr.height * (0.22f + 0.1f * sin((x - scr.left) / scr.width * 6f + t * 6.28f))); x += scr.width / 30 }
            lineTo(scr.right, scr.bottom); close()
        }
        drawPath(hills, Color(0xFF1F5A43))
    }
    drawRoundRect(Line, Offset(l, top), Size(tvW, tvH), CornerRadius(s * 0.02f), style = Stroke(s * 0.01f))
}

private fun DrawScope.fridge(variant: String?, t: Float, p: Float) {
    val w = size.width; val h = size.height; val s = size.minDimension
    val v = variant ?: "Double door"
    val wide = v.startsWith("Side") || v.startsWith("French")
    val l = if (wide) w * 0.18f else w * 0.27f; val r = if (wide) w * 0.82f else w * 0.73f
    box(l, h * 0.06f, r, h * 0.9f, s * 0.04f)
    val handle = { x: Float, y1: Float, y2: Float -> drawLine(Steel, Offset(x, y1), Offset(x, y2), s * 0.022f, StrokeCap.Round) }
    when {
        v.startsWith("Single") -> { handle(r - w * 0.06f, h * 0.3f, h * 0.5f); drawLine(Line, Offset(l + w * 0.03f, h * 0.22f), Offset(r - w * 0.03f, h * 0.22f), s * 0.004f) }
        v.startsWith("Side") -> {
            drawLine(Line, Offset(w * 0.5f, h * 0.06f), Offset(w * 0.5f, h * 0.9f), s * 0.01f)
            handle(w * 0.46f, h * 0.3f, h * 0.6f); handle(w * 0.54f, h * 0.3f, h * 0.6f)
            box(w * 0.27f, h * 0.2f, w * 0.42f, h * 0.36f, s * 0.015f, Brush.verticalGradient(listOf(Color(0xFF1B2A23), Color(0xFF34473E))))
            drawCircle(Color(0xFF9FD3F0).copy(alpha = 0.6f + 0.4f * p), s * 0.012f, Offset(w * 0.345f, h * 0.33f))
        }
        v.startsWith("French") -> {
            drawLine(Line, Offset(l, h * 0.58f), Offset(r, h * 0.58f), s * 0.01f)
            drawLine(Line, Offset(w * 0.5f, h * 0.06f), Offset(w * 0.5f, h * 0.58f), s * 0.01f)
            handle(w * 0.46f, h * 0.25f, h * 0.45f); handle(w * 0.54f, h * 0.25f, h * 0.45f)
            drawLine(Steel, Offset(w * 0.38f, h * 0.64f), Offset(w * 0.62f, h * 0.64f), s * 0.022f, StrokeCap.Round)
        }
        else -> { // double door: freezer on top
            drawLine(Line, Offset(l, h * 0.34f), Offset(r, h * 0.34f), s * 0.01f)
            handle(r - w * 0.06f, h * 0.14f, h * 0.27f); handle(r - w * 0.06f, h * 0.42f, h * 0.62f)
        }
    }
    // frost sparkles
    for (i in 0 until 5) {
        val ph = (t + i * 0.2f) % 1f
        val a = sin(ph * PI.toFloat())
        val x = l + (r - l) * (0.2f + 0.15f * i); val y = h * (0.12f + 0.05f * ((i * 7) % 5))
        drawLine(Color.White.copy(alpha = a), Offset(x - s * 0.02f * a, y), Offset(x + s * 0.02f * a, y), s * 0.006f, StrokeCap.Round)
        drawLine(Color.White.copy(alpha = a), Offset(x, y - s * 0.02f * a), Offset(x, y + s * 0.02f * a), s * 0.006f, StrokeCap.Round)
        drawCircle(Glass1.copy(alpha = a * 0.6f), s * 0.006f, Offset(x, y))
    }
}

private fun DrawScope.ac(variant: String?, t: Float) {
    val w = size.width; val h = size.height; val s = size.minDimension
    when {
        variant?.startsWith("Window", true) == true -> {
            box(w * 0.2f, h * 0.25f, w * 0.8f, h * 0.72f, s * 0.03f)
            for (i in 0 until 6) drawLine(Line.copy(alpha = 0.5f), Offset(w * 0.26f, h * (0.32f + i * 0.045f)), Offset(w * 0.6f, h * (0.32f + i * 0.045f)), s * 0.008f)
            knob(Offset(w * 0.7f, h * 0.38f), s * 0.035f, t); knob(Offset(w * 0.7f, h * 0.55f), s * 0.035f, -t)
        }
        variant?.startsWith("Portable", true) == true -> {
            box(w * 0.32f, h * 0.18f, w * 0.68f, h * 0.88f, s * 0.05f)
            for (i in 0 until 4) drawLine(Line.copy(alpha = 0.5f), Offset(w * 0.38f, h * (0.26f + i * 0.04f)), Offset(w * 0.62f, h * (0.26f + i * 0.04f)), s * 0.008f)
            drawPath(Path().apply { moveTo(w * 0.68f, h * 0.4f); cubicTo(w * 0.85f, h * 0.4f, w * 0.85f, h * 0.15f, w * 0.92f, h * 0.1f) }, Steel, style = Stroke(s * 0.04f, cap = StrokeCap.Round))
        }
        else -> { // split wall unit
            box(w * 0.1f, h * 0.22f, w * 0.9f, h * 0.44f, s * 0.06f)
            drawLine(Line, Offset(w * 0.16f, h * 0.4f), Offset(w * 0.84f, h * 0.4f), s * 0.008f)
            box(w * 0.66f, h * 0.27f, w * 0.8f, h * 0.33f, s * 0.01f, Brush.linearGradient(listOf(Color(0xFF1B2A23), Color(0xFF34473E))))
            drawCircle(Color(0xFF7FE0A0), s * 0.01f, Offset(w * 0.7f, h * 0.3f))
        }
    }
    // cool air
    val baseY = if (variant?.startsWith("Window", true) == true) h * 0.72f else if (variant?.startsWith("Portable", true) == true) h * 0.3f else h * 0.46f
    for (i in 0 until 4) {
        val ph = (t + i * 0.25f) % 1f
        val x = w * (0.25f + i * 0.17f)
        val path = Path().apply {
            moveTo(x, baseY + ph * h * 0.05f)
            cubicTo(x - w * 0.04f, baseY + h * (0.1f + ph * 0.1f), x + w * 0.04f, baseY + h * (0.18f + ph * 0.1f), x, baseY + h * (0.26f + ph * 0.1f))
        }
        drawPath(path, Glass1.copy(alpha = (1 - ph) * 0.9f), style = Stroke(s * 0.014f, cap = StrokeCap.Round))
    }
}

private fun DrawScope.microwave(t: Float, p: Float) {
    val w = size.width; val h = size.height; val s = size.minDimension
    box(w * 0.12f, h * 0.28f, w * 0.88f, h * 0.8f, s * 0.04f)
    val win = Rect(w * 0.18f, h * 0.34f, w * 0.64f, h * 0.74f)
    drawRoundRect(Brush.radialGradient(listOf(Warm.copy(alpha = 0.55f + 0.35f * p), Color(0xFF3A2A12)), win.center, win.width * 0.7f), win.topLeft, win.size, CornerRadius(s * 0.02f))
    // rotating plate with a bowl
    val plate = Rect(win.left + win.width * 0.12f, win.bottom - win.height * 0.32f, win.right - win.width * 0.12f, win.bottom - win.height * 0.08f)
    drawOval(Color.White.copy(alpha = 0.5f), plate.topLeft, plate.size)
    val bx = plate.center.x + cos(t * 2 * PI.toFloat()) * plate.width * 0.22f
    val bowl = Path().apply { moveTo(bx - s * 0.08f, plate.center.y - s * 0.05f); quadraticTo(bx, plate.center.y + s * 0.05f, bx + s * 0.08f, plate.center.y - s * 0.05f); close() }
    drawPath(bowl, Hot)
    drawRoundRect(Line, win.topLeft, win.size, CornerRadius(s * 0.02f), style = Stroke(s * 0.01f))
    box(w * 0.69f, h * 0.36f, w * 0.83f, h * 0.43f, s * 0.008f, Brush.linearGradient(listOf(Color(0xFF1B2A23), Color(0xFF34473E))))
    for (r in 0 until 3) for (c in 0 until 3) drawCircle(Steel, s * 0.012f, Offset(w * (0.715f + c * 0.045f), h * (0.5f + r * 0.06f)))
}

private fun DrawScope.laptop(variant: String?, t: Float, p: Float) {
    val w = size.width; val h = size.height; val s = size.minDimension
    val inch = variant?.substringBefore(' ')?.toFloatOrNull() ?: 14f
    val k = (0.82f + (inch - 13f) * 0.05f).coerceIn(0.8f, 1f)
    val sl = w * (0.5f - 0.32f * k); val sr = w * (0.5f + 0.32f * k)
    drawRoundRect(Color(0xFF1C2421), Offset(sl, h * 0.22f), Size(sr - sl, h * 0.44f), CornerRadius(s * 0.02f))
    val scr = Rect(sl + s * 0.02f, h * 0.24f, sr - s * 0.02f, h * 0.64f)
    drawRect(Brush.linearGradient(listOf(Color(0xFF14332A), Color(0xFF1F5A43)), scr.topLeft, scr.bottomRight), scr.topLeft, scr.size)
    for (i in 0 until 5) {
        val len = listOf(0.6f, 0.4f, 0.75f, 0.5f, 0.3f)[i] * (if (i == 4) t else 1f)
        drawLine(listOf(Color(0xFFB5E36B), Glass1, Warm, Glass1, Color.White)[i], Offset(scr.left + scr.width * 0.08f, scr.top + scr.height * (0.15f + i * 0.16f)),
            Offset(scr.left + scr.width * (0.08f + 0.8f * len), scr.top + scr.height * (0.15f + i * 0.16f)), s * 0.014f, StrokeCap.Round)
    }
    val base = Path().apply { moveTo(sl - w * 0.06f, h * 0.7f); lineTo(sr + w * 0.06f, h * 0.7f); lineTo(sr + w * 0.02f, h * 0.66f); lineTo(sl - w * 0.02f, h * 0.66f); close() }
    drawPath(base, Brush.verticalGradient(listOf(Steel, Color(0xFF8C9792)), h * 0.66f, h * 0.7f))
    drawPath(base, Line, style = Stroke(s * 0.008f))
    led(Offset(w * 0.5f, h * 0.68f), s * 0.006f, Accent, p)
}

private fun DrawScope.phone(variant: String?, t: Float) {
    val w = size.width; val h = size.height; val s = size.minDimension
    val l = w * 0.34f; val r = w * 0.66f; val top = h * 0.1f; val bot = h * 0.88f
    drawRoundRect(Color(0xFF151A18), Offset(l, top), Size(r - l, bot - top), CornerRadius(s * 0.06f))
    val scr = Rect(l + s * 0.015f, top + s * 0.015f, r - s * 0.015f, bot - s * 0.015f)
    drawRoundRect(Brush.verticalGradient(listOf(Color(0xFF6B5BD8), Color(0xFF2FA3A3)), scr.top, scr.bottom), scr.topLeft, scr.size, CornerRadius(s * 0.05f))
    if (variant == "iPhone") drawRoundRect(Color(0xFF151A18), Offset(w * 0.45f, top + s * 0.03f), Size(w * 0.1f, s * 0.025f), CornerRadius(s * 0.02f))
    else drawCircle(Color(0xFF151A18), s * 0.012f, Offset(w * 0.5f, top + s * 0.04f))
    val y = scr.top + scr.height * (0.15f + 0.1f * kotlin.math.min(1f, t * 3f))
    drawRoundRect(Color.White.copy(alpha = if (t < 0.85f) 0.9f else (1 - t) * 6f), Offset(scr.left + s * 0.02f, y), Size(scr.width - s * 0.04f, scr.height * 0.1f), CornerRadius(s * 0.02f))
    for (r2 in 0 until 3) for (c in 0 until 3) drawRoundRect(Color.White.copy(alpha = 0.5f), Offset(scr.left + scr.width * (0.12f + c * 0.28f), scr.top + scr.height * (0.45f + r2 * 0.14f)),
        Size(scr.width * 0.18f, scr.width * 0.18f), CornerRadius(s * 0.015f))
}

private fun DrawScope.purifier(t: Float) {
    val w = size.width; val h = size.height; val s = size.minDimension
    box(w * 0.3f, h * 0.08f, w * 0.7f, h * 0.62f, s * 0.08f, Brush.verticalGradient(listOf(Color(0xFFEAF6FB), Color(0xFFC5E3F0)), h * 0.08f, h * 0.62f))
    drawCircle(Glass2.copy(alpha = 0.8f), s * 0.035f, Offset(w * 0.5f, h * 0.22f))
    drawLine(Steel, Offset(w * 0.5f, h * 0.62f), Offset(w * 0.5f, h * 0.67f), s * 0.03f, StrokeCap.Round)
    // glass filling up
    val glass = Rect(w * 0.42f, h * 0.74f, w * 0.58f, h * 0.9f)
    wave(glass, 0.15f + 0.7f * t, t * 3, Glass1)
    drawPath(Path().apply { moveTo(glass.left, glass.top); lineTo(glass.left + s * 0.01f, glass.bottom); lineTo(glass.right - s * 0.01f, glass.bottom); lineTo(glass.right, glass.top) }, Line, style = Stroke(s * 0.01f))
    for (i in 0 until 3) {
        val ph = (t * 3 + i / 3f) % 1f
        drawCircle(Glass2, s * 0.012f, Offset(w * 0.5f, h * (0.68f + ph * 0.12f)))
    }
}

private fun DrawScope.geyser(t: Float, p: Float) {
    val w = size.width; val h = size.height; val s = size.minDimension
    box(w * 0.3f, h * 0.22f, w * 0.7f, h * 0.84f, s * 0.12f)
    drawCircle(Color(0xFF1B2A23), s * 0.06f, Offset(w * 0.5f, h * 0.45f))
    drawArc(Brush.sweepGradient(listOf(Accent, Warm, Hot)), 140f, 260f * (0.4f + 0.6f * p), false, Offset(w * 0.5f - s * 0.05f, h * 0.45f - s * 0.05f), Size(s * 0.1f, s * 0.1f), style = Stroke(s * 0.012f, cap = StrokeCap.Round))
    drawLine(Steel, Offset(w * 0.42f, h * 0.84f), Offset(w * 0.42f, h * 0.92f), s * 0.02f); drawLine(Steel, Offset(w * 0.58f, h * 0.84f), Offset(w * 0.58f, h * 0.92f), s * 0.02f)
    for (i in 0 until 3) {
        val ph = (t + i / 3f) % 1f
        val x = w * (0.4f + i * 0.1f)
        val path = Path().apply { moveTo(x, h * 0.2f - ph * h * 0.02f); cubicTo(x - w * 0.03f, h * (0.15f - ph * 0.04f), x + w * 0.03f, h * (0.11f - ph * 0.04f), x, h * (0.06f - ph * 0.04f)) }
        drawPath(path, Hot.copy(alpha = (1 - ph) * 0.8f), style = Stroke(s * 0.012f, cap = StrokeCap.Round))
    }
}

private fun DrawScope.fan(variant: String?, t: Float) {
    val w = size.width; val h = size.height; val s = size.minDimension
    val ceiling = variant == null || variant.startsWith("Ceiling", true)
    val c = if (ceiling) Offset(w * 0.5f, h * 0.48f) else Offset(w * 0.5f, h * 0.38f)
    val r = if (ceiling) w * 0.4f else w * 0.26f
    if (ceiling) drawLine(Line, Offset(w * 0.5f, 0f), c, s * 0.02f)
    else {
        drawLine(Line, c, Offset(w * 0.5f, h * 0.84f), s * 0.025f)
        drawOval(Line, Offset(w * 0.34f, h * 0.82f), Size(w * 0.32f, h * 0.06f))
        drawCircle(Line.copy(alpha = 0.25f), r * 1.1f, c, style = Stroke(s * 0.008f))
        for (i in 0 until 12) { val a = i * PI.toFloat() / 6; drawLine(Line.copy(alpha = 0.2f), c, Offset(c.x + cos(a) * r * 1.1f, c.y + sin(a) * r * 1.1f), s * 0.004f) }
    }
    rotate(t * 360f * 3, c) {
        for (i in 0 until 3) {
            rotate(i * 120f, c) {
                drawRoundRect(Brush.linearGradient(listOf(Color(0xFF8C6A4F), Color(0xFFB8926F))), Offset(c.x - r * 0.1f, c.y - r), Size(r * 0.2f, r * 0.85f), CornerRadius(r * 0.1f))
            }
        }
    }
    drawCircle(Steel, r * 0.16f, c); drawCircle(Line, r * 0.16f, c, style = Stroke(s * 0.01f))
}

private fun DrawScope.mixer(t: Float) {
    val w = size.width; val h = size.height; val s = size.minDimension
    box(w * 0.3f, h * 0.66f, w * 0.7f, h * 0.88f, s * 0.04f)
    knob(Offset(w * 0.5f, h * 0.77f), s * 0.04f, t * 3)
    val jar = Path().apply { moveTo(w * 0.32f, h * 0.18f); lineTo(w * 0.68f, h * 0.18f); lineTo(w * 0.62f, h * 0.65f); lineTo(w * 0.38f, h * 0.65f); close() }
    drawPath(jar, Glass1.copy(alpha = 0.5f))
    clipPath(jar) {
        val fill = Path().apply { moveTo(w * 0.3f, h * 0.4f); var x = w * 0.3f; while (x <= w * 0.7f) { lineTo(x, h * 0.4f + sin(x / w * 20 + t * 6.28f * 3) * h * 0.03f); x += w * 0.02f }; lineTo(w * 0.7f, h * 0.7f); lineTo(w * 0.3f, h * 0.7f); close() }
        drawPath(fill, Color(0xFFF2A65A).copy(alpha = 0.85f))
        rotate(t * 360f * 4, Offset(w * 0.5f, h * 0.58f)) { drawLine(Steel, Offset(w * 0.42f, h * 0.58f), Offset(w * 0.58f, h * 0.58f), s * 0.02f, StrokeCap.Round) }
    }
    drawPath(jar, Line, style = Stroke(s * 0.01f))
    drawRoundRect(Line, Offset(w * 0.34f, h * 0.13f), Size(w * 0.32f, h * 0.05f), CornerRadius(s * 0.02f))
}

private fun DrawScope.dishwasher(t: Float) {
    val w = size.width; val h = size.height; val s = size.minDimension
    box(w * 0.2f, h * 0.12f, w * 0.8f, h * 0.9f, s * 0.04f)
    drawLine(Line, Offset(w * 0.2f, h * 0.24f), Offset(w * 0.8f, h * 0.24f), s * 0.008f)
    drawLine(Steel, Offset(w * 0.36f, h * 0.31f), Offset(w * 0.64f, h * 0.31f), s * 0.025f, StrokeCap.Round)
    for (i in 0 until 4) led(Offset(w * (0.5f + i * 0.06f), h * 0.18f), s * 0.012f, Accent, if ((t * 4).toInt() == i) 1f else 0f)
    for (i in 0 until 6) {
        val ph = (t + i / 6f) % 1f
        drawCircle(Glass1.copy(alpha = 1 - ph), s * (0.015f + 0.01f * (i % 3)), Offset(w * (0.3f + i * 0.08f), h * (0.85f - ph * 0.5f)), style = Stroke(s * 0.006f))
    }
}

private fun DrawScope.chimney(t: Float) {
    val w = size.width; val h = size.height; val s = size.minDimension
    box(w * 0.43f, h * 0.06f, w * 0.57f, h * 0.42f, s * 0.01f)
    val hood = Path().apply { moveTo(w * 0.4f, h * 0.42f); lineTo(w * 0.6f, h * 0.42f); lineTo(w * 0.86f, h * 0.62f); lineTo(w * 0.14f, h * 0.62f); close() }
    drawPath(hood, Brush.verticalGradient(listOf(Steel, Color(0xFF8C9792)), h * 0.42f, h * 0.62f)); drawPath(hood, Line, style = Stroke(s * 0.01f))
    drawRect(Color(0xFF1B2A23), Offset(w * 0.14f, h * 0.62f), Size(w * 0.72f, h * 0.03f))
    for (i in 0 until 3) {
        val ph = (t + i / 3f) % 1f
        drawCircle(Color.Gray.copy(alpha = (1 - ph) * 0.35f), s * (0.04f + ph * 0.05f), Offset(w * (0.38f + i * 0.12f), h * (0.86f - ph * 0.2f)))
    }
}

private fun DrawScope.vacuum(variant: String?, t: Float) {
    val w = size.width; val h = size.height; val s = size.minDimension
    if (variant == null || variant.startsWith("Robot", true)) {
        val x = w * 0.5f + sin(t * 2 * PI.toFloat()) * w * 0.12f
        for (i in 0 until 8) drawCircle(Accent.copy(alpha = 0.25f), s * 0.008f, Offset(w * (0.2f + i * 0.08f), h * 0.82f))
        drawOval(Color(0xFF2B2F2D), Offset(x - w * 0.24f, h * 0.48f), Size(w * 0.48f, h * 0.3f))
        drawOval(Color(0xFF4B524E), Offset(x - w * 0.2f, h * 0.5f), Size(w * 0.4f, h * 0.22f))
        drawCircle(Steel, s * 0.05f, Offset(x, h * 0.6f))
        drawCircle(Color(0xFF7FE0A0), s * 0.01f, Offset(x + w * 0.1f, h * 0.58f))
    } else {
        box(w * 0.2f, h * 0.55f, w * 0.52f, h * 0.84f, s * 0.08f)
        drawPath(Path().apply { moveTo(w * 0.5f, h * 0.62f); cubicTo(w * 0.7f, h * 0.5f, w * 0.75f, h * 0.3f, w * 0.72f, h * 0.15f) }, Line, style = Stroke(s * 0.025f, cap = StrokeCap.Round))
        drawLine(Steel, Offset(w * 0.72f, h * 0.15f), Offset(w * 0.84f, h * 0.86f), s * 0.025f, StrokeCap.Round)
        drawRoundRect(Line, Offset(w * 0.76f, h * 0.84f), Size(w * 0.16f, h * 0.04f), CornerRadius(s * 0.02f))
    }
}

private fun DrawScope.parcel(p: Float) {
    val w = size.width; val h = size.height; val s = size.minDimension
    box(w * 0.22f, h * 0.34f, w * 0.78f, h * 0.86f, s * 0.03f, Brush.verticalGradient(listOf(Color(0xFFE2B77E), Color(0xFFC79457)), h * 0.34f, h * 0.86f))
    drawRect(Accent, Offset(w * 0.46f, h * 0.34f), Size(w * 0.08f, h * 0.52f))
    val bowY = h * (0.3f - 0.02f * p)
    drawOval(Accent, Offset(w * 0.36f, bowY - h * 0.05f), Size(w * 0.14f, h * 0.08f))
    drawOval(Accent, Offset(w * 0.5f, bowY - h * 0.05f), Size(w * 0.14f, h * 0.08f))
}
