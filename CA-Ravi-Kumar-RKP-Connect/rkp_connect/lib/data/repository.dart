import 'dart:convert';

import 'package:flutter/services.dart';

import 'due_dates_feed.dart';
import 'howto_feed.dart';
import 'models.dart';
import 'updates_feed.dart';
import '../app/assets.dart';

/// Loads the bundled, editable JSON data in assets/data/.
///
/// Phase 2+ will try Firestore first (service_catalog, updates) and fall
/// back to these bundled files when Firestore is empty or offline.
class Repo {
  Repo._();
  static final Repo instance = Repo._();

  Future<List<ServiceItem>>? _services;
  Future<List<DueDate>>? _dueDates;
  DateTime? _dueDatesAt;
  Future<List<UpdateItem>>? _updates;
  Future<(String, List<TdsRate>)>? _tds;

  Future<Map<String, dynamic>> _load(String name) async =>
      jsonDecode(await rootBundle.loadString(AppAssets.data(name))) as Map<String, dynamic>;

  Future<List<ServiceItem>> services() => _services ??= _load('services.json').then((j) {
    final list = (j['services'] as List)
        .cast<Map<String, dynamic>>()
        .where((s) => s['isActive'] != false)
        .map(ServiceItem.fromJson)
        .toList();
    list.sort((a, b) => a.sortOrder.compareTo(b.sortOrder));
    return list;
  });

  /// Due dates: the office's Google Sheet (has extended dates) first, then
  /// the last copy saved on the phone, then the bundled file.
  Future<List<DueDate>> dueDates({bool refresh = false}) {
    // Download again after a few minutes, so a date changed in the sheet
    // shows even when the app was left open in the background.
    final stale = _dueDatesAt == null || DateTime.now().difference(_dueDatesAt!) > const Duration(minutes: 5);
    if (refresh || stale) {
      _dueDates = null;
      _dueDatesAt = DateTime.now();
    }
    return _dueDates ??= () async {
      final List<DueDate> list = await DueDatesFeed.fetch() ?? await DueDatesFeed.cached() ?? await _bundledDueDates();
      list.sort((a, b) => a.date.compareTo(b.date));
      return list;
    }();
  }

  Future<List<DueDate>> _bundledDueDates() async {
    final j = await _load('due_dates.json');
    return (j['dueDates'] as List).cast<Map<String, dynamic>>().map(DueDate.fromJson).toList();
  }

  /// Latest Updates: Google Sheet first, then the last copy saved on the
  /// phone, then the bundled file. [refresh] forces a new download.
  Future<List<UpdateItem>> updates({bool refresh = false}) {
    if (refresh) _updates = null;
    return _updates ??= () async {
      final list = await UpdatesFeed.fetch() ?? await UpdatesFeed.cached() ?? await _bundledUpdates();
      list.sort((a, b) => b.date.compareTo(a.date));
      return list;
    }();
  }

  Future<List<UpdateItem>> _bundledUpdates() =>
      _load('latest_updates.json').then((j) => (j['updates'] as List).cast<Map<String, dynamic>>().map(UpdateItem.fromJson).toList());

  Future<List<HowToItem>>? _howTo;

  /// How To guides: Google Sheet first, then the phone's copy, then bundled.
  Future<List<HowToItem>> howTos({bool refresh = false}) {
    if (refresh) _howTo = null;
    return _howTo ??= () async {
      final List<HowToItem> list =
          await HowToFeed.fetch() ??
          await HowToFeed.cached() ??
          await _load('how_to.json').then((j) => (j['howTo'] as List).cast<Map<String, dynamic>>().map(HowToItem.fromJson).toList());
      list.sort((a, b) => a.order.compareTo(b.order));
      return list;
    }();
  }

  Future<(String, List<TdsRate>)> tdsRates() =>
      _tds ??= _load('tds_rates.json')
          .then((j) => ((j['label'] ?? '') as String, (j['rates'] as List).cast<Map<String, dynamic>>().map(TdsRate.fromJson).toList()));

  Future<List<DocChecklist>>? _docs;
  Future<AboutInfo>? _about;

  Future<List<DocChecklist>> docChecklists() =>
      _docs ??= _load('doc_checklists.json')
          .then((j) => (j['checklists'] as List).cast<Map<String, dynamic>>().map(DocChecklist.fromJson).toList());

  Future<AboutInfo> about() => _about ??= _load('about.json').then(AboutInfo.new);

  /// Next due date on or after today.
  Future<DueDate?> nextDueDate() async {
    final today = todayDate();
    for (final d in await dueDates()) {
      if (!d.date.isBefore(today)) return d;
    }
    return null;
  }
}

DateTime todayDate() {
  final n = DateTime.now();
  return DateTime(n.year, n.month, n.day);
}
