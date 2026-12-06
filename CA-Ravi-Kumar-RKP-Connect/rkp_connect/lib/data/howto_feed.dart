import 'dart:convert';

import 'package:shared_preferences/shared_preferences.dart';

import '../app/config.dart';
import '../app/lang.dart';
import 'updates_feed.dart';

/// One "How To" guide: short steps plus an optional video and website link.
class HowToItem {
  HowToItem({
    required this.order,
    required String category,
    required String title,
    String? titleHi,
    required String steps,
    String? stepsHi,
    this.videoUrl,
    this.siteUrl,
  }) : _category = category, // ignore: prefer_initializing_formals
       _title = title, // ignore: prefer_initializing_formals
       _titleHi = titleHi, // ignore: prefer_initializing_formals
       _steps = steps, // ignore: prefer_initializing_formals
       _stepsHi = stepsHi; // ignore: prefer_initializing_formals

  final int order;
  final String _category;
  final String _title;
  final String? _titleHi;
  final String _steps;
  final String? _stepsHi;
  final String? videoUrl;
  final String? siteUrl;

  String get categoryEn => _category;
  String get category => tr(_category);
  String get title => pick(_title, _titleHi);

  /// One step per line in the sheet cell.
  List<String> get steps => [
    for (final l in pick(_steps, _stepsHi).split('\n'))
      if (l.trim().isNotEmpty) l.trim().replaceFirst(RegExp(r'^\d+[.)]\s*'), ''),
  ];

  /// YouTube video id, when the video link is a YouTube link (for a thumbnail).
  String? get youTubeId {
    final u = videoUrl;
    if (u == null) return null;
    final m = RegExp(r'(?:youtu\.be/|v=|/shorts/|/embed/|/live/)([A-Za-z0-9_-]{11})').firstMatch(u);
    return m?.group(1);
  }

  factory HowToItem.fromJson(Map<String, dynamic> j) => HowToItem(
    order: (j['order'] as num?)?.toInt() ?? 999,
    category: (j['category'] ?? 'Other') as String,
    title: j['title'] as String,
    titleHi: j['title_hi'] as String?,
    steps: (j['steps'] ?? '') as String,
    stepsHi: j['steps_hi'] as String?,
    videoUrl: j['video'] as String?,
    siteUrl: j['link'] as String?,
  );

  Map<String, dynamic> toJson() => {
    'order': order,
    'category': _category,
    'title': _title,
    'title_hi': _titleHi,
    'steps': _steps,
    'steps_hi': _stepsHi,
    'video': videoUrl,
    'link': siteUrl,
  };
}

/// How To guides from the office's Google Sheet ("RKP Connect - How To").
///
/// Sheet columns (row 1 = headers, any order, case does not matter):
///   show | order | category | title | steps | video_link | site_link | title_hindi | steps_hindi
/// - show: "no" hides a row.
/// - steps: one step per line (Alt+Enter / Ctrl+Enter in the cell).
/// - video_link: YouTube (or any) video link. site_link: official website.
class HowToFeed {
  HowToFeed._();

  static const _cacheKey = 'howToCache';

  static Future<List<HowToItem>?> fetch() async {
    final body = await fetchSheetCsv(AppConfig.howToSheetId);
    if (body == null) return null;
    final items = parseCsv(body);
    try {
      final p = await SharedPreferences.getInstance();
      await p.setString(_cacheKey, jsonEncode(items.map((e) => e.toJson()).toList()));
    } catch (_) {}
    return items;
  }

  static Future<List<HowToItem>?> cached() async {
    try {
      final p = await SharedPreferences.getInstance();
      final s = p.getString(_cacheKey);
      if (s == null) return null;
      return (jsonDecode(s) as List).cast<Map<String, dynamic>>().map(HowToItem.fromJson).toList();
    } catch (_) {
      return null;
    }
  }

  static List<HowToItem> parseCsv(String csv) {
    final rows = UpdatesFeed.csvRows(csv);
    if (rows.isEmpty) return [];
    final head = [for (final h in rows.first) h.trim().toLowerCase().replaceAll(' ', '_')];
    String cell(List<String> r, List<String> names) {
      for (final n in names) {
        final i = head.indexOf(n);
        if (i >= 0 && i < r.length && r[i].trim().isNotEmpty) return r[i].trim();
      }
      return '';
    }

    String? link(String s) => s.startsWith('http') ? s : null;
    String? orNull(String s) => s.isEmpty ? null : s;
    final out = <HowToItem>[];
    for (final r in rows.skip(1)) {
      final show = cell(r, ['show']).toLowerCase();
      if (show == 'no' || show == 'n' || show == 'false' || show == 'hide') continue;
      final title = cell(r, ['title']);
      if (title.isEmpty) continue;
      out.add(
        HowToItem(
          order: int.tryParse(cell(r, ['order', 'sort'])) ?? 999,
          category: cell(r, ['category', 'type']).isEmpty ? 'Other' : cell(r, ['category', 'type']),
          title: title,
          titleHi: orNull(cell(r, ['title_hindi', 'title_hi'])),
          steps: cell(r, ['steps', 'details']),
          stepsHi: orNull(cell(r, ['steps_hindi', 'steps_hi', 'details_hindi'])),
          videoUrl: link(cell(r, ['video_link', 'video', 'youtube'])),
          siteUrl: link(cell(r, ['site_link', 'link', 'website'])),
        ),
      );
    }
    return out;
  }
}
