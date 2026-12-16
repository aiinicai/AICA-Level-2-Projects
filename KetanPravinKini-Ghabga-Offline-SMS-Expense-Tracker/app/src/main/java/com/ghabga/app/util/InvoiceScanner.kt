package com.ghabga.app.util

import android.content.Context
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.graphics.ImageDecoder
import android.graphics.Matrix
import android.media.ExifInterface
import android.net.Uri
import android.os.Build
import android.util.Log
import com.google.mlkit.vision.common.InputImage
import com.google.mlkit.vision.text.TextRecognition
import com.google.mlkit.vision.text.latin.TextRecognizerOptions
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.suspendCancellableCoroutine
import kotlinx.coroutines.withContext
import kotlin.coroutines.resume

/** On-device OCR (ML Kit, bundled model — the photo never leaves the phone). */
object InvoiceScanner {
    private const val TAG = "InvoiceScanner"
    /** Longest side fed to OCR. Phone cameras shoot 50 MP+; decoding that at full size runs out of memory. */
    private const val MAX_SIDE = 2400

    suspend fun read(context: Context, uri: Uri): String? {
        val bitmap = withContext(Dispatchers.IO) {
            runCatching { decode(context, uri) }.onFailure { Log.w(TAG, "decode failed", it) }.getOrNull()
        } ?: return null
        val recognizer = TextRecognition.getClient(TextRecognizerOptions.DEFAULT_OPTIONS)
        return try {
            suspendCancellableCoroutine { cont ->
                recognizer.process(InputImage.fromBitmap(bitmap, 0))
                    .addOnSuccessListener { r -> cont.resume(r.textBlocks.flatMap { b -> b.lines.map { it.text } }.joinToString("\n")) }
                    .addOnFailureListener { e -> Log.w(TAG, "OCR failed", e); cont.resume(null) }
            }
        } catch (e: Throwable) {
            Log.w(TAG, "OCR crashed", e); null
        } finally {
            recognizer.close()
        }
    }

    /** Decodes [uri] down-sampled to at most [maxSide] px, upright (EXIF rotation applied). Also used by the photo cropper. */
    fun decode(context: Context, uri: Uri, maxSide: Int = MAX_SIDE): Bitmap? {
        val cr = context.contentResolver
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.P) {
            // ImageDecoder applies EXIF orientation and handles HEIC / WebP.
            val src = ImageDecoder.createSource(cr, uri)
            return ImageDecoder.decodeBitmap(src) { dec, info, _ ->
                val w = info.size.width; val h = info.size.height
                val scale = maxSide.toFloat() / maxOf(w, h)
                if (scale < 1f) dec.setTargetSize((w * scale).toInt().coerceAtLeast(1), (h * scale).toInt().coerceAtLeast(1))
                dec.allocator = ImageDecoder.ALLOCATOR_SOFTWARE
                dec.isMutableRequired = false
            }
        }
        val bounds = BitmapFactory.Options().apply { inJustDecodeBounds = true }
        cr.openInputStream(uri)?.use { BitmapFactory.decodeStream(it, null, bounds) }
        if (bounds.outWidth <= 0 || bounds.outHeight <= 0) return null
        var sample = 1
        while (maxOf(bounds.outWidth, bounds.outHeight) / (sample * 2) >= maxSide) sample *= 2
        val raw = cr.openInputStream(uri)?.use { BitmapFactory.decodeStream(it, null, BitmapFactory.Options().apply { inSampleSize = sample }) } ?: return null
        val degrees = runCatching {
            cr.openInputStream(uri)?.use {
                when (ExifInterface(it).getAttributeInt(ExifInterface.TAG_ORIENTATION, ExifInterface.ORIENTATION_NORMAL)) {
                    ExifInterface.ORIENTATION_ROTATE_90 -> 90; ExifInterface.ORIENTATION_ROTATE_180 -> 180; ExifInterface.ORIENTATION_ROTATE_270 -> 270; else -> 0
                }
            } ?: 0
        }.getOrDefault(0)
        if (degrees == 0) return raw
        return Bitmap.createBitmap(raw, 0, 0, raw.width, raw.height, Matrix().apply { postRotate(degrees.toFloat()) }, true)
    }

    suspend fun scan(context: Context, uri: Uri): InvoiceData? = read(context, uri)?.takeIf { it.isNotBlank() }?.let { InvoiceParser.parse(it) }
}
