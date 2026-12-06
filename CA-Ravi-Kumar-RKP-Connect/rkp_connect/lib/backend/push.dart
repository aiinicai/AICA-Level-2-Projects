// getToken/onTokenRefresh are deprecated in firebase_messaging 17 in favour of
// installation IDs, but the deployed Cloud Functions send to FCM tokens.
// ignore_for_file: deprecated_member_use

import 'dart:async';
import 'dart:io';

import 'package:firebase_messaging/firebase_messaging.dart';
import 'package:flutter_local_notifications/flutter_local_notifications.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:timezone/data/latest.dart' as tzdata;
import 'package:timezone/timezone.dart' as tz;

import '../app/config.dart';
import '../app/lang.dart';
import '../data/models.dart';
import '../data/repository.dart';
import 'session.dart';

/// Push notifications (FCM) and local due date reminders.
///
/// - FCM: the phone's token is saved in `user_devices` after sign in, and
///   every install joins the topic `all_clients`, so the office can send a
///   message to everyone from Firebase console > Messaging.
/// - Due date reminders are scheduled on the phone from the Due Dates sheet:
///   3 days before (10 AM) and on the day (9 AM). They work without login.
class Push {
  Push._();

  static final _local = FlutterLocalNotificationsPlugin();
  static bool _ready = false;
  static bool _fcm = false;

  /// Opens the in-app notification center (set by the app shell).
  static void Function()? openNotifications;

  /// Opens one request's detail screen (set by the app shell).
  static void Function(String requestDocId)? openRequest;

  static void _open(String? requestDocId) {
    if (requestDocId != null &&
        requestDocId.isNotEmpty &&
        openRequest != null) {
      openRequest!(requestDocId);
    } else {
      openNotifications?.call();
    }
  }

  static const _prefKey = 'dueReminders';
  static const _channelUpdates = AndroidNotificationChannel(
    'rkp_updates',
    'RKP Connect updates',
    description: 'Replies, request status and shared task updates',
    importance: Importance.high,
  );
  static const _channelDue = AndroidNotificationChannel(
    'rkp_due_dates',
    'Due date reminders',
    description: 'Reminders before compliance due dates',
    importance: Importance.defaultImportance,
  );

  static Future<void> init({required bool firebase}) async {
    if (!Platform.isAndroid) return;
    try {
      tzdata.initializeTimeZones();
      tz.setLocalLocation(tz.getLocation('Asia/Kolkata'));
      await _local.initialize(
        settings: const InitializationSettings(
          android: AndroidInitializationSettings('@mipmap/ic_launcher'),
        ),
        onDidReceiveNotificationResponse: (r) {
          final p = r.payload ?? '';
          if (p.startsWith('req:')) {
            _open(p.substring(4));
          } else if (p == 'notifications') {
            openNotifications?.call();
          }
        },
      );
      final android = _local
          .resolvePlatformSpecificImplementation<
            AndroidFlutterLocalNotificationsPlugin
          >();
      await android?.createNotificationChannel(_channelUpdates);
      await android?.createNotificationChannel(_channelDue);
      _ready = true;
    } catch (_) {}
    if (firebase) await _initFcm();
    unawaited(rescheduleDueDates());
  }

  static Future<void> _initFcm() async {
    try {
      final m = FirebaseMessaging.instance;
      _fcm = true;
      unawaited(m.subscribeToTopic('all_clients').catchError((_) {}));
      FirebaseMessaging.onMessage.listen((msg) {
        final n = msg.notification;
        if (n == null || !_ready) return;
        _local.show(
          id: msg.hashCode & 0x7fffffff,
          title: n.title,
          body: n.body,
          notificationDetails: NotificationDetails(
            android: AndroidNotificationDetails(
              _channelUpdates.id,
              _channelUpdates.name,
              importance: Importance.high,
              priority: Priority.high,
            ),
          ),
          payload: (msg.data['requestId'] ?? '').toString().isNotEmpty
              ? 'req:${msg.data['requestId']}'
              : 'notifications',
        );
      });
      FirebaseMessaging.onMessageOpenedApp.listen(
        (msg) => _open(msg.data['requestId'] as String?),
      );
      final first = await m.getInitialMessage();
      if (first != null)
        Future.delayed(
          const Duration(seconds: 3),
          () => _open(first.data['requestId'] as String?),
        );
      m.onTokenRefresh.listen((t) => _saveToken(t));
      Session.instance.onSignedIn = registerToken;
    } catch (_) {}
  }

  /// Asks for permission (Android 13+) and saves this phone's token.
  static Future<void> registerToken() async {
    if (!_fcm) return;
    try {
      await FirebaseMessaging.instance.requestPermission();
      final t = await FirebaseMessaging.instance.getToken();
      if (t != null) await _saveToken(t);
    } catch (_) {}
  }

  static Future<void> _saveToken(String token) async {
    final b = Session.instance.backend;
    if (b == null || b.currentUid == null) return;
    await b.registerDevice(
      token,
      platform: 'android',
      appVersion: AppConfig.appVersion,
    );
  }

  // ---- Due date reminders ----

  static Future<bool> remindersOn() async {
    try {
      final p = await SharedPreferences.getInstance();
      return p.getBool(_prefKey) ?? false;
    } catch (_) {
      return false;
    }
  }

  /// Returns false when the user did not allow notifications.
  static Future<bool> setReminders(bool on) async {
    if (on && _ready) {
      final android = _local
          .resolvePlatformSpecificImplementation<
            AndroidFlutterLocalNotificationsPlugin
          >();
      final ok = await android?.requestNotificationsPermission() ?? true;
      if (!ok) return false;
    }
    try {
      final p = await SharedPreferences.getInstance();
      await p.setBool(_prefKey, on);
    } catch (_) {}
    await rescheduleDueDates();
    return true;
  }

  static Future<void> rescheduleDueDates({List<DueDate>? dates}) async {
    if (!_ready) return;
    try {
      for (final p in await _local.pendingNotificationRequests()) {
        if (p.id >= 900000) await _local.cancel(id: p.id);
      }
      if (!await remindersOn()) return;
      final list = dates ?? await Repo.instance.dueDates();
      final now = tz.TZDateTime.now(tz.local);
      var id = 900000;
      for (final d in list) {
        if (id > 900120) break;
        final before = tz.TZDateTime(
          tz.local,
          d.date.year,
          d.date.month,
          d.date.day - 3,
          10,
        );
        final onDay = tz.TZDateTime(
          tz.local,
          d.date.year,
          d.date.month,
          d.date.day,
          9,
        );
        if (before.isAfter(now)) {
          await _schedule(
            id++,
            before,
            l10n('Due in 3 days: ${d.title}', '3 दिन में due: ${d.title}'),
            _when(d),
          );
        }
        if (onDay.isAfter(now)) {
          await _schedule(
            id++,
            onDay,
            l10n('Due today: ${d.title}', 'आज due है: ${d.title}'),
            _when(d),
          );
        }
      }
    } catch (_) {}
  }

  static String _when(DueDate d) {
    final day = '${d.date.day} ${monthYear(d.date)}';
    final base = l10n('Due date: $day.', 'Due date: $day।');
    return d.extended ? '$base ${l10n('(extended)', '(बढ़ाई गई)')}' : base;
  }

  static Future<void> _schedule(
    int id,
    tz.TZDateTime at,
    String title,
    String body,
  ) => _local.zonedSchedule(
    id: id,
    scheduledDate: at,
    title: title,
    body: body,
    notificationDetails: NotificationDetails(
      android: AndroidNotificationDetails(_channelDue.id, _channelDue.name),
    ),
    androidScheduleMode: AndroidScheduleMode.inexactAllowWhileIdle,
  );
}
