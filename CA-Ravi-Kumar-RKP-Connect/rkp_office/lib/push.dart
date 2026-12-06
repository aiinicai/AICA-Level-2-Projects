// getToken is deprecated in firebase_messaging 17 in favour of installation
// IDs, but the office script sends to FCM tokens.
// ignore_for_file: deprecated_member_use

import 'package:firebase_messaging/firebase_messaging.dart';
import 'package:flutter/foundation.dart';
import 'package:flutter_local_notifications/flutter_local_notifications.dart';
import 'package:material_ui/material_ui.dart';

import 'data/repo.dart';
import 'screens/request_detail_screen.dart';

/// Push on the office Android app: new requests (admins), assigned requests
/// and approvals (staff). The web version has no push; it updates live.
class OfficePush {
  OfficePush._();
  static bool _started = false;
  static final _local = FlutterLocalNotificationsPlugin();
  static const _channel = AndroidNotificationChannel(
    'office_updates',
    'Office updates',
    description: 'New and assigned requests, approvals',
    importance: Importance.high,
  );

  static Future<void> start(GlobalKey<NavigatorState> nav) async {
    if (_started || kIsWeb || defaultTargetPlatform != TargetPlatform.android) return;
    _started = true;
    void open(String? id) {
      if (id == null || id.isEmpty) return;
      nav.currentState?.push(MaterialPageRoute(builder: (_) => RequestDetailScreen(requestId: id)));
    }

    try {
      await _local.initialize(
        settings: const InitializationSettings(android: AndroidInitializationSettings('@mipmap/ic_launcher')),
        onDidReceiveNotificationResponse: (r) => open(r.payload),
      );
      await _local.resolvePlatformSpecificImplementation<AndroidFlutterLocalNotificationsPlugin>()?.createNotificationChannel(_channel);
      final m = FirebaseMessaging.instance;
      await m.requestPermission();
      final t = await m.getToken();
      if (t != null) await Repo.instance.saveFcmToken(t);
      m.onTokenRefresh.listen((t) => Repo.instance.saveFcmToken(t));
      FirebaseMessaging.onMessage.listen((msg) {
        final n = msg.notification;
        if (n == null) return;
        _local.show(
          id: msg.hashCode & 0x7fffffff,
          title: n.title,
          body: n.body,
          notificationDetails: NotificationDetails(
            android: AndroidNotificationDetails(_channel.id, _channel.name, importance: Importance.high, priority: Priority.high),
          ),
          payload: msg.data['requestId'] as String?,
        );
      });
      FirebaseMessaging.onMessageOpenedApp.listen((msg) => open(msg.data['requestId'] as String?));
      final first = await m.getInitialMessage();
      if (first != null) Future.delayed(const Duration(seconds: 2), () => open(first.data['requestId'] as String?));
    } catch (_) {}
  }
}
