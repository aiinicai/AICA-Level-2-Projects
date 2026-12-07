import 'package:firebase_app_check/firebase_app_check.dart';
import 'package:flutter/foundation.dart';
import 'package:flutter/services.dart';
import 'package:material_ui/material_ui.dart';

import 'package:firebase_core/firebase_core.dart';

import 'app/config.dart';
import 'backend/firebase_backend.dart';
import 'backend/push.dart';
import 'backend/session.dart';
import 'app/lang.dart';
import 'app/theme.dart';
import 'screens/splash_screen.dart';

final GlobalKey<NavigatorState> rootNavigatorKey = GlobalKey<NavigatorState>();

Future<void> main() async {
  WidgetsFlutterBinding.ensureInitialized();
  await SystemChrome.setPreferredOrientations([DeviceOrientation.portraitUp]);
  SystemChrome.setEnabledSystemUIMode(SystemUiMode.edgeToEdge);
  SystemChrome.setSystemUIOverlayStyle(kLightSystemUi);
  await Lang.load();
  // Firebase (project rkp-connect). Without android/app/google-services.json
  // this fails and the app runs as the public Phase 1 app.
  var firebase = false;
  try {
    await Firebase.initializeApp();
    firebase = true;
    // App Check (Ravi, 29 Nov 2026): only the real app on a real phone may
    // ask for OTP SMS or read data. Console is in MONITOR mode until the
    // Play Store launch; a debug build uses the debug provider.
    try {
      await FirebaseAppCheck.instance.activate(
        providerAndroid: kReleaseMode ? const AndroidPlayIntegrityProvider() : const AndroidDebugProvider(),
      );
    } catch (_) {}
  } catch (_) {}
  await Session.instance.init(firebase ? FirebaseBackend() : null);
  await Push.init(firebase: firebase);
  runApp(const RkpConnectApp());
}

class RkpConnectApp extends StatelessWidget {
  const RkpConnectApp({super.key});

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: AppConfig.appName,
      debugShowCheckedModeBanner: false,
      navigatorKey: rootNavigatorKey,
      theme: buildAppTheme(),
      themeMode: ThemeMode.light, // Light theme only (spec 2).
      builder: (context, child) {
        // Keep layouts intact on small phones with large font settings.
        final mq = MediaQuery.of(context);
        return AnnotatedRegion<SystemUiOverlayStyle>(
          value: kLightSystemUi,
          child: MediaQuery(
            data: mq.copyWith(textScaler: mq.textScaler.clamp(minScaleFactor: 0.9, maxScaleFactor: 1.15)),
            child: child!,
          ),
        );
      },
      home: const SplashScreen(),
    );
  }
}
