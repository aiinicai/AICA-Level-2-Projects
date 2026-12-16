package com.ghabga.app.util

import android.content.ActivityNotFoundException
import android.content.Context
import android.content.Intent
import android.net.Uri
import android.provider.ContactsContract
import androidx.activity.result.contract.ActivityResultContract

/** Opens WhatsApp / SMS / the share sheet with a ready message. Ghabga itself sends nothing. */
object Share {
    private fun digits(phone: String) = phone.filter { it.isDigit() }.let { if (it.length == 10) "91$it" else it.removePrefix("0") }

    fun whatsApp(context: Context, phone: String?, text: String) {
        val uri = if (phone != null) Uri.parse("https://wa.me/${digits(phone)}?text=${Uri.encode(text)}") else null
        try {
            if (uri != null) context.startActivity(Intent(Intent.ACTION_VIEW, uri).setPackage("com.whatsapp").addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
            else context.startActivity(Intent(Intent.ACTION_SEND).setType("text/plain").putExtra(Intent.EXTRA_TEXT, text).setPackage("com.whatsapp").addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
        } catch (_: ActivityNotFoundException) { any(context, text) }
    }

    fun sms(context: Context, phone: String?, text: String) {
        try {
            context.startActivity(Intent(Intent.ACTION_SENDTO, Uri.parse("smsto:${phone ?: ""}")).putExtra("sms_body", text).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
        } catch (_: ActivityNotFoundException) { any(context, text) }
    }

    fun any(context: Context, text: String) {
        val send = Intent(Intent.ACTION_SEND).setType("text/plain").putExtra(Intent.EXTRA_TEXT, text)
        context.startActivity(Intent.createChooser(send, "Send with").addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
    }

    fun dial(context: Context, number: String) {
        try { context.startActivity(Intent(Intent.ACTION_DIAL, Uri.parse("tel:${number.filter { it.isDigit() || it == '+' }}")).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)) } catch (_: ActivityNotFoundException) { }
    }
}

/**
 * Android's contact picker for one phone number. Ghabga only receives the contact the user taps — no READ_CONTACTS
 * permission and no access to the rest of the address book.
 */
class PickPhoneContact : ActivityResultContract<Unit, Uri?>() {
    override fun createIntent(context: Context, input: Unit): Intent =
        Intent(Intent.ACTION_PICK, ContactsContract.CommonDataKinds.Phone.CONTENT_URI)
    override fun parseResult(resultCode: Int, intent: Intent?): Uri? = intent?.data

    companion object {
        /** Name and number of the single contact the user picked (temporary read grant from the picker). */
        fun read(context: Context, uri: Uri): Pair<String, String>? = runCatching {
            context.contentResolver.query(uri, arrayOf(ContactsContract.CommonDataKinds.Phone.DISPLAY_NAME, ContactsContract.CommonDataKinds.Phone.NUMBER), null, null, null)?.use { cur ->
                if (cur.moveToFirst()) (cur.getString(0) ?: "Friend") to (cur.getString(1) ?: "") else null
            }
        }.getOrNull()
    }
}

/** A content:// Uri for the camera app to write a photo into (private cache, shared only with the camera via FileProvider). */
fun newCaptureUri(context: Context): Uri {
    val dir = java.io.File(context.cacheDir, "captures").apply { mkdirs() }
    val f = java.io.File(dir, "capture_${System.currentTimeMillis()}.jpg")
    return androidx.core.content.FileProvider.getUriForFile(context, "${context.packageName}.files", f)
}
