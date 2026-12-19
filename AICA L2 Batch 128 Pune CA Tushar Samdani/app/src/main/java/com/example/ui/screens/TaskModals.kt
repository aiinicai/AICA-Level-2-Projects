package com.example.ui.screens

import androidx.activity.compose.BackHandler
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.rounded.Send
import androidx.compose.material.icons.rounded.Add
import androidx.compose.material.icons.rounded.Business
import androidx.compose.material.icons.rounded.CalendarMonth
import androidx.compose.material.icons.rounded.CancelScheduleSend
import androidx.compose.material.icons.rounded.Check
import androidx.compose.material.icons.rounded.CloudDone
import androidx.compose.material.icons.rounded.CloudUpload
import androidx.compose.material.icons.rounded.Delete
import androidx.compose.material.icons.rounded.Edit
import androidx.compose.material.icons.rounded.EmojiEvents
import androidx.compose.material.icons.rounded.EventRepeat
import androidx.compose.material.icons.rounded.History
import androidx.compose.material.icons.rounded.PlayArrow
import androidx.compose.material.icons.rounded.Replay
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.Checkbox
import androidx.compose.material3.DatePicker
import androidx.compose.material3.DatePickerDialog
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.ExposedDropdownMenuBox
import androidx.compose.material3.ExposedDropdownMenuDefaults
import androidx.compose.material3.FilterChip
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.MenuAnchorType
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.SegmentedButton
import androidx.compose.material3.SegmentedButtonDefaults
import androidx.compose.material3.SingleChoiceSegmentedButtonRow
import androidx.compose.material3.Slider
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.rememberDatePickerState
import androidx.compose.material3.rememberModalBottomSheetState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableStateListOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import com.example.model.CompletionTimeliness
import com.example.model.CrewTask
import com.example.model.RepeatInterval
import com.example.model.TaskFrequency
import com.example.model.TaskPriority
import com.example.model.TaskStatus
import com.example.model.UserRole
import com.example.model.WorkspaceClient
import com.example.model.WorkspaceMember
import com.example.model.endOfDayMs
import com.example.model.todayBoundsMs
import com.example.ui.components.PriorityBadge
import com.example.ui.components.StatusBadge
import com.example.ui.components.formatDateTime
import com.example.ui.components.formatShortDate
import com.example.ui.theme.LocalCrewColors
import java.util.Calendar
import java.util.TimeZone
import kotlin.math.roundToInt

private val TASK_CATEGORIES = listOf("Compliance", "Filing", "Audit", "Operations", "Maintenance", "General")

@OptIn(ExperimentalMaterial3Api::class, ExperimentalLayoutApi::class)
@Composable
fun TaskEditorModal(
  existingTask: CrewTask?,
  initialClientId: String? = null,
  members: List<WorkspaceMember>,
  clients: List<WorkspaceClient>,
  currentUserRole: UserRole,
  isMutating: Boolean,
  onQuickAddClient: (name: String, refCode: String, onCreated: (WorkspaceClient) -> Unit) -> Unit,
  onDismiss: () -> Unit,
  onSaveCreate: (
    title: String,
    description: String,
    category: String,
    priority: TaskPriority,
    frequency: TaskFrequency,
    repeatInterval: RepeatInterval,
    assigneeUid: String,
    assigneeName: String,
    dueDateEpochMs: Long?,
    selectedClients: List<WorkspaceClient>,
  ) -> Unit,
  onSaveEdit: (
    title: String,
    description: String,
    category: String,
    priority: TaskPriority,
    frequency: TaskFrequency,
    repeatInterval: RepeatInterval,
    repeatActive: Boolean,
    assigneeUid: String,
    assigneeName: String,
    dueDateEpochMs: Long?,
    clientId: String,
    clientName: String,
  ) -> Unit,
) {
  BackHandler(onBack = onDismiss)

  var title by remember(existingTask) { mutableStateOf(existingTask?.title ?: "") }
  var description by remember(existingTask) { mutableStateOf(existingTask?.description ?: "") }
  var category by remember(existingTask) { mutableStateOf(existingTask?.category ?: "Filing") }
  var priority by remember(existingTask) { mutableStateOf(existingTask?.taskPriority ?: TaskPriority.MEDIUM) }
  var frequency by remember(existingTask) { mutableStateOf(existingTask?.taskFrequency ?: TaskFrequency.ONE_TIME) }
  var repeatInterval by remember(existingTask) { mutableStateOf(existingTask?.taskRepeatInterval ?: RepeatInterval.MONTHLY) }
  var repeatActive by remember(existingTask) { mutableStateOf(existingTask?.repeatActive ?: true) }
  var selectedAssigneeUid by remember(existingTask) { mutableStateOf(existingTask?.assigneeUid ?: "") }
  var selectedAssigneeName by remember(existingTask) { mutableStateOf(existingTask?.assigneeName ?: "") }
  var dueDateEpochMs by remember(existingTask) { mutableStateOf(existingTask?.dueDateEpochMs) }

  var assigneeExpanded by remember { mutableStateOf(false) }
  var clientDropdownExpanded by remember { mutableStateOf(false) }

  val resolvedInitialClientId = existingTask?.clientId?.takeIf { it.isNotBlank() } ?: initialClientId.orEmpty()
  var primaryClientId by remember(existingTask, initialClientId) {
    mutableStateOf(resolvedInitialClientId)
  }
  var batchMultiClients by remember { mutableStateOf(false) }
  val extraClientIds = remember(existingTask) { mutableStateListOf<String>() }

  var showQuickClientForm by remember { mutableStateOf(false) }
  var quickClientName by remember { mutableStateOf("") }
  var quickClientCode by remember { mutableStateOf("") }

  var showDatePicker by remember { mutableStateOf(false) }

  if (showDatePicker) {
    val datePickerState = rememberDatePickerState(
      initialSelectedDateMillis = dueDateEpochMs ?: System.currentTimeMillis(),
    )
    DatePickerDialog(
      onDismissRequest = { showDatePicker = false },
      confirmButton = {
        TextButton(
          onClick = {
            val utcMillis = datePickerState.selectedDateMillis
            if (utcMillis != null) {
              val utcCal = Calendar.getInstance(TimeZone.getTimeZone("UTC")).apply {
                timeInMillis = utcMillis
              }
              val localCal = Calendar.getInstance().apply {
                set(Calendar.YEAR, utcCal.get(Calendar.YEAR))
                set(Calendar.MONTH, utcCal.get(Calendar.MONTH))
                set(Calendar.DAY_OF_MONTH, utcCal.get(Calendar.DAY_OF_MONTH))
                set(Calendar.HOUR_OF_DAY, 23)
                set(Calendar.MINUTE, 59)
                set(Calendar.SECOND, 59)
                set(Calendar.MILLISECOND, 0)
              }
              dueDateEpochMs = localCal.timeInMillis
            }
            showDatePicker = false
          },
        ) {
          Text("Set Date")
        }
      },
      dismissButton = {
        TextButton(onClick = { showDatePicker = false }) {
          Text("Cancel")
        }
      },
    ) {
      DatePicker(state = datePickerState)
    }
  }

  ModalBottomSheet(
    onDismissRequest = onDismiss,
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
        text = if (existingTask == null) "Create New Task" else "Edit Task",
        style = MaterialTheme.typography.headlineSmall,
        fontWeight = FontWeight.Bold,
      )

      // STEP 1: Task Details
      OutlinedTextField(
        value = title,
        onValueChange = { if (it.length <= 100) title = it },
        label = { Text("1. Task Title *") },
        placeholder = { Text("e.g., GSTR-1 Filing") },
        singleLine = true,
        modifier = Modifier
          .fillMaxWidth()
          .testTag("task_title_input"),
      )

      OutlinedTextField(
        value = description,
        onValueChange = { if (it.length <= 600) description = it },
        label = { Text("Instructions / Scope") },
        placeholder = { Text("Add checklist steps, portal notes, or documents required") },
        minLines = 2,
        maxLines = 4,
        modifier = Modifier
          .fillMaxWidth()
          .testTag("task_description_input"),
      )

      // STEP 2: Frequency (Repeating vs One-Time)
      Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
        Text(
          text = "2. Frequency",
          style = MaterialTheme.typography.titleSmall,
          fontWeight = FontWeight.SemiBold,
        )
        SingleChoiceSegmentedButtonRow(modifier = Modifier.fillMaxWidth()) {
          SegmentedButton(
            selected = frequency == TaskFrequency.ONE_TIME,
            onClick = { frequency = TaskFrequency.ONE_TIME },
            shape = SegmentedButtonDefaults.itemShape(0, 2),
            modifier = Modifier.testTag("frequency_one_time"),
          ) {
            Text("One-Time")
          }
          SegmentedButton(
            selected = frequency == TaskFrequency.REPEATING,
            onClick = {
              frequency = TaskFrequency.REPEATING
              repeatActive = true
            },
            shape = SegmentedButtonDefaults.itemShape(1, 2),
            modifier = Modifier.testTag("frequency_repeating"),
          ) {
            Text("Repeating")
          }
        }

        if (frequency == TaskFrequency.REPEATING) {
          FlowRow(
            horizontalArrangement = Arrangement.spacedBy(8.dp),
            verticalArrangement = Arrangement.spacedBy(6.dp),
          ) {
            RepeatInterval.entries.forEach { interval ->
              FilterChip(
                selected = repeatInterval == interval,
                onClick = { repeatInterval = interval },
                label = { Text(interval.label) },
                modifier = Modifier.testTag("repeat_interval_${interval.name.lowercase()}"),
              )
            }
          }
          Text(
            text = "Repeats ${repeatInterval.label.lowercase()} for the assigned person until cancelled.",
            style = MaterialTheme.typography.bodySmall,
            color = MaterialTheme.colorScheme.primary,
          )
        }
      }

      // STEP 3: Assign Client (Dropdown)
      Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
        Row(
          modifier = Modifier.fillMaxWidth(),
          horizontalArrangement = Arrangement.SpaceBetween,
          verticalAlignment = Alignment.CenterVertically,
        ) {
          Text(
            text = "3. Assign Client",
            style = MaterialTheme.typography.titleSmall,
            fontWeight = FontWeight.SemiBold,
          )
          TextButton(
            onClick = { showQuickClientForm = !showQuickClientForm },
            modifier = Modifier.testTag("quick_add_client_toggle"),
          ) {
            Icon(Icons.Rounded.Add, contentDescription = null, modifier = Modifier.size(16.dp))
            Spacer(Modifier.width(4.dp))
            Text(if (showQuickClientForm) "Close" else "New Client")
          }
        }

        if (showQuickClientForm) {
          Surface(
            color = MaterialTheme.colorScheme.surfaceVariant.copy(alpha = 0.6f),
            shape = MaterialTheme.shapes.medium,
            modifier = Modifier.fillMaxWidth(),
          ) {
            Column(
              modifier = Modifier.padding(12.dp),
              verticalArrangement = Arrangement.spacedBy(8.dp),
            ) {
              OutlinedTextField(
                value = quickClientName,
                onValueChange = { if (it.length <= 80) quickClientName = it },
                label = { Text("Client Name *") },
                placeholder = { Text("e.g., A Ltd") },
                singleLine = true,
                modifier = Modifier
                  .fillMaxWidth()
                  .testTag("quick_client_name_input"),
              )
              Row(
                horizontalArrangement = Arrangement.spacedBy(8.dp),
                verticalAlignment = Alignment.CenterVertically,
              ) {
                OutlinedTextField(
                  value = quickClientCode,
                  onValueChange = { if (it.length <= 32) quickClientCode = it },
                  label = { Text("Code / GSTIN") },
                  singleLine = true,
                  modifier = Modifier.weight(1f),
                )
                Button(
                  onClick = {
                    onQuickAddClient(quickClientName, quickClientCode) { created ->
                      primaryClientId = created.id
                      quickClientName = ""
                      quickClientCode = ""
                      showQuickClientForm = false
                    }
                  },
                  enabled = !isMutating && quickClientName.trim().isNotEmpty(),
                  modifier = Modifier.testTag("quick_client_save_button"),
                ) {
                  Text("Add")
                }
              }
            }
          }
        }

        val selectedPrimaryClient = clients.firstOrNull { it.id == primaryClientId }
        val primaryClientDisplay = selectedPrimaryClient?.let {
          if (it.referenceCode.isNotBlank()) "${it.name} (${it.referenceCode})" else it.name
        } ?: if (existingTask?.clientName?.isNotBlank() == true) {
          existingTask.clientName
        } else {
          "No Client (Internal Task)"
        }

        ExposedDropdownMenuBox(
          expanded = clientDropdownExpanded,
          onExpandedChange = { clientDropdownExpanded = !clientDropdownExpanded },
        ) {
          OutlinedTextField(
            value = primaryClientDisplay,
            onValueChange = {},
            readOnly = true,
            label = { Text("Select Client") },
            leadingIcon = { Icon(Icons.Rounded.Business, contentDescription = null) },
            trailingIcon = { ExposedDropdownMenuDefaults.TrailingIcon(expanded = clientDropdownExpanded) },
            modifier = Modifier
              .fillMaxWidth()
              .menuAnchor(MenuAnchorType.PrimaryNotEditable)
              .testTag("task_client_dropdown"),
          )
          ExposedDropdownMenu(
            expanded = clientDropdownExpanded,
            onDismissRequest = { clientDropdownExpanded = false },
          ) {
            DropdownMenuItem(
              text = { Text("No Client (Internal Task)") },
              onClick = {
                primaryClientId = ""
                clientDropdownExpanded = false
              },
            )
            clients.forEach { client ->
              val label = if (client.referenceCode.isNotBlank()) {
                "${client.name} • ${client.referenceCode}"
              } else {
                client.name
              }
              DropdownMenuItem(
                text = { Text(label) },
                onClick = {
                  primaryClientId = client.id
                  extraClientIds.remove(client.id)
                  clientDropdownExpanded = false
                },
                modifier = Modifier.testTag("dropdown_client_${client.id}"),
              )
            }
          }
        }

        if (existingTask == null && clients.size > 1) {
          Row(
            verticalAlignment = Alignment.CenterVertically,
            modifier = Modifier.fillMaxWidth(),
          ) {
            Checkbox(
              checked = batchMultiClients,
              onCheckedChange = { checked ->
                batchMultiClients = checked
                if (!checked) extraClientIds.clear()
              },
            )
            Text(
              text = "Also dispatch to additional clients at once",
              style = MaterialTheme.typography.bodySmall,
              color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
          }

          if (batchMultiClients) {
            FlowRow(
              horizontalArrangement = Arrangement.spacedBy(8.dp),
              verticalArrangement = Arrangement.spacedBy(6.dp),
            ) {
              clients.filter { it.id != primaryClientId }.forEach { client ->
                val isExtra = client.id in extraClientIds
                FilterChip(
                  selected = isExtra,
                  onClick = {
                    if (isExtra) extraClientIds.remove(client.id) else extraClientIds.add(client.id)
                  },
                  label = { Text(client.name) },
                )
              }
            }
          }
        }
      }

      // STEP 4: Assign People & Due Date
      Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
        Text(
          text = "4. Assign Team Member",
          style = MaterialTheme.typography.titleSmall,
          fontWeight = FontWeight.SemiBold,
        )
        ExposedDropdownMenuBox(
          expanded = assigneeExpanded,
          onExpandedChange = { assigneeExpanded = !assigneeExpanded },
        ) {
          OutlinedTextField(
            value = selectedAssigneeName.ifBlank { "Unassigned" },
            onValueChange = {},
            readOnly = true,
            label = { Text("Assign to Person") },
            trailingIcon = { ExposedDropdownMenuDefaults.TrailingIcon(expanded = assigneeExpanded) },
            modifier = Modifier
              .fillMaxWidth()
              .menuAnchor(MenuAnchorType.PrimaryNotEditable)
              .testTag("task_assignee_dropdown"),
          )
          ExposedDropdownMenu(
            expanded = assigneeExpanded,
            onDismissRequest = { assigneeExpanded = false },
          ) {
            DropdownMenuItem(
              text = { Text("Unassigned") },
              onClick = {
                selectedAssigneeUid = ""
                selectedAssigneeName = ""
                assigneeExpanded = false
              },
            )
            members.forEach { member ->
              DropdownMenuItem(
                text = { Text("${member.name} (${member.role.label})") },
                onClick = {
                  selectedAssigneeUid = member.uid
                  selectedAssigneeName = member.name
                  assigneeExpanded = false
                },
              )
            }
          }
        }
        Text(
          text = if (currentUserRole == UserRole.MANAGER) {
            "Need to add a new team member? Open the Team tab to share the Manager invite code."
          } else {
            "Only Managers can add new people to the team."
          },
          style = MaterialTheme.typography.bodySmall,
          color = MaterialTheme.colorScheme.onSurfaceVariant,
        )
      }

      Text(
        text = "Priority",
        style = MaterialTheme.typography.titleSmall,
      )
      FlowRow(
        horizontalArrangement = Arrangement.spacedBy(8.dp),
        verticalArrangement = Arrangement.spacedBy(6.dp),
      ) {
        TaskPriority.entries.forEach { item ->
          FilterChip(
            selected = priority == item,
            onClick = { priority = item },
            label = { Text("${item.label} (+${item.basePoints}pt)") },
            modifier = Modifier.testTag("priority_chip_${item.name.lowercase()}"),
          )
        }
      }

      Text(
        text = "Category",
        style = MaterialTheme.typography.titleSmall,
      )
      FlowRow(
        horizontalArrangement = Arrangement.spacedBy(8.dp),
        verticalArrangement = Arrangement.spacedBy(6.dp),
      ) {
        TASK_CATEGORIES.forEach { cat ->
          FilterChip(
            selected = category == cat,
            onClick = { category = cat },
            label = { Text(cat) },
          )
        }
      }

      Text(
        text = "Due Date & Reminder Start" + (dueDateEpochMs?.let { " (${formatShortDate(it)})" } ?: ""),
        style = MaterialTheme.typography.titleSmall,
      )
      val (todayStart, todayEnd) = remember { todayBoundsMs() }
      val tomorrowEnd = remember { endOfDayMs(1) }
      val nextWeekEnd = remember { endOfDayMs(7) }
      FlowRow(
        horizontalArrangement = Arrangement.spacedBy(8.dp),
        verticalArrangement = Arrangement.spacedBy(6.dp),
      ) {
        FilterChip(
          selected = dueDateEpochMs == null,
          onClick = { dueDateEpochMs = null },
          label = { Text("No deadline") },
        )
        FilterChip(
          selected = dueDateEpochMs != null && dueDateEpochMs!! in todayStart..todayEnd,
          onClick = { dueDateEpochMs = todayEnd },
          label = { Text("Today") },
          modifier = Modifier.testTag("due_chip_today"),
        )
        FilterChip(
          selected = dueDateEpochMs != null && dueDateEpochMs!! in (todayEnd + 1)..tomorrowEnd,
          onClick = { dueDateEpochMs = tomorrowEnd },
          label = { Text("Tomorrow") },
        )
        FilterChip(
          selected = dueDateEpochMs != null && dueDateEpochMs!! > tomorrowEnd,
          onClick = { dueDateEpochMs = nextWeekEnd },
          label = { Text("Next Week") },
        )
        FilterChip(
          selected = false,
          onClick = { showDatePicker = true },
          label = { Text("Pick Date") },
          leadingIcon = {
            Icon(Icons.Rounded.CalendarMonth, contentDescription = null, modifier = Modifier.size(16.dp))
          },
          modifier = Modifier.testTag("due_chip_pick_date"),
        )
      }

      Row(
        modifier = Modifier
          .fillMaxWidth()
          .padding(top = 8.dp),
        horizontalArrangement = Arrangement.spacedBy(12.dp),
      ) {
        OutlinedButton(
          onClick = onDismiss,
          modifier = Modifier.weight(1f),
        ) {
          Text("Cancel")
        }
        val chosenCreateClients = buildList {
          clients.firstOrNull { it.id == primaryClientId }?.let { add(it) }
          if (batchMultiClients) {
            clients.filter { it.id in extraClientIds && it.id != primaryClientId }.forEach { add(it) }
          }
        }
        Button(
          onClick = {
            if (existingTask == null) {
              onSaveCreate(
                title,
                description,
                category,
                priority,
                frequency,
                repeatInterval,
                selectedAssigneeUid,
                selectedAssigneeName,
                dueDateEpochMs,
                chosenCreateClients,
              )
            } else {
              val chosenClient = clients.firstOrNull { it.id == primaryClientId }
              val fallbackName = if (primaryClientId == existingTask.clientId) existingTask.clientName else ""
              onSaveEdit(
                title,
                description,
                category,
                priority,
                frequency,
                repeatInterval,
                repeatActive,
                selectedAssigneeUid,
                selectedAssigneeName,
                dueDateEpochMs,
                primaryClientId,
                chosenClient?.name ?: fallbackName,
              )
            }
          },
          enabled = !isMutating && title.trim().length >= 2,
          modifier = Modifier
            .weight(1.4f)
            .testTag("save_task_button"),
        ) {
          val count = chosenCreateClients.size
          Text(
            when {
              existingTask != null -> "Save Changes"
              count > 1 -> "Dispatch Tasks ($count)"
              else -> "Dispatch Task"
            }
          )
        }
      }
    }
  }
}

@OptIn(ExperimentalMaterial3Api::class, ExperimentalLayoutApi::class)
@Composable
fun TaskDetailSheet(
  task: CrewTask,
  currentUserId: String,
  currentUserRole: UserRole,
  isMutating: Boolean,
  onDismiss: () -> Unit,
  onEditClick: () -> Unit,
  onDeleteTask: () -> Unit,
  onCancelSeries: () -> Unit,
  onWorkerUpdate: (status: TaskStatus, progress: Int, note: String) -> Unit,
  onLeaderStatusChange: (status: TaskStatus, progress: Int, reviewNote: String) -> Unit,
) {
  BackHandler(onBack = onDismiss)

  val crewColors = LocalCrewColors.current
  val isLeader = currentUserRole == UserRole.MANAGER
  val isAssignedWorker = task.assigneeUid == currentUserId
  var progressSlider by remember(task.id, task.progressPercent) {
    mutableFloatStateOf(task.safeProgress.toFloat())
  }
  var workerNote by remember(task.id, task.workerNote) { mutableStateOf(task.workerNote) }
  var reviewNote by remember(task.id, task.reviewNote) { mutableStateOf(task.reviewNote) }
  var confirmDelete by remember { mutableStateOf(false) }
  var confirmCancelSeries by remember { mutableStateOf(false) }
  var showHistoryDialog by remember { mutableStateOf(false) }

  if (showHistoryDialog) {
    val activityEntries = remember(task.activityLog) { task.parsedActivityLog() }
    AlertDialog(
      onDismissRequest = { showHistoryDialog = false },
      title = { Text("Task Activity & Timestamps") },
      text = {
        Column(
          modifier = Modifier.verticalScroll(rememberScrollState()),
          verticalArrangement = Arrangement.spacedBy(6.dp),
        ) {
          task.createdAt?.toDate()?.time?.let { MetaRow(label = "Created", value = formatDateTime(it)) }
          task.assignedAtEpochMs?.let { MetaRow(label = "Assigned", value = formatDateTime(it)) }
          task.startedAtEpochMs?.let { MetaRow(label = "Started", value = formatDateTime(it)) }
          task.submittedAtEpochMs?.let { MetaRow(label = "Submitted", value = formatDateTime(it)) }
          task.completedAtEpochMs?.let { MetaRow(label = "Completed", value = formatDateTime(it)) }
          task.updatedAt?.toDate()?.time?.let { MetaRow(label = "Last Updated", value = formatDateTime(it)) }

          if (activityEntries.isNotEmpty()) {
            HorizontalDivider(modifier = Modifier.padding(vertical = 4.dp))
            activityEntries.take(8).forEach { entry ->
              Column(verticalArrangement = Arrangement.spacedBy(1.dp)) {
                Text(
                  text = entry.action,
                  style = MaterialTheme.typography.bodySmall,
                  fontWeight = FontWeight.Medium,
                )
                Text(
                  text = "${entry.actorName} • ${formatDateTime(entry.atEpochMs)}",
                  style = MaterialTheme.typography.labelSmall,
                  color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
              }
            }
          }
        }
      },
      confirmButton = {
        TextButton(onClick = { showHistoryDialog = false }) {
          Text("Close")
        }
      },
    )
  }

  if (confirmDelete) {
    AlertDialog(
      onDismissRequest = { confirmDelete = false },
      title = { Text("Delete Task?") },
      text = { Text("Managers can delete tasks. This will remove \"${task.title}\" across synced devices.") },
      confirmButton = {
        Button(
          onClick = {
            confirmDelete = false
            onDeleteTask()
          },
          colors = ButtonDefaults.buttonColors(containerColor = MaterialTheme.colorScheme.error),
        ) {
          Text("Delete")
        }
      },
      dismissButton = {
        TextButton(onClick = { confirmDelete = false }) {
          Text("Cancel")
        }
      },
    )
  }

  if (confirmCancelSeries) {
    AlertDialog(
      onDismissRequest = { confirmCancelSeries = false },
      title = { Text("Cancel Repeating Schedule?") },
      text = {
        Text(
          "\"${task.title}\" will stop repeating after this task. No future ${task.taskRepeatInterval.label.lowercase()} cycles will be auto-created."
        )
      },
      confirmButton = {
        Button(
          onClick = {
            confirmCancelSeries = false
            onCancelSeries()
          },
          colors = ButtonDefaults.buttonColors(containerColor = MaterialTheme.colorScheme.error),
        ) {
          Text("Cancel Series")
        }
      },
      dismissButton = {
        TextButton(onClick = { confirmCancelSeries = false }) {
          Text("Keep Repeating")
        }
      },
    )
  }

  ModalBottomSheet(
    onDismissRequest = onDismiss,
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
      Row(
        modifier = Modifier.fillMaxWidth(),
        horizontalArrangement = Arrangement.SpaceBetween,
        verticalAlignment = Alignment.CenterVertically,
      ) {
        FlowRow(
          modifier = Modifier.weight(1f),
          horizontalArrangement = Arrangement.spacedBy(8.dp),
          verticalArrangement = Arrangement.spacedBy(6.dp),
        ) {
          PriorityBadge(priority = task.taskPriority)
          StatusBadge(status = task.taskStatus)
          if (task.taskFrequency == TaskFrequency.REPEATING) {
            Surface(
              color = if (task.repeatActive) MaterialTheme.colorScheme.tertiaryContainer
              else MaterialTheme.colorScheme.surfaceVariant,
              shape = RoundedCornerShape(6.dp),
            ) {
              Row(
                modifier = Modifier.padding(horizontal = 8.dp, vertical = 4.dp),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(4.dp),
              ) {
                Icon(Icons.Rounded.EventRepeat, contentDescription = null, modifier = Modifier.size(13.dp))
                Text(
                  text = if (task.repeatActive) "${task.taskRepeatInterval.label} Repeating" else "Series Cancelled",
                  style = MaterialTheme.typography.labelMedium,
                )
              }
            }
          }
        }
        Row(
          verticalAlignment = Alignment.CenterVertically,
          horizontalArrangement = Arrangement.spacedBy(2.dp),
        ) {
          Surface(
            color = if (task.hasPendingSync) crewColors.pendingBg else crewColors.syncedBg,
            shape = RoundedCornerShape(999.dp),
          ) {
            Row(
              modifier = Modifier.padding(horizontal = 8.dp, vertical = 4.dp),
              verticalAlignment = Alignment.CenterVertically,
              horizontalArrangement = Arrangement.spacedBy(4.dp),
            ) {
              Icon(
                imageVector = if (task.hasPendingSync) Icons.Rounded.CloudUpload else Icons.Rounded.CloudDone,
                contentDescription = null,
                tint = if (task.hasPendingSync) crewColors.pendingFg else crewColors.syncedFg,
                modifier = Modifier.size(13.dp),
              )
              Text(
                text = if (task.hasPendingSync) "Pending Sync" else "Synced",
                style = MaterialTheme.typography.labelSmall,
                color = if (task.hasPendingSync) crewColors.pendingFg else crewColors.syncedFg,
              )
            }
          }
          IconButton(
            onClick = { showHistoryDialog = true },
            modifier = Modifier.testTag("task_history_button"),
          ) {
            Icon(
              imageVector = Icons.Rounded.History,
              contentDescription = "View timestamps & audit log",
              tint = MaterialTheme.colorScheme.onSurfaceVariant,
              modifier = Modifier.size(18.dp),
            )
          }
        }
      }

      Text(
        text = task.title,
        style = MaterialTheme.typography.headlineSmall,
        fontWeight = FontWeight.Bold,
      )

      if (task.description.isNotBlank()) {
        Text(
          text = task.description,
          style = MaterialTheme.typography.bodyLarge,
          color = MaterialTheme.colorScheme.onSurfaceVariant,
        )
      }

      if (task.taskStatus == TaskStatus.COMPLETED && task.safePoints > 0) {
        val isLate = task.timeliness == CompletionTimeliness.LATE
        Surface(
          color = if (isLate) crewColors.pendingBg else crewColors.syncedBg,
          border = BorderStroke(1.dp, (if (isLate) crewColors.pendingFg else crewColors.syncedFg).copy(alpha = 0.35f)),
          shape = MaterialTheme.shapes.medium,
          modifier = Modifier.fillMaxWidth(),
        ) {
          Row(
            modifier = Modifier.padding(12.dp),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(10.dp),
          ) {
            Icon(
              imageVector = Icons.Rounded.EmojiEvents,
              contentDescription = null,
              tint = if (isLate) crewColors.pendingFg else crewColors.syncedFg,
            )
            Column {
              Text(
                text = "+${task.safePoints} Performance Points Awarded",
                style = MaterialTheme.typography.titleSmall,
                fontWeight = FontWeight.Bold,
                color = if (isLate) crewColors.pendingFg else crewColors.syncedFg,
              )
              Text(
                text = "Timeliness: ${task.timeliness.label}",
                style = MaterialTheme.typography.bodySmall,
                color = if (isLate) crewColors.pendingFg else crewColors.syncedFg,
              )
            }
          }
        }
      }

      Surface(
        color = MaterialTheme.colorScheme.surfaceVariant.copy(alpha = 0.6f),
        shape = MaterialTheme.shapes.medium,
        modifier = Modifier.fillMaxWidth(),
      ) {
        Column(
          modifier = Modifier.padding(14.dp),
          verticalArrangement = Arrangement.spacedBy(6.dp),
        ) {
          if (task.clientName.isNotBlank()) {
            MetaRow(label = "Client", value = task.clientName)
          }
          MetaRow(
            label = "Frequency",
            value = if (task.taskFrequency == TaskFrequency.REPEATING) {
              if (task.repeatActive) "Repeating (${task.taskRepeatInterval.label})"
              else "Repeating (Cancelled)"
            } else {
              "One-Time"
            },
          )
          MetaRow(label = "Category", value = task.category)
          MetaRow(
            label = "Assigned To",
            value = task.assigneeName.ifBlank { "Unassigned" },
          )
          MetaRow(label = "Assigned By", value = task.createdByName)
          if (task.dueDateEpochMs != null) {
            MetaRow(label = "Due Date", value = formatShortDate(task.dueDateEpochMs))
          }
          if (task.isFutureCycle() && task.cycleStartEpochMs != null) {
            MetaRow(label = "Cycle Opens", value = formatShortDate(task.cycleStartEpochMs))
          }
        }
      }

      if (task.reviewNote.isNotBlank() && !isLeader) {
        Surface(
          color = crewColors.pendingBg,
          border = BorderStroke(1.dp, crewColors.pendingFg.copy(alpha = 0.3f)),
          shape = MaterialTheme.shapes.medium,
          modifier = Modifier.fillMaxWidth(),
        ) {
          Column(
            modifier = Modifier.padding(12.dp),
            verticalArrangement = Arrangement.spacedBy(4.dp),
          ) {
            Text(
              text = "Manager Feedback",
              style = MaterialTheme.typography.labelMedium,
              fontWeight = FontWeight.Bold,
              color = crewColors.pendingFg,
            )
            Text(
              text = task.reviewNote,
              style = MaterialTheme.typography.bodyMedium,
              color = crewColors.pendingFg,
            )
          }
        }
      }

      if (task.workerNote.isNotBlank() && isLeader) {
        Surface(
          color = MaterialTheme.colorScheme.primaryContainer.copy(alpha = 0.65f),
          shape = MaterialTheme.shapes.medium,
          modifier = Modifier.fillMaxWidth(),
        ) {
          Column(
            modifier = Modifier.padding(12.dp),
            verticalArrangement = Arrangement.spacedBy(4.dp),
          ) {
            Text(
              text = "Associate Progress Note",
              style = MaterialTheme.typography.labelMedium,
              fontWeight = FontWeight.Bold,
              color = MaterialTheme.colorScheme.onPrimaryContainer,
            )
            Text(
              text = task.workerNote,
              style = MaterialTheme.typography.bodyMedium,
              color = MaterialTheme.colorScheme.onPrimaryContainer,
            )
          }
        }
      }

      HorizontalDivider()

      if (isAssignedWorker && task.taskStatus != TaskStatus.COMPLETED) {
        Text(
          text = "Task Execution",
          style = MaterialTheme.typography.titleMedium,
          fontWeight = FontWeight.SemiBold,
        )

        Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
          Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.SpaceBetween,
          ) {
            Text(text = "Progress", style = MaterialTheme.typography.bodyMedium)
            Text(
              text = "${progressSlider.roundToInt()}%",
              style = MaterialTheme.typography.labelLarge,
              color = MaterialTheme.colorScheme.primary,
            )
          }
          Slider(
            value = progressSlider,
            onValueChange = { progressSlider = it },
            valueRange = 0f..100f,
            steps = 9,
          )
        }

        OutlinedTextField(
          value = workerNote,
          onValueChange = { if (it.length <= 400) workerNote = it },
          label = { Text("Associate Log / Completion Note") },
          placeholder = { Text("Log findings, ARN/filing ref, or verification notes") },
          minLines = 2,
          maxLines = 3,
          modifier = Modifier
            .fillMaxWidth()
            .testTag("worker_note_input"),
        )

        Row(
          modifier = Modifier.fillMaxWidth(),
          horizontalArrangement = Arrangement.spacedBy(10.dp),
        ) {
          if (task.taskStatus == TaskStatus.TODO) {
            Button(
              onClick = {
                val p = progressSlider.roundToInt().coerceAtLeast(10)
                onWorkerUpdate(TaskStatus.IN_PROGRESS, p, workerNote)
              },
              enabled = !isMutating,
              modifier = Modifier
                .weight(1f)
                .testTag("worker_start_task_button"),
            ) {
              Icon(Icons.Rounded.PlayArrow, contentDescription = null, modifier = Modifier.size(18.dp))
              Spacer(Modifier.width(6.dp))
              Text("Start Work")
            }
          } else {
            OutlinedButton(
              onClick = {
                onWorkerUpdate(TaskStatus.IN_PROGRESS, progressSlider.roundToInt(), workerNote)
              },
              enabled = !isMutating,
              modifier = Modifier
                .weight(1f)
                .testTag("worker_save_progress_button"),
            ) {
              Text("Save Progress")
            }
            Button(
              onClick = {
                onWorkerUpdate(TaskStatus.IN_REVIEW, 100, workerNote)
              },
              enabled = !isMutating,
              modifier = Modifier
                .weight(1.2f)
                .testTag("worker_submit_review_button"),
            ) {
              Icon(Icons.AutoMirrored.Rounded.Send, contentDescription = null, modifier = Modifier.size(16.dp))
              Spacer(Modifier.width(6.dp))
              Text("Submit Review")
            }
          }
        }
      }

      if (isLeader) {
        Text(
          text = "${currentUserRole.label} Controls",
          style = MaterialTheme.typography.titleMedium,
          fontWeight = FontWeight.SemiBold,
        )

        OutlinedTextField(
          value = reviewNote,
          onValueChange = { if (it.length <= 400) reviewNote = it },
          label = { Text("Manager Review Note") },
          placeholder = { Text("Add approval note or revision instructions") },
          minLines = 2,
          maxLines = 3,
          modifier = Modifier
            .fillMaxWidth()
            .testTag("review_note_input"),
        )

        if (task.taskStatus == TaskStatus.IN_REVIEW || task.taskStatus == TaskStatus.IN_PROGRESS || task.taskStatus == TaskStatus.TODO) {
          Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.spacedBy(10.dp),
          ) {
            if (task.taskStatus == TaskStatus.IN_REVIEW) {
              OutlinedButton(
                onClick = {
                  onLeaderStatusChange(TaskStatus.IN_PROGRESS, task.safeProgress.coerceAtMost(80), reviewNote)
                },
                enabled = !isMutating,
                modifier = Modifier
                  .weight(1f)
                  .testTag("request_revision_button"),
              ) {
                Icon(Icons.Rounded.Replay, contentDescription = null, modifier = Modifier.size(16.dp))
                Spacer(Modifier.width(6.dp))
                Text("Return")
              }
            }
            Button(
              onClick = {
                onLeaderStatusChange(TaskStatus.COMPLETED, 100, reviewNote)
              },
              enabled = !isMutating,
              modifier = Modifier
                .weight(1.2f)
                .testTag("approve_complete_button"),
              colors = ButtonDefaults.buttonColors(containerColor = MaterialTheme.colorScheme.tertiary),
            ) {
              Icon(Icons.Rounded.Check, contentDescription = null, modifier = Modifier.size(18.dp))
              Spacer(Modifier.width(6.dp))
              Text("Approve & Award Pts")
            }
          }
        } else if (task.taskStatus == TaskStatus.COMPLETED && currentUserRole == UserRole.MANAGER) {
          OutlinedButton(
            onClick = {
              onLeaderStatusChange(TaskStatus.IN_PROGRESS, 50, reviewNote)
            },
            enabled = !isMutating,
            modifier = Modifier
              .fillMaxWidth()
              .testTag("reopen_task_button"),
          ) {
            Icon(Icons.Rounded.Replay, contentDescription = null, modifier = Modifier.size(16.dp))
            Spacer(Modifier.width(6.dp))
            Text("Reopen Completed Task")
          }
        }

        if (task.taskFrequency == TaskFrequency.REPEATING && task.repeatActive && task.taskStatus != TaskStatus.COMPLETED) {
          OutlinedButton(
            onClick = { confirmCancelSeries = true },
            enabled = !isMutating,
            colors = ButtonDefaults.outlinedButtonColors(contentColor = MaterialTheme.colorScheme.error),
            modifier = Modifier
              .fillMaxWidth()
              .testTag("cancel_repeating_series_button"),
          ) {
            Icon(Icons.Rounded.CancelScheduleSend, contentDescription = null, modifier = Modifier.size(16.dp))
            Spacer(Modifier.width(6.dp))
            Text("Cancel Repeating Schedule")
          }
        }

        Row(
          modifier = Modifier.fillMaxWidth(),
          horizontalArrangement = Arrangement.spacedBy(10.dp),
        ) {
          OutlinedButton(
            onClick = onEditClick,
            enabled = !isMutating,
            modifier = Modifier
              .weight(1f)
              .testTag("edit_task_button"),
          ) {
            Icon(Icons.Rounded.Edit, contentDescription = null, modifier = Modifier.size(16.dp))
            Spacer(Modifier.width(6.dp))
            Text("Edit Details")
          }

          if (currentUserRole == UserRole.MANAGER) {
            OutlinedButton(
              onClick = { confirmDelete = true },
              enabled = !isMutating,
              colors = ButtonDefaults.outlinedButtonColors(contentColor = MaterialTheme.colorScheme.error),
              modifier = Modifier
                .weight(1f)
                .testTag("delete_task_button"),
            ) {
              Icon(Icons.Rounded.Delete, contentDescription = null, modifier = Modifier.size(16.dp))
              Spacer(Modifier.width(6.dp))
              Text("Delete")
            }
          }
        }
      }

      if (!isLeader && !isAssignedWorker) {
        Text(
          text = "Read-only view: This task is assigned to ${task.assigneeName.ifBlank { "another team member" }}.",
          style = MaterialTheme.typography.bodySmall,
          color = MaterialTheme.colorScheme.onSurfaceVariant,
        )
      }
      Spacer(modifier = Modifier.height(8.dp))
    }
  }
}

@Composable
private fun MetaRow(label: String, value: String) {
  Row(
    modifier = Modifier.fillMaxWidth(),
    horizontalArrangement = Arrangement.SpaceBetween,
  ) {
    Text(
      text = label,
      style = MaterialTheme.typography.bodySmall,
      color = MaterialTheme.colorScheme.onSurfaceVariant,
    )
    Text(
      text = value,
      style = MaterialTheme.typography.bodySmall,
      fontWeight = FontWeight.SemiBold,
      color = MaterialTheme.colorScheme.onSurface,
    )
  }
}
