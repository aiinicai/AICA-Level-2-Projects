package com.ghabga.app.ui.screens

import com.ghabga.app.i18n.tr
import androidx.compose.foundation.background
import androidx.compose.foundation.border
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
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.grid.GridCells
import androidx.compose.foundation.lazy.grid.GridItemSpan
import androidx.compose.foundation.lazy.grid.LazyVerticalGrid
import androidx.compose.foundation.lazy.grid.items
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.Add
import androidx.compose.material.icons.rounded.Check
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.rememberModalBottomSheetState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.unit.dp
import androidx.navigation.NavHostController
import com.ghabga.app.data.Category
import com.ghabga.app.data.CategoryGroup
import com.ghabga.app.data.DefaultData
import com.ghabga.app.model.Money
import com.ghabga.app.ui.AppViewModel
import com.ghabga.app.ui.components.CategoryBadge
import com.ghabga.app.ui.components.GCard
import com.ghabga.app.ui.components.IconBadge
import com.ghabga.app.ui.components.Label
import com.ghabga.app.ui.components.MoneyField
import com.ghabga.app.ui.components.PillTabs
import com.ghabga.app.ui.components.SectionHeader
import com.ghabga.app.ui.components.TopBar
import com.ghabga.app.ui.icons.IconLibrary
import com.ghabga.app.ui.theme.G

@Composable
fun CategoriesScreen(vm: AppViewModel, nav: NavHostController) {
    val categories by vm.categories.collectAsState()
    val txns by vm.txns.collectAsState()
    val counts = remember(txns) { txns.groupingBy { it.categoryId }.eachCount() }
    var editing by remember { mutableStateOf<Category?>(null) }
    var creating by remember { mutableStateOf(false) }

    Column(Modifier.fillMaxSize()) {
        TopBar(tr("Categories"), onBack = { nav.popBackStack() }) { IconButton(onClick = { creating = true }) { Icon(Icons.Rounded.Add, tr("New category")) } }
        LazyColumn(contentPadding = PaddingValues(start = 16.dp, end = 16.dp, bottom = 40.dp)) {
            CategoryGroup.entries.forEach { g ->
                val list = categories.filter { it.group == g }
                if (list.isEmpty()) return@forEach
                item { SectionHeader(when (g) { CategoryGroup.EXPENSE -> tr("Spending"); CategoryGroup.INCOME -> tr("Income"); CategoryGroup.OTHER -> tr("Not counted as spending") }) }
                item {
                    GCard(padding = PaddingValues(horizontal = 12.dp, vertical = 4.dp)) {
                        list.forEach { c ->
                            Row(Modifier.fillMaxWidth().clip(MaterialTheme.shapes.medium).clickable { editing = c }.padding(vertical = 10.dp), verticalAlignment = Alignment.CenterVertically) {
                                CategoryBadge(c, 38.dp)
                                Spacer(Modifier.width(12.dp))
                                Column(Modifier.weight(1f)) {
                                    Text(c.label, style = MaterialTheme.typography.titleSmall)
                                    Text(tr("{0} transactions", counts[c.id] ?: 0) + (c.monthlyBudgetPaise?.let { tr(" · cap {0}", Money.format(it, decimals = false)) } ?: ""),
                                        style = MaterialTheme.typography.bodySmall, color = G.colors.muted)
                                }
                            }
                        }
                    }
                }
            }
        }
    }
    if (creating) CategoryEditor(null, categories, { creating = false }, { vm.saveCategory(it); creating = false }, null)
    editing?.let { c -> CategoryEditor(c, categories, { editing = null }, { vm.saveCategory(it); editing = null }, { moveTo -> vm.deleteCategory(c, moveTo); editing = null }) }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun CategoryEditor(existing: Category?, all: List<Category>, onDismiss: () -> Unit, onSave: (Category) -> Unit, onDelete: ((Long) -> Unit)?, defaultGroup: CategoryGroup = CategoryGroup.EXPENSE) {
    var name by remember { mutableStateOf(existing?.name ?: "") }
    var icon by remember { mutableStateOf(existing?.iconKey ?: "star") }
    var color by remember { mutableStateOf(existing?.colorArgb ?: DefaultData.palette[5]) }
    var group by remember { mutableStateOf(existing?.group ?: defaultGroup) }
    var cap by remember { mutableStateOf(existing?.monthlyBudgetPaise?.let { Money.toPlainString(it) } ?: "") }
    var confirmDelete by remember { mutableStateOf(false) }
    val state = rememberModalBottomSheetState(skipPartiallyExpanded = true)

    ModalBottomSheet(onDismissRequest = onDismiss, sheetState = state) {
        LazyVerticalGrid(GridCells.Adaptive(52.dp), Modifier.fillMaxWidth(), contentPadding = PaddingValues(start = 16.dp, end = 16.dp, bottom = 16.dp)) {
            item(span = { GridItemSpan(maxLineSpan) }) {
                Column {
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        IconBadge(IconLibrary.get(icon), Color(color), 56.dp)
                        Spacer(Modifier.width(14.dp))
                        OutlinedTextField(name, { name = it }, label = { Text(tr("Category name")) }, singleLine = true, modifier = Modifier.weight(1f))
                    }
                    Spacer(Modifier.height(12.dp))
                    if (existing?.isSystem != true) PillTabs(listOf(tr("Spending"), tr("Income"), tr("Other")), group.ordinal, { group = CategoryGroup.entries[it] })
                    if (group == CategoryGroup.EXPENSE) { Spacer(Modifier.height(8.dp)); MoneyField(cap, { cap = it }, tr("Monthly cap (optional)")) }
                    Label(tr("Colour"))
                    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
                        DefaultData.palette.take(10).forEach { c -> Swatch(c, c == color) { color = c } }
                    }
                    Spacer(Modifier.height(6.dp))
                    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
                        DefaultData.palette.drop(10).take(10).forEach { c -> Swatch(c, c == color) { color = c } }
                    }
                }
            }
            IconLibrary.groups.forEach { (title, icons) ->
                item(span = { GridItemSpan(maxLineSpan) }) { Label(title) }
                items(icons, key = { it.first + title }) { (key, vec) ->
                    Box(
                        Modifier.padding(4.dp).size(44.dp).clip(CircleShape)
                            .background(if (key == icon) Color(color) else MaterialTheme.colorScheme.surfaceContainerHigh)
                            .clickable { icon = key },
                        contentAlignment = Alignment.Center,
                    ) { Icon(vec, key, tint = if (key == icon) Color.White else MaterialTheme.colorScheme.onSurfaceVariant, modifier = Modifier.size(22.dp)) }
                }
            }
            item(span = { GridItemSpan(maxLineSpan) }) {
                Column(Modifier.navigationBarsPadding().padding(top = 16.dp)) {
                    Button(enabled = name.isNotBlank(), onClick = {
                        val capPaise = Money.parse(cap)?.takeIf { it > 0 && group == CategoryGroup.EXPENSE }
                        onSave((existing ?: Category(key = "", name = name, iconKey = icon, colorArgb = color)).copy(
                            name = name.trim(), iconKey = icon, colorArgb = color, group = group, monthlyBudgetPaise = capPaise,
                        ))
                    }, modifier = Modifier.fillMaxWidth().height(52.dp)) { Text(tr("Save category")) }
                    if (onDelete != null && existing?.isSystem == false) TextButton(onClick = { confirmDelete = true }, Modifier.fillMaxWidth()) {
                        Text(tr("Delete category"), color = MaterialTheme.colorScheme.error)
                    }
                    if (existing?.isSystem == true) Text(tr("Built-in categories can be renamed and restyled but not deleted, because auto-categorisation relies on them."),
                        style = MaterialTheme.typography.bodySmall, color = G.colors.muted, modifier = Modifier.padding(top = 8.dp))
                }
            }
        }
    }
    if (confirmDelete && existing != null && onDelete != null) {
        val fallback = all.firstOrNull { it.key == "misc" }
        AlertDialog(
            onDismissRequest = { confirmDelete = false },
            title = { Text(tr("Delete {0}?", existing.label)) },
            text = { Text(tr("Its transactions and merchant rules will move to {0}.", fallback?.label ?: tr("Miscellaneous"))) },
            confirmButton = { TextButton(onClick = { fallback?.let { onDelete(it.id) }; confirmDelete = false }) { Text(tr("Delete"), color = MaterialTheme.colorScheme.error) } },
            dismissButton = { TextButton(onClick = { confirmDelete = false }) { Text(tr("Cancel")) } },
        )
    }
}

@Composable
private fun Swatch(c: Int, selected: Boolean, onClick: () -> Unit) {
    Box(
        Modifier.size(28.dp).clip(CircleShape).background(Color(c))
            .border(if (selected) 3.dp else 0.dp, MaterialTheme.colorScheme.onSurface.copy(alpha = 0.6f), CircleShape).clickable(onClick = onClick),
        contentAlignment = Alignment.Center,
    ) { if (selected) Icon(Icons.Rounded.Check, null, tint = Color.White, modifier = Modifier.size(16.dp)) }
}
