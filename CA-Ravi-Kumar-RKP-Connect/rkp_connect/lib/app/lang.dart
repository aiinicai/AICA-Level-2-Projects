import 'package:flutter/widgets.dart';
import 'package:shared_preferences/shared_preferences.dart';

import 'strings_hi.dart';

/// App language. Hindi is simple, everyday Hindi (tax terms stay in English).
enum AppLang { en, hi }

class Lang {
  Lang._();

  static const _prefKey = 'appLang';
  static AppLang current = AppLang.en;
  static bool get isHi => current == AppLang.hi;

  /// Rebuilds listeners (e.g. MaterialApp) when the language changes.
  static final ValueNotifier<AppLang> notifier = ValueNotifier(AppLang.en);

  static Future<void> load() async {
    try {
      final p = await SharedPreferences.getInstance();
      current = p.getString(_prefKey) == 'hi' ? AppLang.hi : AppLang.en;
    } catch (_) {}
    notifier.value = current;
  }

  static Future<void> set(AppLang lang) async {
    if (lang == current) return;
    current = lang;
    notifier.value = lang;
    _rebuildAll();
    try {
      final p = await SharedPreferences.getInstance();
      await p.setString(_prefKey, lang == AppLang.hi ? 'hi' : 'en');
    } catch (_) {}
  }

  static Future<void> toggle() => set(isHi ? AppLang.en : AppLang.hi);

  /// Marks every element dirty so every screen (also those under the
  /// current route) picks up the new language.
  static void _rebuildAll() {
    final root = WidgetsBinding.instance.rootElement;
    if (root == null) return;
    void mark(Element e) {
      e.markNeedsBuild();
      e.visitChildren(mark);
    }

    root.visitChildren(mark);
  }
}

/// Translates a fixed English UI string. Unknown strings stay in English.
String tr(String en) => Lang.isHi ? (kHindi[en] ?? en) : en;

/// Picks the Hindi value from data when Hindi is on and it exists.
String pick(String en, String? hi) => Lang.isHi && hi != null && hi.trim().isNotEmpty ? hi : en;

/// English or Hindi text built in code (for strings with numbers in them).
String l10n(String en, String hi) => Lang.isHi ? hi : en;

const _monthsEn = [
  'January',
  'February',
  'March',
  'April',
  'May',
  'June',
  'July',
  'August',
  'September',
  'October',
  'November',
  'December',
];
const _monthsHi = ['जनवरी', 'फरवरी', 'मार्च', 'अप्रैल', 'मई', 'जून', 'जुलाई', 'अगस्त', 'सितंबर', 'अक्टूबर', 'नवंबर', 'दिसंबर'];

/// "November 2026" / "नवंबर 2026".
String monthYear(DateTime d) => '${(Lang.isHi ? _monthsHi : _monthsEn)[d.month - 1]} ${d.year}';
