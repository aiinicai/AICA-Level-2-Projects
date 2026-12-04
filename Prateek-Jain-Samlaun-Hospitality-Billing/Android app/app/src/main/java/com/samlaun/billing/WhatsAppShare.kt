package com.samlaun.billing

import android.content.ActivityNotFoundException
import android.content.Context
import android.content.Intent
import android.net.Uri
import android.widget.Toast
import androidx.core.content.FileProvider
import java.io.File

/** Open installed WhatsApp (or Business) with invoice PDF or text. */
object WhatsAppShare {
    private val PACKAGES = listOf("com.whatsapp", "com.whatsapp.w4b")

    fun sharePdf(ctx: Context, pdfFile: File, phoneRaw: String? = null, caption: String? = null) {
        if (!pdfFile.isFile || pdfFile.length() == 0L) {
            Toast.makeText(ctx, "Invoice PDF missing", Toast.LENGTH_SHORT).show()
            return
        }
        val uri = FileProvider.getUriForFile(
            ctx,
            "${ctx.packageName}.fileprovider",
            pdfFile,
        )
        val send = Intent(Intent.ACTION_SEND).apply {
            type = "application/pdf"
            putExtra(Intent.EXTRA_STREAM, uri)
            val cap = caption?.trim().orEmpty()
            if (cap.isNotEmpty()) putExtra(Intent.EXTRA_TEXT, cap)
            addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_GRANT_READ_URI_PERMISSION)
            clipData = android.content.ClipData.newUri(ctx.contentResolver, "invoice", uri)
        }
        // Prefer WhatsApp / Business; fall back to system share sheet
        for (pkg in PACKAGES) {
            if (isInstalled(ctx, pkg)) {
                try {
                    send.setPackage(pkg)
                    // Grant this package read access explicitly (some OEMs need it)
                    ctx.grantUriPermission(pkg, uri, Intent.FLAG_GRANT_READ_URI_PERMISSION)
                    ctx.startActivity(send)
                    return
                } catch (_: Exception) {
                    send.setPackage(null)
                }
            }
        }
        try {
            ctx.startActivity(
                Intent.createChooser(send, "Share invoice PDF")
                    .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK),
            )
        } catch (_: ActivityNotFoundException) {
            Toast.makeText(ctx, "WhatsApp not installed", Toast.LENGTH_LONG).show()
            // Still useful: open chat with caption if phone known
            val phone = normalizePhone(phoneRaw)
            if (phone.isNotBlank() && !caption.isNullOrBlank()) {
                shareText(ctx, caption, phone)
            }
        }
    }

    fun sharePdfBytes(
        ctx: Context,
        bytes: ByteArray,
        filename: String,
        phoneRaw: String? = null,
        caption: String? = null,
    ) {
        val dir = File(ctx.cacheDir, "wa_share").apply { mkdirs() }
        val safe = filename.replace(Regex("""[^\w.\-]+"""), "_").ifBlank { "invoice.pdf" }
        val file = File(dir, if (safe.endsWith(".pdf", true)) safe else "$safe.pdf")
        file.writeBytes(bytes)
        sharePdf(ctx, file, phoneRaw, caption)
    }

    fun shareText(ctx: Context, text: String, phoneRaw: String? = null) {
        val body = text.trim()
        if (body.isEmpty()) {
            Toast.makeText(ctx, "Nothing to share", Toast.LENGTH_SHORT).show()
            return
        }
        val phone = normalizePhone(phoneRaw)
        if (phone.isNotBlank()) {
            try {
                val uri = Uri.parse("https://api.whatsapp.com/send?phone=$phone&text=${Uri.encode(body)}")
                val intent = Intent(Intent.ACTION_VIEW, uri).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
                for (pkg in PACKAGES) {
                    if (isInstalled(ctx, pkg)) {
                        intent.setPackage(pkg)
                        ctx.startActivity(intent)
                        return
                    }
                }
                ctx.startActivity(intent)
                return
            } catch (_: Exception) {
                /* fall through */
            }
        }
        val send = Intent(Intent.ACTION_SEND).apply {
            type = "text/plain"
            putExtra(Intent.EXTRA_TEXT, body)
            addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
        }
        for (pkg in PACKAGES) {
            if (isInstalled(ctx, pkg)) {
                try {
                    send.setPackage(pkg)
                    ctx.startActivity(send)
                    return
                } catch (_: Exception) {
                    send.setPackage(null)
                }
            }
        }
        try {
            ctx.startActivity(Intent.createChooser(send, "Share invoice").addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
        } catch (_: ActivityNotFoundException) {
            Toast.makeText(ctx, "WhatsApp not installed", Toast.LENGTH_LONG).show()
        }
    }

    private fun isInstalled(ctx: Context, pkg: String): Boolean =
        try {
            ctx.packageManager.getPackageInfo(pkg, 0)
            true
        } catch (_: Exception) {
            false
        }

    /** Digits only; prefix 91 for 10-digit Indian mobiles when missing country code. */
    fun normalizePhone(raw: String?): String {
        val d = (raw ?: "").filter { it.isDigit() }
        if (d.isBlank()) return ""
        if (d.length == 10) return "91$d"
        return d
    }
}
