import 'package:shared_preferences/shared_preferences.dart';

import 'config.dart';

/// Small wrapper around local storage (spec 4: persist `welcomeShown`
/// and last-known user state). Every call is defensive so a storage
/// failure never blocks app start.
class AppPrefs {
  AppPrefs._();

  static Future<bool> welcomeShown() async {
    try {
      final p = await SharedPreferences.getInstance();
      return p.getBool(PrefKeys.welcomeShown) ?? false;
    } catch (_) {
      return false;
    }
  }

  static Future<void> markWelcomeShown() async {
    try {
      final p = await SharedPreferences.getInstance();
      await p.setBool(PrefKeys.welcomeShown, true);
    } catch (_) {}
  }

  /// `public` | `verified_user` | `linked_client`. Phase 1 is always public.
  static Future<String> lastUserState() async {
    try {
      final p = await SharedPreferences.getInstance();
      return p.getString(PrefKeys.lastUserState) ?? 'public';
    } catch (_) {
      return 'public';
    }
  }
}
