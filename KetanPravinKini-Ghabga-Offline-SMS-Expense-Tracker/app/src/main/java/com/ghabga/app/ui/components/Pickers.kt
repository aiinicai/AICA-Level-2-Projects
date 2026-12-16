package com.ghabga.app.ui.components

import com.ghabga.app.i18n.tr
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.combinedClickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.grid.GridCells
import androidx.compose.foundation.lazy.grid.GridItemSpan
import androidx.compose.foundation.lazy.grid.LazyVerticalGrid
import androidx.compose.foundation.lazy.grid.items
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.Add
import androidx.compose.material.icons.rounded.ExpandMore
import androidx.compose.material3.DatePicker
import androidx.compose.material3.DatePickerDialog
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.rememberDatePickerState
import androidx.compose.material3.rememberModalBottomSheetState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import com.ghabga.app.data.Account
import com.ghabga.app.data.Category
import com.ghabga.app.data.CategoryGroup
import com.ghabga.app.ui.icons.IconLibrary
import com.ghabga.app.ui.theme.G
import com.ghabga.app.util.Time
import java.time.Instant
import java.time.ZoneOffset

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun CategorySheet(
    categories: List<Category>, selected: Long?, onPick: (Category) -> Unit, onDismiss: () -> Unit,
    onCreate: ((CategoryGroup) -> Unit)? = null, onEdit: ((Category) -> Unit)? = null, firstGroup: CategoryGroup? = null,
) {
    val state = rememberModalBottomSheetState(skipPartiallyExpanded = true)
    var editMode by remember { mutableStateOf(false) }
    val groups = CategoryGroup.entries.sortedBy { if (it == firstGroup) -1 else it.ordinal }
    ModalBottomSheet(onDismissRequest = onDismiss, sheetState = state, containerColor = MaterialTheme.colorScheme.surface) {
        LazyVerticalGrid(GridCells.Fixed(4), contentPadding = PaddingValues(start = 12.dp, end = 12.dp, bottom = 32.dp)) {
            if (onEdit != null) item(span = { GridItemSpan(maxLineSpan) }) {
                Row(verticalAlignment = Alignment.CenterVertically, modifier = Modifier.padding(start = 6.dp)) {
                    Text(if (editMode) tr("Tap a category to rename it or change its icon and colour") else tr("Tap to choose · long-press to change a category's icon or colour"),
                        style = MaterialTheme.typography.bodySmall, color = G.colors.muted, modifier = Modifier.weight(1f))
                    TextButton(onClick = { editMode = !editMode }) { Text(if (editMode) tr("Done") else tr("Edit")) }
                }
            }
            for (g in groups) {
                val list = categories.filter { it.group == g }
                if (list.isEmpty() && (onCreate == null || g == CategoryGroup.OTHER)) continue
                item(span = { GridItemSpan(maxLineSpan) }) {
                    Label(when (g) { CategoryGroup.EXPENSE -> tr("Spending"); CategoryGroup.INCOME -> tr("Income"); CategoryGroup.OTHER -> tr("Not spending") }, Modifier.padding(start = 6.dp))
                }
                items(list, key = { it.id }) { c ->
                    CategoryCell(c, c.id == selected && !editMode, onLongClick = onEdit?.let { { it(c) } }) { if (editMode && onEdit != null) onEdit(c) else onPick(c) }
                }
                if (onCreate != null && g != CategoryGroup.OTHER) item(key = "new_${g.name}") { NewCategoryCell { onCreate(g) } }
            }
        }
    }
}

/** The "+ New" tile shown at the end of a category grid. */
@Composable
fun NewCategoryCell(onClick: () -> Unit) {
    Column(Modifier.clip(MaterialTheme.shapes.medium).clickable(onClickLabel = tr("New category"), onClick = onClick).padding(vertical = 10.dp, horizontal = 2.dp),
        horizontalAlignment = Alignment.CenterHorizontally) {
        Box(Modifier.size(46.dp).clip(CircleShape).border(1.5.dp, MaterialTheme.colorScheme.outline, CircleShape), contentAlignment = Alignment.Center) {
            Icon(Icons.Rounded.Add, null)
        }
        Spacer(Modifier.height(6.dp))
        Text(tr("New"), style = MaterialTheme.typography.labelSmall)
    }
}

@OptIn(androidx.compose.foundation.ExperimentalFoundationApi::class)
@Composable
fun CategoryCell(c: Category, selected: Boolean, onLongClick: (() -> Unit)? = null, onClick: () -> Unit) {
    val color = Color(c.colorArgb)
    Column(
        Modifier.clip(MaterialTheme.shapes.medium).background(if (selected) color.copy(alpha = 0.12f) else Color.Transparent)
            .combinedClickable(onClick = onClick, onLongClick = onLongClick).padding(vertical = 10.dp, horizontal = 2.dp),
        horizontalAlignment = Alignment.CenterHorizontally,
    ) {
        IconBadge(IconLibrary.get(c.iconKey), color, 46.dp, filled = selected)
        Spacer(Modifier.height(6.dp))
        Text(c.label, style = MaterialTheme.typography.labelSmall, maxLines = 2, textAlign = TextAlign.Center, overflow = TextOverflow.Ellipsis)
    }
}

/** A tappable field that opens the category picker (choose, create or edit). */
@Composable
fun CategoryField(vm: com.ghabga.app.ui.AppViewModel, selected: Category?, firstGroup: CategoryGroup? = null, onPick: (Category) -> Unit) {
    var open by remember { mutableStateOf(false) }
    FieldShell(tr("Category"), onClick = { open = true }) {
        CategoryBadge(selected, 30.dp)
        Spacer(Modifier.width(10.dp))
        Text(selected?.label ?: tr("Choose"), style = MaterialTheme.typography.bodyLarge, modifier = Modifier.weight(1f))
    }
    if (open) CategoryPicker(vm, selected?.id, firstGroup, onPick = { onPick(it); open = false }, onDismiss = { open = false })
}

@Composable
fun AccountField(accounts: List<Account>, selected: Account?, onPick: (Account) -> Unit) {
    var open by remember { mutableStateOf(false) }
    Box {
        FieldShell(tr("Account"), onClick = { open = true }) {
            selected?.let { BrandBadge(it, 30.dp) }
            Spacer(Modifier.width(10.dp))
            Text(selected?.name ?: tr("Not linked to an account"), style = MaterialTheme.typography.bodyLarge, modifier = Modifier.weight(1f))
        }
        DropdownMenu(open, { open = false }) {
            accounts.forEach { a ->
                DropdownMenuItem(
                    text = { Column { Text(a.name); Text(a.type.label, style = MaterialTheme.typography.bodySmall, color = G.colors.muted) } },
                    leadingIcon = { BrandBadge(a, 28.dp) },
                    onClick = { onPick(a); open = false },
                )
            }
        }
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun DateField(millis: Long, onPick: (Long) -> Unit) {
    var open by remember { mutableStateOf(false) }
    FieldShell(tr("Date"), onClick = { open = true }) {
        Text(Time.full(millis), style = MaterialTheme.typography.bodyLarge, modifier = Modifier.weight(1f))
    }
    if (open) {
        // DatePicker works in UTC; convert the local date both ways and keep the time of day.
        val local = Time.dateTime(millis)
        val state = rememberDatePickerState(initialSelectedDateMillis = local.toLocalDate().atStartOfDay().toInstant(ZoneOffset.UTC).toEpochMilli())
        DatePickerDialog(
            onDismissRequest = { open = false },
            confirmButton = {
                TextButton(onClick = {
                    state.selectedDateMillis?.let { utc ->
                        val d = Instant.ofEpochMilli(utc).atZone(ZoneOffset.UTC).toLocalDate()
                        onPick(d.atTime(local.toLocalTime()).atZone(Time.zone).toInstant().toEpochMilli())
                    }
                    open = false
                }) { Text(tr("OK")) }
            },
            dismissButton = { TextButton(onClick = { open = false }) { Text(tr("Cancel")) } },
        ) { DatePicker(state) }
    }
}

@Composable
fun FieldShell(label: String, onClick: () -> Unit, content: @Composable androidx.compose.foundation.layout.RowScope.() -> Unit) {
    Column(Modifier.fillMaxWidth().padding(vertical = 4.dp)) {
        Text(label, style = MaterialTheme.typography.labelMedium, color = G.colors.muted, modifier = Modifier.padding(start = 4.dp, bottom = 4.dp))
        Row(
            Modifier.fillMaxWidth().clip(MaterialTheme.shapes.medium).background(MaterialTheme.colorScheme.surfaceContainerLowest)
                .border(1.dp, MaterialTheme.colorScheme.outlineVariant, MaterialTheme.shapes.medium)
                .clickable(onClick = onClick).padding(horizontal = 12.dp, vertical = 12.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            content()
            Icon(Icons.Rounded.ExpandMore, null, tint = G.colors.muted)
        }
    }
}

@Composable
fun MoneyField(value: String, onChange: (String) -> Unit, label: String, modifier: Modifier = Modifier) {
    OutlinedTextField(
        value, { v -> onChange(v.filter { it.isDigit() || it == '.' || it == ',' }) },
        modifier = modifier.fillMaxWidth(), label = { Text(label) }, prefix = { Text(com.ghabga.app.model.Money.symbol + " ") }, singleLine = true,
        keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Decimal),
    )
}

@Composable
fun <T> Segmented(options: List<Pair<T, String>>, selected: T, onSelect: (T) -> Unit) {
    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        options.forEach { (v, label) ->
            Box(Modifier.weight(1f)) { Pill(label, v == selected) { onSelect(v) } }
        }
    }
}
