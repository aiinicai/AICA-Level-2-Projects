package com.ghabga.app.ui.screens

import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.RadioButton
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material.icons.rounded.Translate
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import com.ghabga.app.i18n.L10n
import com.ghabga.app.i18n.tr
import com.ghabga.app.ui.theme.G

/** Short label for the current choice: "हिन्दी" or "Phone default (English)". */
fun languageLabel(pref: String): String {
    val now = L10n.languages.firstOrNull { it.tag == L10n.resolve(pref) } ?: L10n.languages[0]
    return if (pref.isBlank()) tr("Phone default ({0})", now.native) else now.native
}

/**
 * Pick the app language. Each language is shown in its own script, with the English name under it, so anyone can
 * find theirs whatever the app is currently showing. [pref] "" = follow the phone.
 */
@Composable
fun LanguageDialog(pref: String, onPick: (String) -> Unit, onDismiss: () -> Unit) {
    AlertDialog(
        onDismissRequest = onDismiss,
        title = { Text(tr("Language")) },
        text = {
            Column(Modifier.verticalScroll(rememberScrollState())) {
                LangRow(tr("Phone default"), L10n.languages.first { it.tag == L10n.resolve("") }.native, pref.isBlank()) { onPick("") }
                L10n.languages.forEach { l -> LangRow(l.native, if (l.native != l.english) l.english else null, pref == l.tag) { onPick(l.tag) } }
                Text(
                    tr("Translations are new — if something reads oddly, tell us. Bank SMS are understood in any language, whatever you pick here."),
                    style = MaterialTheme.typography.bodySmall, color = G.colors.muted, modifier = Modifier.padding(top = 8.dp),
                )
            }
        },
        confirmButton = { TextButton(onClick = onDismiss) { Text(tr("Close")) } },
    )
}

@Composable
private fun LangRow(title: String, subtitle: String?, selected: Boolean, onClick: () -> Unit) {
    Row(
        Modifier.fillMaxWidth().heightIn(min = 52.dp).clickable(onClick = onClick).padding(vertical = 4.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        RadioButton(selected, onClick)
        Spacer(Modifier.width(8.dp))
        Column {
            Text(title, style = MaterialTheme.typography.bodyLarge)
            subtitle?.let { Text(it, style = MaterialTheme.typography.labelSmall, color = G.colors.muted) }
        }
    }
}

/** "Language" row for settings lists; opens [LanguageDialog]. */
@Composable
fun LanguageRow(vm: com.ghabga.app.ui.AppViewModel) {
    val s by vm.settings.collectAsState()
    var open by remember { mutableStateOf(false) }
    com.ghabga.app.ui.components.SettingRow(androidx.compose.material.icons.Icons.Rounded.Translate, tr("Language"), languageLabel(s.language)) { open = true }
    if (open) LanguageDialog(s.language, { tag -> vm.updateSettings { it.copy(language = tag) }; open = false }, { open = false })
}
