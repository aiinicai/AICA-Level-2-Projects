package com.samlaun.billing

import android.content.Intent
import android.os.Bundle
import android.widget.RadioButton
import android.widget.RadioGroup
import android.widget.Toast
import androidx.appcompat.app.AppCompatActivity
import com.google.android.material.button.MaterialButton
import com.google.android.material.textfield.TextInputEditText
import com.samlaun.billing.local.LocalApiServer

/**
 * Mode picker:
 * - **On this phone** (default): local DB + UI, optional Google Sheet sync, no PC needed
 * - **PC server**: classic WebView → PC :8000
 */
class SetupActivity : AppCompatActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)

        val forceSetup = intent?.getBooleanExtra(EXTRA_FORCE_SETUP, false) == true
        if (!forceSetup) {
            SamlaunApp.instance.startLocalServer()
            openMain(Prefs.getOrCreateServerUrl(this))
            return
        }

        setContentView(R.layout.activity_setup)

        val inputServer = findViewById<TextInputEditText>(R.id.inputServer)
        val btnConnect = findViewById<MaterialButton>(R.id.btnConnect)
        val modeGroup = findViewById<RadioGroup>(R.id.modeGroup)
        val modeLocal = findViewById<RadioButton>(R.id.modeLocal)
        val modePc = findViewById<RadioButton>(R.id.modePc)

        if (Prefs.getMode(this) == Prefs.MODE_PC) modePc.isChecked = true else modeLocal.isChecked = true

        val saved = Prefs.getServerUrl(this).ifEmpty {
            if (Prefs.isEmulator()) Prefs.DEFAULT_EMULATOR_PC_URL else Prefs.DEFAULT_PHONE_PC_URL
        }
        inputServer.setText(saved)

        fun syncInputEnabled() {
            val pc = modePc.isChecked
            inputServer.isEnabled = pc
            inputServer.alpha = if (pc) 1f else 0.45f
        }
        modeGroup.setOnCheckedChangeListener { _, _ -> syncInputEnabled() }
        syncInputEnabled()

        btnConnect.setOnClickListener {
            if (modeLocal.isChecked) {
                Prefs.setMode(this, Prefs.MODE_LOCAL)
                SamlaunApp.instance.startLocalServer()
                openMain(LocalApiServer.LOCAL_URL)
                return@setOnClickListener
            }
            val url = Prefs.normalizeUrl(inputServer.text?.toString().orEmpty())
            if (url.isEmpty()) {
                Toast.makeText(this, "Enter PC server address", Toast.LENGTH_SHORT).show()
                return@setOnClickListener
            }
            Prefs.setMode(this, Prefs.MODE_PC)
            Prefs.setServerUrl(this, url)
            openMain(url)
        }
    }

    private fun openMain(url: String) {
        startActivity(
            Intent(this, MainActivity::class.java).putExtra(MainActivity.EXTRA_URL, url)
        )
        finish()
    }

    companion object {
        const val EXTRA_FORCE_SETUP = "force_setup"
    }
}
