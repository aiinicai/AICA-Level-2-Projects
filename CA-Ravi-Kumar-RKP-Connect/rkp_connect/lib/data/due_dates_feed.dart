import 'dart:convert';

import 'package:shared_preferences/shared_preferences.dart';

import '../app/config.dart';
import 'models.dart';
import 'updates_feed.dart';

/// Due dates from the office's Google Sheet, so extensions (e.g. ROC or
/// GST due dates extended by the government) show without an app update.
///
/// Sheet columns (row 1 = headers, any order, case does not matter):
///   show | date | extended_date | category | title | note | title_hindi | note_hindi
/// - date: the original due date. extended_date: fill only when extended.
/// - category: GST, TDS, Income Tax or ROC.
/// - show: "no" hides a row.
class DueDatesFeed {
  DueDatesFeed._();

  static const _cacheKey = 'dueDatesCache';

  /// Downloads the sheet (each time the app starts and is online).
  static Future<List<DueDate>?> fetch() async {
    final body = await fetchSheetCsv(AppConfig.dueDatesSheetId);
    if (body == null) return null;
    final items = parseCsv(body);
    if (items.isEmpty) return null; // an empty or broken sheet never wipes the calendar
    try {
      final p = await SharedPreferences.getInstance();
      await p.setString(_cacheKey, jsonEncode(items.map((e) => e.toJson()).toList()));
    } catch (_) {}
    return items;
  }

  static Future<List<DueDate>?> cached() async {
    try {
      final p = await SharedPreferences.getInstance();
      final s = p.getString(_cacheKey);
      if (s == null) return null;
      return (jsonDecode(s) as List).cast<Map<String, dynamic>>().map(DueDate.fromJson).toList();
    } catch (_) {
      return null;
    }
  }

  static List<DueDate> parseCsv(String csv) {
    final rows = UpdatesFeed.csvRows(csv);
    if (rows.isEmpty) return [];
    final head = [for (final h in rows.first) h.trim().toLowerCase().replaceAll(' ', '_')];
    String cell(List<String> r, String n) {
      final i = head.indexOf(n);
      return i >= 0 && i < r.length ? r[i].trim() : '';
    }

    final out = <DueDate>[];
    for (final r in rows.skip(1)) {
      final show = cell(r, 'show').toLowerCase();
      if (show == 'no' || show == 'n' || show == 'hide') continue;
      final title = cell(r, 'title');
      final date = UpdatesFeed.parseFlexibleDate(cell(r, 'date'));
      if (title.isEmpty || date == null) continue;
      final ext = UpdatesFeed.parseFlexibleDate(cell(r, 'extended_date'));
      final hiT = cell(r, 'title_hindi');
      final hiN = cell(r, 'note_hindi');
      out.add(
        DueDate(
          date: ext ?? date,
          originalDate: ext == null ? null : date,
          title: title,
          titleHi: hiT.isEmpty ? null : hiT,
          category: cell(r, 'category').isEmpty ? 'GST' : cell(r, 'category'),
          note: cell(r, 'note'),
          noteHi: hiN.isEmpty ? null : hiN,
        ),
      );
    }
    return out;
  }
}
