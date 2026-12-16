package com.ghabga.app.ui.components

import androidx.compose.foundation.Canvas
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.drawscope.DrawScope
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.drawscope.clipPath

/** Skin tones offered in the profile picker: base, shade, highlight. */
val AvatarTones: List<Triple<Color, Color, Color>> = listOf(
    Triple(Color(0xFFF1D0B9), Color(0xFFDDB094), Color(0xFFFBE4D3)),
    Triple(Color(0xFFDDAA84), Color(0xFFC48E68), Color(0xFFEDC3A2)),
    Triple(Color(0xFFBF845C), Color(0xFFA36B46), Color(0xFFD49C76)),
    Triple(Color(0xFF8A5A3C), Color(0xFF6F452C), Color(0xFFA06C4B)),
)

/**
 * Portrait-style default avatar used when there's no photo: gender ("female" / "male" / neutral), style
 * ("pro": blazer & collar, "casual": tee / top / hoodie) and skin tone. Drawn as a clean, proportioned
 * illustration with soft studio lighting.
 */
@Composable
fun PersonAvatar(gender: String, modifier: Modifier = Modifier, animate: Boolean = false, style: String = "pro", tone: Int = 1) {
    val (skin, shade, light) = AvatarTones[tone.coerceIn(0, AvatarTones.lastIndex)]
    val pro = style != "casual"
    Canvas(modifier) {
        val s = size.minDimension
        fun o(x: Float, y: Float) = Offset(x * s, y * s)
        val circle = Path().apply { addOval(androidx.compose.ui.geometry.Rect(0f, 0f, s, s)) }
        clipPath(circle) {
            // Studio backdrop
            drawRect(
                Brush.radialGradient(
                    if (pro) listOf(Color(0xFFC9D3DD), Color(0xFF8C9BAA)) else listOf(Color(0xFFF3E3D3), Color(0xFFD9B99B)),
                    center = o(0.5f, 0.35f), radius = s * 0.8f,
                ),
            )
            val hair = Color(0xFF231812)
            val hairHi = Color(0xFF4A3426)
            val female = gender == "female"
            val male = gender == "male"

            // Long hair falls behind the shoulders
            if (female) {
                val back = Path().apply {
                    moveTo(0.30f * s, 0.34f * s)
                    cubicTo(0.24f * s, 0.55f * s, 0.25f * s, 0.72f * s, 0.22f * s, 0.86f * s)
                    lineTo(0.78f * s, 0.86f * s)
                    cubicTo(0.75f * s, 0.72f * s, 0.76f * s, 0.55f * s, 0.70f * s, 0.34f * s)
                    close()
                }
                drawPath(back, Brush.verticalGradient(listOf(hair, hairHi.copy(alpha = 0.95f), hair), startY = 0.3f * s, endY = 0.86f * s))
            }

            // Neck with the shadow under the jaw
            drawRect(Brush.verticalGradient(listOf(shade, skin), startY = 0.55f * s, endY = 0.70f * s), topLeft = o(0.43f, 0.54f), size = Size(0.14f * s, 0.2f * s))

            // Clothing
            drawTorso(s, gender, pro, skin, shade)

            // Ears
            for (x in listOf(0.335f, 0.665f)) {
                drawOval(shade, topLeft = o(x - 0.026f, 0.37f), size = Size(0.052f * s, 0.09f * s))
                drawOval(skin, topLeft = o(x - 0.018f, 0.38f), size = Size(0.036f * s, 0.07f * s))
            }

            // Head: slightly tapered towards the chin
            val head = Path().apply {
                moveTo(0.5f * s, 0.20f * s)
                cubicTo(0.61f * s, 0.20f * s, 0.67f * s, 0.29f * s, 0.665f * s, 0.40f * s)
                cubicTo(0.66f * s, 0.50f * s, 0.60f * s, 0.585f * s, 0.5f * s, 0.595f * s)
                cubicTo(0.40f * s, 0.585f * s, 0.34f * s, 0.50f * s, 0.335f * s, 0.40f * s)
                cubicTo(0.33f * s, 0.29f * s, 0.39f * s, 0.20f * s, 0.5f * s, 0.20f * s)
                close()
            }
            drawPath(head, Brush.radialGradient(listOf(light, skin, shade), center = o(0.45f, 0.36f), radius = s * 0.30f))
            // Cheek / jaw contour
            drawPath(head, Brush.horizontalGradient(listOf(shade.copy(alpha = 0.35f), Color.Transparent, Color.Transparent, shade.copy(alpha = 0.35f)), startX = 0.33f * s, endX = 0.67f * s))
            if (male && !pro) drawPath(head, Brush.verticalGradient(listOf(Color.Transparent, Color.Transparent, hair.copy(alpha = 0.16f)), startY = 0.40f * s, endY = 0.6f * s)) // light stubble

            // Brows
            val browW = if (female) 0.010f * s else 0.014f * s
            drawLine(hair, o(0.405f, 0.352f), o(0.468f, 0.345f), browW, StrokeCap.Round)
            drawLine(hair, o(0.532f, 0.345f), o(0.595f, 0.352f), browW, StrokeCap.Round)

            // Eyes: almond whites, iris, upper lid
            for (cx in listOf(0.437f, 0.563f)) {
                val eye = Path().apply {
                    moveTo((cx - 0.030f) * s, 0.392f * s)
                    quadraticBezierTo(cx * s, 0.372f * s, (cx + 0.030f) * s, 0.392f * s)
                    quadraticBezierTo(cx * s, 0.408f * s, (cx - 0.030f) * s, 0.392f * s)
                    close()
                }
                drawPath(eye, Color(0xFFF4EFEA))
                clipPath(eye) {
                    drawCircle(Color(0xFF4B3022), radius = 0.013f * s, center = o(cx, 0.390f))
                    drawCircle(Color(0xFF1A110C), radius = 0.0065f * s, center = o(cx, 0.390f))
                    drawCircle(Color.White.copy(alpha = 0.85f), radius = 0.0028f * s, center = o(cx + 0.004f, 0.386f))
                }
                drawPath(Path().apply {
                    moveTo((cx - 0.031f) * s, 0.393f * s); quadraticBezierTo(cx * s, 0.370f * s, (cx + 0.031f) * s, 0.393f * s)
                }, Color(0xFF2A1A12), style = Stroke(width = (if (female) 0.0075f else 0.006f) * s, cap = StrokeCap.Round))
            }

            // Nose: side shadow and nostril hint
            drawPath(Path().apply {
                moveTo(0.505f * s, 0.405f * s); quadraticBezierTo(0.522f * s, 0.455f * s, 0.512f * s, 0.472f * s)
            }, shade, style = Stroke(width = 0.008f * s, cap = StrokeCap.Round))
            drawPath(Path().apply {
                moveTo(0.478f * s, 0.474f * s); quadraticBezierTo(0.5f * s, 0.486f * s, 0.522f * s, 0.474f * s)
            }, shade.copy(alpha = 0.9f), style = Stroke(width = 0.007f * s, cap = StrokeCap.Round))

            // Lips with a soft smile
            val lip = if (female) Color(0xFFB4565A) else lerpColor(shade, Color(0xFF9E5B50), 0.45f)
            val upper = Path().apply {
                moveTo(0.455f * s, 0.522f * s)
                quadraticBezierTo(0.48f * s, 0.510f * s, 0.5f * s, 0.516f * s)
                quadraticBezierTo(0.52f * s, 0.510f * s, 0.545f * s, 0.522f * s)
                quadraticBezierTo(0.5f * s, 0.528f * s, 0.455f * s, 0.522f * s)
                close()
            }
            val lower = Path().apply {
                moveTo(0.458f * s, 0.523f * s)
                quadraticBezierTo(0.5f * s, 0.548f * s, 0.542f * s, 0.523f * s)
                quadraticBezierTo(0.5f * s, 0.530f * s, 0.458f * s, 0.523f * s)
                close()
            }
            drawPath(upper, lip); drawPath(lower, lip.copy(alpha = 0.85f))

            // Front hair
            when {
                female -> {
                    val fringe = Path().apply {
                        moveTo(0.33f * s, 0.42f * s)
                        cubicTo(0.30f * s, 0.24f * s, 0.42f * s, 0.15f * s, 0.54f * s, 0.17f * s)
                        cubicTo(0.66f * s, 0.18f * s, 0.71f * s, 0.30f * s, 0.67f * s, 0.44f * s)
                        cubicTo(0.65f * s, 0.34f * s, 0.60f * s, 0.27f * s, 0.52f * s, 0.26f * s)
                        cubicTo(0.45f * s, 0.30f * s, 0.39f * s, 0.32f * s, 0.36f * s, 0.44f * s)
                        close()
                    }
                    drawPath(fringe, Brush.linearGradient(listOf(hairHi, hair), start = o(0.4f, 0.16f), end = o(0.6f, 0.4f)))
                    // Small studs
                    drawCircle(Color(0xFFE2C275), radius = 0.008f * s, center = o(0.338f, 0.455f))
                    drawCircle(Color(0xFFE2C275), radius = 0.008f * s, center = o(0.662f, 0.455f))
                }
                male -> {
                    val cap = Path().apply {
                        moveTo(0.335f * s, 0.39f * s)
                        cubicTo(0.32f * s, 0.24f * s, 0.41f * s, 0.165f * s, 0.51f * s, 0.168f * s)
                        cubicTo(0.62f * s, 0.17f * s, 0.69f * s, 0.25f * s, 0.665f * s, 0.39f * s)
                        cubicTo(0.655f * s, 0.32f * s, 0.635f * s, 0.29f * s, 0.60f * s, 0.285f * s)
                        cubicTo(0.53f * s, 0.27f * s, 0.46f * s, 0.30f * s, 0.40f * s, 0.29f * s)
                        cubicTo(0.37f * s, 0.30f * s, 0.345f * s, 0.33f * s, 0.335f * s, 0.39f * s)
                        close()
                    }
                    drawPath(cap, Brush.linearGradient(listOf(hairHi, hair), start = o(0.45f, 0.17f), end = o(0.55f, 0.36f)))
                    // Side part highlight
                    drawLine(hairHi.copy(alpha = 0.7f), o(0.42f, 0.205f), o(0.40f, 0.27f), 0.006f * s, StrokeCap.Round)
                }
                else -> {
                    val crop = Path().apply {
                        moveTo(0.335f * s, 0.40f * s)
                        cubicTo(0.31f * s, 0.23f * s, 0.42f * s, 0.16f * s, 0.52f * s, 0.17f * s)
                        cubicTo(0.64f * s, 0.18f * s, 0.70f * s, 0.27f * s, 0.665f * s, 0.41f * s)
                        cubicTo(0.64f * s, 0.33f * s, 0.58f * s, 0.30f * s, 0.50f * s, 0.31f * s)
                        cubicTo(0.43f * s, 0.30f * s, 0.37f * s, 0.32f * s, 0.335f * s, 0.40f * s)
                        close()
                    }
                    drawPath(crop, Brush.linearGradient(listOf(hairHi, hair), start = o(0.45f, 0.17f), end = o(0.55f, 0.36f)))
                }
            }
        }
    }
}

private fun lerpColor(a: Color, b: Color, t: Float) = androidx.compose.ui.graphics.lerp(a, b, t)

private fun DrawScope.drawTorso(s: Float, gender: String, pro: Boolean, skin: Color, shade: Color) {
    fun o(x: Float, y: Float) = Offset(x * s, y * s)
    val body = Path().apply {
        moveTo(0.04f * s, 1.02f * s)
        cubicTo(0.06f * s, 0.86f * s, 0.14f * s, 0.78f * s, 0.30f * s, 0.745f * s)
        lineTo(0.43f * s, 0.70f * s)
        lineTo(0.57f * s, 0.70f * s)
        lineTo(0.70f * s, 0.745f * s)
        cubicTo(0.86f * s, 0.78f * s, 0.94f * s, 0.86f * s, 0.96f * s, 1.02f * s)
        close()
    }
    val female = gender == "female"
    if (pro) {
        val jacket = if (female) listOf(Color(0xFF3B3F4C), Color(0xFF262A33)) else listOf(Color(0xFF2E4057), Color(0xFF1B2838))
        drawPath(body, Brush.verticalGradient(jacket, startY = 0.7f * s, endY = s))
        // Shirt / blouse in the V
        val v = Path().apply {
            moveTo(0.42f * s, 0.705f * s); lineTo(0.5f * s, if (female) 0.86f * s else 0.92f * s); lineTo(0.58f * s, 0.705f * s); close()
        }
        drawPath(v, if (female) Color(0xFFF3E9DF) else Color(0xFFF7F8FA))
        if (female) {
            // Skin at the neckline
            drawPath(Path().apply { moveTo(0.445f * s, 0.705f * s); quadraticBezierTo(0.5f * s, 0.80f * s, 0.555f * s, 0.705f * s); close() }, skin)
        } else {
            // Collar wings and tie
            drawPath(Path().apply { moveTo(0.43f * s, 0.70f * s); lineTo(0.5f * s, 0.76f * s); lineTo(0.455f * s, 0.79f * s); close() }, Color.White)
            drawPath(Path().apply { moveTo(0.57f * s, 0.70f * s); lineTo(0.5f * s, 0.76f * s); lineTo(0.545f * s, 0.79f * s); close() }, Color.White)
            drawPath(Path().apply {
                moveTo(0.488f * s, 0.762f * s); lineTo(0.512f * s, 0.762f * s); lineTo(0.522f * s, 0.90f * s); lineTo(0.5f * s, 0.925f * s); lineTo(0.478f * s, 0.90f * s); close()
            }, Brush.verticalGradient(listOf(Color(0xFF7A2E3B), Color(0xFF5C1F2B)), startY = 0.76f * s, endY = 0.93f * s))
        }
        // Lapels
        val lapel = Color.Black.copy(alpha = 0.22f)
        drawPath(Path().apply { moveTo(0.42f * s, 0.705f * s); lineTo(0.5f * s, 0.92f * s); lineTo(0.36f * s, 0.80f * s); close() }, lapel)
        drawPath(Path().apply { moveTo(0.58f * s, 0.705f * s); lineTo(0.5f * s, 0.92f * s); lineTo(0.64f * s, 0.80f * s); close() }, lapel)
    } else {
        val top = when (gender) { "female" -> listOf(Color(0xFFB5838D), Color(0xFF946A73)); "male" -> listOf(Color(0xFF7D8B99), Color(0xFF5E6B78)); else -> listOf(Color(0xFF5F7D6E), Color(0xFF47604F)) }
        drawPath(body, Brush.verticalGradient(top, startY = 0.7f * s, endY = s))
        // Neckline: scoop (female), crew (male), hood (neutral)
        when (gender) {
            "female" -> drawPath(Path().apply { moveTo(0.40f * s, 0.705f * s); quadraticBezierTo(0.5f * s, 0.85f * s, 0.60f * s, 0.705f * s); close() }, skin)
            "male" -> {
                drawPath(Path().apply { moveTo(0.43f * s, 0.70f * s); quadraticBezierTo(0.5f * s, 0.77f * s, 0.57f * s, 0.70f * s); close() }, skin)
                drawPath(Path().apply { moveTo(0.425f * s, 0.70f * s); quadraticBezierTo(0.5f * s, 0.785f * s, 0.575f * s, 0.70f * s) }, Color.Black.copy(alpha = 0.18f), style = Stroke(0.012f * s))
            }
            else -> {
                drawPath(Path().apply { moveTo(0.36f * s, 0.73f * s); quadraticBezierTo(0.5f * s, 0.86f * s, 0.64f * s, 0.73f * s) }, Color.Black.copy(alpha = 0.22f), style = Stroke(0.03f * s))
                drawLine(Color(0xFFE8E2D6), o(0.47f, 0.78f), o(0.465f, 0.90f), 0.008f * s, StrokeCap.Round)
                drawLine(Color(0xFFE8E2D6), o(0.53f, 0.78f), o(0.535f, 0.90f), 0.008f * s, StrokeCap.Round)
            }
        }
        // Soft shading under the neck
        drawOval(shade.copy(alpha = 0.25f), topLeft = o(0.44f, 0.69f), size = Size(0.12f * s, 0.03f * s))
    }
}
