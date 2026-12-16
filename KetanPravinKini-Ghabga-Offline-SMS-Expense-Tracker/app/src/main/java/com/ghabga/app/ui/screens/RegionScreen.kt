package com.ghabga.app.ui.screens

import com.ghabga.app.i18n.L10n
import com.ghabga.app.i18n.tr
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.FlowRow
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
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.Info
import androidx.compose.material3.FilterChip
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.RadioButton
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.unit.dp
import androidx.navigation.NavHostController
import com.ghabga.app.model.Money
import com.ghabga.app.ui.AppViewModel
import com.ghabga.app.ui.components.GCard
import com.ghabga.app.ui.components.SectionHeader
import com.ghabga.app.ui.components.TopBar
import com.ghabga.app.ui.theme.G
import java.util.Currency
import java.util.Locale

/** Number formats people actually use, each shown with a live sample. "" = follow the phone. */
private val numberFormats get() = listOf(
    "" to tr("Phone default"),
    "en-IN" to tr("India (lakh · crore grouping)"),
    "en-US" to tr("International (US, UK, UAE, Singapore…)"),
    "de-DE" to tr("Most of Europe, Brazil, Indonesia"),
    "fr-FR" to tr("France, Canada (French), South Africa"),
    "de-CH" to tr("Switzerland"),
)

/** Common currencies first; the search box reaches every ISO 4217 currency. */
private val popularCurrencies = listOf("INR", "USD", "EUR", "GBP", "AED", "SAR", "QAR", "SGD", "AUD", "CAD", "NZD", "JPY", "CNY", "HKD", "MYR", "THB",
    "IDR", "PHP", "CHF", "ZAR", "KWD", "BHD", "OMR", "BDT", "NPR", "LKR", "PKR")

@OptIn(ExperimentalLayoutApi::class)
@Composable
fun RegionScreen(vm: AppViewModel, nav: NavHostController) {
    val settings by vm.settings.collectAsState()
    var query by remember { mutableStateOf("") }
    val region = Money.region
    val phone = Locale.getDefault()
    val currencies = remember(query) {
        val all = Currency.getAvailableCurrencies().sortedBy { it.currencyCode }
        if (query.isBlank()) popularCurrencies.mapNotNull { c -> all.firstOrNull { it.currencyCode == c } }
        else all.filter { it.currencyCode.contains(query.trim(), true) || it.getDisplayName(Locale.ENGLISH).contains(query.trim(), true) }.take(30)
    }

    LazyColumn(Modifier.fillMaxSize(), contentPadding = PaddingValues(start = 16.dp, end = 16.dp, bottom = 40.dp)) {
        item {
            TopBar(tr("Region & currency"), onBack = { nav.popBackStack() })
            // Live preview of what every screen will show.
            GCard {
                Text(tr("Preview"), style = MaterialTheme.typography.labelMedium, color = G.colors.muted)
                Spacer(Modifier.height(6.dp))
                Text(Money.format(1_234_567_89), style = MaterialTheme.typography.headlineSmall)
                Spacer(Modifier.height(4.dp))
                Text(listOf(950_00L, 12_400_00L, 12_40_500_00L, 3_200_000_000_00L).joinToString("   ·   ") { Money.compact(it) },
                    style = MaterialTheme.typography.bodyMedium, color = G.colors.muted)
                Spacer(Modifier.height(4.dp))
                Text("${region.code} · ${region.currency.getDisplayName(L10n.locale)} · ${region.locale.getDisplayName(L10n.locale)}", style = MaterialTheme.typography.bodySmall, color = G.colors.muted)
            }
        }

        item {
            SectionHeader(tr("Short amounts"))
            Text(tr("Used on charts, tiles and summaries."), style = MaterialTheme.typography.bodySmall, color = G.colors.muted)
            Spacer(Modifier.height(8.dp))
            GCard(padding = PaddingValues(horizontal = 8.dp, vertical = 4.dp)) {
                listOf(
                    "auto" to tr("Automatic (by number format)"),
                    "intl" to tr("International — K · M · B · T"),
                    "indian" to tr("Indian — K · L · Cr"),
                ).forEach { (id, label) ->
                    val r = Money.Region(settings.currency, settings.numberLocale, id)
                    Choice(settings.compactStyle == id, label, listOf(12_400_00L, 12_40_500_00L, 3_200_000_000_00L).joinToString(" · ") { Money.compact(it, r) }) {
                        vm.updateSettings { it.copy(compactStyle = id) }
                    }
                }
            }
        }

        item {
            SectionHeader(tr("Number format"))
            GCard(padding = PaddingValues(horizontal = 8.dp, vertical = 4.dp)) {
                numberFormats.forEach { (tag, label) ->
                    val r = Money.Region(settings.currency, tag, settings.compactStyle)
                    val title = if (tag.isEmpty()) "$label (${phone.displayName})" else label
                    Choice(settings.numberLocale == tag, title, Money.format(1_234_567_89, r = r)) { vm.updateSettings { it.copy(numberLocale = tag) } }
                }
            }
        }

        item {
            SectionHeader(tr("Currency"))
            OutlinedTextField(query, { query = it.take(20) }, Modifier.fillMaxWidth(), singleLine = true,
                label = { Text(tr("Search all currencies (code or name)")) })
            Spacer(Modifier.height(10.dp))
            FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                FilterChip(settings.currency.isEmpty(), { vm.updateSettings { it.copy(currency = "") } },
                    label = { Text(tr("Phone default ({0})", runCatching { Currency.getInstance(phone).currencyCode }.getOrDefault("INR"))) })
                currencies.forEach { c ->
                    FilterChip(settings.currency == c.currencyCode, { vm.updateSettings { it.copy(currency = c.currencyCode) } },
                        label = { Text("${c.getSymbol(region.locale)}  ${c.currencyCode}") })
                }
            }
            if (query.isNotBlank() && currencies.isEmpty()) Text(tr("No currency matches “{0}”.", query), style = MaterialTheme.typography.bodySmall, color = G.colors.muted, modifier = Modifier.padding(top = 6.dp))
        }

        item {
            Spacer(Modifier.height(18.dp))
            GCard {
                Row(verticalAlignment = Alignment.Top) {
                    Icon(Icons.Rounded.Info, null, Modifier.size(18.dp), tint = G.colors.muted)
                    Spacer(Modifier.width(10.dp))
                    Column {
                        Text(tr("Your home currency"), style = MaterialTheme.typography.titleSmall)
                        Text(tr("Amounts in another currency (a card used abroad, say) are converted to this one at an approximate rate when they're recorded, and the original amount is kept. Changing it doesn't convert amounts already recorded. Symbols follow the international standards (ISO 4217 codes, Unicode CLDR symbols). SMS reading understands banks and mobile-money services in India, the Gulf, Southeast Asia, the UK & Europe, the Americas and Africa."),
                            style = MaterialTheme.typography.bodySmall, color = G.colors.muted)
                    }
                }
            }
        }
    }
}

@Composable
private fun Choice(selected: Boolean, title: String, sample: String, onClick: () -> Unit) {
    Row(
        Modifier.fillMaxWidth().clip(MaterialTheme.shapes.medium).clickable(role = Role.RadioButton, onClick = onClick).padding(vertical = 6.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        RadioButton(selected, null)
        Spacer(Modifier.width(8.dp))
        Column(Modifier.weight(1f)) {
            Text(title, style = MaterialTheme.typography.bodyMedium)
            Text(sample, style = MaterialTheme.typography.bodySmall, color = G.colors.muted)
        }
    }
}
