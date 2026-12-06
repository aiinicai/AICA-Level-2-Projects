import 'dart:convert';

import 'package:flutter/foundation.dart';
import 'package:flutter/services.dart';

import '../app/assets.dart';

/// One entry of a GST rate notification (goods).
class GstRateEntry {
  const GstRateEntry({
    required this.codes,
    required this.except,
    required this.rate,
    required this.schedule,
    required this.sno,
    required this.notification,
    required this.description,
    required this.anyChapter,
  });
  final List<String> codes;
  final List<String> except;
  final num rate;
  final String schedule; // I, II, III, IV, V, VI or Exempt
  final String sno;
  final String notification; // e.g. 09/2025-CT
  final String description;
  final bool anyChapter;

  bool get exempt => schedule == 'Exempt';

  /// "Notfn 09/2025-CT, Sch I, S.No. 2" / "Notfn 10/2025-CT (exempt), S.No. 5"
  String get reference => exempt ? 'Notfn $notification (exempt), S.No. $sno' : 'Notfn $notification, Sch $schedule, S.No. $sno';
}

/// GST rate(s) that may apply to one HSN code.
class GstRateInfo {
  const GstRateInfo({required this.rates, required this.entries, this.residual = false});

  /// Distinct rates, low to high (0 = exempt / nil).
  final List<num> rates;

  /// Matching notification entries, most specific first.
  final List<GstRateEntry> entries;

  /// True when no schedule lists the code, so the 18% residual entry applies.
  final bool residual;

  bool get single => rates.length == 1;
  static const none = GstRateInfo(rates: [], entries: []);
}

String rateLabel(num r) => r == 0 ? 'Nil' : '${r % 1 == 0 ? r.toInt() : r}%';

/// GST rates for goods from the Gazette rate notifications
/// (assets/data/gst_rates.json). Services (SAC) are not covered.
class GstRates {
  GstRates._(this.entries, this.inForceAsOf);
  final List<GstRateEntry> entries;
  final String inForceAsOf;
  final Map<String, GstRateInfo> _cache = {};

  static Future<GstRates>? _loading;

  static Future<GstRates> load() => _loading ??= () async {
    final raw = await rootBundle.loadString(AppAssets.data('gst_rates.json'));
    return compute(parse, raw);
  }();

  @visibleForTesting
  static GstRates parse(String raw) {
    final j = jsonDecode(raw) as Map<String, dynamic>;
    final list = <GstRateEntry>[
      for (final e in (j['entries'] as List).cast<List<dynamic>>())
        GstRateEntry(
          codes: (e[0] as List).cast<String>(),
          except: (e[1] as List).cast<String>(),
          rate: e[2] as num,
          schedule: e[3] as String,
          sno: e[4] as String,
          notification: e[5] as String,
          description: e[6] as String,
          anyChapter: e[7] == 1,
        ),
    ];
    return GstRates._(list, (j['in_force_as_of'] ?? '') as String);
  }

  GstRateEntry? get _residual =>
      entries.where((e) => e.anyChapter && e.description.startsWith('Goods which are not specified in Schedule')).firstOrNull;

  /// Rates for a goods HSN code (4, 6 or 8 digits). For a 4/6-digit code,
  /// entries listed only for some 8-digit items under it are included too.
  GstRateInfo forCode(String code) {
    final c = code.replaceAll(RegExp(r'[\s.]'), '');
    if (c.length < 4 || c.startsWith('99')) return GstRateInfo.none;
    return _cache[c] ??= _compute(c);
  }

  GstRateInfo _compute(String c) {
    final covers = <(GstRateEntry, int)>[];
    final within = <GstRateEntry>[];
    for (final e in entries) {
      if (e.except.any(c.startsWith)) continue;
      var best = -1;
      var inside = false;
      for (final ec in e.codes) {
        if (c.startsWith(ec)) {
          if (ec.length > best) best = ec.length;
        } else if (ec.startsWith(c)) {
          inside = true;
        }
      }
      if (best >= 0) {
        covers.add((e, best));
      } else if (inside) {
        within.add(e);
      }
    }
    // Entries listed against a whole chapter are mostly special-purpose
    // (renewable energy devices, parts of specified machinery ...): use them
    // only when nothing at heading level or finer lists the code.
    final specific = covers.where((x) => x.$2 >= 4).toList();
    final main = specific.isNotEmpty ? specific : covers;
    main.sort((a, b) => b.$2.compareTo(a.$2));
    final mainEntries = [for (final x in main) x.$1];
    final taxable = mainEntries.where((e) => !e.exempt);
    final residual = taxable.isEmpty ? _residual : null;
    final all = [...mainEntries, ...within, ?residual];
    final rates = {for (final e in all) e.rate}.toList()..sort();
    return GstRateInfo(rates: rates, entries: all, residual: residual != null && mainEntries.isEmpty);
  }
}
