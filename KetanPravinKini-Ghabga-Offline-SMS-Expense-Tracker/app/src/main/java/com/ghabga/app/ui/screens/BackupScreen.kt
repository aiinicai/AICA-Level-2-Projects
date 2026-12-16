package com.ghabga.app.ui.screens

import com.ghabga.app.i18n.tr
import android.net.Uri
import android.provider.OpenableColumns
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.CloudDone
import androidx.compose.material.icons.rounded.CloudUpload
import androidx.compose.material.icons.rounded.Lock
import androidx.compose.material.icons.rounded.Photo
import androidx.compose.material.icons.rounded.Restore
import androidx.compose.material.icons.rounded.Schedule
import androidx.compose.material.icons.rounded.Shield
import androidx.compose.material.icons.rounded.Visibility
import androidx.compose.material.icons.rounded.VisibilityOff
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.text.input.VisualTransformation
import androidx.compose.ui.unit.dp
import androidx.navigation.NavHostController
import com.ghabga.app.ui.AppViewModel
import com.ghabga.app.ui.components.GCard
import com.ghabga.app.ui.components.IconBadge
import com.ghabga.app.ui.components.SectionHeader
import com.ghabga.app.ui.components.SettingRow
import com.ghabga.app.ui.components.ShieldIllustration
import com.ghabga.app.ui.components.TopBar
import com.ghabga.app.ui.theme.G
import com.ghabga.app.util.Time
import java.time.LocalDate

/**
 * Encrypted backup to the user's own Google Drive (or any storage they pick) through the system
 * file picker. Ghabga itself never connects to the internet: the Drive app does the upload.
 */
@Composable
fun BackupScreen(vm: AppViewModel, nav: NavHostController) {
    val context = LocalContext.current
    val s by vm.settings.collectAsState()
    val busy by vm.busy.collectAsState()
    var pass by remember { mutableStateOf("") }
    var pass2 by remember { mutableStateOf("") }
    var show by remember { mutableStateOf(false) }
    var photos by remember(s.backupPhotos) { mutableStateOf(s.backupPhotos) }
    var remember by remember { mutableStateOf(true) }
    var restoreUri by remember { mutableStateOf<Uri?>(null) }

    val passOk = pass.length >= 8 && pass == pass2
    var tried by remember { mutableStateOf(false) }
    val creator = rememberLauncherForActivityResult(ActivityResultContracts.CreateDocument("application/octet-stream")) { uri ->
        val held = vm.takeBackupPass()
        when {
            uri == null -> held?.fill(' ') // picker closed without choosing
            held == null || held.isEmpty() -> vm.toast(tr("Please enter your backup password again, then pick the Drive folder."))
            else -> { vm.backupNow(uri, held, photos, remember); pass = ""; pass2 = ""; tried = false }
        }
    }
    val opener = rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()) { uri -> restoreUri = uri }

    Column(Modifier.fillMaxSize()) {
        TopBar(tr("Backup & restore"), onBack = { nav.popBackStack() })
        LazyColumn(contentPadding = PaddingValues(start = 16.dp, end = 16.dp, bottom = 40.dp)) {
            item {
                GCard {
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        ShieldIllustration(Modifier.size(84.dp))
                        Spacer(Modifier.width(12.dp))
                        Column(Modifier.weight(1f)) {
                            Text(tr("Your Google Drive, your data"), style = MaterialTheme.typography.titleMedium)
                            Text(tr("Free. Uses your own Drive space. Encrypted on this phone before it leaves."), style = MaterialTheme.typography.bodySmall, color = G.colors.muted)
                        }
                    }
                    Spacer(Modifier.height(10.dp))
                    val where = s.backupUri?.let { fileName(context, Uri.parse(it)) }
                    Text(
                        if (s.lastBackupAt > 0) tr("Last backup {0}", Time.full(s.lastBackupAt)) + (where?.let { " · $it" } ?: "") else tr("No backup yet"),
                        style = MaterialTheme.typography.labelLarge,
                        color = if (s.lastBackupAt > 0) G.colors.positive else G.colors.muted,
                    )
                    busy?.let {
                        Spacer(Modifier.height(8.dp))
                        Text(it, style = MaterialTheme.typography.bodySmall)
                        LinearProgressIndicator(Modifier.fillMaxWidth().padding(top = 4.dp))
                    }
                }
            }
            item {
                SectionHeader(tr("Back up now"))
                GCard {
                    Text(tr("Choose a backup password. You'll need it to restore — Ghabga can't recover it for you."), style = MaterialTheme.typography.bodySmall, color = G.colors.muted)
                    Spacer(Modifier.height(8.dp))
                    val vt = if (show) VisualTransformation.None else PasswordVisualTransformation()
                    OutlinedTextField(pass, { pass = it.take(64) }, Modifier.fillMaxWidth(), label = { Text(tr("Backup password (min 8)")) }, singleLine = true,
                        visualTransformation = vt, keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Password),
                        trailingIcon = { IconButton(onClick = { show = !show }) { Icon(if (show) Icons.Rounded.VisibilityOff else Icons.Rounded.Visibility, tr("Show password")) } })
                    OutlinedTextField(pass2, { pass2 = it.take(64) }, Modifier.fillMaxWidth().padding(top = 6.dp), label = { Text(tr("Confirm password")) }, singleLine = true,
                        visualTransformation = vt, keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Password),
                        isError = pass2.isNotEmpty() && pass2 != pass,
                        supportingText = { if (pass2.isNotEmpty() && pass2 != pass) Text(tr("Passwords don't match")) })
                    SettingRow(Icons.Rounded.Photo, tr("Include photos"), tr("Profile, receipts and invoice photos (needs more Drive space)"),
                        trailing = { Switch(photos, { photos = it }) }, onClick = { photos = !photos })
                    SettingRow(Icons.Rounded.Schedule, tr("Back up automatically every week"), tr("Overwrites the same file. Password is sealed in this phone's secure hardware."),
                        trailing = { Switch(remember, { remember = it }) }, onClick = { remember = !remember })
                    Spacer(Modifier.height(8.dp))
                    val problem = when {
                        pass.length < 8 -> tr("Enter a backup password of at least 8 characters ({0}/8).", pass.length)
                        pass2.isEmpty() -> tr("Type the same password again in “Confirm password”.")
                        pass != pass2 -> tr("The two passwords don't match.")
                        else -> null
                    }
                    if (tried && problem != null) Text(problem, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.error, modifier = Modifier.padding(bottom = 6.dp))
                    Button(onClick = {
                        tried = true
                        if (passOk) {
                            vm.holdBackupPass(pass.toCharArray())
                            runCatching { creator.launch("ghabga-backup-${LocalDate.now()}.gbk") }
                                .onFailure { vm.takeBackupPass()?.fill(' '); vm.toast(tr("No file picker found on this phone")) }
                        }
                    }, enabled = busy == null, modifier = Modifier.fillMaxWidth()) {
                        Icon(Icons.Rounded.CloudUpload, null); Spacer(Modifier.width(8.dp)); Text(if (passOk) tr("Back up to Google Drive") else tr("Set a password to back up"))
                    }
                    Text(tr("In the file picker, tap ☰ and choose Drive, then a folder. Any other location works too."),
                        style = MaterialTheme.typography.bodySmall, color = G.colors.muted, modifier = Modifier.padding(top = 6.dp))
                }
            }
            if (s.autoBackup) item {
                SectionHeader(tr("Automatic backup"))
                GCard(padding = PaddingValues(4.dp)) {
                    SettingRow(Icons.Rounded.CloudDone, tr("Weekly backup is on"), s.backupUri?.let { fileName(context, Uri.parse(it)) } ?: "",
                        trailing = { Switch(true, { vm.stopAutoBackup() }) }, onClick = { vm.stopAutoBackup() })
                }
            }
            item {
                SectionHeader(tr("Restore"))
                GCard(padding = PaddingValues(4.dp)) {
                    SettingRow(Icons.Rounded.Restore, tr("Restore from a backup"), tr("Replaces the data on this phone with the backup")) { opener.launch(arrayOf("*/*")) }
                }
            }
            item {
                SectionHeader(tr("Your privacy"))
                GCard {
                    PrivacyLine(Icons.Rounded.Shield, tr("We do not share or sell your information with anyone."))
                    PrivacyLine(Icons.Rounded.Lock, tr("Backups are encrypted with AES-256 using your password before they leave the phone. Google sees only an unreadable file."))
                    PrivacyLine(Icons.Rounded.CloudDone, tr("Ghabga has no servers and no internet permission — the backup goes straight to your own Drive."))
                    PrivacyLine(Icons.Rounded.Restore, tr("Restores are strictly checked: only Ghabga's own data format is accepted, field by field."))
                }
            }
        }
    }

    restoreUri?.let { uri ->
        var rp by remember { mutableStateOf("") }
        AlertDialog(
            onDismissRequest = { restoreUri = null },
            title = { Text(tr("Restore backup?")) },
            text = {
                Column {
                    Text(tr("Everything currently in Ghabga will be replaced by {0}.", fileName(context, uri) ?: tr("this backup")), style = MaterialTheme.typography.bodyMedium)
                    OutlinedTextField(rp, { rp = it.take(64) }, Modifier.fillMaxWidth().padding(top = 10.dp), label = { Text(tr("Backup password")) }, singleLine = true,
                        visualTransformation = PasswordVisualTransformation(), keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Password))
                }
            },
            confirmButton = { Button(onClick = { vm.restoreBackup(uri, rp.toCharArray()); restoreUri = null }, enabled = rp.isNotEmpty()) { Text(tr("Restore")) } },
            dismissButton = { TextButton(onClick = { restoreUri = null }) { Text(tr("Cancel")) } },
        )
    }
}

@Composable
private fun PrivacyLine(icon: androidx.compose.ui.graphics.vector.ImageVector, text: String) {
    Row(Modifier.padding(vertical = 5.dp), verticalAlignment = Alignment.Top) {
        Icon(icon, null, Modifier.size(18.dp), tint = G.colors.positive)
        Spacer(Modifier.width(10.dp))
        Text(text, style = MaterialTheme.typography.bodySmall)
    }
}

private fun fileName(context: android.content.Context, uri: Uri): String? = runCatching {
    context.contentResolver.query(uri, arrayOf(OpenableColumns.DISPLAY_NAME), null, null, null)?.use { c -> if (c.moveToFirst()) c.getString(0) else null }
}.getOrNull()
