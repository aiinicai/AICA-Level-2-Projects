package com.ghabga.app.ui.components

import com.ghabga.app.i18n.trn
import com.ghabga.app.i18n.tr
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.height
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.ui.unit.dp
import com.ghabga.app.data.ApplyScope
import com.ghabga.app.data.Category
import com.ghabga.app.data.CategoryGroup
import com.ghabga.app.model.Direction
import com.ghabga.app.data.Txn
import com.ghabga.app.ui.AppViewModel
import com.ghabga.app.ui.screens.CategoryEditor
import com.ghabga.app.ui.theme.G
import kotlinx.coroutines.launch

/** Tap a category icon anywhere → pick a new category (or long-press one to change its icon) → choose how far it applies. */
class CategoryChanger internal constructor() {
    internal var txn by mutableStateOf<Txn?>(null)
    fun open(t: Txn) { txn = t }
}

@Composable
fun rememberCategoryChanger(vm: AppViewModel): CategoryChanger {
    val changer = remember { CategoryChanger() }
    val categories by vm.categories.collectAsState()
    val scope = rememberCoroutineScope()
    var pending by remember { mutableStateOf<Pair<Txn, Int>?>(null) }

    changer.txn?.let { t ->
        CategoryPicker(
            vm, t.categoryId, if (t.direction == Direction.CREDIT) CategoryGroup.INCOME else CategoryGroup.EXPENSE,
            onPick = { c ->
                changer.txn = null
                if (c.id == t.categoryId) return@CategoryPicker
                val updated = t.copy(categoryId = c.id)
                scope.launch {
                    val similar = vm.similarCount(t)
                    if (similar == 0 || t.merchant == null) vm.saveTxn(updated, ApplyScope.THIS_AND_FUTURE) else pending = updated to similar
                }
            },
            onDismiss = { changer.txn = null },
        )
    }
    pending?.let { (t, n) -> ApplyScopeDialog(t, n, categories.firstOrNull { it.id == t.categoryId }, onDone = { pending = null }) { vm.saveTxn(t, it) } }
    return changer
}

/**
 * The one category picker used across the app: tap to choose, "+ New" to create one in that group
 * (it is selected straight away), long-press or "Edit" to rename / restyle an existing one.
 */
@Composable
fun CategoryPicker(vm: AppViewModel, selected: Long?, firstGroup: CategoryGroup?, onPick: (Category) -> Unit, onDismiss: () -> Unit) {
    val categories by vm.categories.collectAsState()
    val scope = rememberCoroutineScope()
    var creating by remember { mutableStateOf<CategoryGroup?>(null) }
    var editing by remember { mutableStateOf<Category?>(null) }
    if (creating == null && editing == null) {
        CategorySheet(categories, selected, onPick, onDismiss, onCreate = { creating = it }, onEdit = { editing = it }, firstGroup = firstGroup)
    }
    creating?.let { g ->
        CategoryEditor(null, categories, onDismiss = { creating = null }, onSave = { c ->
            scope.launch { val id = vm.createCategory(c); creating = null; onPick(c.copy(id = id)) }
        }, onDelete = null, defaultGroup = g)
    }
    editing?.let { c -> CategoryEditor(c, categories, onDismiss = { editing = null }, onSave = { vm.saveCategory(it); editing = null }, onDelete = null) }
}

/** "Apply to all 12 Swiggy transactions?" */
@Composable
fun ApplyScopeDialog(t: Txn, similar: Int, cat: Category?, onDone: () -> Unit, onApply: (ApplyScope) -> Unit) {
    AlertDialog(
        onDismissRequest = onDone,
        title = { Text(tr("Move {0} to {1}?", t.merchant, cat?.label ?: tr("this category"))) },
        text = {
            Column {
                Text(trn(similar, "You have {0} other transaction from {1}.", "You have {0} other transactions from {1}.", t.merchant), style = MaterialTheme.typography.bodyMedium)
                Spacer(Modifier.height(14.dp))
                Button(onClick = { onApply(ApplyScope.ALL_PAST_AND_FUTURE); onDone() }, Modifier.fillMaxWidth()) { Text(tr("All past & future")) }
                OutlinedButton(onClick = { onApply(ApplyScope.THIS_AND_FUTURE); onDone() }, Modifier.fillMaxWidth()) { Text(tr("This one & future only")) }
                OutlinedButton(onClick = { onApply(ApplyScope.ONLY_THIS); onDone() }, Modifier.fillMaxWidth()) { Text(tr("Only this one")) }
                Spacer(Modifier.height(6.dp))
                Text(tr("Future SMS from {0} follow your choice automatically.", t.merchant), style = MaterialTheme.typography.bodySmall, color = G.colors.muted)
            }
        },
        confirmButton = {}, dismissButton = { TextButton(onClick = onDone) { Text(tr("Cancel")) } },
    )
}
