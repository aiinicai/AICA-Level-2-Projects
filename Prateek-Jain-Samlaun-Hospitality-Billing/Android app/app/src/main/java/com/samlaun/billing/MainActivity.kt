package com.samlaun.billing

import android.annotation.SuppressLint
import android.content.Intent
import android.graphics.Bitmap
import android.graphics.Color
import android.net.Uri
import android.os.Bundle
import android.view.View
import android.webkit.JavascriptInterface
import android.webkit.WebChromeClient
import android.webkit.WebResourceError
import android.webkit.WebResourceRequest
import android.webkit.WebSettings
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.FrameLayout
import android.widget.ImageButton
import android.widget.LinearLayout
import android.widget.ProgressBar
import android.widget.TextView
import android.widget.Toast
import androidx.activity.OnBackPressedCallback
import androidx.appcompat.app.AlertDialog
import androidx.appcompat.app.AppCompatActivity
import androidx.core.view.ViewCompat
import androidx.core.view.WindowCompat
import androidx.core.view.WindowInsetsCompat
import com.google.android.material.button.MaterialButton
import kotlin.math.max

class MainActivity : AppCompatActivity() {
    private lateinit var webView: WebView
    private lateinit var progress: ProgressBar
    private lateinit var errorPanel: LinearLayout
    private lateinit var errorText: TextView
    private lateinit var serverUrl: String
    private var lastBottomInsetPx = -1

    @SuppressLint("SetJavaScriptEnabled")
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)

        // Edge-to-edge: we shrink the WebView with layout margins (setPadding is ignored by WebView HTML).
        WindowCompat.setDecorFitsSystemWindows(window, false)
        @Suppress("DEPRECATION")
        run {
            window.statusBarColor = Color.TRANSPARENT
            window.navigationBarColor = Color.TRANSPARENT
        }

        setContentView(R.layout.activity_main)

        webView = findViewById(R.id.webView)
        progress = findViewById(R.id.progress)
        errorPanel = findViewById(R.id.errorPanel)
        errorText = findViewById(R.id.errorText)
        val btnRetry = findViewById<MaterialButton>(R.id.btnRetry)
        val btnChangeServer = findViewById<MaterialButton>(R.id.btnChangeServer)
        val btnMenu = findViewById<ImageButton>(R.id.btnMenu)
        val root = findViewById<View>(R.id.root)

        serverUrl = intent.getStringExtra(EXTRA_URL)?.trim().orEmpty()
        if (serverUrl.isEmpty()) {
            serverUrl = Prefs.getServerUrl(this)
        }
        if (serverUrl.isEmpty()) {
            goSetup(force = true)
            return
        }

        // Match mobile nav strip so gap above system buttons looks intentional
        root.setBackgroundColor(Color.parseColor("#EEF3F0"))
        webView.setBackgroundColor(Color.parseColor("#EEF3F0"))
        webView.settings.apply {
            javaScriptEnabled = true
            domStorageEnabled = true
            @Suppress("DEPRECATION")
            databaseEnabled = true
            loadWithOverviewMode = true
            useWideViewPort = true
            builtInZoomControls = false
            displayZoomControls = false
            mixedContentMode = WebSettings.MIXED_CONTENT_COMPATIBILITY_MODE
            cacheMode = WebSettings.LOAD_DEFAULT
            mediaPlaybackRequiresUserGesture = false
            setSupportMultipleWindows(false)
        }
        webView.addJavascriptInterface(AndroidBridge(), "SamlaunAndroid")

        ViewCompat.setOnApplyWindowInsetsListener(root) { _, insets ->
            applySystemInsets(insets, btnMenu)
            insets
        }
        // Also listen on WebView — some devices only deliver insets here
        ViewCompat.setOnApplyWindowInsetsListener(webView) { _, insets ->
            applySystemInsets(insets, btnMenu)
            insets
        }
        root.post {
            ViewCompat.getRootWindowInsets(root)?.let { applySystemInsets(it, btnMenu) }
            ViewCompat.requestApplyInsets(root)
        }

        webView.webChromeClient = WebChromeClient()
        webView.webViewClient = object : WebViewClient() {
            override fun onPageStarted(view: WebView?, url: String?, favicon: Bitmap?) {
                progress.visibility = View.VISIBLE
                errorPanel.visibility = View.GONE
            }

            override fun onPageFinished(view: WebView?, url: String?) {
                progress.visibility = View.GONE
                // Re-apply after page load (SPA may reset styles)
                ViewCompat.getRootWindowInsets(root)?.let { applySystemInsets(it, btnMenu) }
                view?.evaluateJavascript(
                    """
                    (function(){
                      try {
                        if (navigator.serviceWorker) {
                          navigator.serviceWorker.getRegistrations()
                            .then(function(rs){ rs.forEach(function(r){ r.unregister(); }); });
                        }
                        var h = Math.max(window.innerHeight||0, document.documentElement.clientHeight||0);
                        if (h > 0) {
                          document.documentElement.style.minHeight = h + 'px';
                          document.body.style.minHeight = h + 'px';
                          var root = document.getElementById('root');
                          if (root) root.style.minHeight = h + 'px';
                        }
                      } catch (e) {}
                    })();
                    """.trimIndent(),
                    null,
                )
            }

            override fun onReceivedError(
                view: WebView?,
                request: WebResourceRequest?,
                error: WebResourceError?,
            ) {
                if (request?.isForMainFrame == true) {
                    progress.visibility = View.GONE
                    errorPanel.visibility = View.VISIBLE
                    errorText.text =
                        "Cannot reach Samlaun server:\n$serverUrl\n\n" +
                            "• PC and phone on same Wi‑Fi\n" +
                            "• Backend running (port 8000)\n" +
                            "• Firewall allows connections"
                }
            }

            override fun shouldOverrideUrlLoading(
                view: WebView?,
                request: WebResourceRequest?,
            ): Boolean {
                val url = request?.url?.toString().orEmpty()
                if (url.startsWith("whatsapp:") ||
                    url.contains("api.whatsapp.com") ||
                    url.contains("wa.me/")
                ) {
                    try {
                        startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(url)))
                    } catch (_: Exception) {
                        Toast.makeText(this@MainActivity, "WhatsApp not installed", Toast.LENGTH_LONG).show()
                    }
                    return true
                }
                return false
            }
        }

        btnRetry.setOnClickListener { loadApp() }
        btnChangeServer.setOnClickListener { goSetup(force = true) }
        btnMenu.setOnClickListener { showMenu() }

        onBackPressedDispatcher.addCallback(
            this,
            object : OnBackPressedCallback(true) {
                override fun handleOnBackPressed() {
                    if (webView.canGoBack()) webView.goBack() else finish()
                }
            },
        )

        loadApp()
    }

    /**
     * Shrink WebView with margins so HTML never draws under status / nav buttons.
     * (WebView.setPadding does not affect page layout — that was the bug.)
     */
    private fun applySystemInsets(insets: WindowInsetsCompat, btnMenu: ImageButton) {
        val bars = insets.getInsets(WindowInsetsCompat.Type.systemBars())
        val nav = insets.getInsetsIgnoringVisibility(WindowInsetsCompat.Type.navigationBars())
        val ime = insets.getInsets(WindowInsetsCompat.Type.ime())
        val bottom = max(max(bars.bottom, nav.bottom), ime.bottom)
        val top = bars.top

        val lp = webView.layoutParams as FrameLayout.LayoutParams
        if (lp.topMargin != top || lp.bottomMargin != bottom ||
            lp.leftMargin != bars.left || lp.rightMargin != bars.right
        ) {
            lp.topMargin = top
            lp.bottomMargin = bottom
            lp.leftMargin = bars.left
            lp.rightMargin = bars.right
            webView.layoutParams = lp
        }

        // Clear any old padding so we don't double-inset
        webView.setPadding(0, 0, 0, 0)

        val mlp = btnMenu.layoutParams as FrameLayout.LayoutParams
        val density = resources.displayMetrics.density
        val wantTop = top + (8 * density).toInt()
        if (mlp.topMargin != wantTop) {
            mlp.topMargin = wantTop
            mlp.marginEnd = (8 * density).toInt()
            btnMenu.layoutParams = mlp
        }

        // CSS fallback (density-independent px) if anything still uses the variable
        if (bottom != lastBottomInsetPx) {
            lastBottomInsetPx = bottom
            val cssPx = bottom / density
            webView.evaluateJavascript(
                "document.documentElement.style.setProperty('--android-nav-inset','${"%.1f".format(cssPx)}px');",
                null,
            )
        }
    }

    private fun loadApp() {
        errorPanel.visibility = View.GONE
        progress.visibility = View.VISIBLE
        webView.loadUrl(serverUrl)
    }

    private fun showMenu() {
        val mode = if (Prefs.getMode(this) == Prefs.MODE_LOCAL) "Phone DB" else "PC server"
        val items = arrayOf("Reload", "Connection mode ($mode)", "Clear cache & reload")
        AlertDialog.Builder(this)
            .setTitle("Samlaun")
            .setItems(items) { _, which ->
                when (which) {
                    0 -> loadApp()
                    1 -> goSetup(force = true)
                    2 -> {
                        webView.clearCache(true)
                        Toast.makeText(this, "Cache cleared", Toast.LENGTH_SHORT).show()
                        loadApp()
                    }
                }
            }
            .show()
    }

    private fun goSetup(force: Boolean) {
        startActivity(
            Intent(this, SetupActivity::class.java)
                .putExtra(SetupActivity.EXTRA_FORCE_SETUP, force)
        )
        finish()
    }

    /** Called from the web UI: window.SamlaunAndroid.* */
    inner class AndroidBridge {
        @JavascriptInterface
        fun shareWhatsApp(text: String?, phone: String?) {
            runOnUiThread {
                WhatsAppShare.shareText(this@MainActivity, text.orEmpty(), phone)
            }
        }

        /** Build thermal invoice PDF from local DB and share via installed WhatsApp. */
        @JavascriptInterface
        fun shareInvoiceWhatsApp(invoiceNo: String?) {
            val no = invoiceNo?.trim().orEmpty()
            if (no.isEmpty()) {
                runOnUiThread {
                    Toast.makeText(this@MainActivity, "Invoice number missing", Toast.LENGTH_SHORT).show()
                }
                return
            }
            Thread {
                try {
                    val db = SamlaunApp.instance.localDb
                    val dir = java.io.File(cacheDir, "wa_share").apply { mkdirs() }
                    val safe = no.replace(Regex("""[^\w.\-]+"""), "_")
                    val file = java.io.File(dir, "$safe.pdf")
                    com.samlaun.billing.local.InvoicePdf.writeInvoice(db, no, file)
                    val detail = com.samlaun.billing.local.LocalBilling(db).getInvoiceDetail(no)
                    val inv = detail.getAsJsonObject("invoice")
                    val mobile = try {
                        inv.get("Mobile")?.asString.orEmpty()
                    } catch (_: Exception) {
                        ""
                    }
                    val caption = "Invoice $no"
                    runOnUiThread {
                        WhatsAppShare.sharePdf(this@MainActivity, file, mobile, caption)
                    }
                } catch (e: Exception) {
                    runOnUiThread {
                        Toast.makeText(
                            this@MainActivity,
                            e.message ?: "WhatsApp share failed",
                            Toast.LENGTH_LONG,
                        ).show()
                    }
                }
            }.start()
        }

        /** Share a PDF already fetched by the web UI (PC-server mode). */
        @JavascriptInterface
        fun shareWhatsAppPdf(base64: String?, filename: String?, phone: String?) {
            Thread {
                try {
                    val raw = android.util.Base64.decode(base64.orEmpty(), android.util.Base64.DEFAULT)
                    if (raw.isEmpty()) throw IllegalArgumentException("Empty PDF")
                    runOnUiThread {
                        WhatsAppShare.sharePdfBytes(
                            this@MainActivity,
                            raw,
                            filename ?: "invoice.pdf",
                            phone,
                            "Invoice ${filename?.removeSuffix(".pdf") ?: ""}".trim(),
                        )
                    }
                } catch (e: Exception) {
                    runOnUiThread {
                        Toast.makeText(
                            this@MainActivity,
                            e.message ?: "WhatsApp PDF share failed",
                            Toast.LENGTH_LONG,
                        ).show()
                    }
                }
            }.start()
        }

        @JavascriptInterface
        fun isAndroidApp(): Boolean = true
    }

    companion object {
        const val EXTRA_URL = "server_url"
    }
}
