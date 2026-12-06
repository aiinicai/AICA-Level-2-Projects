import 'dart:convert';

import 'package:flutter/foundation.dart';
import 'package:http/http.dart' as http;

import 'package:shared_preferences/shared_preferences.dart';

import '../app/config.dart';
import 'models.dart';

/// Downloads a Google Sheet (shared "Anyone with the link") as CSV text.
/// Returns null when offline or the sheet is not shared.
Future<String?> fetchSheetCsv(String sheetId) async {
  if (sheetId.isEmpty) return null;
  // On the web (RKP Desk in a browser) the "gviz" address allows reading
  // from another site; the phone uses the plain CSV export.
  final url = kIsWeb
      ? 'https://docs.google.com/spreadsheets/d/$sheetId/gviz/tq?tqx=out:csv&headers=1'
      : 'https://docs.google.com/spreadsheets/d/$sheetId/export?format=csv';
  try {
    final res = await http.get(Uri.parse(url)).timeout(const Duration(seconds: 15));
    if (res.statusCode != 200) return null;
    final body = utf8.decode(res.bodyBytes);
    if (body.trimLeft().startsWith('<')) return null; // sign-in page: sheet is not shared
    return body;
  } catch (_) {
    return null;
  }
}

/// Latest Updates from the office's Google Sheet (published as CSV).
///
/// Sheet columns (row 1 = headers, any order, case does not matter):
///   show | date | title | details | type | link | title_hindi | details_hindi
/// - show: "no" hides a row. Empty or "yes" shows it.
/// - date: 2026-11-25, 25-11-2026, 25/11/2026 or 25 Nov 2026.
/// - type: "Firm update", "Reminder" or "Official update".
class UpdatesFeed {
  UpdatesFeed._();

  static const _cacheKey = 'updatesCache';

  /// Fetches the sheet. Returns null when offline or the sheet is not
  /// reachable, so the caller can fall back to the cache.
  static Future<List<UpdateItem>?> fetch() async {
    final body = await fetchSheetCsv(AppConfig.updatesSheetId);
    if (body == null) return null;
    final items = parseCsv(body);
    await _saveCache(items);
    return items;
  }

  static Future<List<UpdateItem>?> cached() async {
    try {
      final p = await SharedPreferences.getInstance();
      final s = p.getString(_cacheKey);
      if (s == null) return null;
      return (jsonDecode(s) as List).cast<Map<String, dynamic>>().map(UpdateItem.fromJson).toList();
    } catch (_) {
      return null;
    }
  }

  static Future<void> _saveCache(List<UpdateItem> items) async {
    try {
      final p = await SharedPreferences.getInstance();
      await p.setString(_cacheKey, jsonEncode(items.map((e) => e.toJson()).toList()));
    } catch (_) {}
  }

  static List<UpdateItem> parseCsv(String csv) {
    final rows = csvRows(csv);
    if (rows.isEmpty) return [];
    final head = [for (final h in rows.first) h.trim().toLowerCase().replaceAll(' ', '_')];
    String cell(List<String> r, List<String> names) {
      for (final n in names) {
        final i = head.indexOf(n);
        if (i >= 0 && i < r.length && r[i].trim().isNotEmpty) return r[i].trim();
      }
      return '';
    }

    final out = <UpdateItem>[];
    for (final r in rows.skip(1)) {
      final show = cell(r, ['show']).toLowerCase();
      if (show == 'no' || show == 'n' || show == 'false' || show == 'hide') continue;
      final title = cell(r, ['title']);
      final date = parseFlexibleDate(cell(r, ['date']));
      if (title.isEmpty || date == null) continue;
      final type = cell(r, ['type', 'source']);
      final link = cell(r, ['link', 'url']);
      final lower = type.toLowerCase();
      out.add(
        UpdateItem(
          title: title,
          titleHi: _nullIfEmpty(cell(r, ['title_hindi', 'title_hi'])),
          date: date,
          source: type.isEmpty ? 'Firm update' : type,
          body: cell(r, ['details', 'body', 'description']),
          bodyHi: _nullIfEmpty(cell(r, ['details_hindi', 'body_hi'])),
          iconKey: lower.contains('remind') || lower.contains('alert') ? 'alert' : 'update',
          url: link.startsWith('http') ? link : null,
        ),
      );
    }
    return out;
  }

  static String? _nullIfEmpty(String s) => s.isEmpty ? null : s;

  static const _months = ['jan', 'feb', 'mar', 'apr', 'may', 'jun', 'jul', 'aug', 'sep', 'oct', 'nov', 'dec'];

  static DateTime? parseFlexibleDate(String s) {
    s = s.trim();
    if (s.isEmpty) return null;
    var m = RegExp(r'^(\d{4})-(\d{1,2})-(\d{1,2})').firstMatch(s);
    if (m != null) return _date(int.parse(m[1]!), int.parse(m[2]!), int.parse(m[3]!));
    m = RegExp(r'^(\d{1,2})[-/.](\d{1,2})[-/.](\d{4})$').firstMatch(s);
    if (m != null) return _date(int.parse(m[3]!), int.parse(m[2]!), int.parse(m[1]!)); // Indian: DD-MM-YYYY
    m = RegExp(r'^(\d{1,2})[\s-]+([A-Za-z]{3})[A-Za-z]*[\s,-]+(\d{4})$').firstMatch(s);
    if (m != null) {
      final mon = _months.indexOf(m[2]!.toLowerCase());
      if (mon >= 0) return _date(int.parse(m[3]!), mon + 1, int.parse(m[1]!));
    }
    return null;
  }

  static DateTime? _date(int y, int mo, int d) {
    if (mo < 1 || mo > 12 || d < 1 || d > 31) return null;
    return DateTime(y, mo, d);
  }

  /// Minimal RFC 4180 CSV reader (quoted fields, "" escapes, newlines in quotes).
  static List<List<String>> csvRows(String text) {
    final rows = <List<String>>[];
    var row = <String>[];
    final field = StringBuffer();
    var inQuotes = false;
    for (var i = 0; i < text.length; i++) {
      final c = text[i];
      if (inQuotes) {
        if (c == '"') {
          if (i + 1 < text.length && text[i + 1] == '"') {
            field.write('"');
            i++;
          } else {
            inQuotes = false;
          }
        } else {
          field.write(c);
        }
      } else if (c == '"') {
        inQuotes = true;
      } else if (c == ',') {
        row.add(field.toString());
        field.clear();
      } else if (c == '\n' || c == '\r') {
        if (c == '\r' && i + 1 < text.length && text[i + 1] == '\n') i++;
        row.add(field.toString());
        field.clear();
        if (row.any((f) => f.trim().isNotEmpty)) rows.add(row);
        row = <String>[];
      } else {
        field.write(c);
      }
    }
    row.add(field.toString());
    if (row.any((f) => f.trim().isNotEmpty)) rows.add(row);
    return rows;
  }
}
