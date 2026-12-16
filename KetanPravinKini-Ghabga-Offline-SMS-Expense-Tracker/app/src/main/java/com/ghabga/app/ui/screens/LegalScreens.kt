package com.ghabga.app.ui.screens

import com.ghabga.app.i18n.tr
import androidx.compose.foundation.background
import androidx.compose.animation.core.animateFloat
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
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
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.Fingerprint
import androidx.compose.material.icons.rounded.Gavel
import androidx.compose.material.icons.rounded.Policy
import androidx.compose.material.icons.rounded.SimCard
import androidx.compose.material3.Button
import androidx.compose.material3.Checkbox
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.navigation.NavHostController
import com.ghabga.app.security.SimBinding
import com.ghabga.app.security.Unlock
import com.ghabga.app.security.findActivity
import com.ghabga.app.ui.AppViewModel
import com.ghabga.app.ui.Legal
import com.ghabga.app.ui.components.GCard
import com.ghabga.app.ui.components.appear
import com.ghabga.app.ui.components.popIn
import com.ghabga.app.ui.components.TopBar
import com.ghabga.app.ui.theme.G

@Composable
fun LegalScreen(nav: NavHostController, which: String) {
    val terms = which == "terms"
    Column(Modifier.fillMaxSize()) {
        TopBar(if (terms) tr("Terms & Conditions") else tr("Privacy Policy"), onBack = { nav.popBackStack() })
        LegalBody(if (terms) Legal.terms else Legal.privacy)
    }
}

@Composable
private fun LegalBody(sections: List<Pair<String, String>>, modifier: Modifier = Modifier) {
    LazyColumn(modifier, contentPadding = PaddingValues(start = 16.dp, end = 16.dp, bottom = 40.dp)) {
        item { Text(tr("Last updated {0} · version {1}", Legal.UPDATED, Legal.VERSION), style = MaterialTheme.typography.labelMedium, color = G.colors.muted, modifier = Modifier.padding(bottom = 8.dp)) }
        itemsIndexed(sections) { i, (h, b) ->
            Column(Modifier.padding(vertical = 8.dp).appear(i)) {
                Text(h, style = MaterialTheme.typography.titleMedium)
                Spacer(Modifier.height(4.dp))
                Text(b, style = MaterialTheme.typography.bodyMedium)
            }
        }
    }
}

/** Existing users accept the (new) Terms & Privacy Policy before continuing. */
@Composable
fun TermsGate(vm: AppViewModel) {
    var show by remember { mutableStateOf<String?>(null) }
    var agreed by remember { mutableStateOf(false) }
    Column(Modifier.fillMaxSize().statusBarsPadding().navigationBarsPadding().padding(20.dp)) {
        if (show != null) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                TextButton(onClick = { show = null }) { Text(tr("← Back")) }
                Text(if (show == "terms") tr("Terms & Conditions") else tr("Privacy Policy"), style = MaterialTheme.typography.titleMedium)
            }
            LegalBody(if (show == "terms") Legal.terms else Legal.privacy, Modifier.weight(1f))
            return@Column
        }
        Spacer(Modifier.weight(1f))
        Icon(Icons.Rounded.Policy, null, Modifier.size(64.dp).popIn(), tint = MaterialTheme.colorScheme.primary)
        Spacer(Modifier.height(16.dp))
        Text(tr("Your privacy, in writing"), style = MaterialTheme.typography.headlineSmall)
        Spacer(Modifier.height(8.dp))
        Text(tr("We do not share or sell your information with anyone. Your data stays on your phone, and backups are encrypted with your password. Please review and accept to continue."),
            style = MaterialTheme.typography.bodyMedium, color = G.colors.muted)
        Spacer(Modifier.height(16.dp))
        GCard(padding = PaddingValues(4.dp)) {
            com.ghabga.app.ui.components.SettingRow(Icons.Rounded.Policy, tr("Privacy Policy"), tr("What Ghabga reads, where it's kept, your rights")) { show = "privacy" }
            com.ghabga.app.ui.components.SettingRow(Icons.Rounded.Gavel, tr("Terms & Conditions"), tr("Using Ghabga, accuracy, responsibilities")) { show = "terms" }
        }
        Spacer(Modifier.weight(1f))
        Row(Modifier.fillMaxWidth().clickable { agreed = !agreed }, verticalAlignment = Alignment.CenterVertically) {
            Checkbox(agreed, { agreed = it })
            Text(tr("I have read and agree to the Terms & Conditions and Privacy Policy"), style = MaterialTheme.typography.bodyMedium)
        }
        Button(onClick = { vm.updateSettings { it.copy(termsVersion = Legal.VERSION) } }, enabled = agreed, modifier = Modifier.fillMaxWidth().height(52.dp)) { Text(tr("Accept and continue")) }
    }
}

/** Shown when App lock is on, or when the SIM that Ghabga is bound to went missing. */
@Composable
fun LockScreen(vm: AppViewModel, simChanged: Boolean, onUnlocked: () -> Unit) {
    val context = LocalContext.current
    var error by remember { mutableStateOf<String?>(null) }
    fun unlock() {
        val act = context.findActivity() ?: return
        if (!Unlock.available(context)) {
            // No screen lock on the phone: nothing stronger to verify with.
            if (simChanged) SimBinding.bindNow(context, vm.repo.prefs)
            vm.updateSettings { it.copy(simLocked = false) }
            onUnlocked(); return
        }
        Unlock.prompt(act, if (simChanged) tr("SIM changed — verify it's you") else tr("Unlock Ghabga"), tr("Use fingerprint, face or your screen lock"),
            onSuccess = {
                if (simChanged) {
                    val n = SimBinding.bindNow(context, vm.repo.prefs)
                    vm.toast(if (n > 0) tr("Ghabga is now bound to the SIM in this phone") else tr("No SIM found — SIM binding paused"))
                }
                vm.updateSettings { it.copy(simLocked = false) }
                onUnlocked()
            },
            onError = { error = it })
    }
    LaunchedEffect(Unit) { unlock() }
    Column(
        Modifier.fillMaxSize().background(androidx.compose.ui.graphics.Brush.verticalGradient(listOf(G.colors.hero, G.colors.heroDeep))).statusBarsPadding().navigationBarsPadding().padding(28.dp),
        horizontalAlignment = Alignment.CenterHorizontally, verticalArrangement = Arrangement.Center,
    ) {
        val pulse = androidx.compose.animation.core.rememberInfiniteTransition(label = "lock")
        val sc by pulse.animateFloat(1f, 1.1f, androidx.compose.animation.core.infiniteRepeatable(androidx.compose.animation.core.tween(900), androidx.compose.animation.core.RepeatMode.Reverse), label = "s")
        Box(Modifier.size(110.dp).popIn().background(androidx.compose.ui.graphics.Color.White.copy(alpha = 0.12f), CircleShape), contentAlignment = Alignment.Center) {
            Icon(if (simChanged) Icons.Rounded.SimCard else Icons.Rounded.Fingerprint, null, Modifier.size((52 * sc).dp), tint = G.colors.accent)
        }
        Spacer(Modifier.height(24.dp))
        Text(if (simChanged) tr("Your SIM card changed") else tr("Ghabga is locked"), style = MaterialTheme.typography.headlineSmall, color = androidx.compose.ui.graphics.Color.White)
        Spacer(Modifier.height(8.dp))
        Text(
            if (simChanged) tr("The SIM Ghabga was bound to is no longer in this phone. To protect your money data, verify it's you. Auto-backup is paused until then.")
            else tr("Verify it's you to see your money."),
            style = MaterialTheme.typography.bodyMedium, color = androidx.compose.ui.graphics.Color.White.copy(alpha = 0.8f), textAlign = TextAlign.Center,
        )
        error?.let { Text(it, style = MaterialTheme.typography.bodySmall, color = G.colors.accent, modifier = Modifier.padding(top = 12.dp)) }
        Spacer(Modifier.height(28.dp))
        Button(onClick = ::unlock, colors = androidx.compose.material3.ButtonDefaults.buttonColors(containerColor = G.colors.accent, contentColor = G.colors.heroDeep)) {
            Icon(Icons.Rounded.Fingerprint, null); Spacer(Modifier.width(8.dp)); Text(tr("Unlock"))
        }
    }
}
