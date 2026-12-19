package com.example.notifications

import android.Manifest
import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.os.Build
import androidx.core.app.NotificationCompat
import androidx.core.app.NotificationManagerCompat
import androidx.core.content.ContextCompat
import com.example.MainActivity
import com.example.R
import com.example.model.CrewTask
import com.example.model.DueUrgency
import com.example.model.TaskStatus
import com.example.model.UserRole
import com.example.model.todayBoundsMs
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

object TaskNotificationHelper {
  const val CHANNEL_ID = "crewtask_due_alerts"
  const val NOTIFICATION_ID = 4102
  const val ACTION_REPOST_PERSISTENT = "com.example.notifications.REPOST_PERSISTENT"

  private const val PREFS_NAME = "crewtask_notif_prefs"
  private const val KEY_ACTIVE = "active"
  private const val KEY_TITLE = "title"
  private const val KEY_BODY = "body"
  private const val KEY_LINES = "lines"
  private const val ONE_DAY_MS = 24L * 60L * 60L * 1000L

  fun ensureChannel(context: Context) {
    if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
      val manager = context.getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager
      val existing = manager.getNotificationChannel(CHANNEL_ID)
      if (existing == null) {
        val channel = NotificationChannel(
          CHANNEL_ID,
          "Pending Today & Overdue Tasks",
          NotificationManager.IMPORTANCE_HIGH,
        ).apply {
          description = "Persistent reminders that remain on screen from due date onward until completed."
          lockscreenVisibility = Notification.VISIBILITY_PUBLIC
          setShowBadge(true)
        }
        manager.createNotificationChannel(channel)
      }
    }
  }

  fun hasNotificationPermission(context: Context): Boolean {
    return if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
      ContextCompat.checkSelfPermission(
        context,
        Manifest.permission.POST_NOTIFICATIONS,
      ) == PackageManager.PERMISSION_GRANTED
    } else {
      true
    }
  }

  fun syncDueNotifications(
    context: Context,
    tasks: List<CrewTask>,
    currentUserId: String,
    currentUserRole: UserRole,
  ) {
    val appContext = context.applicationContext
    ensureChannel(appContext)

    val now = System.currentTimeMillis()
    val relevant = tasks.filter { task ->
      if (task.taskStatus == TaskStatus.COMPLETED || task.isFutureCycle(now)) return@filter false
      when (currentUserRole) {
        UserRole.MANAGER -> true
        UserRole.ASSOCIATE -> task.assigneeUid == currentUserId
      }
    }

    val (startOfToday, _) = todayBoundsMs(now)
    val overdue = relevant.filter { it.dueUrgency(now) == DueUrgency.OVERDUE }
      .sortedBy { it.dueDateEpochMs ?: Long.MAX_VALUE }
    val dueToday = relevant.filter { it.dueUrgency(now) == DueUrgency.DUE_TODAY }
      .sortedByDescending { it.taskPriority.weight }

    if (overdue.isEmpty() && dueToday.isEmpty()) {
      clearNotification(appContext)
      return
    }

    val titleParts = buildList {
      if (overdue.isNotEmpty()) add("${overdue.size} Overdue")
      if (dueToday.isNotEmpty()) add("${dueToday.size} Due Today")
    }
    val title = titleParts.joinToString(" • ")

    val dateFormatter = SimpleDateFormat("MMM d", Locale.getDefault())
    val lines = buildList {
      overdue.forEach { task ->
        val dueMs = task.dueDateEpochMs ?: startOfToday
        val daysLate = ((startOfToday - dueMs) / ONE_DAY_MS + 1).coerceAtLeast(1)
        val clientSuffix = if (task.clientName.isNotBlank()) " (${task.clientName})" else ""
        val dueLabel = dateFormatter.format(Date(dueMs))
        add("OVERDUE ${daysLate}d: ${task.title}$clientSuffix • Due $dueLabel")
      }
      dueToday.forEach { task ->
        val clientSuffix = if (task.clientName.isNotBlank()) " (${task.clientName})" else ""
        add("DUE TODAY: ${task.title}$clientSuffix")
      }
    }.take(6)

    val body = lines.firstOrNull() ?: "You have pending tasks requiring attention."

    saveNotificationSnapshot(appContext, title, body, lines)
    postPersistentNotification(appContext, title, body, lines)
  }

  fun repostIfActive(context: Context) {
    val appContext = context.applicationContext
    val prefs = appContext.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)
    if (!prefs.getBoolean(KEY_ACTIVE, false)) return
    val title = prefs.getString(KEY_TITLE, null) ?: return
    val body = prefs.getString(KEY_BODY, null) ?: return
    val lines = prefs.getString(KEY_LINES, "")?.split("\n")?.filter { it.isNotBlank() }.orEmpty()
    ensureChannel(appContext)
    postPersistentNotification(appContext, title, body, lines)
  }

  fun clearNotification(context: Context) {
    val appContext = context.applicationContext
    appContext.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)
      .edit()
      .clear()
      .apply()
    try {
      NotificationManagerCompat.from(appContext).cancel(NOTIFICATION_ID)
    } catch (_: SecurityException) {
    }
  }

  private fun saveNotificationSnapshot(
    context: Context,
    title: String,
    body: String,
    lines: List<String>,
  ) {
    context.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)
      .edit()
      .putBoolean(KEY_ACTIVE, true)
      .putString(KEY_TITLE, title)
      .putString(KEY_BODY, body)
      .putString(KEY_LINES, lines.joinToString("\n"))
      .apply()
  }

  private fun postPersistentNotification(
    context: Context,
    title: String,
    body: String,
    lines: List<String>,
  ) {
    if (!hasNotificationPermission(context)) return

    val openIntent = Intent(context, MainActivity::class.java).apply {
      flags = Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_CLEAR_TOP
    }
    val openPendingIntent = PendingIntent.getActivity(
      context,
      101,
      openIntent,
      PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE,
    )

    val repostIntent = Intent(context, TaskNotificationReceiver::class.java).apply {
      action = ACTION_REPOST_PERSISTENT
    }
    val deletePendingIntent = PendingIntent.getBroadcast(
      context,
      102,
      repostIntent,
      PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE,
    )

    val inboxStyle = NotificationCompat.InboxStyle()
      .setBigContentTitle(title)
      .setSummaryText("Stays active until task is completed")
    lines.forEach { inboxStyle.addLine(it) }

    val notification = NotificationCompat.Builder(context, CHANNEL_ID)
      .setSmallIcon(R.mipmap.ic_launcher)
      .setContentTitle(title)
      .setContentText(body)
      .setStyle(inboxStyle)
      .setPriority(NotificationCompat.PRIORITY_HIGH)
      .setCategory(NotificationCompat.CATEGORY_REMINDER)
      .setVisibility(NotificationCompat.VISIBILITY_PUBLIC)
      .setOngoing(true)
      .setAutoCancel(false)
      .setOnlyAlertOnce(true)
      .setContentIntent(openPendingIntent)
      .setDeleteIntent(deletePendingIntent)
      .build()
      .apply {
        flags = flags or Notification.FLAG_NO_CLEAR or Notification.FLAG_ONGOING_EVENT
      }

    try {
      NotificationManagerCompat.from(context).notify(NOTIFICATION_ID, notification)
    } catch (_: SecurityException) {
    }
  }
}
