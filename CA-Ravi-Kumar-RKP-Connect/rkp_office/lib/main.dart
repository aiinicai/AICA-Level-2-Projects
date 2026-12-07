import 'package:cloud_firestore/cloud_firestore.dart';
import 'package:firebase_auth/firebase_auth.dart';
import 'package:flutter/foundation.dart' show kIsWeb;
import 'package:firebase_core/firebase_core.dart';
import 'package:material_ui/material_ui.dart';
import 'package:rkp_connect/app/assets.dart';

import 'app/config.dart';
import 'app/theme.dart';
import 'data/models.dart';
import 'data/repo.dart';
import 'firebase_options.dart';
import 'push.dart';
import 'screens/login_screen.dart';
import 'screens/shell.dart';
import 'screens/splash_screen.dart';

final navigatorKey = GlobalKey<NavigatorState>();

Future<void> main() async {
  WidgetsFlutterBinding.ensureInitialized();
  // The tools come from the client app package; its data files live there.
  AppAssets.prefix = 'packages/rkp_connect/';
  SharedTools.showReminders = false;
  SharedTools.officeMode = true;
  await Firebase.initializeApp(options: DefaultFirebaseOptions.currentPlatform);
  // Web: keep Firestore data in the browser (IndexedDB) so clients and
  // tasks show at once on the next visit instead of being downloaded
  // again; all open tabs share it. Android already caches by default.
  if (kIsWeb) {
    try {
      FirebaseFirestore.instance.settings = const Settings(
        persistenceEnabled: true,
        webPersistentTabManager: WebPersistentMultipleTabManager(),
      );
    } catch (_) {}
  }
  runApp(const RkpDeskApp());
}

class RkpDeskApp extends StatelessWidget {
  const RkpDeskApp({super.key, this.home});

  /// Tests pass a screen here; the app starts at the sign-in gate.
  final Widget? home;

  @override
  Widget build(BuildContext context) => MaterialApp(
    title: AppConfig.appName,
    debugShowCheckedModeBanner: false,
    navigatorKey: navigatorKey,
    theme: buildAppTheme(),
    home: home ?? const SplashScreen(next: AuthGate()),
  );
}

/// Google sign-in, then the `office_users` allow-list check.
class AuthGate extends StatelessWidget {
  const AuthGate({super.key});

  @override
  Widget build(BuildContext context) => StreamBuilder<User?>(
    stream: Repo.instance.authChanges(),
    builder: (context, auth) {
      if (auth.connectionState == ConnectionState.waiting) return const _Loading();
      if (auth.data == null) return const LoginScreen();
      return StreamBuilder<OfficeUser?>(
        stream: Repo.instance.watchMe(),
        builder: (context, me) {
          if (me.connectionState == ConnectionState.waiting) return const _Loading();
          final u = me.data;
          if (u == null || !u.active) return NoAccessScreen(email: auth.data!.email ?? '');
          OfficePush.start(navigatorKey);
          return HomeShell(me: u);
        },
      );
    },
  );
}

class _Loading extends StatelessWidget {
  const _Loading();
  @override
  Widget build(BuildContext context) => const Scaffold(body: Center(child: CircularProgressIndicator()));
}
