package com.example.model

import androidx.annotation.Keep
import com.google.firebase.Timestamp
import com.google.firebase.firestore.DocumentId
import com.google.firebase.firestore.Exclude
import com.google.firebase.firestore.IgnoreExtraProperties
import com.google.firebase.firestore.ServerTimestamp
import java.util.Calendar

enum class UserRole(val label: String, val description: String) {
  MANAGER(
    "Manager",
    "Team Lead • manage members, clients, tasks, approvals & points",
  ),
  ASSOCIATE(
    "Associate",
    "Handle assigned client tasks, log progress, submit for review & earn points",
  );

  companion object {
    fun fromRaw(raw: String?): UserRole = when (raw?.uppercase()) {
      "ADMIN", "SUPERVISOR", "MANAGER", "TEAM_LEAD" -> MANAGER
      "WORKER", "ASSOCIATE" -> ASSOCIATE
      else -> ASSOCIATE
    }
  }
}

enum class TaskStatus(val label: String) {
  TODO("To Do"),
  IN_PROGRESS("In Progress"),
  IN_REVIEW("In Review"),
  COMPLETED("Completed");

  companion object {
    fun fromRaw(raw: String?): TaskStatus =
      entries.firstOrNull { it.name == raw } ?: TODO
  }
}

enum class TaskPriority(val label: String, val weight: Int, val basePoints: Int) {
  URGENT("Urgent", 4, 25),
  HIGH("High", 3, 20),
  MEDIUM("Medium", 2, 15),
  LOW("Low", 1, 10);

  companion object {
    fun fromRaw(raw: String?): TaskPriority =
      entries.firstOrNull { it.name == raw } ?: MEDIUM
  }
}

enum class TaskFrequency(val label: String) {
  ONE_TIME("One-Time"),
  REPEATING("Repeating");

  companion object {
    fun fromRaw(raw: String?): TaskFrequency =
      entries.firstOrNull { it.name == raw } ?: ONE_TIME
  }
}

enum class RepeatInterval(val label: String, val shortLabel: String) {
  WEEKLY("Weekly", "Weekly"),
  MONTHLY("Monthly", "Monthly"),
  QUARTERLY("Quarterly", "Quarterly"),
  YEARLY("Yearly", "Yearly");

  companion object {
    fun fromRaw(raw: String?): RepeatInterval =
      entries.firstOrNull { it.name == raw } ?: MONTHLY
  }
}

enum class CompletionTimeliness(val label: String) {
  NONE("Pending"),
  EARLY("Before Time"),
  ON_TIME("On Time"),
  LATE("After Due Date"),
  COMPLETED("Completed");

  companion object {
    fun fromRaw(raw: String?): CompletionTimeliness =
      entries.firstOrNull { it.name == raw } ?: NONE
  }
}

enum class DueUrgency(val label: String) {
  OVERDUE("Overdue"),
  DUE_TODAY("Due Today"),
  UPCOMING("Upcoming"),
  NONE("No Deadline"),
}

enum class NetworkSyncStatus(val label: String) {
  SYNCED("Cloud Synced"),
  SYNCING("Pending Sync"),
  OFFLINE("Offline Cache"),
}

enum class PerformanceTier(
  val label: String,
  val minPoints: Int,
  val nextThreshold: Int?,
  val incentiveHint: String,
) {
  BRONZE("Bronze", 0, 150, "Baseline performance — keep completing tasks on time to unlock incentives"),
  SILVER("Silver", 150, 300, "Eligible for 5% quarterly incentive & recognition"),
  GOLD("Gold", 300, 500, "Eligible for 10% performance bonus + priority appraisal rating"),
  PLATINUM("Platinum", 500, null, "Top 15%+ bonus tier, spot awards & fast-track appraisal");

  companion object {
    fun forPoints(points: Int): PerformanceTier = when {
      points >= 500 -> PLATINUM
      points >= 300 -> GOLD
      points >= 150 -> SILVER
      else -> BRONZE
    }
  }
}

data class PointsEvaluation(
  val points: Int,
  val timeliness: CompletionTimeliness,
)

object PointsCalculator {
  private const val EARLY_THRESHOLD_MS = 24L * 60L * 60L * 1000L

  fun evaluate(
    priority: TaskPriority,
    frequency: TaskFrequency,
    dueDateEpochMs: Long?,
    effectiveCompletionMs: Long,
  ): PointsEvaluation {
    val base = priority.basePoints
    if (dueDateEpochMs == null) {
      val repeatBonus = if (frequency == TaskFrequency.REPEATING) 5 else 0
      return PointsEvaluation(points = base + 5 + repeatBonus, timeliness = CompletionTimeliness.COMPLETED)
    }

    val (_, dueDayEnd) = todayBoundsMs(dueDateEpochMs)
    val earlyCutoff = dueDayEnd - EARLY_THRESHOLD_MS

    return when {
      effectiveCompletionMs <= earlyCutoff -> {
        val repeatBonus = if (frequency == TaskFrequency.REPEATING) 5 else 0
        PointsEvaluation(points = base + 15 + repeatBonus, timeliness = CompletionTimeliness.EARLY)
      }
      effectiveCompletionMs <= dueDayEnd -> {
        val repeatBonus = if (frequency == TaskFrequency.REPEATING) 5 else 0
        PointsEvaluation(points = base + 10 + repeatBonus, timeliness = CompletionTimeliness.ON_TIME)
      }
      else -> {
        PointsEvaluation(points = (base / 2).coerceAtLeast(5), timeliness = CompletionTimeliness.LATE)
      }
    }
  }
}

data class TaskActivityEntry(
  val atEpochMs: Long,
  val actorName: String,
  val action: String,
)

sealed interface UiState<out T> {
  data object Loading : UiState<Nothing>
  data class Success<T>(val data: T) : UiState<T>
  data class Error(val message: String) : UiState<Nothing>
}

@Keep
@IgnoreExtraProperties
data class UserProfile(
  @DocumentId val id: String = "",
  val userId: String = "",
  val displayName: String = "",
  val email: String = "",
  val activeWorkspaceId: String? = null,
  @ServerTimestamp val createdAt: Timestamp? = null,
  @ServerTimestamp val updatedAt: Timestamp? = null,
)

@Keep
@IgnoreExtraProperties
data class WorkspaceMember(
  val uid: String = "",
  val name: String = "",
  val role: UserRole = UserRole.ASSOCIATE,
  val department: String = "",
  val isOwner: Boolean = false,
) {
  @get:Exclude
  val displayDepartment: String
    get() {
      val trimmed = department.trim()
      val isLegacyLabel = trimmed.isBlank() ||
        trimmed.equals("Field Crew", ignoreCase = true) ||
        trimmed.equals("Field Technician", ignoreCase = true) ||
        trimmed.equals("Crew Member", ignoreCase = true) ||
        trimmed.equals("Crew", ignoreCase = true) ||
        trimmed.equals("Worker", ignoreCase = true)
      return if (isLegacyLabel) {
        if (role == UserRole.MANAGER) "Team Lead" else "Associate"
      } else {
        trimmed
      }
    }
}

@Keep
@IgnoreExtraProperties
data class Workspace(
  @DocumentId val id: String = "",
  val name: String = "",
  val inviteCode: String = "",
  val ownerId: String = "",
  val memberUids: List<String> = emptyList(),
  val adminUids: List<String> = emptyList(),
  val supervisorUids: List<String> = emptyList(),
  val memberDirectory: Map<String, Map<String, Any>> = emptyMap(),
  @ServerTimestamp val createdAt: Timestamp? = null,
  @ServerTimestamp val updatedAt: Timestamp? = null,
  @get:Exclude val hasPendingSync: Boolean = false,
) {
  fun roleForUser(uid: String): UserRole {
    if (uid in adminUids || uid in supervisorUids || uid == ownerId) return UserRole.MANAGER
    val dirRole = (memberDirectory[uid]?.get("role") as? String)
    return UserRole.fromRaw(dirRole)
  }

  fun membersList(): List<WorkspaceMember> {
    val result = mutableListOf<WorkspaceMember>()
    memberUids.forEach { uid ->
      val entry = memberDirectory[uid]
      val name = (entry?.get("name") as? String)?.takeIf { it.isNotBlank() } ?: "Team Member"
      val dept = (entry?.get("dept") as? String) ?: ""
      val role = roleForUser(uid)
      result.add(
        WorkspaceMember(
          uid = uid,
          name = name,
          role = role,
          department = dept,
          isOwner = uid == ownerId,
        )
      )
    }
    return result.sortedWith(
      compareBy<WorkspaceMember> {
        when (it.role) {
          UserRole.MANAGER -> 0
          UserRole.ASSOCIATE -> 1
        }
      }.thenBy { it.name.lowercase() }
    )
  }
}

@Keep
@IgnoreExtraProperties
data class WorkspaceClient(
  @DocumentId val id: String = "",
  val workspaceId: String = "",
  val name: String = "",
  val referenceCode: String = "",
  val contactNote: String = "",
  val approved: Boolean = true,
  val assignedMemberUids: List<String> = emptyList(),
  val createdByUid: String = "",
  val visibleToUids: List<String> = emptyList(),
  @ServerTimestamp val createdAt: Timestamp? = null,
  @ServerTimestamp val updatedAt: Timestamp? = null,
  @get:Exclude val hasPendingSync: Boolean = false,
)

@Keep
@IgnoreExtraProperties
data class CrewTask(
  @DocumentId val id: String = "",
  val workspaceId: String = "",
  val title: String = "",
  val description: String = "",
  val category: String = "Operations",
  val priority: String = TaskPriority.MEDIUM.name,
  val status: String = TaskStatus.TODO.name,
  val progressPercent: Long = 0L,
  val assigneeUid: String = "",
  val assigneeName: String = "",
  val createdByUid: String = "",
  val createdByName: String = "",
  val workerNote: String = "",
  val reviewNote: String = "",
  val dueDateEpochMs: Long? = null,
  val cycleStartEpochMs: Long? = null,
  val clientId: String = "",
  val clientName: String = "",
  val frequency: String = TaskFrequency.ONE_TIME.name,
  val repeatInterval: String = RepeatInterval.MONTHLY.name,
  val repeatActive: Boolean = true,
  val seriesId: String = "",
  val assignedAtEpochMs: Long? = null,
  val startedAtEpochMs: Long? = null,
  val submittedAtEpochMs: Long? = null,
  val completedAtEpochMs: Long? = null,
  val pointsAwarded: Long = 0L,
  val completionTimeliness: String = CompletionTimeliness.NONE.name,
  val activityLog: List<Map<String, Any>> = emptyList(),
  val visibleToUids: List<String> = emptyList(),
  @ServerTimestamp val createdAt: Timestamp? = null,
  @ServerTimestamp val updatedAt: Timestamp? = null,
  @get:Exclude val hasPendingSync: Boolean = false,
) {
  val taskStatus: TaskStatus
    get() = TaskStatus.fromRaw(status)

  val taskPriority: TaskPriority
    get() = TaskPriority.fromRaw(priority)

  val taskFrequency: TaskFrequency
    get() = TaskFrequency.fromRaw(frequency)

  val taskRepeatInterval: RepeatInterval
    get() = RepeatInterval.fromRaw(repeatInterval)

  val timeliness: CompletionTimeliness
    get() = CompletionTimeliness.fromRaw(completionTimeliness)

  val safeProgress: Int
    get() = progressPercent.toInt().coerceIn(0, 100)

  val safePoints: Int
    get() = pointsAwarded.toInt().coerceAtLeast(0)

  fun isFutureCycle(nowMs: Long = System.currentTimeMillis()): Boolean {
    if (taskFrequency != TaskFrequency.REPEATING || taskStatus != TaskStatus.TODO) return false
    val startMs = cycleStartEpochMs ?: return false
    return nowMs < startMs
  }

  fun parsedActivityLog(): List<TaskActivityEntry> {
    return activityLog.mapNotNull { entry ->
      val at = (entry["at"] as? Number)?.toLong() ?: return@mapNotNull null
      val actor = (entry["actor"] as? String).orEmpty().ifBlank { "System" }
      val action = (entry["action"] as? String).orEmpty().ifBlank { return@mapNotNull null }
      TaskActivityEntry(atEpochMs = at, actorName = actor, action = action)
    }.sortedByDescending { it.atEpochMs }
  }

  fun dueUrgency(nowMs: Long = System.currentTimeMillis()): DueUrgency {
    if (taskStatus == TaskStatus.COMPLETED || isFutureCycle(nowMs)) return DueUrgency.NONE
    val due = dueDateEpochMs ?: return DueUrgency.NONE
    val (startOfToday, endOfToday) = todayBoundsMs(nowMs)
    return when {
      due < startOfToday -> DueUrgency.OVERDUE
      due <= endOfToday -> DueUrgency.DUE_TODAY
      else -> DueUrgency.UPCOMING
    }
  }
}

fun nextCycleWindowMs(
  currentDueMs: Long?,
  interval: RepeatInterval,
  nowMs: Long = System.currentTimeMillis(),
): Pair<Long, Long> {
  val baseMs = currentDueMs ?: endOfDayMs(0, nowMs)
  val dueCal = Calendar.getInstance().apply {
    timeInMillis = baseMs
    when (interval) {
      RepeatInterval.WEEKLY -> add(Calendar.WEEK_OF_YEAR, 1)
      RepeatInterval.MONTHLY -> add(Calendar.MONTH, 1)
      RepeatInterval.QUARTERLY -> add(Calendar.MONTH, 3)
      RepeatInterval.YEARLY -> add(Calendar.YEAR, 1)
    }
    set(Calendar.HOUR_OF_DAY, 23)
    set(Calendar.MINUTE, 59)
    set(Calendar.SECOND, 59)
    set(Calendar.MILLISECOND, 0)
  }

  val startCal = Calendar.getInstance().apply {
    timeInMillis = dueCal.timeInMillis
    set(Calendar.HOUR_OF_DAY, 0)
    set(Calendar.MINUTE, 0)
    set(Calendar.SECOND, 0)
    set(Calendar.MILLISECOND, 0)
    when (interval) {
      RepeatInterval.WEEKLY -> {
        val currentDayEnd = todayBoundsMs(baseMs).second + 1L
        set(Calendar.DAY_OF_WEEK, firstDayOfWeek)
        if (timeInMillis < currentDayEnd) {
          timeInMillis = currentDayEnd
        }
      }
      RepeatInterval.MONTHLY -> {
        set(Calendar.DAY_OF_MONTH, 1)
      }
      RepeatInterval.QUARTERLY -> {
        val qMonth = (get(Calendar.MONTH) / 3) * 3
        set(Calendar.MONTH, qMonth)
        set(Calendar.DAY_OF_MONTH, 1)
      }
      RepeatInterval.YEARLY -> {
        set(Calendar.MONTH, Calendar.JANUARY)
        set(Calendar.DAY_OF_MONTH, 1)
      }
    }
  }
  return startCal.timeInMillis to dueCal.timeInMillis
}

fun nextRecurrenceDueMs(currentDueMs: Long?, interval: RepeatInterval, nowMs: Long = System.currentTimeMillis()): Long {
  return nextCycleWindowMs(currentDueMs, interval, nowMs).second
}

fun todayBoundsMs(nowMs: Long = System.currentTimeMillis()): Pair<Long, Long> {
  val cal = Calendar.getInstance().apply {
    timeInMillis = nowMs
    set(Calendar.HOUR_OF_DAY, 0)
    set(Calendar.MINUTE, 0)
    set(Calendar.SECOND, 0)
    set(Calendar.MILLISECOND, 0)
  }
  val start = cal.timeInMillis
  cal.set(Calendar.HOUR_OF_DAY, 23)
  cal.set(Calendar.MINUTE, 59)
  cal.set(Calendar.SECOND, 59)
  cal.set(Calendar.MILLISECOND, 999)
  val end = cal.timeInMillis
  return start to end
}

fun endOfDayMs(daysOffset: Int, nowMs: Long = System.currentTimeMillis()): Long {
  val cal = Calendar.getInstance().apply {
    timeInMillis = nowMs
    add(Calendar.DAY_OF_YEAR, daysOffset)
    set(Calendar.HOUR_OF_DAY, 23)
    set(Calendar.MINUTE, 59)
    set(Calendar.SECOND, 59)
    set(Calendar.MILLISECOND, 0)
  }
  return cal.timeInMillis
}

data class WorkspaceSyncSnapshot(
  val workspaces: List<Workspace>,
  val isFromCache: Boolean,
  val hasPendingWrites: Boolean,
)

data class ClientSyncSnapshot(
  val clients: List<WorkspaceClient>,
  val isFromCache: Boolean,
  val hasPendingWrites: Boolean,
)

data class TaskSyncSnapshot(
  val tasks: List<CrewTask>,
  val isFromCache: Boolean,
  val hasPendingWrites: Boolean,
  val pendingWriteCount: Int,
)

enum class WriteOutcome {
  SYNCED,
  QUEUED_OFFLINE,
}
