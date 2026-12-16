package com.ghabga.app.security

import android.Manifest
import android.annotation.SuppressLint
import android.content.Context
import android.content.ContextWrapper
import android.content.pm.PackageManager
import android.os.Build
import android.telephony.SubscriptionManager
import androidx.biometric.BiometricManager
import androidx.biometric.BiometricManager.Authenticators.BIOMETRIC_WEAK
import androidx.biometric.BiometricManager.Authenticators.DEVICE_CREDENTIAL
import androidx.biometric.BiometricPrompt
import androidx.core.content.ContextCompat
import androidx.fragment.app.FragmentActivity
import com.ghabga.app.data.Prefs
import java.security.MessageDigest
import java.security.SecureRandom

/**
 * SIM binding: Ghabga remembers (as salted hashes, never the numbers themselves) which SIM(s) were in the phone
 * when the owner turned it on. If they all disappear — SIM removed or swapped, e.g. a stolen phone — Ghabga locks
 * and pauses auto-backup until the owner verifies with fingerprint / face / screen lock.
 */
object SimBinding {
    fun hasPermission(context: Context) =
        ContextCompat.checkSelfPermission(context, Manifest.permission.READ_PHONE_STATE) == PackageManager.PERMISSION_GRANTED

    /** Salted fingerprints of the active SIMs, or null if we can't tell (no permission / no telephony). */
    @SuppressLint("MissingPermission")
    fun current(context: Context): Set<String>? {
        if (!hasPermission(context)) return null
        val sm = context.getSystemService(SubscriptionManager::class.java) ?: return null
        val list = runCatching { sm.activeSubscriptionInfoList }.getOrNull() ?: return emptySet()
        val salt = salt(context)
        return list.map { info ->
            @Suppress("DEPRECATION")
            val net = if (Build.VERSION.SDK_INT >= 29) "${info.mccString}-${info.mncString}" else "${info.mcc}-${info.mnc}"
            sha("$salt|${info.subscriptionId}|$net")
        }.toSet()
    }

    /** Binds to the SIMs in the phone right now. Returns how many were bound (0 = none found). */
    fun bindNow(context: Context, prefs: Prefs): Int {
        val sims = current(context) ?: return 0
        prefs.update { it.copy(simBinding = sims.isNotEmpty(), boundSim = sims.joinToString(",").ifBlank { null }, simLocked = false) }
        return sims.size
    }

    /** Called on app start and before auto-backup. Locks Ghabga if none of the bound SIMs is present. */
    fun check(context: Context, prefs: Prefs): Boolean {
        val s = prefs.current
        if (!s.simBinding || s.boundSim == null) return false
        val now = current(context) ?: return s.simLocked // permission revoked → keep the current state
        val bound = s.boundSim.split(',').toSet()
        val changed = now.none { it in bound }
        if (changed && !s.simLocked) prefs.update { it.copy(simLocked = true) }
        return changed || s.simLocked
    }

    private fun salt(context: Context): String {
        val sp = context.getSharedPreferences("ghabga_sec", Context.MODE_PRIVATE)
        sp.getString("salt", null)?.let { return it }
        val b = ByteArray(16).also { SecureRandom().nextBytes(it) }
        val s = b.joinToString("") { "%02x".format(it) }
        sp.edit().putString("salt", s).apply()
        return s
    }

    private fun sha(s: String) = MessageDigest.getInstance("SHA-256").digest(s.toByteArray()).take(12).joinToString("") { "%02x".format(it) }
}

/** Fingerprint / face / device PIN prompt. */
object Unlock {
    private const val AUTH = BIOMETRIC_WEAK or DEVICE_CREDENTIAL

    fun available(context: Context) = BiometricManager.from(context).canAuthenticate(AUTH) == BiometricManager.BIOMETRIC_SUCCESS

    fun prompt(activity: FragmentActivity, title: String, subtitle: String, onSuccess: () -> Unit, onError: (String) -> Unit = {}) {
        val prompt = BiometricPrompt(activity, ContextCompat.getMainExecutor(activity), object : BiometricPrompt.AuthenticationCallback() {
            override fun onAuthenticationSucceeded(result: BiometricPrompt.AuthenticationResult) = onSuccess()
            override fun onAuthenticationError(errorCode: Int, errString: CharSequence) = onError(errString.toString())
        })
        val info = BiometricPrompt.PromptInfo.Builder().setTitle(title).setSubtitle(subtitle).setAllowedAuthenticators(AUTH).build()
        runCatching { prompt.authenticate(info) }.onFailure { onError(it.message ?: "Couldn't show the unlock prompt") }
    }
}

tailrec fun Context.findActivity(): FragmentActivity? = when (this) {
    is FragmentActivity -> this
    is ContextWrapper -> baseContext.findActivity()
    else -> null
}
