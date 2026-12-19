package com.example.ui.screens

import androidx.activity.compose.BackHandler
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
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
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.Add
import androidx.compose.material.icons.rounded.Business
import androidx.compose.material.icons.rounded.CheckCircle
import androidx.compose.material.icons.rounded.Delete
import androidx.compose.material.icons.rounded.Edit
import androidx.compose.material.icons.rounded.FilterList
import androidx.compose.material.icons.rounded.PendingActions
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.FilterChip
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.SegmentedButton
import androidx.compose.material3.SegmentedButtonDefaults
import androidx.compose.material3.SingleChoiceSegmentedButtonRow
import androidx.compose.material3.Surface
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.rememberModalBottomSheetState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateListOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import com.example.model.ClientSyncSnapshot
import com.example.model.CrewTask
import com.example.model.DueUrgency
import com.example.model.TaskStatus
import com.example.model.UserRole
import com.example.model.WorkspaceClient
import com.example.model.WorkspaceMember
import com.example.ui.components.CompactSearchBar
import com.example.ui.components.TaskCard
import com.example.ui.theme.LocalCrewColors

@OptIn(ExperimentalMaterial3Api::class, ExperimentalLayoutApi::class)
@Composable
fun ClientsScreen(
  clientSnapshot: ClientSyncSnapshot,
  tasks: List<CrewTask>,
  members: List<WorkspaceMember>,
  currentUserId: String,
  currentUserRole: UserRole,
  isMutating: Boolean,
  onCreateClient: (
    name: String,
    refCode: String,
    note: String,
    approved: Boolean,
    assignedMemberUids: List<String>,
    onDone: () -> Unit,
  ) -> Unit,
  onUpdateClient: (
    client: WorkspaceClient,
    name: String,
    refCode: String,
    note: String,
    approved: Boolean,
    assignedMemberUids: List<String>,
    onDone: () -> Unit,
  ) -> Unit,
  onDeleteClient: (WorkspaceClient) -> Unit,
  onTaskClick: (CrewTask) -> Unit,
  onCreateTaskForClient: (WorkspaceClient) -> Unit,
  onOpenInTasksTab: (WorkspaceClient) -> Unit,
  modifier: Modifier = Modifier,
) {
  val crewColors = LocalCrewColors.current
  val isLeader = currentUserRole == UserRole.MANAGER
  val now = remember(tasks) { System.currentTimeMillis() }
  val activeTasks = remember(tasks, now) {
    tasks.filter { !it.isFutureCycle(now) }
  }

  var searchQuery by remember { mutableStateOf("") }
  var showEditor by remember { mutableStateOf(false) }
  var editingClient by remember { mutableStateOf<WorkspaceClient?>(null) }
  var deletingClient by remember { mutableStateOf<WorkspaceClient?>(null) }
  var inspectingClientId by remember { mutableStateOf<String?>(null) }

  // Associates only see approved & assigned clients
  val visibleClients = remember(clientSnapshot.clients, activeTasks, currentUserId, isLeader) {
    if (isLeader) {
      clientSnapshot.clients
    } else {
      val assignedClientIds = activeTasks
        .filter { it.assigneeUid == currentUserId && it.clientId.isNotBlank() }
        .map { it.clientId }
        .toSet()
      clientSnapshot.clients.filter { client ->
        client.approved && (currentUserId in client.assignedMemberUids || client.id in assignedClientIds)
      }
    }
  }

  val inspectingClient = inspectingClientId?.let { id ->
    visibleClients.firstOrNull { it.id == id }
  }

  val filteredClients = remember(visibleClients, searchQuery) {
    if (searchQuery.isBlank()) visibleClients
    else visibleClients.filter {
      it.name.contains(searchQuery, ignoreCase = true) ||
        it.referenceCode.contains(searchQuery, ignoreCase = true) ||
        it.contactNote.contains(searchQuery, ignoreCase = true)
    }
  }

  if (inspectingClient != null) {
    ClientTaskHubSheet(
      client = inspectingClient,
      tasks = activeTasks.filter { it.clientId == inspectingClient.id },
      currentUserId = currentUserId,
      isLeader = isLeader,
      onDismiss = { inspectingClientId = null },
      onTaskClick = { task ->
        onTaskClick(task)
      },
      onCreateTaskForClient = {
        inspectingClientId = null
        onCreateTaskForClient(inspectingClient)
      },
      onOpenInTasksTab = {
        inspectingClientId = null
        onOpenInTasksTab(inspectingClient)
      },
    )
  }

  if (deletingClient != null) {
    val target = deletingClient!!
    AlertDialog(
      onDismissRequest = { deletingClient = null },
      title = { Text("Remove Client?") },
      text = { Text("Remove \"${target.name}\" from the workspace client directory? Existing tasks keep their client label.") },
      confirmButton = {
        Button(
          onClick = {
            onDeleteClient(target)
            deletingClient = null
          },
          colors = ButtonDefaults.buttonColors(containerColor = MaterialTheme.colorScheme.error),
        ) {
          Text("Remove")
        }
      },
      dismissButton = {
        TextButton(onClick = { deletingClient = null }) {
          Text("Cancel")
        }
      },
    )
  }

  if (showEditor || editingClient != null) {
    val current = editingClient
    BackHandler {
      showEditor = false
      editingClient = null
    }
    var name by remember(current) { mutableStateOf(current?.name ?: "") }
    var refCode by remember(current) { mutableStateOf(current?.referenceCode ?: "") }
    var note by remember(current) { mutableStateOf(current?.contactNote ?: "") }
    var approved by remember(current) { mutableStateOf(current?.approved ?: true) }
    val assignedUids = remember(current) {
      mutableStateListOf<String>().apply {
        addAll(current?.assignedMemberUids.orEmpty())
      }
    }

    ModalBottomSheet(
      onDismissRequest = {
        showEditor = false
        editingClient = null
      },
      sheetState = rememberModalBottomSheetState(skipPartiallyExpanded = true),
    ) {
      Column(
        modifier = Modifier
          .fillMaxWidth()
          .verticalScroll(rememberScrollState())
          .padding(horizontal = 20.dp)
          .padding(bottom = 28.dp),
        verticalArrangement = Arrangement.spacedBy(14.dp),
      ) {
        Text(
          text = if (current == null) "Add Client" else "Edit Client",
          style = MaterialTheme.typography.headlineSmall,
          fontWeight = FontWeight.Bold,
        )
        Text(
          text = "Only approved clients assigned to an Associate appear in their Clients tab.",
          style = MaterialTheme.typography.bodySmall,
          color = MaterialTheme.colorScheme.onSurfaceVariant,
        )
        OutlinedTextField(
          value = name,
          onValueChange = { if (it.length <= 80) name = it },
          label = { Text("Client Name *") },
          placeholder = { Text("e.g., A Ltd or Acme Traders Pvt Ltd") },
          singleLine = true,
          modifier = Modifier
            .fillMaxWidth()
            .testTag("client_name_input"),
        )
        OutlinedTextField(
          value = refCode,
          onValueChange = { if (it.length <= 32) refCode = it },
          label = { Text("Client Code / GSTIN / Ref") },
          placeholder = { Text("e.g., GST-001") },
          singleLine = true,
          modifier = Modifier
            .fillMaxWidth()
            .testTag("client_ref_input"),
        )
        OutlinedTextField(
          value = note,
          onValueChange = { if (it.length <= 200) note = it },
          label = { Text("Notes / Filing Details") },
          placeholder = { Text("e.g., Monthly GSTR-1 due 11th") },
          minLines = 2,
          maxLines = 3,
          modifier = Modifier
            .fillMaxWidth()
            .testTag("client_note_input"),
        )

        Surface(
          color = MaterialTheme.colorScheme.surfaceVariant.copy(alpha = 0.55f),
          shape = MaterialTheme.shapes.medium,
          modifier = Modifier.fillMaxWidth(),
        ) {
          Row(
            modifier = Modifier
              .fillMaxWidth()
              .padding(horizontal = 14.dp, vertical = 10.dp),
            horizontalArrangement = Arrangement.SpaceBetween,
            verticalAlignment = Alignment.CenterVertically,
          ) {
            Column(modifier = Modifier.weight(1f)) {
              Text(
                text = "Client Approved",
                style = MaterialTheme.typography.titleSmall,
                fontWeight = FontWeight.SemiBold,
              )
              Text(
                text = if (approved) "Visible to assigned Associates" else "Hidden from Associates until approved",
                style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
              )
            }
            Switch(
              checked = approved,
              onCheckedChange = { approved = it },
              modifier = Modifier.testTag("client_approved_switch"),
            )
          }
        }

        val associates = remember(members) { members.filter { it.role == UserRole.ASSOCIATE } }
        if (associates.isNotEmpty()) {
          Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
            Text(
              text = "Assign Associates",
              style = MaterialTheme.typography.titleSmall,
              fontWeight = FontWeight.SemiBold,
            )
            FlowRow(
              horizontalArrangement = Arrangement.spacedBy(8.dp),
              verticalArrangement = Arrangement.spacedBy(6.dp),
            ) {
              associates.forEach { member ->
                val isSelected = member.uid in assignedUids
                FilterChip(
                  selected = isSelected,
                  onClick = {
                    if (isSelected) assignedUids.remove(member.uid) else assignedUids.add(member.uid)
                  },
                  label = { Text(member.name) },
                )
              }
            }
          }
        }

        Row(
          modifier = Modifier.fillMaxWidth(),
          horizontalArrangement = Arrangement.spacedBy(10.dp),
        ) {
          OutlinedButton(
            onClick = {
              showEditor = false
              editingClient = null
            },
            modifier = Modifier.weight(1f),
          ) {
            Text("Cancel")
          }
          Button(
            onClick = {
              val selectedMembers = assignedUids.toList()
              if (current == null) {
                onCreateClient(name, refCode, note, approved, selectedMembers) {
                  showEditor = false
                }
              } else {
                onUpdateClient(current, name, refCode, note, approved, selectedMembers) {
                  editingClient = null
                }
              }
            },
            enabled = !isMutating && name.trim().isNotEmpty(),
            modifier = Modifier
              .weight(1.3f)
              .testTag("save_client_button"),
          ) {
            Text(if (current == null) "Save Client" else "Update Client")
          }
        }
      }
    }
  }

  Column(modifier = modifier.fillMaxSize()) {
    Column(
      modifier = Modifier
        .fillMaxWidth()
        .padding(horizontal = 16.dp, vertical = 6.dp),
      verticalArrangement = Arrangement.spacedBy(8.dp),
    ) {
      Row(
        modifier = Modifier.fillMaxWidth(),
        horizontalArrangement = Arrangement.SpaceBetween,
        verticalAlignment = Alignment.CenterVertically,
      ) {
        Column(modifier = Modifier.weight(1f)) {
          Text(
            text = if (isLeader) "Clients Directory (${visibleClients.size})" else "My Clients (${visibleClients.size})",
            style = MaterialTheme.typography.titleMedium,
            fontWeight = FontWeight.Bold,
          )
          Text(
            text = if (isLeader) {
              "Tap any client to view tasks, approvals & assignments"
            } else {
              "Approved clients currently assigned to you"
            },
            style = MaterialTheme.typography.bodySmall,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
          )
        }
        if (isLeader) {
          Button(
            onClick = { showEditor = true },
            contentPadding = PaddingValues(horizontal = 14.dp, vertical = 10.dp),
            modifier = Modifier.testTag("add_client_button"),
          ) {
            Icon(Icons.Rounded.Add, contentDescription = null, modifier = Modifier.size(18.dp))
            Spacer(Modifier.width(6.dp))
            Text("Add Client")
          }
        }
      }

      CompactSearchBar(
        query = searchQuery,
        onQueryChange = { searchQuery = it },
        placeholder = "Search anything",
        testTag = "client_search_input",
      )
    }

    if (filteredClients.isEmpty()) {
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
            color = MaterialTheme.colorScheme.secondaryContainer,
            shape = RoundedCornerShape(20.dp),
          ) {
            Icon(
              imageVector = Icons.Rounded.Business,
              contentDescription = null,
              tint = MaterialTheme.colorScheme.onSecondaryContainer,
              modifier = Modifier
                .padding(18.dp)
                .size(36.dp),
            )
          }
          Text(
            text = if (visibleClients.isEmpty()) "No assigned clients yet" else "No matching clients",
            style = MaterialTheme.typography.titleMedium,
            fontWeight = FontWeight.SemiBold,
            textAlign = TextAlign.Center,
          )
          Text(
            text = if (isLeader) {
              "Add A Ltd, Client 1, Client 2, etc. so tasks like GSTR-1 Filing can be assigned per client."
            } else {
              "Only approved clients assigned to you by a Manager will appear here."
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
        contentPadding = PaddingValues(16.dp),
        verticalArrangement = Arrangement.spacedBy(10.dp),
      ) {
        items(filteredClients, key = { it.id }) { client ->
          val clientTasks = activeTasks.filter { it.clientId == client.id }
          val myPending = clientTasks.count { it.assigneeUid == currentUserId && it.taskStatus != TaskStatus.COMPLETED }
          val activeCount = clientTasks.count { it.taskStatus != TaskStatus.COMPLETED }
          val overdueCount = clientTasks.count { it.dueUrgency(now) == DueUrgency.OVERDUE }
          val doneCount = clientTasks.count { it.taskStatus == TaskStatus.COMPLETED }

          Card(
            onClick = { inspectingClientId = client.id },
            colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surface),
            border = BorderStroke(1.dp, crewColors.cardBorder),
            shape = MaterialTheme.shapes.medium,
            modifier = Modifier
              .fillMaxWidth()
              .testTag("client_card_${client.id}"),
          ) {
            Column(
              modifier = Modifier.padding(14.dp),
              verticalArrangement = Arrangement.spacedBy(8.dp),
            ) {
              Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.CenterVertically,
              ) {
                Row(
                  modifier = Modifier.weight(1f),
                  verticalAlignment = Alignment.CenterVertically,
                  horizontalArrangement = Arrangement.spacedBy(10.dp),
                ) {
                  Surface(
                    color = MaterialTheme.colorScheme.secondaryContainer,
                    shape = RoundedCornerShape(10.dp),
                  ) {
                    Icon(
                      imageVector = Icons.Rounded.Business,
                      contentDescription = null,
                      tint = MaterialTheme.colorScheme.onSecondaryContainer,
                      modifier = Modifier
                        .padding(8.dp)
                        .size(20.dp),
                    )
                  }
                  Column(verticalArrangement = Arrangement.spacedBy(2.dp)) {
                    Text(
                      text = client.name,
                      style = MaterialTheme.typography.titleMedium,
                      fontWeight = FontWeight.SemiBold,
                    )
                    if (client.referenceCode.isNotBlank()) {
                      Text(
                        text = client.referenceCode,
                        style = MaterialTheme.typography.labelSmall,
                        color = MaterialTheme.colorScheme.primary,
                      )
                    }
                  }
                }

                if (isLeader) {
                  Row(verticalAlignment = Alignment.CenterVertically) {
                    Surface(
                      color = if (client.approved) crewColors.syncedBg else crewColors.pendingBg,
                      shape = RoundedCornerShape(6.dp),
                    ) {
                      Row(
                        modifier = Modifier.padding(horizontal = 6.dp, vertical = 3.dp),
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.spacedBy(3.dp),
                      ) {
                        Icon(
                          imageVector = if (client.approved) Icons.Rounded.CheckCircle else Icons.Rounded.PendingActions,
                          contentDescription = null,
                          tint = if (client.approved) crewColors.syncedFg else crewColors.pendingFg,
                          modifier = Modifier.size(11.dp),
                        )
                        Text(
                          text = if (client.approved) "Approved" else "Pending",
                          style = MaterialTheme.typography.labelSmall,
                          color = if (client.approved) crewColors.syncedFg else crewColors.pendingFg,
                        )
                      }
                    }
                    IconButton(
                      onClick = { editingClient = client },
                      modifier = Modifier.testTag("edit_client_${client.id}"),
                    ) {
                      Icon(Icons.Rounded.Edit, contentDescription = "Edit ${client.name}")
                    }
                    IconButton(
                      onClick = { deletingClient = client },
                      modifier = Modifier.testTag("delete_client_${client.id}"),
                    ) {
                      Icon(
                        Icons.Rounded.Delete,
                        contentDescription = "Delete ${client.name}",
                        tint = MaterialTheme.colorScheme.error,
                      )
                    }
                  }
                }
              }

              if (client.contactNote.isNotBlank()) {
                Text(
                  text = client.contactNote,
                  style = MaterialTheme.typography.bodySmall,
                  color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
              }

              if (isLeader) {
                if (clientTasks.isEmpty()) {
                  Text(
                    text = "No tasks assigned yet",
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                  )
                } else {
                  val whoDoingWhat = clientTasks
                    .groupBy { it.assigneeName.ifBlank { "Unassigned" } }
                    .entries
                    .sortedByDescending { it.value.size }
                    .joinToString(" • ") { (person, list) ->
                      val pending = list.count { it.taskStatus != TaskStatus.COMPLETED }
                      if (pending > 0) "$person ($pending active)" else "$person (${list.size} done)"
                    }
                  Text(
                    text = "${clientTasks.size} task${if (clientTasks.size == 1) "" else "s"} • $whoDoingWhat",
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                  )
                }
              }

              Row(
                horizontalArrangement = Arrangement.spacedBy(8.dp),
                verticalAlignment = Alignment.CenterVertically,
              ) {
                if (myPending > 0) {
                  Surface(
                    color = MaterialTheme.colorScheme.tertiaryContainer,
                    shape = RoundedCornerShape(6.dp),
                  ) {
                    Text(
                      text = "$myPending for you",
                      style = MaterialTheme.typography.labelSmall,
                      fontWeight = FontWeight.SemiBold,
                      color = MaterialTheme.colorScheme.onTertiaryContainer,
                      modifier = Modifier.padding(horizontal = 8.dp, vertical = 4.dp),
                    )
                  }
                }
                if (isLeader) {
                  Surface(
                    color = MaterialTheme.colorScheme.primaryContainer,
                    shape = RoundedCornerShape(6.dp),
                  ) {
                    Text(
                      text = "$activeCount active",
                      style = MaterialTheme.typography.labelSmall,
                      color = MaterialTheme.colorScheme.onPrimaryContainer,
                      modifier = Modifier.padding(horizontal = 8.dp, vertical = 4.dp),
                    )
                  }
                }
                if (overdueCount > 0) {
                  Surface(
                    color = crewColors.urgentBg,
                    shape = RoundedCornerShape(6.dp),
                  ) {
                    Text(
                      text = "$overdueCount overdue",
                      style = MaterialTheme.typography.labelSmall,
                      color = crewColors.urgentFg,
                      modifier = Modifier.padding(horizontal = 8.dp, vertical = 4.dp),
                    )
                  }
                }
                Surface(
                  color = crewColors.syncedBg,
                  shape = RoundedCornerShape(6.dp),
                ) {
                  Text(
                    text = "$doneCount done",
                    style = MaterialTheme.typography.labelSmall,
                    color = crewColors.syncedFg,
                    modifier = Modifier.padding(horizontal = 8.dp, vertical = 4.dp),
                  )
                }
              }
            }
          }
        }
        item { Spacer(modifier = Modifier.height(16.dp)) }
      }
    }
  }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
private fun ClientTaskHubSheet(
  client: WorkspaceClient,
  tasks: List<CrewTask>,
  currentUserId: String,
  isLeader: Boolean,
  onDismiss: () -> Unit,
  onTaskClick: (CrewTask) -> Unit,
  onCreateTaskForClient: () -> Unit,
  onOpenInTasksTab: () -> Unit,
) {
  BackHandler(onBack = onDismiss)

  val myTasks = remember(tasks, currentUserId) {
    tasks.filter { it.assigneeUid == currentUserId }
  }
  val myPendingCount = myTasks.count { it.taskStatus != TaskStatus.COMPLETED }
  val allPendingCount = tasks.count { it.taskStatus != TaskStatus.COMPLETED }

  var selectedScope by remember(client.id, isLeader) {
    mutableIntStateOf(if (isLeader) 1 else 0)
  }

  val displayedTasks = if (!isLeader || selectedScope == 0) myTasks else tasks

  ModalBottomSheet(
    onDismissRequest = onDismiss,
    sheetState = rememberModalBottomSheetState(skipPartiallyExpanded = true),
  ) {
    Column(
      modifier = Modifier
        .fillMaxWidth()
        .padding(horizontal = 20.dp)
        .padding(bottom = 24.dp),
      verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
      Row(
        modifier = Modifier.fillMaxWidth(),
        horizontalArrangement = Arrangement.SpaceBetween,
        verticalAlignment = Alignment.CenterVertically,
      ) {
        Column(modifier = Modifier.weight(1f)) {
          Text(
            text = client.name,
            style = MaterialTheme.typography.headlineSmall,
            fontWeight = FontWeight.Bold,
          )
          if (client.referenceCode.isNotBlank() || client.contactNote.isNotBlank()) {
            Text(
              text = listOf(client.referenceCode, client.contactNote)
                .filter { it.isNotBlank() }
                .joinToString(" • "),
              style = MaterialTheme.typography.bodySmall,
              color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
          }
        }
        IconButton(onClick = onOpenInTasksTab) {
          Icon(Icons.Rounded.FilterList, contentDescription = "Filter in Tasks tab")
        }
      }

      if (isLeader) {
        SingleChoiceSegmentedButtonRow(modifier = Modifier.fillMaxWidth()) {
          SegmentedButton(
            selected = selectedScope == 0,
            onClick = { selectedScope = 0 },
            shape = SegmentedButtonDefaults.itemShape(0, 2),
            modifier = Modifier.testTag("client_hub_my_tasks"),
          ) {
            Text("My Tasks ($myPendingCount pending)")
          }
          SegmentedButton(
            selected = selectedScope == 1,
            onClick = { selectedScope = 1 },
            shape = SegmentedButtonDefaults.itemShape(1, 2),
            modifier = Modifier.testTag("client_hub_all_tasks"),
          ) {
            Text("All Team ($allPendingCount pending)")
          }
        }

        OutlinedButton(
          onClick = onCreateTaskForClient,
          modifier = Modifier
            .fillMaxWidth()
            .testTag("client_hub_new_task_button"),
        ) {
          Icon(Icons.Rounded.Add, contentDescription = null, modifier = Modifier.size(16.dp))
          Spacer(Modifier.width(6.dp))
          Text("Assign New Task for ${client.name}")
        }

        if (displayedTasks.isNotEmpty() && selectedScope == 1) {
          val memberSummaries = displayedTasks
            .groupBy { it.assigneeName.ifBlank { "Unassigned" } }
            .entries
            .sortedByDescending { it.value.size }
          Surface(
            color = MaterialTheme.colorScheme.surfaceVariant.copy(alpha = 0.55f),
            shape = MaterialTheme.shapes.medium,
            modifier = Modifier.fillMaxWidth(),
          ) {
            Column(
              modifier = Modifier.padding(12.dp),
              verticalArrangement = Arrangement.spacedBy(3.dp),
            ) {
              Text(
                text = "${displayedTasks.size} total task${if (displayedTasks.size == 1) "" else "s"} • Who is doing what",
                style = MaterialTheme.typography.labelMedium,
                fontWeight = FontWeight.Bold,
                color = MaterialTheme.colorScheme.primary,
              )
              memberSummaries.forEach { (person, list) ->
                val statusBreakdown = TaskStatus.entries
                  .mapNotNull { st ->
                    val c = list.count { it.taskStatus == st }
                    if (c > 0) "$c ${st.label}" else null
                  }
                  .joinToString(", ")
                Text(
                  text = "$person (${list.size}): $statusBreakdown",
                  style = MaterialTheme.typography.bodySmall,
                  color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
              }
            }
          }
        }
      }

      if (displayedTasks.isEmpty()) {
        Surface(
          color = MaterialTheme.colorScheme.surfaceVariant.copy(alpha = 0.5f),
          shape = MaterialTheme.shapes.medium,
          modifier = Modifier.fillMaxWidth(),
        ) {
          Text(
            text = if (!isLeader || selectedScope == 0) {
              "You have no pending tasks assigned for ${client.name}."
            } else {
              "No tasks recorded for ${client.name} yet."
            },
            style = MaterialTheme.typography.bodyMedium,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
            textAlign = TextAlign.Center,
            modifier = Modifier.padding(20.dp),
          )
        }
      } else {
        LazyColumn(
          modifier = Modifier
            .fillMaxWidth()
            .height(340.dp),
          verticalArrangement = Arrangement.spacedBy(10.dp),
        ) {
          items(displayedTasks, key = { it.id }) { task ->
            TaskCard(
              task = task,
              currentUserId = currentUserId,
              onClick = { onTaskClick(task) },
            )
          }
        }
      }
    }
  }
}
