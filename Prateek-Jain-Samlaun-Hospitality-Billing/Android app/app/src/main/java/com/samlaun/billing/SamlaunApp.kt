package com.samlaun.billing

import android.app.Application
import android.os.Handler
import android.os.Looper
import android.util.Log
import com.samlaun.billing.local.LocalApiServer
import com.samlaun.billing.local.LocalDb
import com.samlaun.billing.local.SheetSync

class SamlaunApp : Application() {
    lateinit var localDb: LocalDb
        private set
    private var server: LocalApiServer? = null
    private val mainHandler = Handler(Looper.getMainLooper())
    private val syncRunnable = object : Runnable {
        override fun run() {
            try {
                if (Prefs.getMode(this@SamlaunApp) == Prefs.MODE_LOCAL) {
                    val s = localDb.readSettings()
                    val url = s.get("GAS WebApp URL")?.asString.orEmpty()
                    val secret = s.get("SYNC_SECRET")?.asString.orEmpty()
                    if (url.isNotBlank() && secret.isNotBlank()) {
                        // Every ~20s: merge-push local DB → Sheet, then pull peers
                        SheetSync.backgroundSync(localDb)
                    } else {
                        Log.w(TAG, "auto-sync idle: set GAS WebApp URL + SYNC_SECRET")
                    }
                }
            } catch (e: Exception) {
                Log.w(TAG, "background sync: ${e.message}")
            }
            mainHandler.postDelayed(this, 20_000L)
        }
    }

    override fun onCreate() {
        super.onCreate()
        instance = this
        localDb = LocalDb.get(this)
        startLocalServer()
        // Ensure any invoices saved before a crash/kill are uploaded on next open
        if (Prefs.getMode(this) == Prefs.MODE_LOCAL) {
            SheetSync.markDirtyPersistent(localDb)
        }
        // First sync soon after launch
        mainHandler.postDelayed(syncRunnable, 5_000L)
    }

    fun startLocalServer() {
        if (server != null) return
        try {
            server = LocalApiServer(this, localDb).also { it.start() }
            Log.i(TAG, "Local Samlaun API on ${LocalApiServer.LOCAL_URL}")
        } catch (e: Exception) {
            Log.e(TAG, "Failed to start local API", e)
            server = null
        }
    }

    companion object {
        private const val TAG = "SamlaunApp"
        lateinit var instance: SamlaunApp
            private set
    }
}
