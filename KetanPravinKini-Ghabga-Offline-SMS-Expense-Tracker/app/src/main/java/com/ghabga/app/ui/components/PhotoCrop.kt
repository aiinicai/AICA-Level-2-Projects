package com.ghabga.app.ui.components

import com.ghabga.app.i18n.tr
import android.graphics.Bitmap
import android.graphics.Matrix
import androidx.activity.compose.BackHandler
import androidx.compose.animation.core.Animatable
import androidx.compose.animation.core.tween
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.foundation.gestures.detectTransformGestures
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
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
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.Refresh
import androidx.compose.material.icons.automirrored.rounded.RotateRight
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.produceState
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Rect
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.ClipOp
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.FilterQuality
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.drawscope.clipPath
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.unit.IntOffset
import androidx.compose.ui.unit.IntSize
import androidx.compose.ui.unit.dp
import androidx.compose.ui.window.Dialog
import androidx.compose.ui.window.DialogProperties
import com.ghabga.app.ui.theme.LocalReduceMotion
import com.ghabga.app.util.InvoiceScanner
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import kotlin.math.max
import kotlin.math.min
import kotlin.math.roundToInt

/** Where the photo to crop comes from: a freshly picked image, or the saved original (re-crop). */
sealed interface CropSource {
    data class Picked(val uri: android.net.Uri) : CropSource
    data class Saved(val file: java.io.File) : CropSource
}

/**
 * Full-screen square/circle cropper for the profile photo. Pinch to zoom, drag to move, double-tap to zoom,
 * rotate in 90° steps. Everything happens on the phone. [onCropped] gets a 640×640 avatar and, for a newly
 * picked photo, the (downsized) original so the crop can be adjusted later.
 */
@Composable
fun PhotoCropDialog(source: CropSource, onDismiss: () -> Unit, onCropped: (cropped: Bitmap, original: Bitmap?) -> Unit) {
    val context = LocalContext.current
    val loaded by produceState<Bitmap?>(null, source) {
        value = withContext(Dispatchers.IO) {
            runCatching {
                when (source) {
                    is CropSource.Picked -> InvoiceScanner.decode(context, source.uri, 2048)
                    is CropSource.Saved -> android.graphics.BitmapFactory.decodeFile(source.file.absolutePath)
                }
            }.getOrNull()
        }
        if (value == null) onDismiss()
    }
    var rotation by remember { mutableStateOf(0) }
    val bitmap = remember(loaded, rotation) {
        loaded?.let { b -> if (rotation == 0) b else Bitmap.createBitmap(b, 0, 0, b.width, b.height, Matrix().apply { postRotate(rotation.toFloat()) }, true) }
    }
    val image = remember(bitmap) { bitmap?.asImageBitmap() }

    var zoom by remember(bitmap) { mutableFloatStateOf(1f) }
    var pan by remember(bitmap) { mutableStateOf(Offset.Zero) }
    var box by remember { mutableStateOf(Size.Zero) }
    var dragging by remember { mutableStateOf(false) }
    val scope = rememberCoroutineScope()
    val reduce = LocalReduceMotion.current
    val margin = with(LocalDensity.current) { 24.dp.toPx() }

    // Crop circle: as large as fits with a margin. The image always covers it (no empty corners).
    fun cropSide() = max(1f, min(box.width, box.height) - 2 * margin)
    fun baseScale(b: Bitmap) = cropSide() / min(b.width, b.height).toFloat()
    fun clampPan(p: Offset, z: Float, b: Bitmap): Offset {
        val s = baseScale(b) * z
        val maxX = max(0f, (b.width * s - cropSide()) / 2f)
        val maxY = max(0f, (b.height * s - cropSide()) / 2f)
        return Offset(p.x.coerceIn(-maxX, maxX), p.y.coerceIn(-maxY, maxY))
    }
    fun animateTo(z: Float, p: Offset) {
        val b = bitmap ?: return
        if (reduce) { zoom = z; pan = clampPan(p, z, b); return }
        val z0 = zoom; val p0 = pan; val target = clampPan(p, z, b)
        scope.launch {
            val a = Animatable(0f)
            a.animateTo(1f, tween(260)) { zoom = z0 + (z - z0) * value; pan = p0 + (target - p0) * value }
        }
    }

    fun crop(): Bitmap? {
        val b = bitmap ?: return null
        val s = baseScale(b) * zoom
        val side = cropSide()
        // Crop square in bitmap pixels: screen centre + pan is where the bitmap's centre sits.
        val srcSide = (side / s).coerceAtMost(min(b.width, b.height).toFloat())
        val cxImg = b.width / 2f - pan.x / s
        val cyImg = b.height / 2f - pan.y / s
        val sideI = srcSide.roundToInt().coerceIn(1, min(b.width, b.height))
        val left = (cxImg - srcSide / 2f).roundToInt().coerceIn(0, b.width - sideI)
        val top = (cyImg - srcSide / 2f).roundToInt().coerceIn(0, b.height - sideI)
        val sq = Bitmap.createBitmap(b, left, top, sideI, sideI)
        return if (sq.width == OUT) sq else Bitmap.createScaledBitmap(sq, OUT, OUT, true)
    }

    Dialog(onDismissRequest = onDismiss, properties = DialogProperties(usePlatformDefaultWidth = false, decorFitsSystemWindows = false)) {
        BackHandler(onBack = onDismiss)
        Column(Modifier.fillMaxSize().background(Color(0xFF0B0F0D)).statusBarsPadding().navigationBarsPadding()) {
            Row(Modifier.fillMaxWidth().padding(horizontal = 8.dp, vertical = 6.dp), verticalAlignment = Alignment.CenterVertically) {
                TextButton(onClick = onDismiss) { Text(tr("Cancel"), color = Color.White) }
                Spacer(Modifier.weight(1f))
                Text(tr("Move and scale"), style = MaterialTheme.typography.titleMedium, color = Color.White)
                Spacer(Modifier.weight(1f))
                TextButton(onClick = { animateTo(1f, Offset.Zero) }) {
                    Icon(Icons.Rounded.Refresh, null, tint = Color.White, modifier = Modifier.size(18.dp)); Spacer(Modifier.width(4.dp)); Text(tr("Reset"), color = Color.White)
                }
            }
            Box(
                Modifier.weight(1f).fillMaxWidth()
                    .semantics { contentDescription = tr("Photo crop area. Pinch to zoom, drag to move, double-tap to zoom.") }
                    .pointerInput(bitmap) {
                        val b = bitmap ?: return@pointerInput
                        detectTransformGestures { centroid, delta, gZoom, _ ->
                            dragging = true
                            val newZoom = (zoom * gZoom).coerceIn(1f, MAX_ZOOM)
                            // Zoom around the fingers: keep the point under the centroid fixed.
                            val c = centroid - Offset(box.width / 2f, box.height / 2f)
                            val f = newZoom / zoom
                            pan = clampPan((pan - c) * f + c + delta, newZoom, b)
                            zoom = newZoom
                        }
                    }
                    .pointerInput(bitmap) {
                        detectTapGestures(
                            onPress = { tryAwaitRelease(); dragging = false },
                            onDoubleTap = { tap ->
                                if (zoom > 1.5f) animateTo(1f, Offset.Zero)
                                else {
                                    val c = tap - Offset(box.width / 2f, box.height / 2f)
                                    animateTo(2.5f, (pan - c) * 2.5f / zoom + c)
                                }
                            },
                        )
                    },
            ) {
                Canvas(Modifier.fillMaxSize()) {
                    box = size
                    val b = bitmap; val img = image
                    if (b == null || img == null) return@Canvas
                    val s = baseScale(b) * zoom
                    val w = b.width * s; val h = b.height * s
                    val cx = size.width / 2f + pan.x; val cy = size.height / 2f + pan.y
                    drawImage(img, srcOffset = IntOffset.Zero, srcSize = IntSize(b.width, b.height),
                        dstOffset = IntOffset((cx - w / 2f).roundToInt(), (cy - h / 2f).roundToInt()), dstSize = IntSize(w.roundToInt(), h.roundToInt()),
                        filterQuality = FilterQuality.High)
                    val side = cropSide()
                    val r = Rect(Offset(size.width / 2f - side / 2f, size.height / 2f - side / 2f), Size(side, side))
                    val circle = Path().apply { addOval(r) }
                    // Dim everything outside the circle.
                    clipPath(circle, ClipOp.Difference) { drawRect(Color.Black.copy(alpha = .62f)) }
                    drawCircle(Color.White.copy(alpha = .9f), side / 2f, r.center, style = Stroke(2.dp.toPx()))
                    // Rule-of-thirds guides while adjusting.
                    if (dragging) clipPath(circle) {
                        for (i in 1..2) {
                            val x = r.left + side * i / 3f; val y = r.top + side * i / 3f
                            drawLine(Color.White.copy(alpha = .35f), Offset(x, r.top), Offset(x, r.bottom), 1.dp.toPx())
                            drawLine(Color.White.copy(alpha = .35f), Offset(r.left, y), Offset(r.right, y), 1.dp.toPx())
                        }
                    }
                }
                if (bitmap == null) CircularProgressIndicator(Modifier.align(Alignment.Center), color = Color.White)
            }
            Text(tr("Pinch to zoom · drag to position · double-tap to zoom"), style = MaterialTheme.typography.bodySmall, color = Color.White.copy(alpha = .7f),
                modifier = Modifier.align(Alignment.CenterHorizontally).padding(top = 8.dp))
            Row(Modifier.fillMaxWidth().padding(16.dp), horizontalArrangement = Arrangement.spacedBy(12.dp), verticalAlignment = Alignment.CenterVertically) {
                TextButton(onClick = { rotation = (rotation + 90) % 360 }, enabled = bitmap != null) {
                    Icon(Icons.AutoMirrored.Rounded.RotateRight, null, tint = Color.White); Spacer(Modifier.width(6.dp)); Text(tr("Rotate"), color = Color.White)
                }
                Spacer(Modifier.weight(1f))
                Button(
                    onClick = {
                        val out = crop() ?: return@Button
                        onCropped(out, if (source is CropSource.Picked) loaded?.let { downsize(it, 1600) } else null)
                    },
                    enabled = bitmap != null, modifier = Modifier.height(52.dp), shape = RoundedCornerShape(26.dp),
                    colors = ButtonDefaults.buttonColors(containerColor = Color.White, contentColor = Color(0xFF0B0F0D)),
                ) { Text(tr("Use photo"), style = MaterialTheme.typography.titleSmall) }
            }
        }
    }
}

private const val OUT = 640
private const val MAX_ZOOM = 6f

private fun downsize(b: Bitmap, maxSide: Int): Bitmap {
    val m = max(b.width, b.height)
    if (m <= maxSide) return b
    val f = maxSide.toFloat() / m
    return Bitmap.createScaledBitmap(b, (b.width * f).roundToInt(), (b.height * f).roundToInt(), true)
}
