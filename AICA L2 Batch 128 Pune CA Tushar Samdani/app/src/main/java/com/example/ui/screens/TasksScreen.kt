package com.example.ui.screens

import androidx.compose.foundation.BorderStroke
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
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.ArrowDropDown
import androidx.compose.material.icons.rounded.AssignmentTurnedIn
import androidx.compose.material.icons.rounded.Business
import androidx.compose.material.icons.rounded.Close
import androidx.compose.material.icons.rounded.EventRepeat
import androidx.compose.material.icons.rounded.NotificationsActive
import androidx.compose.material.icons.rounded.NotificationsOff
import androidx.compose.material.icons.rounded.Person
import androidx.compose.material.icons.rounded.WarningAmber
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.FilterChip
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import com.example.model.CrewTask
import com.example.model.DueUrgency
import com.example.model.TaskStatus
import com.example.model.TaskSyncSnapshot
import com.example.model.UserRole
import com.example.model.WorkspaceClient
import com.example.model.WorkspaceMember
import com.example.ui.components.CompactSearchBar
import com.example.ui.components.TaskCard
import com.example.ui.components.formatShortDate
import com.example.ui.theme.LocalCrewColors
import com.example.viewmodel.TaskFilterState

@Composable
fun TasksScreen(
  snapshot: TaskSyncSnapshot,
  clients: List<WorkspaceClient>,
  members: List<WorkspaceMember>,
  filterState: TaskFilterState,
  currentUserId: String,
  currentUserRole: UserRole,
  hasNotificationPermission: Boolean,
  onRequestNotificationPermission: () -> Unit,
  onSearchChange: (String) -> Unit,
  onStatusFilterSelect: (TaskStatus?) -> Unit,
  onClientFilterSelect: (String?) -> Unit,
  onPersonScopeSelect: (String) -> Unit,
  onToggleDueAlertFilter: () -> Unit,
  onTaskClick: (CrewTask) -> Unit,
  modifier: Modifier = Modifier,
) {
  val crewColors = LocalCrewColors.current
  val now = remember(snapshot.tasks) { System.currentTimeMillis() }
  val isManager = currentUserRole == UserRole.MANAGER

  // Active tasks exclude next-cycle repeating tasks whose cycle has not started yet (e.g. Jan cycle while in Dec)
  val activeTasks = remember(snapshot.tasks, now) {
    snapshot.tasks.filter { !it.isFutureCycle(now) }
  }
  val futureCycleTasks = remember(snapshot.tasks, now) {
    snapshot.tasks.filter { it.isFutureCycle(now) }
  }

  val effectivePersonUid = if (isManager) {
    filterState.personScopeUid.ifBlank { TaskFilterState.ALL_TEAM_KEY }
  } else {
    currentUserId
  }

  val personScopedTasks = remember(activeTasks, effectivePersonUid, currentUserId) {
    when (effectivePersonUid) {
      TaskFilterState.ALL_TEAM_KEY -> activeTasks
      TaskFilterState.ASSIGNED_BY_ME_KEY -> activeTasks.filter { it.createdByUid == currentUserId }
      TaskFilterState.UNASSIGNED_PERSON_KEY -> activeTasks.filter { it.assigneeUid.isBlank() }
      else -> activeTasks.filter { it.assigneeUid == effectivePersonUid }
    }
  }

  val overdueCount = remember(personScopedTasks, now) {
    personScopedTasks.count { it.dueUrgency(now) == DueUrgency.OVERDUE }
  }
  val dueTodayCount = remember(personScopedTasks, now) {
    personScopedTasks.count { it.dueUrgency(now) == DueUrgency.DUE_TODAY }
  }

  val isTeamWideQuery = isManager && (filterState.searchQuery.isNotBlank() || filterState.clientIdFilter != null)
  val searchSourceTasks = if (isTeamWideQuery) activeTasks else personScopedTasks

  val filteredTasks = remember(searchSourceTasks, filterState, now) {
    searchSourceTasks.filter { task ->
      val matchesSearch = filterState.searchQuery.isBlank() ||
        task.title.contains(filterState.searchQuery, ignoreCase = true) ||
        task.description.contains(filterState.searchQuery, ignoreCase = true) ||
        task.category.contains(filterState.searchQuery, ignoreCase = true) ||
        task.clientName.contains(filterState.searchQuery, ignoreCase = true) ||
        task.assigneeName.contains(filterState.searchQuery, ignoreCase = true)

      val matchesStatus = filterState.statusFilter == null || task.taskStatus == filterState.statusFilter
      val matchesClient = filterState.clientIdFilter == null ||
        task.clientId == filterState.clientIdFilter ||
        task.clientName == filterState.clientIdFilter
      val matchesDue = !filterState.onlyDueTodayOrOverdue ||
        (task.dueUrgency(now) == DueUrgency.OVERDUE || task.dueUrgency(now) == DueUrgency.DUE_TODAY)
      matchesSearch && matchesStatus && matchesClient && matchesDue
    }
  }

  var personMenuExpanded by remember { mutableStateOf(false) }
  var showUpcomingCyclesDialog by remember { mutableStateOf(false) }
  val hasUnassigned = remember(activeTasks) { activeTasks.any { it.assigneeUid.isBlank() } }

  if (showUpcomingCyclesDialog) {
    AlertDialog(
      onDismissRequest = { showUpcomingCyclesDialog = false },
      title = { Text("Scheduled Future Cycles (${futureCycleTasks.size})") },
      text = {
        Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
          Text(
            text = "These repeating tasks belong to an upcoming period and stay hidden from pending lists until their cycle starts.",
            style = MaterialTheme.typography.bodySmall,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
          )
          futureCycleTasks.take(10).forEach { task ->
            val startLabel = task.cycleStartEpochMs?.let { formatShortDate(it) } ?: "Next period"
            Surface(
              onClick = {
                showUpcomingCyclesDialog = false
                onTaskClick(task)
              },
              color = MaterialTheme.colorScheme.surfaceVariant.copy(alpha = 0.55f),
              shape = MaterialTheme.shapes.small,
              modifier = Modifier.fillMaxWidth(),
            ) {
              Column(modifier = Modifier.padding(10.dp)) {
                Text(
                  text = if (task.clientName.isNotBlank()) "${task.title} — ${task.clientName}" else task.title,
                  style = MaterialTheme.typography.bodyMedium,
                  fontWeight = FontWeight.SemiBold,
                )
                Text(
                  text = "Opens $startLabel • ${task.assigneeName.ifBlank { "Unassigned" }}",
                  style = MaterialTheme.typography.labelSmall,
                  color = MaterialTheme.colorScheme.primary,
                )
              }
            }
          }
        }
      },
      confirmButton = {
        TextButton(onClick = { showUpcomingCyclesDialog = false }) {
          Text("Close")
        }
      },
    )
  }

  Column(modifier = modifier.fillMaxSize()) {
    Column(
      modifier = Modifier
        .fillMaxWidth()
        .padding(horizontal = 16.dp, vertical = 6.dp),
      verticalArrangement = Arrangement.spacedBy(8.dp),
    ) {
      if (!hasNotificationPermission) {
        Surface(
          color = MaterialTheme.colorScheme.secondaryContainer,
          shape = MaterialTheme.shapes.medium,
          modifier = Modifier.fillMaxWidth(),
        ) {
          Row(
            modifier = Modifier
              .fillMaxWidth()
              .padding(horizontal = 12.dp, vertical = 8.dp),
            horizontalArrangement = Arrangement.SpaceBetween,
            verticalAlignment = Alignment.CenterVertically,
          ) {
            Row(
              modifier = Modifier.weight(1f),
              verticalAlignment = Alignment.CenterVertically,
              horizontalArrangement = Arrangement.spacedBy(8.dp),
            ) {
              Icon(
                imageVector = Icons.Rounded.NotificationsOff,
                contentDescription = null,
                tint = MaterialTheme.colorScheme.onSecondaryContainer,
                modifier = Modifier.size(18.dp),
              )
              Text(
                text = "Enable notifications so Today & Overdue task alerts stay on screen until completed.",
                style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.onSecondaryContainer,
              )
            }
            OutlinedButton(
              onClick = onRequestNotificationPermission,
              contentPadding = PaddingValues(horizontal = 10.dp, vertical = 4.dp),
              modifier = Modifier.testTag("enable_notifications_button"),
            ) {
              Text("Allow", style = MaterialTheme.typography.labelSmall)
            }
          }
        }
      }

      if (overdueCount > 0 || dueTodayCount > 0) {
        val hasOverdue = overdueCount > 0
        val bg = if (hasOverdue) crewColors.urgentBg else crewColors.pendingBg
        val fg = if (hasOverdue) crewColors.urgentFg else crewColors.pendingFg
        val summary = buildList {
          if (overdueCount > 0) add("$overdueCount Overdue")
          if (dueTodayCount > 0) add("$dueTodayCount Due Today")
        }.joinToString(" • ")

        Surface(
          onClick = onToggleDueAlertFilter,
          color = bg,
          border = BorderStroke(
            width = if (filterState.onlyDueTodayOrOverdue) 2.dp else 1.dp,
            color = fg.copy(alpha = 0.45f),
          ),
          shape = MaterialTheme.shapes.medium,
          modifier = Modifier
            .fillMaxWidth()
            .testTag("due_alert_banner"),
        ) {
          Row(
            modifier = Modifier
              .fillMaxWidth()
              .padding(horizontal = 12.dp, vertical = 8.dp),
            horizontalArrangement = Arrangement.SpaceBetween,
            verticalAlignment = Alignment.CenterVertically,
          ) {
            Row(
              modifier = Modifier.weight(1f),
              verticalAlignment = Alignment.CenterVertically,
              horizontalArrangement = Arrangement.spacedBy(10.dp),
            ) {
              Icon(
                imageVector = if (hasOverdue) Icons.Rounded.WarningAmber else Icons.Rounded.NotificationsActive,
                contentDescription = "Due task alert",
                tint = fg,
                modifier = Modifier.size(18.dp),
              )
              Column {
                Text(
                  text = summary,
                  style = MaterialTheme.typography.titleSmall,
                  fontWeight = FontWeight.Bold,
                  color = fg,
                )
                Text(
                  text = if (filterState.onlyDueTodayOrOverdue) {
                    "Showing Today & Overdue only — tap to show all"
                  } else {
                    "Persistent reminder active until completed • tap to filter"
                  },
                  style = MaterialTheme.typography.bodySmall,
                  color = fg.copy(alpha = 0.9f),
                )
              }
            }
          }
        }
      }

      CompactSearchBar(
        query = filterState.searchQuery,
        onQueryChange = onSearchChange,
        placeholder = "Search anything",
        testTag = "task_search_input",
      )

      LazyRow(
        horizontalArrangement = Arrangement.spacedBy(8.dp),
        verticalAlignment = Alignment.CenterVertically,
      ) {
        if (isManager) {
          item {
            val selectedLabel = when (effectivePersonUid) {
              TaskFilterState.ALL_TEAM_KEY -> "All Team"
              TaskFilterState.ASSIGNED_BY_ME_KEY -> "Assigned by Me"
              currentUserId -> "My Tasks"
              TaskFilterState.UNASSIGNED_PERSON_KEY -> "Unassigned"
              else -> members.firstOrNull { it.uid == effectivePersonUid }?.name ?: "Member"
            }
            Box {
              FilterChip(
                selected = true,
                onClick = { personMenuExpanded = true },
                label = { Text(selectedLabel) },
                leadingIcon = {
                  Icon(
                    imageVector = Icons.Rounded.Person,
                    contentDescription = null,
                    modifier = Modifier.size(16.dp),
                  )
                },
                trailingIcon = {
                  Icon(
                    imageVector = Icons.Rounded.ArrowDropDown,
                    contentDescription = "Switch task scope",
                    modifier = Modifier.size(18.dp),
                  )
                },
                modifier = Modifier.testTag("filter_person_dropdown"),
              )
              DropdownMenu(
                expanded = personMenuExpanded,
                onDismissRequest = { personMenuExpanded = false },
              ) {
                DropdownMenuItem(
                  text = { Text("All Team Tasks") },
                  onClick = {
                    onPersonScopeSelect(TaskFilterState.ALL_TEAM_KEY)
                    personMenuExpanded = false
                  },
                )
                DropdownMenuItem(
                  text = { Text("Assigned by Me") },
                  onClick = {
                    onPersonScopeSelect(TaskFilterState.ASSIGNED_BY_ME_KEY)
                    personMenuExpanded = false
                  },
                )
                members.forEach { member ->
                  val label = if (member.uid == currentUserId) {
                    "My Tasks (${member.name})"
                  } else {
                    "${member.name} • ${member.role.label}"
                  }
                  DropdownMenuItem(
                    text = { Text(label) },
                    onClick = {
                      onPersonScopeSelect(member.uid)
                      personMenuExpanded = false
                    },
                  )
                }
                if (hasUnassigned) {
                  DropdownMenuItem(
                    text = { Text("Unassigned") },
                    onClick = {
                      onPersonScopeSelect(TaskFilterState.UNASSIGNED_PERSON_KEY)
                      personMenuExpanded = false
                    },
                  )
                }
              }
            }
          }
        }

        item {
          FilterChip(
            selected = filterState.statusFilter == null,
            onClick = { onStatusFilterSelect(null) },
            label = { Text("All (${personScopedTasks.size})") },
            modifier = Modifier.testTag("filter_status_all"),
          )
        }
        items(TaskStatus.entries) { status ->
          val count = personScopedTasks.count { it.taskStatus == status }
          FilterChip(
            selected = filterState.statusFilter == status,
            onClick = {
              onStatusFilterSelect(if (filterState.statusFilter == status) null else status)
            },
            label = { Text("${status.label} ($count)") },
            modifier = Modifier.testTag("filter_status_${status.name.lowercase()}"),
          )
        }

        if (isManager && futureCycleTasks.isNotEmpty()) {
          item {
            FilterChip(
              selected = false,
              onClick = { showUpcomingCyclesDialog = true },
              label = { Text("Next Cycle (${futureCycleTasks.size})") },
              leadingIcon = {
                Icon(
                  imageVector = Icons.Rounded.EventRepeat,
                  contentDescription = null,
                  modifier = Modifier.size(16.dp),
                )
              },
              modifier = Modifier.testTag("future_cycles_chip"),
            )
          }
        }
      }

      if (filterState.clientIdFilter != null) {
        val activeClientName = clients.firstOrNull { it.id == filterState.clientIdFilter }?.name
          ?: filterState.clientIdFilter
        Row(verticalAlignment = Alignment.CenterVertically) {
          FilterChip(
            selected = true,
            onClick = { onClientFilterSelect(null) },
            label = { Text("Client: $activeClientName") },
            leadingIcon = {
              Icon(
                imageVector = Icons.Rounded.Business,
                contentDescription = null,
                modifier = Modifier.size(15.dp),
              )
            },
            trailingIcon = {
              Icon(
                imageVector = Icons.Rounded.Close,
                contentDescription = "Clear client filter",
                modifier = Modifier.size(16.dp),
              )
            },
            modifier = Modifier.testTag("active_client_filter_chip"),
          )
        }
      }
    }

    if (filteredTasks.isEmpty()) {
      Box(
        modifier = Modifier
          .fillMaxSize()
          .padding(32.dp),
        contentAlignment = Alignment.Center,
      ) {
        Column(
          horizontalAlignment = Alignment.CenterHorizontally,
          verticalArrangement = Arrangement.spacedBy(12.dp),
        ) {
          Surface(
            color = MaterialTheme.colorScheme.primaryContainer,
            shape = RoundedCornerShape(20.dp),
          ) {
            Icon(
              imageVector = Icons.Rounded.AssignmentTurnedIn,
              contentDescription = null,
              tint = MaterialTheme.colorScheme.onPrimaryContainer,
              modifier = Modifier
                .padding(18.dp)
                .size(36.dp),
            )
          }
          Text(
            text = if (searchSourceTasks.isEmpty()) "No active tasks for this person" else "No matching tasks",
            style = MaterialTheme.typography.titleMedium,
            fontWeight = FontWeight.SemiBold,
            textAlign = TextAlign.Center,
          )
          Text(
            text = when {
              searchSourceTasks.isNotEmpty() -> "Try clearing your search or status filters."
              currentUserRole == UserRole.ASSOCIATE ->
                "Tasks assigned to you by a Manager will sync here automatically, even offline."
              else ->
                "Tap + to create a one-time or repeating task (e.g., GSTR-1 Filing), or switch the person selector above."
            },
            style = MaterialTheme.typography.bodyMedium,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
            textAlign = TextAlign.Center,
          )
        }
      }
    } else {
      LazyColumn(
        modifier = Modifier.fillMaxSize(),
        contentPadding = PaddingValues(start = 16.dp, end = 16.dp, top = 6.dp, bottom = 96.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
      ) {
        if (isTeamWideQuery) {
          item(key = "manager_team_search_summary") {
            val activeCount = filteredTasks.count { it.taskStatus != TaskStatus.COMPLETED }
            val completedCount = filteredTasks.size - activeCount
            val byPerson = filteredTasks
              .groupBy { it.assigneeName.ifBlank { "Unassigned" } }
              .entries
              .sortedByDescending { it.value.size }
            Surface(
              color = MaterialTheme.colorScheme.primaryContainer.copy(alpha = 0.55f),
              border = BorderStroke(1.dp, MaterialTheme.colorScheme.primary.copy(alpha = 0.25f)),
              shape = MaterialTheme.shapes.medium,
              modifier = Modifier
                .fillMaxWidth()
                .testTag("manager_search_summary"),
            ) {
              Column(
                modifier = Modifier.padding(horizontal = 12.dp, vertical = 10.dp),
                verticalArrangement = Arrangement.spacedBy(4.dp),
              ) {
                Text(
                  text = "${filteredTasks.size} team task${if (filteredTasks.size == 1) "" else "s"} found • $activeCount active, $completedCount done",
                  style = MaterialTheme.typography.labelLarge,
                  fontWeight = FontWeight.Bold,
                  color = MaterialTheme.colorScheme.onPrimaryContainer,
                )
                byPerson.forEach { (person, list) ->
                  val breakdown = TaskStatus.entries
                    .mapNotNull { status ->
                      val c = list.count { it.taskStatus == status }
                      if (c > 0) "$c ${status.label}" else null
                    }
                    .joinToString(", ")
                  Text(
                    text = "$person (${list.size}): $breakdown",
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onPrimaryContainer,
                  )
                }
              }
            }
          }
        }
        items(filteredTasks, key = { it.id }) { task ->
          TaskCard(
            task = task,
            currentUserId = currentUserId,
            onClick = { onTaskClick(task) },
          )
        }
        item { Spacer(modifier = Modifier.height(8.dp)) }
      }
    }
  }
}
