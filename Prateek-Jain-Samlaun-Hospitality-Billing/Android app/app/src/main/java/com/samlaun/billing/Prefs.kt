package com.samlaun.billing

import android.content.Context
import android.os.Build
import com.samlaun.billing.local.LocalApiServer

object Prefs {
    private const val NAME = "samlaun"
    private const val KEY_SERVER = "server_url"
    private const val KEY_MODE = "run_mode" // local | pc

    const val MODE_LOCAL = "local"
    const val MODE_PC = "pc"

    const val DEFAULT_EMULATOR_PC_URL = "http://10.0.2.2:8000"
    const val DEFAULT_PHONE_PC_URL = "http://192.168.0.200:8000"

    fun getMode(ctx: Context): String =
        ctx.getSharedPreferences(NAME, Context.MODE_PRIVATE)
            .getString(KEY_MODE, MODE_LOCAL)
            ?.trim()
            .orEmpty()
            .ifEmpty { MODE_LOCAL }

    fun setMode(ctx: Context, mode: String) {
        ctx.getSharedPreferences(NAME, Context.MODE_PRIVATE)
            .edit()
            .putString(KEY_MODE, mode)
            .apply()
    }

    fun getServerUrl(ctx: Context): String =
        ctx.getSharedPreferences(NAME, Context.MODE_PRIVATE)
            .getString(KEY_SERVER, "")
            ?.trim()
            .orEmpty()

    fun setServerUrl(ctx: Context, url: String) {
        ctx.getSharedPreferences(NAME, Context.MODE_PRIVATE)
            .edit()
            .putString(KEY_SERVER, normalizeUrl(url))
            .apply()
    }

    /** Prefer on-device local server; PC URL only in PC mode. */
    fun getOrCreateServerUrl(ctx: Context): String {
        if (getMode(ctx) == MODE_LOCAL) {
            return LocalApiServer.LOCAL_URL
        }
        val saved = getServerUrl(ctx)
        if (saved.isNotEmpty()) return saved
        val initial = normalizeUrl(if (isEmulator()) DEFAULT_EMULATOR_PC_URL else DEFAULT_PHONE_PC_URL)
        setServerUrl(ctx, initial)
        return initial
    }

    fun normalizeUrl(raw: String): String {
        var u = raw.trim().trimEnd('/')
        if (u.isEmpty()) return ""
        if (!u.startsWith("http://") && !u.startsWith("https://")) {
            u = "http://$u"
        }
        return u.trimEnd('/')
    }

    fun isEmulator(): Boolean {
        val fp = Build.FINGERPRINT
        val model = Build.MODEL
        val product = Build.PRODUCT
        return fp.startsWith("generic") ||
            fp.contains("emulator") ||
            model.contains("Emulator") ||
            model.contains("Android SDK") ||
            product.contains("sdk") ||
            product.contains("emulator") ||
            Build.HARDWARE.contains("goldfish") ||
            Build.HARDWARE.contains("ranchu")
    }
}
