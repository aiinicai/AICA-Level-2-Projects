package com.example.ui.components

import androidx.compose.animation.animateColorAsState
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.Badge
import androidx.compose.material.icons.rounded.Business
import androidx.compose.material.icons.rounded.CalendarToday
import androidx.compose.material.icons.rounded.CheckCircle
import androidx.compose.material.icons.rounded.Close
import androidx.compose.material.icons.rounded.CloudDone
import androidx.compose.material.icons.rounded.CloudOff
import androidx.compose.material.icons.rounded.CloudUpload
import androidx.compose.material.icons.rounded.Construction
import androidx.compose.material.icons.rounded.EmojiEvents
import androidx.compose.material.icons.rounded.EventRepeat
import androidx.compose.material.icons.rounded.Flag
import androidx.compose.material.icons.rounded.HourglassTop
import androidx.compose.material.icons.rounded.NotificationsActive
import androidx.compose.material.icons.rounded.Person
import androidx.compose.material.icons.rounded.RateReview
import androidx.compose.material.icons.rounded.Search
import androidx.compose.material.icons.rounded.SupervisorAccount
import androidx.compose.material.icons.rounded.WarningAmber
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.Icon
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.minimumInteractiveComponentSize
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import com.example.model.CrewTask
import com.example.model.DueUrgency
import com.example.model.NetworkSyncStatus
import com.example.model.TaskFrequency
import com.example.model.TaskPriority
import com.example.model.TaskStatus
import com.example.model.UserRole
import com.example.ui.theme.LocalCrewColors
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

@Composable
fun SyncStatusPill(
  status: NetworkSyncStatus,
  pendingCount: Int,
  modifier: Modifier = Modifier,
) {
  val crewColors = LocalCrewColors.current
  val targetBg: Color
  val targetFg: Color
  val icon: ImageVector
  val label: String

  when (status) {
    NetworkSyncStatus.SYNCED -> {
      targetBg = crewColors.syncedBg
      targetFg = crewColors.syncedFg
      icon = Icons.Rounded.CloudDone
      label = "Synced"
    }
    NetworkSyncStatus.SYNCING -> {
      targetBg = crewColors.pendingBg
      targetFg = crewColors.pendingFg
      icon = Icons.Rounded.CloudUpload
      label = if (pendingCount > 0) "Syncing ($pendingCount)" else "Pending Sync"
    }
    NetworkSyncStatus.OFFLINE -> {
      targetBg = crewColors.offlineBg
      targetFg = crewColors.offlineFg
      icon = Icons.Rounded.CloudOff
      label = if (pendingCount > 0) "Offline • $pendingCount queued" else "Offline Cache"
    }
  }

  val bg by animateColorAsState(targetBg, label = "syncBg")
  val fg by animateColorAsState(targetFg, label = "syncFg")

  Surface(
    modifier = modifier.testTag("sync_status_pill"),
    color = bg,
    shape = RoundedCornerShape(999.dp),
  ) {
    Row(
      modifier = Modifier.padding(horizontal = 10.dp, vertical = 6.dp),
      verticalAlignment = Alignment.CenterVertically,
      horizontalArrangement = Arrangement.spacedBy(6.dp),
    ) {
      Icon(
        imageVector = icon,
        contentDescription = label,
        tint = fg,
        modifier = Modifier.size(15.dp),
      )
      Text(
        text = label,
        style = MaterialTheme.typography.labelSmall,
        color = fg,
        maxLines = 1,
      )
    }
  }
}

@Composable
fun CompactSearchBar(
  query: String,
  onQueryChange: (String) -> Unit,
  placeholder: String = "Search anything",
  testTag: String = "compact_search_input",
  modifier: Modifier = Modifier,
) {
  Surface(
    color = MaterialTheme.colorScheme.surface,
    shape = RoundedCornerShape(12.dp),
    border = BorderStroke(1.dp, MaterialTheme.colorScheme.outline.copy(alpha = 0.45f)),
    modifier = modifier
      .fillMaxWidth()
      .height(42.dp),
  ) {
    Row(
      modifier = Modifier
        .fillMaxSize()
        .padding(horizontal = 12.dp),
      verticalAlignment = Alignment.CenterVertically,
      horizontalArrangement = Arrangement.spacedBy(8.dp),
    ) {
      Icon(
        imageVector = Icons.Rounded.Search,
        contentDescription = null,
        tint = MaterialTheme.colorScheme.onSurfaceVariant,
        modifier = Modifier.size(18.dp),
      )
      Box(
        modifier = Modifier.weight(1f),
        contentAlignment = Alignment.CenterStart,
      ) {
        if (query.isEmpty()) {
          Text(
            text = placeholder,
            style = MaterialTheme.typography.bodyMedium,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
            maxLines = 1,
            overflow = TextOverflow.Ellipsis,
          )
        }
        BasicTextField(
          value = query,
          onValueChange = onQueryChange,
          singleLine = true,
          textStyle = MaterialTheme.typography.bodyMedium.copy(
            color = MaterialTheme.colorScheme.onSurface,
          ),
          cursorBrush = SolidColor(MaterialTheme.colorScheme.primary),
          modifier = Modifier
            .fillMaxWidth()
            .testTag(testTag),
        )
      }
      if (query.isNotEmpty()) {
        Box(
          modifier = Modifier
            .minimumInteractiveComponentSize()
            .size(28.dp)
            .clip(CircleShape)
            .clickable { onQueryChange("") },
          contentAlignment = Alignment.Center,
        ) {
          Icon(
            imageVector = Icons.Rounded.Close,
            contentDescription = "Clear search",
            tint = MaterialTheme.colorScheme.onSurfaceVariant,
            modifier = Modifier.size(16.dp),
          )
        }
      }
    }
  }
}

@Composable
fun RoleBadge(
  role: UserRole,
  modifier: Modifier = Modifier,
) {
  val crewColors = LocalCrewColors.current
  val (bg, fg, icon) = when (role) {
    UserRole.MANAGER -> Triple(crewColors.adminBg, crewColors.adminFg, Icons.Rounded.SupervisorAccount)
    UserRole.ASSOCIATE -> Triple(crewColors.workerBg, crewColors.workerFg, Icons.Rounded.Badge)
  }

  Surface(
    modifier = modifier,
    color = bg,
    shape = RoundedCornerShape(8.dp),
  ) {
    Row(
      modifier = Modifier.padding(horizontal = 8.dp, vertical = 4.dp),
      verticalAlignment = Alignment.CenterVertically,
      horizontalArrangement = Arrangement.spacedBy(4.dp),
    ) {
      Icon(
        imageVector = icon,
        contentDescription = role.label,
        tint = fg,
        modifier = Modifier.size(13.dp),
      )
      Text(
        text = role.label,
        style = MaterialTheme.typography.labelMedium,
        fontWeight = FontWeight.SemiBold,
        color = fg,
      )
    }
  }
}

@Composable
fun PriorityBadge(
  priority: TaskPriority,
  modifier: Modifier = Modifier,
) {
  val crewColors = LocalCrewColors.current
  val (bg, fg) = when (priority) {
    TaskPriority.URGENT -> crewColors.urgentBg to crewColors.urgentFg
    TaskPriority.HIGH -> crewColors.pendingBg to crewColors.pendingFg
    TaskPriority.MEDIUM -> MaterialTheme.colorScheme.primaryContainer to MaterialTheme.colorScheme.onPrimaryContainer
    TaskPriority.LOW -> MaterialTheme.colorScheme.surfaceVariant to MaterialTheme.colorScheme.onSurfaceVariant
  }

  Surface(
    modifier = modifier,
    color = bg,
    shape = RoundedCornerShape(6.dp),
  ) {
    Row(
      modifier = Modifier.padding(horizontal = 7.dp, vertical = 3.dp),
      verticalAlignment = Alignment.CenterVertically,
      horizontalArrangement = Arrangement.spacedBy(3.dp),
    ) {
      Icon(
        imageVector = Icons.Rounded.Flag,
        contentDescription = priority.label,
        tint = fg,
        modifier = Modifier.size(12.dp),
      )
      Text(
        text = priority.label,
        style = MaterialTheme.typography.labelSmall,
        color = fg,
      )
    }
  }
}

@Composable
fun StatusBadge(
  status: TaskStatus,
  modifier: Modifier = Modifier,
) {
  val crewColors = LocalCrewColors.current
  val (bg, fg, icon) = when (status) {
    TaskStatus.TODO -> Triple(
      MaterialTheme.colorScheme.surfaceVariant,
      MaterialTheme.colorScheme.onSurfaceVariant,
      Icons.Rounded.HourglassTop,
    )
    TaskStatus.IN_PROGRESS -> Triple(
      MaterialTheme.colorScheme.primaryContainer,
      MaterialTheme.colorScheme.onPrimaryContainer,
      Icons.Rounded.Construction,
    )
    TaskStatus.IN_REVIEW -> Triple(
      crewColors.pendingBg,
      crewColors.pendingFg,
      Icons.Rounded.RateReview,
    )
    TaskStatus.COMPLETED -> Triple(
      crewColors.syncedBg,
      crewColors.syncedFg,
      Icons.Rounded.CheckCircle,
    )
  }

  Surface(
    modifier = modifier,
    color = bg,
    shape = RoundedCornerShape(6.dp),
  ) {
    Row(
      modifier = Modifier.padding(horizontal = 8.dp, vertical = 4.dp),
      verticalAlignment = Alignment.CenterVertically,
      horizontalArrangement = Arrangement.spacedBy(4.dp),
    ) {
      Icon(
        imageVector = icon,
        contentDescription = status.label,
        tint = fg,
        modifier = Modifier.size(13.dp),
      )
      Text(
        text = status.label,
        style = MaterialTheme.typography.labelMedium,
        fontWeight = FontWeight.SemiBold,
        color = fg,
      )
    }
  }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
fun TaskCard(
  task: CrewTask,
  currentUserId: String,
  onClick: () -> Unit,
  modifier: Modifier = Modifier,
) {
  val crewColors = LocalCrewColors.current
  val isAssignedToMe = task.assigneeUid == currentUserId
  val dueText = task.dueDateEpochMs?.let { formatShortDate(it) }
  val urgency = task.dueUrgency()

  Card(
    onClick = onClick,
    modifier = modifier
      .fillMaxWidth()
      .testTag("task_card_${task.id}"),
    shape = MaterialTheme.shapes.medium,
    colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surface),
    border = BorderStroke(
      width = when {
        urgency == DueUrgency.OVERDUE -> 1.5.dp
        isAssignedToMe && task.taskStatus != TaskStatus.COMPLETED -> 1.5.dp
        else -> 1.dp
      },
      color = when {
        urgency == DueUrgency.OVERDUE -> MaterialTheme.colorScheme.error.copy(alpha = 0.65f)
        isAssignedToMe && task.taskStatus != TaskStatus.COMPLETED -> MaterialTheme.colorScheme.primary.copy(alpha = 0.45f)
        else -> crewColors.cardBorder
      },
    ),
    elevation = CardDefaults.cardElevation(defaultElevation = 1.dp),
  ) {
    Column(
      modifier = Modifier.padding(16.dp),
      verticalArrangement = Arrangement.spacedBy(10.dp),
    ) {
      Row(
        modifier = Modifier.fillMaxWidth(),
        horizontalArrangement = Arrangement.SpaceBetween,
        verticalAlignment = Alignment.Top,
      ) {
        FlowRow(
          modifier = Modifier.weight(1f),
          horizontalArrangement = Arrangement.spacedBy(6.dp),
          verticalArrangement = Arrangement.spacedBy(6.dp),
        ) {
          PriorityBadge(priority = task.taskPriority)
          if (task.clientName.isNotBlank()) {
            Surface(
              color = MaterialTheme.colorScheme.secondaryContainer,
              shape = RoundedCornerShape(6.dp),
            ) {
              Row(
                modifier = Modifier.padding(horizontal = 7.dp, vertical = 3.dp),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(4.dp),
              ) {
                Icon(
                  imageVector = Icons.Rounded.Business,
                  contentDescription = "Client",
                  tint = MaterialTheme.colorScheme.onSecondaryContainer,
                  modifier = Modifier.size(12.dp),
                )
                Text(
                  text = task.clientName,
                  style = MaterialTheme.typography.labelSmall,
                  color = MaterialTheme.colorScheme.onSecondaryContainer,
                  maxLines = 1,
                )
              }
            }
          }
          if (task.taskFrequency == TaskFrequency.REPEATING) {
            Surface(
              color = if (task.repeatActive) MaterialTheme.colorScheme.tertiaryContainer
              else MaterialTheme.colorScheme.surfaceVariant,
              shape = RoundedCornerShape(6.dp),
            ) {
              Row(
                modifier = Modifier.padding(horizontal = 7.dp, vertical = 3.dp),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(3.dp),
              ) {
                Icon(
                  imageVector = Icons.Rounded.EventRepeat,
                  contentDescription = "Repeating",
                  tint = if (task.repeatActive) MaterialTheme.colorScheme.onTertiaryContainer
                  else MaterialTheme.colorScheme.onSurfaceVariant,
                  modifier = Modifier.size(12.dp),
                )
                Text(
                  text = if (task.repeatActive) task.taskRepeatInterval.shortLabel else "Series Cancelled",
                  style = MaterialTheme.typography.labelSmall,
                  color = if (task.repeatActive) MaterialTheme.colorScheme.onTertiaryContainer
                  else MaterialTheme.colorScheme.onSurfaceVariant,
                )
              }
            }
          }
          Surface(
            color = MaterialTheme.colorScheme.surfaceVariant,
            shape = RoundedCornerShape(6.dp),
          ) {
            Text(
              text = task.category,
              style = MaterialTheme.typography.labelSmall,
              color = MaterialTheme.colorScheme.onSurfaceVariant,
              modifier = Modifier.padding(horizontal = 7.dp, vertical = 3.dp),
            )
          }
          if (task.safePoints > 0 && task.taskStatus == TaskStatus.COMPLETED) {
            Surface(
              color = crewColors.syncedBg,
              shape = RoundedCornerShape(6.dp),
            ) {
              Row(
                modifier = Modifier.padding(horizontal = 6.dp, vertical = 3.dp),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(3.dp),
              ) {
                Icon(
                  imageVector = Icons.Rounded.EmojiEvents,
                  contentDescription = "Points earned",
                  tint = crewColors.syncedFg,
                  modifier = Modifier.size(11.dp),
                )
                Text(
                  text = "+${task.safePoints} pts",
                  style = MaterialTheme.typography.labelSmall,
                  fontWeight = FontWeight.SemiBold,
                  color = crewColors.syncedFg,
                )
              }
            }
          }
          if (task.hasPendingSync) {
            Surface(
              color = crewColors.pendingBg,
              shape = RoundedCornerShape(6.dp),
            ) {
              Row(
                modifier = Modifier.padding(horizontal = 6.dp, vertical = 3.dp),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(3.dp),
              ) {
                Icon(
                  imageVector = Icons.Rounded.CloudUpload,
                  contentDescription = "Pending cloud sync",
                  tint = crewColors.pendingFg,
                  modifier = Modifier.size(11.dp),
                )
                Text(
                  text = "Queued",
                  style = MaterialTheme.typography.labelSmall,
                  color = crewColors.pendingFg,
                )
              }
            }
          }
        }
        StatusBadge(status = task.taskStatus, modifier = Modifier.padding(start = 8.dp))
      }

      Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
        Text(
          text = task.title,
          style = MaterialTheme.typography.titleMedium,
          color = MaterialTheme.colorScheme.onSurface,
          maxLines = 2,
          overflow = TextOverflow.Ellipsis,
        )
        if (task.description.isNotBlank()) {
          Text(
            text = task.description,
            style = MaterialTheme.typography.bodyMedium,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
            maxLines = 2,
            overflow = TextOverflow.Ellipsis,
          )
        }
      }

      if (task.safeProgress > 0 || task.taskStatus == TaskStatus.IN_PROGRESS || task.taskStatus == TaskStatus.IN_REVIEW) {
        Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
          Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.SpaceBetween,
          ) {
            Text(
              text = "Execution progress",
              style = MaterialTheme.typography.bodySmall,
              color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
            Text(
              text = "${task.safeProgress}%",
              style = MaterialTheme.typography.labelSmall,
              color = MaterialTheme.colorScheme.primary,
            )
          }
          LinearProgressIndicator(
            progress = { task.safeProgress / 100f },
            modifier = Modifier
              .fillMaxWidth()
              .height(6.dp)
              .clip(RoundedCornerShape(999.dp)),
            trackColor = MaterialTheme.colorScheme.surfaceVariant,
          )
        }
      }

      Row(
        modifier = Modifier.fillMaxWidth(),
        horizontalArrangement = Arrangement.SpaceBetween,
        verticalAlignment = Alignment.CenterVertically,
      ) {
        Row(
          modifier = Modifier.weight(1f).padding(end = 8.dp),
          verticalAlignment = Alignment.CenterVertically,
          horizontalArrangement = Arrangement.spacedBy(6.dp),
        ) {
          Box(
            modifier = Modifier
              .size(24.dp)
              .clip(CircleShape)
              .background(
                if (isAssignedToMe) MaterialTheme.colorScheme.primaryContainer
                else MaterialTheme.colorScheme.surfaceVariant
              ),
            contentAlignment = Alignment.Center,
          ) {
            Icon(
              imageVector = Icons.Rounded.Person,
              contentDescription = null,
              tint = if (isAssignedToMe) MaterialTheme.colorScheme.onPrimaryContainer
              else MaterialTheme.colorScheme.onSurfaceVariant,
              modifier = Modifier.size(14.dp),
            )
          }
          val assigneeLabel = when {
            isAssignedToMe -> "Assigned to You"
            task.assigneeName.isNotBlank() -> task.assigneeName
            else -> "Unassigned"
          }
          val assignerSuffix = when {
            task.createdByName.isBlank() -> ""
            task.createdByUid == currentUserId && !isAssignedToMe -> " • by You"
            task.createdByUid != currentUserId -> " • by ${task.createdByName}"
            else -> ""
          }
          Text(
            text = "$assigneeLabel$assignerSuffix",
            style = MaterialTheme.typography.bodySmall,
            fontWeight = if (isAssignedToMe) FontWeight.SemiBold else FontWeight.Normal,
            color = if (isAssignedToMe) MaterialTheme.colorScheme.primary
            else MaterialTheme.colorScheme.onSurfaceVariant,
            maxLines = 1,
            overflow = TextOverflow.Ellipsis,
          )
        }

        if (dueText != null) {
          val dueBg = when (urgency) {
            DueUrgency.OVERDUE -> crewColors.urgentBg
            DueUrgency.DUE_TODAY -> crewColors.pendingBg
            else -> Color.Transparent
          }
          val dueFg = when (urgency) {
            DueUrgency.OVERDUE -> crewColors.urgentFg
            DueUrgency.DUE_TODAY -> crewColors.pendingFg
            else -> MaterialTheme.colorScheme.onSurfaceVariant
          }
          Surface(
            color = dueBg,
            shape = RoundedCornerShape(6.dp),
          ) {
            Row(
              modifier = Modifier.padding(
                horizontal = if (dueBg == Color.Transparent) 0.dp else 7.dp,
                vertical = if (dueBg == Color.Transparent) 0.dp else 3.dp,
              ),
              verticalAlignment = Alignment.CenterVertically,
              horizontalArrangement = Arrangement.spacedBy(4.dp),
            ) {
              Icon(
                imageVector = when (urgency) {
                  DueUrgency.OVERDUE -> Icons.Rounded.WarningAmber
                  DueUrgency.DUE_TODAY -> Icons.Rounded.NotificationsActive
                  else -> Icons.Rounded.CalendarToday
                },
                contentDescription = urgency.label,
                tint = dueFg,
                modifier = Modifier.size(13.dp),
              )
              Text(
                text = when (urgency) {
                  DueUrgency.OVERDUE -> "Overdue • $dueText"
                  DueUrgency.DUE_TODAY -> "Today • $dueText"
                  else -> dueText
                },
                style = MaterialTheme.typography.labelSmall,
                color = dueFg,
              )
            }
          }
        }
      }
    }
  }
}

fun formatShortDate(epochMs: Long): String {
  val formatter = SimpleDateFormat("MMM d", Locale.getDefault())
  return formatter.format(Date(epochMs))
}

fun formatDateTime(epochMs: Long): String {
  val formatter = SimpleDateFormat("MMM d, h:mm a", Locale.getDefault())
  return formatter.format(Date(epochMs))
}
