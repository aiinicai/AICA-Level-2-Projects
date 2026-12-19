package com.example.ui.screens

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.Canvas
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
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.AssignmentLate
import androidx.compose.material.icons.rounded.Business
import androidx.compose.material.icons.rounded.CloudDone
import androidx.compose.material.icons.rounded.CloudOff
import androidx.compose.material.icons.rounded.CloudUpload
import androidx.compose.material.icons.rounded.EmojiEvents
import androidx.compose.material.icons.rounded.ExpandLess
import androidx.compose.material.icons.rounded.ExpandMore
import androidx.compose.material.icons.rounded.Info
import androidx.compose.material.icons.rounded.Person
import androidx.compose.material.icons.rounded.Storage
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.SegmentedButton
import androidx.compose.material3.SegmentedButtonDefaults
import androidx.compose.material3.SingleChoiceSegmentedButtonRow
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import com.example.model.CompletionTimeliness
import com.example.model.CrewTask
import com.example.model.DueUrgency
import com.example.model.NetworkSyncStatus
import com.example.model.PerformanceTier
import com.example.model.TaskStatus
import com.example.model.TaskSyncSnapshot
import com.example.model.UserRole
import com.example.model.Workspace
import com.example.model.WorkspaceClient
import com.example.ui.components.RoleBadge
import com.example.ui.components.StatusBadge
import com.example.ui.components.formatShortDate
import com.example.ui.theme.LocalCrewColors

private data class TaskTitleSummary(
  val title: String,
  val pendingTasks: List<CrewTask>,
  val distinctAssignees: Int,
  val distinctClients: Int,
  val overdueCount: Int,
)

private data class ClientPendingSummary(
  val clientKey: String,
  val clientName: String,
  val pendingTasks: List<CrewTask>,
  val completedCount: Int,
  val distinctAssignees: Int,
  val overdueCount: Int,
)

@Composable
fun OverviewScreen(
  workspace: Workspace,
  snapshot: TaskSyncSnapshot,
  clients: List<WorkspaceClient>,
  currentUserId: String,
  currentUserRole: UserRole,
  syncStatus: NetworkSyncStatus,
  onTaskClick: (CrewTask) -> Unit,
  onFilterByPerson: (uid: String) -> Unit,
  onFilterByClient: (clientId: String) -> Unit,
  modifier: Modifier = Modifier,
) {
  val crewColors = LocalCrewColors.current
  val now = remember(snapshot.tasks) { System.currentTimeMillis() }
  val tasks = remember(snapshot.tasks, now) {
    snapshot.tasks.filter { !it.isFutureCycle(now) }
  }
  val total = tasks.size
  val todoCount = tasks.count { it.taskStatus == TaskStatus.TODO }
  val inProgressCount = tasks.count { it.taskStatus == TaskStatus.IN_PROGRESS }
  val inReviewCount = tasks.count { it.taskStatus == TaskStatus.IN_REVIEW }
  val completedCount = tasks.count { it.taskStatus == TaskStatus.COMPLETED }
  val overdueCount = tasks.count { it.dueUrgency(now) == DueUrgency.OVERDUE }
  val completionPct = if (total == 0) 0 else (completedCount * 100) / total

  val members = remember(workspace) { workspace.membersList() }
  val isLeader = currentUserRole == UserRole.MANAGER

  // Personal performance metrics
  val myCompleted = remember(tasks, currentUserId) {
    tasks.filter { it.assigneeUid == currentUserId && it.taskStatus == TaskStatus.COMPLETED }
  }
  val myPoints = remember(myCompleted) { myCompleted.sumOf { it.safePoints } }
  val myEarlyOrOnTime = remember(myCompleted) {
    myCompleted.count {
      it.timeliness == CompletionTimeliness.EARLY || it.timeliness == CompletionTimeliness.ON_TIME
    }
  }
  val myOnTimePct = if (myCompleted.isEmpty()) 100 else (myEarlyOrOnTime * 100) / myCompleted.size
  val myTier = remember(myPoints) { PerformanceTier.forPoints(myPoints) }

  var showIncentiveGuide by remember { mutableStateOf(false) }
  var trackerTab by remember { mutableIntStateOf(0) } // 0 = By Task Type, 1 = By Person (Manager only), 2 = By Client
  var expandedTaskTitle by remember { mutableStateOf<String?>(null) }
  var expandedMemberUid by remember { mutableStateOf<String?>(null) }
  var expandedClientKey by remember { mutableStateOf<String?>(null) }

  val taskTitleSummaries = remember(tasks, now) {
    tasks.filter { it.taskStatus != TaskStatus.COMPLETED }
      .groupBy { it.title.trim().ifBlank { "Untitled" } }
      .map { (title, list) ->
        TaskTitleSummary(
          title = title,
          pendingTasks = list.sortedBy { it.dueDateEpochMs ?: Long.MAX_VALUE },
          distinctAssignees = list.map { it.assigneeUid }.filter { it.isNotBlank() }.distinct().size,
          distinctClients = list.map { it.clientName }.filter { it.isNotBlank() }.distinct().size,
          overdueCount = list.count { it.dueUrgency(now) == DueUrgency.OVERDUE },
        )
      }
      .sortedWith(compareByDescending<TaskTitleSummary> { it.overdueCount }.thenByDescending { it.pendingTasks.size })
  }

  val clientSummaries = remember(tasks, clients, now) {
    val byKey = tasks.filter { it.clientName.isNotBlank() || it.clientId.isNotBlank() }
      .groupBy { it.clientId.ifBlank { it.clientName } }
    byKey.map { (key, list) ->
      val pending = list.filter { it.taskStatus != TaskStatus.COMPLETED }
      val name = list.firstOrNull { it.clientName.isNotBlank() }?.clientName
        ?: clients.firstOrNull { it.id == key }?.name
        ?: "Client"
      ClientPendingSummary(
        clientKey = key,
        clientName = name,
        pendingTasks = pending.sortedBy { it.dueDateEpochMs ?: Long.MAX_VALUE },
        completedCount = list.size - pending.size,
        distinctAssignees = pending.map { it.assigneeUid }.filter { it.isNotBlank() }.distinct().size,
        overdueCount = pending.count { it.dueUrgency(now) == DueUrgency.OVERDUE },
      )
    }.sortedWith(compareByDescending<ClientPendingSummary> { it.overdueCount }.thenByDescending { it.pendingTasks.size })
  }

  if (showIncentiveGuide) {
    AlertDialog(
      onDismissRequest = { showIncentiveGuide = false },
      title = { Text("Points, Incentives & Appraisal Guide") },
      text = {
        Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
          Text(
            text = "How Associates Earn Points:",
            style = MaterialTheme.typography.titleSmall,
            fontWeight = FontWeight.Bold,
          )
          Text(
            text = "• Priority Base: Low 10, Medium 15, High 20, Urgent 25 pts\n" +
              "• Before Time (24h+ early): +15 bonus pts\n" +
              "• On Time (on due date): +10 bonus pts\n" +
              "• Repeating Compliance Bonus: +5 pts\n" +
              "• Completed Late: 50% base points (encourages clearing backlog)",
            style = MaterialTheme.typography.bodySmall,
          )
          Text(
            text = "Appraisal & Bonus Linkage:",
            style = MaterialTheme.typography.titleSmall,
            fontWeight = FontWeight.Bold,
          )
          Text(
            text = "• Silver (150+ pts): 5% quarterly incentive eligibility\n" +
              "• Gold (300+ pts): 10% performance bonus + priority appraisal\n" +
              "• Platinum (500+ pts): 15%+ top bonus tier & spot awards\n" +
              "• Anti-gaming: Timeliness locks to your submission time and requires Manager approval.",
            style = MaterialTheme.typography.bodySmall,
          )
        }
      },
      confirmButton = {
        TextButton(onClick = { showIncentiveGuide = false }) {
          Text("Got It")
        }
      },
    )
  }

  LazyColumn(
    modifier = modifier.fillMaxSize(),
    contentPadding = PaddingValues(16.dp),
    verticalArrangement = Arrangement.spacedBy(14.dp),
  ) {
    // Personal Performance & Points Card
    item {
      Card(
        colors = CardDefaults.cardColors(
          containerColor = MaterialTheme.colorScheme.primaryContainer.copy(alpha = 0.45f),
        ),
        border = BorderStroke(1.dp, MaterialTheme.colorScheme.primary.copy(alpha = 0.3f)),
        shape = MaterialTheme.shapes.large,
        modifier = Modifier
          .fillMaxWidth()
          .testTag("my_points_card"),
      ) {
        Column(
          modifier = Modifier.padding(16.dp),
          verticalArrangement = Arrangement.spacedBy(10.dp),
        ) {
          Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.SpaceBetween,
            verticalAlignment = Alignment.CenterVertically,
          ) {
            Row(
              verticalAlignment = Alignment.CenterVertically,
              horizontalArrangement = Arrangement.spacedBy(8.dp),
            ) {
              Icon(
                imageVector = Icons.Rounded.EmojiEvents,
                contentDescription = null,
                tint = MaterialTheme.colorScheme.primary,
              )
              Column {
                Text(
                  text = "My Performance & Rewards",
                  style = MaterialTheme.typography.titleMedium,
                  fontWeight = FontWeight.Bold,
                )
                Text(
                  text = "${myTier.label} Tier • $myOnTimePct% On-Time Rate",
                  style = MaterialTheme.typography.labelMedium,
                  color = MaterialTheme.colorScheme.primary,
                )
              }
            }
            IconButton(
              onClick = { showIncentiveGuide = true },
              modifier = Modifier.testTag("incentive_guide_button"),
            ) {
              Icon(Icons.Rounded.Info, contentDescription = "How points link to appraisal")
            }
          }

          Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.SpaceBetween,
            verticalAlignment = Alignment.Bottom,
          ) {
            Text(
              text = "$myPoints pts",
              style = MaterialTheme.typography.headlineMedium,
              fontWeight = FontWeight.Bold,
              color = MaterialTheme.colorScheme.onSurface,
            )
            val nextTarget = myTier.nextThreshold
            if (nextTarget != null) {
              Text(
                text = "${(nextTarget - myPoints).coerceAtLeast(0)} pts to next bonus tier",
                style = MaterialTheme.typography.labelSmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
              )
            } else {
              Text(
                text = "Top Platinum Bonus Tier Unlocked!",
                style = MaterialTheme.typography.labelSmall,
                color = MaterialTheme.colorScheme.primary,
                fontWeight = FontWeight.SemiBold,
              )
            }
          }

          val progressToNext = myTier.nextThreshold?.let { next ->
            val span = (next - myTier.minPoints).coerceAtLeast(1)
            ((myPoints - myTier.minPoints).toFloat() / span.toFloat()).coerceIn(0f, 1f)
          } ?: 1f
          LinearProgressIndicator(
            progress = { progressToNext },
            modifier = Modifier
              .fillMaxWidth()
              .height(7.dp)
              .clip(RoundedCornerShape(999.dp)),
          )
          Text(
            text = myTier.incentiveHint,
            style = MaterialTheme.typography.bodySmall,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
          )
        }
      }
    }

    // Workspace Pulse Card
    item {
      Card(
        colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surface),
        border = BorderStroke(1.dp, crewColors.cardBorder),
        shape = MaterialTheme.shapes.large,
        modifier = Modifier.fillMaxWidth(),
      ) {
        Row(
          modifier = Modifier
            .fillMaxWidth()
            .padding(18.dp),
          horizontalArrangement = Arrangement.SpaceBetween,
          verticalAlignment = Alignment.CenterVertically,
        ) {
          Column(
            modifier = Modifier.weight(1f),
            verticalArrangement = Arrangement.spacedBy(6.dp),
          ) {
            RoleBadge(role = currentUserRole)
            Text(
              text = if (isLeader) "${workspace.name} Pulse" else "My Impact Pulse",
              style = MaterialTheme.typography.titleLarge,
              fontWeight = FontWeight.Bold,
            )
            Text(
              text = "$total total tasks • $overdueCount overdue",
              style = MaterialTheme.typography.bodySmall,
              color = if (overdueCount > 0) MaterialTheme.colorScheme.error else MaterialTheme.colorScheme.onSurfaceVariant,
            )
          }

          val primaryColor = MaterialTheme.colorScheme.primary
          val trackColor = MaterialTheme.colorScheme.surfaceVariant
          val tertiaryColor = MaterialTheme.colorScheme.tertiary
          Box(
            modifier = Modifier.size(86.dp),
            contentAlignment = Alignment.Center,
          ) {
            Canvas(modifier = Modifier.fillMaxSize()) {
              val stroke = Stroke(width = 10.dp.toPx(), cap = StrokeCap.Round)
              drawArc(
                color = trackColor,
                startAngle = -90f,
                sweepAngle = 360f,
                useCenter = false,
                style = stroke,
              )
              if (total > 0) {
                val activeSweep = ((inProgressCount + inReviewCount).toFloat() / total) * 360f
                val completeSweep = (completedCount.toFloat() / total) * 360f
                drawArc(
                  color = primaryColor,
                  startAngle = -90f,
                  sweepAngle = completeSweep + activeSweep,
                  useCenter = false,
                  style = stroke,
                )
                drawArc(
                  color = tertiaryColor,
                  startAngle = -90f,
                  sweepAngle = completeSweep,
                  useCenter = false,
                  style = stroke,
                )
              }
            }
            Column(horizontalAlignment = Alignment.CenterHorizontally) {
              Text(
                text = "$completionPct%",
                style = MaterialTheme.typography.titleMedium,
                fontWeight = FontWeight.Bold,
              )
              Text(
                text = "Done",
                style = MaterialTheme.typography.labelSmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
              )
            }
          }
        }
      }
    }

    item {
      Row(
        modifier = Modifier.fillMaxWidth(),
        horizontalArrangement = Arrangement.spacedBy(10.dp),
      ) {
        KpiCard(
          label = "Pending",
          value = (todoCount + inProgressCount).toString(),
          modifier = Modifier.weight(1f),
        )
        KpiCard(
          label = "Overdue",
          value = overdueCount.toString(),
          isError = overdueCount > 0,
          modifier = Modifier.weight(1f),
        )
        KpiCard(
          label = "In Review",
          value = inReviewCount.toString(),
          highlight = inReviewCount > 0,
          modifier = Modifier.weight(1f),
        )
      }
    }

    // Manager / Personal Breakdown Switcher (Associates only see their own tasks/clients, never teammates)
    item {
      Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
        Text(
          text = if (isLeader) "Manager Tracker & Leaderboard" else "My Task & Client Breakdown",
          style = MaterialTheme.typography.titleMedium,
          fontWeight = FontWeight.Bold,
        )
        SingleChoiceSegmentedButtonRow(modifier = Modifier.fillMaxWidth()) {
          val tabCount = if (isLeader) 3 else 2
          SegmentedButton(
            selected = trackerTab == 0,
            onClick = { trackerTab = 0 },
            shape = SegmentedButtonDefaults.itemShape(0, tabCount),
            modifier = Modifier.testTag("tracker_tab_task_type"),
          ) {
            Text("By Task")
          }
          if (isLeader) {
            SegmentedButton(
              selected = trackerTab == 1,
              onClick = { trackerTab = 1 },
              shape = SegmentedButtonDefaults.itemShape(1, tabCount),
              modifier = Modifier.testTag("tracker_tab_person"),
            ) {
              Text("By Person")
            }
          }
          SegmentedButton(
            selected = trackerTab == 2,
            onClick = { trackerTab = 2 },
            shape = SegmentedButtonDefaults.itemShape(if (isLeader) 2 else 1, tabCount),
            modifier = Modifier.testTag("tracker_tab_client"),
          ) {
            Text("By Client")
          }
        }
      }
    }

    val effectiveTab = if (!isLeader && trackerTab == 1) 0 else trackerTab
    when (effectiveTab) {
      0 -> {
        if (taskTitleSummaries.isEmpty()) {
          item {
            EmptyTrackerCard("No pending tasks right now — all filings and assignments are complete!")
          }
        } else {
          items(taskTitleSummaries, key = { it.title }) { group ->
            val isExpanded = expandedTaskTitle == group.title
            Card(
              onClick = {
                expandedTaskTitle = if (isExpanded) null else group.title
              },
              colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surface),
              border = BorderStroke(
                width = 1.dp,
                color = if (group.overdueCount > 0) MaterialTheme.colorScheme.error.copy(alpha = 0.5f)
                else crewColors.cardBorder,
              ),
              shape = MaterialTheme.shapes.medium,
              modifier = Modifier.fillMaxWidth(),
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
                  Column(modifier = Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(2.dp)) {
                    Text(
                      text = group.title,
                      style = MaterialTheme.typography.titleSmall,
                      fontWeight = FontWeight.Bold,
                    )
                    Text(
                      text = "${group.pendingTasks.size} pending • ${group.distinctAssignees} people • ${group.distinctClients} clients",
                      style = MaterialTheme.typography.bodySmall,
                      color = MaterialTheme.colorScheme.onSurfaceVariant,
                    )
                  }
                  Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                    if (group.overdueCount > 0) {
                      Surface(color = crewColors.urgentBg, shape = RoundedCornerShape(6.dp)) {
                        Text(
                          text = "${group.overdueCount} overdue",
                          style = MaterialTheme.typography.labelSmall,
                          color = crewColors.urgentFg,
                          modifier = Modifier.padding(horizontal = 6.dp, vertical = 3.dp),
                        )
                      }
                    }
                    Icon(
                      imageVector = if (isExpanded) Icons.Rounded.ExpandLess else Icons.Rounded.ExpandMore,
                      contentDescription = "Expand",
                    )
                  }
                }

                if (isExpanded) {
                  HorizontalDivider()
                  group.pendingTasks.forEach { task ->
                    Surface(
                      onClick = { onTaskClick(task) },
                      color = MaterialTheme.colorScheme.surfaceVariant.copy(alpha = 0.45f),
                      shape = MaterialTheme.shapes.small,
                      modifier = Modifier.fillMaxWidth(),
                    ) {
                      Row(
                        modifier = Modifier
                          .fillMaxWidth()
                          .padding(10.dp),
                        horizontalArrangement = Arrangement.SpaceBetween,
                        verticalAlignment = Alignment.CenterVertically,
                      ) {
                        Column(modifier = Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(2.dp)) {
                          Text(
                            text = task.clientName.ifBlank { "Internal / No Client" },
                            style = MaterialTheme.typography.bodyMedium,
                            fontWeight = FontWeight.SemiBold,
                          )
                          Text(
                            text = "With: ${task.assigneeName.ifBlank { "Unassigned" }}" +
                              (task.dueDateEpochMs?.let { " • Due ${formatShortDate(it)}" } ?: ""),
                            style = MaterialTheme.typography.labelSmall,
                            color = if (task.dueUrgency() == DueUrgency.OVERDUE) MaterialTheme.colorScheme.error
                            else MaterialTheme.colorScheme.onSurfaceVariant,
                          )
                        }
                        StatusBadge(status = task.taskStatus)
                      }
                    }
                  }
                }
              }
            }
          }
        }
      }

      1 -> {
        val rankedMembers = members.map { member ->
          val assigned = tasks.filter { it.assigneeUid == member.uid }
          val doneTasks = assigned.filter { it.taskStatus == TaskStatus.COMPLETED }
          val pendingTasks = assigned.filter { it.taskStatus != TaskStatus.COMPLETED }
          val memberPoints = doneTasks.sumOf { it.safePoints }
          Triple(member, pendingTasks, doneTasks to memberPoints)
        }.sortedByDescending { it.third.second }

        items(rankedMembers, key = { it.first.uid }) { (member, pendingTasks, donePair) ->
          val (doneTasks, memberPoints) = donePair
          val memberOverdue = pendingTasks.count { it.dueUrgency() == DueUrgency.OVERDUE }
          val tier = PerformanceTier.forPoints(memberPoints)
          val isExpanded = expandedMemberUid == member.uid

          Card(
            onClick = { expandedMemberUid = if (isExpanded) null else member.uid },
            colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surface),
            border = BorderStroke(1.dp, crewColors.cardBorder),
            shape = MaterialTheme.shapes.medium,
            modifier = Modifier.fillMaxWidth(),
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
                  horizontalArrangement = Arrangement.spacedBy(8.dp),
                ) {
                  Icon(Icons.Rounded.Person, contentDescription = null, tint = MaterialTheme.colorScheme.primary)
                  Column {
                    Text(
                      text = member.name,
                      style = MaterialTheme.typography.titleSmall,
                      fontWeight = FontWeight.SemiBold,
                    )
                    Text(
                      text = "${pendingTasks.size} pending" +
                        (if (memberOverdue > 0) " ($memberOverdue overdue)" else "") +
                        " • ${doneTasks.size} done",
                      style = MaterialTheme.typography.bodySmall,
                      color = if (memberOverdue > 0) MaterialTheme.colorScheme.error
                      else MaterialTheme.colorScheme.onSurfaceVariant,
                    )
                  }
                }
                Column(horizontalAlignment = Alignment.End, verticalArrangement = Arrangement.spacedBy(4.dp)) {
                  Surface(color = crewColors.syncedBg, shape = RoundedCornerShape(6.dp)) {
                    Text(
                      text = "$memberPoints pts • ${tier.label}",
                      style = MaterialTheme.typography.labelSmall,
                      fontWeight = FontWeight.Bold,
                      color = crewColors.syncedFg,
                      modifier = Modifier.padding(horizontal = 7.dp, vertical = 3.dp),
                    )
                  }
                  RoleBadge(role = member.role)
                }
              }

              if (isExpanded) {
                HorizontalDivider()
                if (pendingTasks.isEmpty()) {
                  Text(
                    text = "Zero pending tasks with ${member.name}.",
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                  )
                } else {
                  pendingTasks.forEach { task ->
                    Surface(
                      onClick = { onTaskClick(task) },
                      color = MaterialTheme.colorScheme.surfaceVariant.copy(alpha = 0.45f),
                      shape = MaterialTheme.shapes.small,
                      modifier = Modifier.fillMaxWidth(),
                    ) {
                      Row(
                        modifier = Modifier
                          .fillMaxWidth()
                          .padding(10.dp),
                        horizontalArrangement = Arrangement.SpaceBetween,
                        verticalAlignment = Alignment.CenterVertically,
                      ) {
                        Column(modifier = Modifier.weight(1f)) {
                          Text(
                            text = if (task.clientName.isNotBlank()) "${task.title} — ${task.clientName}" else task.title,
                            style = MaterialTheme.typography.bodyMedium,
                            fontWeight = FontWeight.Medium,
                          )
                          task.dueDateEpochMs?.let { due ->
                            Text(
                              text = "Due ${formatShortDate(due)}",
                              style = MaterialTheme.typography.labelSmall,
                              color = if (task.dueUrgency() == DueUrgency.OVERDUE) MaterialTheme.colorScheme.error
                              else MaterialTheme.colorScheme.onSurfaceVariant,
                            )
                          }
                        }
                        StatusBadge(status = task.taskStatus)
                      }
                    }
                  }
                  TextButton(onClick = { onFilterByPerson(member.uid) }) {
                    Text("View all ${member.name} tasks in Tasks board")
                  }
                }
              }
            }
          }
        }
      }

      2 -> {
        if (clientSummaries.isEmpty()) {
          item {
            EmptyTrackerCard("Link clients to tasks to see client-wise team assignments and pending counts.")
          }
        } else {
          items(clientSummaries, key = { it.clientKey }) { cSummary ->
            val isExpanded = expandedClientKey == cSummary.clientKey
            Card(
              onClick = { expandedClientKey = if (isExpanded) null else cSummary.clientKey },
              colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surface),
              border = BorderStroke(1.dp, crewColors.cardBorder),
              shape = MaterialTheme.shapes.medium,
              modifier = Modifier.fillMaxWidth(),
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
                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                  ) {
                    Icon(Icons.Rounded.Business, contentDescription = null, tint = MaterialTheme.colorScheme.primary)
                    Column {
                      Text(
                        text = cSummary.clientName,
                        style = MaterialTheme.typography.titleSmall,
                        fontWeight = FontWeight.Bold,
                      )
                      Text(
                        text = "${cSummary.pendingTasks.size} pending across ${cSummary.distinctAssignees} people • ${cSummary.completedCount} done",
                        style = MaterialTheme.typography.bodySmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                      )
                    }
                  }
                  if (cSummary.overdueCount > 0) {
                    Surface(color = crewColors.urgentBg, shape = RoundedCornerShape(6.dp)) {
                      Text(
                        text = "${cSummary.overdueCount} overdue",
                        style = MaterialTheme.typography.labelSmall,
                        color = crewColors.urgentFg,
                        modifier = Modifier.padding(horizontal = 6.dp, vertical = 3.dp),
                      )
                    }
                  }
                }

                if (isExpanded) {
                  HorizontalDivider()
                  if (cSummary.pendingTasks.isEmpty()) {
                    Text(
                      text = "All tasks for ${cSummary.clientName} are completed.",
                      style = MaterialTheme.typography.bodySmall,
                      color = MaterialTheme.colorScheme.onSurfaceVariant,
                    )
                  } else {
                    cSummary.pendingTasks.forEach { task ->
                      Surface(
                        onClick = { onTaskClick(task) },
                        color = MaterialTheme.colorScheme.surfaceVariant.copy(alpha = 0.45f),
                        shape = MaterialTheme.shapes.small,
                        modifier = Modifier.fillMaxWidth(),
                      ) {
                        Row(
                          modifier = Modifier
                            .fillMaxWidth()
                            .padding(10.dp),
                          horizontalArrangement = Arrangement.SpaceBetween,
                          verticalAlignment = Alignment.CenterVertically,
                        ) {
                          Column(modifier = Modifier.weight(1f)) {
                            Text(
                              text = task.title,
                              style = MaterialTheme.typography.bodyMedium,
                              fontWeight = FontWeight.Medium,
                            )
                            Text(
                              text = "Assigned to: ${task.assigneeName.ifBlank { "Unassigned" }}" +
                                (task.dueDateEpochMs?.let { " • Due ${formatShortDate(it)}" } ?: ""),
                              style = MaterialTheme.typography.labelSmall,
                              color = MaterialTheme.colorScheme.onSurfaceVariant,
                            )
                          }
                          StatusBadge(status = task.taskStatus)
                        }
                      }
                    }
                  }
                  TextButton(onClick = { onFilterByClient(cSummary.clientKey) }) {
                    Text("Filter ${cSummary.clientName} in Tasks board")
                  }
                }
              }
            }
          }
        }
      }
    }

    item {
      val (syncBg, syncFg, syncIcon) = when (syncStatus) {
        NetworkSyncStatus.SYNCED -> Triple(crewColors.syncedBg, crewColors.syncedFg, Icons.Rounded.CloudDone)
        NetworkSyncStatus.SYNCING -> Triple(crewColors.pendingBg, crewColors.pendingFg, Icons.Rounded.CloudUpload)
        NetworkSyncStatus.OFFLINE -> Triple(crewColors.offlineBg, crewColors.offlineFg, Icons.Rounded.CloudOff)
      }
      Card(
        colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surface),
        border = BorderStroke(1.dp, crewColors.cardBorder),
        shape = MaterialTheme.shapes.medium,
        modifier = Modifier.fillMaxWidth(),
      ) {
        Column(
          modifier = Modifier.padding(16.dp),
          verticalArrangement = Arrangement.spacedBy(8.dp),
        ) {
          Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.SpaceBetween,
            verticalAlignment = Alignment.CenterVertically,
          ) {
            Row(
              verticalAlignment = Alignment.CenterVertically,
              horizontalArrangement = Arrangement.spacedBy(8.dp),
            ) {
              Icon(Icons.Rounded.Storage, contentDescription = null, tint = MaterialTheme.colorScheme.primary)
              Text(
                text = "Offline Cache & Cloud Sync",
                style = MaterialTheme.typography.titleSmall,
                fontWeight = FontWeight.SemiBold,
              )
            }
            Surface(color = syncBg, shape = MaterialTheme.shapes.small) {
              Row(
                modifier = Modifier.padding(horizontal = 8.dp, vertical = 4.dp),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(4.dp),
              ) {
                Icon(syncIcon, contentDescription = null, tint = syncFg, modifier = Modifier.size(14.dp))
                Text(syncStatus.label, style = MaterialTheme.typography.labelSmall, color = syncFg)
              }
            }
          }
          Text(
            text = "100 MB on-device cache active. Pending local mutations: ${snapshot.pendingWriteCount}.",
            style = MaterialTheme.typography.bodySmall,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
          )
        }
      }
    }
  }
}

@Composable
private fun EmptyTrackerCard(message: String) {
  val crewColors = LocalCrewColors.current
  Card(
    colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surface),
    border = BorderStroke(1.dp, crewColors.cardBorder),
    shape = MaterialTheme.shapes.medium,
    modifier = Modifier.fillMaxWidth(),
  ) {
    Text(
      text = message,
      style = MaterialTheme.typography.bodyMedium,
      color = MaterialTheme.colorScheme.onSurfaceVariant,
      modifier = Modifier.padding(16.dp),
    )
  }
}

@Composable
private fun KpiCard(
  label: String,
  value: String,
  highlight: Boolean = false,
  isError: Boolean = false,
  modifier: Modifier = Modifier,
) {
  val crewColors = LocalCrewColors.current
  val bg = when {
    isError -> crewColors.urgentBg
    highlight -> crewColors.pendingBg
    else -> MaterialTheme.colorScheme.surface
  }
  val fg = when {
    isError -> crewColors.urgentFg
    highlight -> crewColors.pendingFg
    else -> MaterialTheme.colorScheme.onSurface
  }
  Card(
    colors = CardDefaults.cardColors(containerColor = bg),
    border = BorderStroke(
      1.dp,
      if (isError || highlight) fg.copy(alpha = 0.4f) else crewColors.cardBorder,
    ),
    shape = MaterialTheme.shapes.medium,
    modifier = modifier,
  ) {
    Column(
      modifier = Modifier.padding(14.dp),
      verticalArrangement = Arrangement.spacedBy(4.dp),
    ) {
      Text(
        text = value,
        style = MaterialTheme.typography.headlineSmall,
        fontWeight = FontWeight.Bold,
        color = fg,
      )
      Text(
        text = label,
        style = MaterialTheme.typography.labelMedium,
        color = if (isError || highlight) fg else MaterialTheme.colorScheme.onSurfaceVariant,
      )
    }
  }
}
