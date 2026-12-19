package com.example.notifications

import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent

class TaskNotificationReceiver : BroadcastReceiver() {
  override fun onReceive(context: Context, intent: Intent?) {
    when (intent?.action) {
      TaskNotificationHelper.ACTION_REPOST_PERSISTENT,
      Intent.ACTION_BOOT_COMPLETED,
      Intent.ACTION_MY_PACKAGE_REPLACED -> {
        TaskNotificationHelper.repostIfActive(context)
      }
    }
  }
}
