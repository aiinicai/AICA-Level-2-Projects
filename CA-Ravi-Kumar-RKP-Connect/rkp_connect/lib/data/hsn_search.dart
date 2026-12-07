import 'dart:convert';
import 'dart:math' as math;

import 'package:flutter/foundation.dart';
import 'package:flutter/services.dart';

import '../app/assets.dart';

/// HSN / SAC search over the official GST portal master list
/// (assets/data/hsn_master.json) plus everyday / Hindi / Hinglish names
/// (assets/data/hsn_aliases.json).
///
/// Results are grouped at the 6-digit level (sub-heading for goods, service
/// code for SAC). Each goods result lists its 8-digit tariff items.

enum HsnKind { goods, services }

class HsnLine {
  const HsnLine(this.code, this.description);
  final String code;
  final String description;
}

class HsnUnit {
  HsnUnit({
    required this.code,
    required this.kind,
    required this.title,
    required this.headingCode,
    required this.headingTitle,
    required this.lines,
  });
  final String code;
  final HsnKind kind;
  final String title;
  final String headingCode;
  final String headingTitle;
  final List<HsnLine> lines;
  final Map<String, double> tokens = {};
}

class HsnAlias {
  HsnAlias(this.label, this.terms, this.codes);
  final String label;
  final List<String> terms; // normalised
  final List<String> codes;
}

class HsnSearchResult {
  const HsnSearchResult({
    required this.units,
    required this.total,
    this.aliasLabels = const [],
    this.corrected = const {},
    this.closest = false,
  });
  final List<HsnUnit> units;
  final int total;
  final List<String> aliasLabels;
  final Map<String, String> corrected; // typed -> matched word
  final bool closest;
  static const empty = HsnSearchResult(units: [], total: 0);
}

const _stop = {
  'of', 'and', 'or', 'the', 'a', 'an', 'for', 'in', 'on', 'with', 'without', 'to', 'by', 'not', 'other', 'than', 'its', //
  'whether', 'including', 'etc', 'as', 'such', 'nes', 'used', 'type', 'kind', 'ka', 'ki', 'ke', 'aur', 'hsn', 'code', 'sac',
};

final _splitter = RegExp(r'[^a-z0-9ऀ-ॿ]+');

String normalise(String s) => s.toLowerCase().replaceAll(RegExp(r"[’'`]"), '').replaceAll(_splitter, ' ').trim();

String stem(String w) {
  if (w.length <= 3 || !RegExp(r'^[a-z]+$').hasMatch(w)) return w;
  if (w.endsWith('ies') && w.length > 4) return '${w.substring(0, w.length - 3)}y';
  if (RegExp(r'(ss|x|ch|sh)es$').hasMatch(w)) return w.substring(0, w.length - 2);
  if (w.endsWith('s') && !w.endsWith('ss') && !w.endsWith('us') && !w.endsWith('is')) return w.substring(0, w.length - 1);
  return w;
}

List<String> tokenize(String s) => normalise(s).split(' ').where((t) => t.isNotEmpty && !_stop.contains(t)).map(stem).toList();

/// Optimal string alignment distance (a swap of two letters counts as 1).
int _editDistance(String a, String b, int max) {
  if ((a.length - b.length).abs() > max) return max + 1;
  final n = a.length, m = b.length;
  var d0 = List<int>.filled(m + 1, 0); // row i-2
  var d1 = List<int>.generate(m + 1, (j) => j); // row i-1
  for (var i = 1; i <= n; i++) {
    final d2 = List<int>.filled(m + 1, 0);
    d2[0] = i;
    var rowMin = i;
    for (var j = 1; j <= m; j++) {
      final cost = a.codeUnitAt(i - 1) == b.codeUnitAt(j - 1) ? 0 : 1;
      var v = math.min(math.min(d2[j - 1] + 1, d1[j] + 1), d1[j - 1] + cost);
      if (i > 1 && j > 1 && a.codeUnitAt(i - 1) == b.codeUnitAt(j - 2) && a.codeUnitAt(i - 2) == b.codeUnitAt(j - 1)) {
        v = math.min(v, d0[j - 2] + 1);
      }
      d2[j] = v;
      rowMin = math.min(rowMin, v);
    }
    if (rowMin > max) return max + 1;
    d0 = d1;
    d1 = d2;
  }
  return d1[m];
}

class HsnIndex {
  HsnIndex._(this.units, this.aliases, this.sourceLabel);

  final List<HsnUnit> units;
  final List<HsnAlias> aliases;
  final String sourceLabel;
  final Map<String, List<int>> _index = {};
  final Map<String, double> _idf = {};
  late final List<String> _vocab;

  static Future<HsnIndex>? _loading;

  /// Loads and indexes the data once, off the UI thread.
  static Future<HsnIndex> load() => _loading ??= () async {
    final master = await rootBundle.loadString(AppAssets.data('hsn_master.json'));
    final aliases = await rootBundle.loadString(AppAssets.data('hsn_aliases.json'));
    return compute(_build, [master, aliases]);
  }();

  static HsnIndex _build(List<String> raw) {
    final m = jsonDecode(raw[0]) as Map<String, dynamic>;
    final a = jsonDecode(raw[1]) as Map<String, dynamic>;
    final goods = <String, String>{for (final e in (m['goods'] as List)) e[0] as String: e[1] as String};
    final services = <String, String>{for (final e in (m['services'] as List)) e[0] as String: e[1] as String};

    final units = <HsnUnit>[];
    void addUnits(Map<String, String> src, HsnKind kind) {
      final codes = src.keys.toList()..sort();
      final byUnit = <String, List<HsnLine>>{};
      final unitCodes = <String>{};
      for (final c in codes) {
        if (c.length == 6) unitCodes.add(c);
      }
      for (final c in codes) {
        if (c.length == 8) {
          final p = c.substring(0, 6);
          unitCodes.add(p);
          byUnit.putIfAbsent(p, () => []).add(HsnLine(c, src[c]!));
        }
      }
      // Headings with nothing below them become their own result.
      final covered = {for (final u in unitCodes) u.substring(0, 4)};
      for (final c in codes) {
        if (c.length == 4 && !covered.contains(c)) unitCodes.add(c);
      }
      for (final u in unitCodes.toList()..sort()) {
        final h = u.substring(0, 4);
        final headingTitle = src[h] ?? '';
        final title = src[u] ?? headingTitle;
        final unit = HsnUnit(
          code: u,
          kind: kind,
          title: title,
          headingCode: h,
          headingTitle: u.length == 4 ? '' : headingTitle,
          lines: byUnit[u] ?? const [],
        );
        void addTokens(String text, double w) {
          for (final t in tokenize(text)) {
            if ((unit.tokens[t] ?? 0) < w) unit.tokens[t] = w;
          }
        }

        addTokens(title, 1);
        for (final l in unit.lines) {
          addTokens(l.description, 0.9);
        }
        addTokens(headingTitle, 0.55);
        units.add(unit);
      }
    }

    addUnits(goods, HsnKind.goods);
    addUnits(services, HsnKind.services);

    final aliases = <HsnAlias>[
      for (final e in (a['aliases'] as List).cast<Map<String, dynamic>>())
        HsnAlias(
          e['label'] as String,
          (e['terms'] as List).map((t) => normalise(t as String)).where((t) => t.isNotEmpty).toList(),
          List<String>.from(e['codes'] as List),
        ),
    ];

    final src = m['source'] as Map<String, dynamic>?;
    final idx = HsnIndex._(units, aliases, src == null ? '' : '${src['name']} (downloaded ${src['downloaded']})');
    for (var i = 0; i < units.length; i++) {
      for (final t in units[i].tokens.keys) {
        idx._index.putIfAbsent(t, () => []).add(i);
      }
    }
    idx._index.forEach((t, l) => idx._idf[t] = math.log(1 + units.length / l.length));
    idx._vocab = idx._index.keys.toList();
    return idx;
  }

  int get goodsCount => units.where((u) => u.kind == HsnKind.goods).length;

  List<HsnUnit> _byPrefix(String prefix, HsnKind? kind) => units
      .where(
        (u) =>
            (kind == null || u.kind == kind) &&
            (u.code.startsWith(prefix) || prefix.startsWith(u.code) || u.lines.any((l) => l.code.startsWith(prefix))),
      )
      .toList();

  /// Word variants in the vocabulary for a typed token: exact, prefix, typo.
  List<(String, double)> _variants(String t, Map<String, String> corrected) {
    final out = <(String, double)>[];
    if (_index.containsKey(t)) out.add((t, 1));
    if (t.length >= 3) {
      for (final v in _vocab) {
        if (v != t && v.startsWith(t)) out.add((v, 0.7));
      }
    }
    if (out.isEmpty && t.length >= 4) {
      final max = t.length >= 7 ? 2 : 1;
      String? best;
      var bestD = max + 1;
      for (final v in _vocab) {
        final d = _editDistance(t, v, max);
        if (d <= max) {
          out.add((v, d == 1 ? 0.6 : 0.45));
          if (d < bestD) {
            bestD = d;
            best = v;
          }
        }
      }
      if (best != null) corrected[t] = best;
    }
    return out;
  }

  Map<int, double> _tokenScores(String t, Map<String, String> corrected) {
    final best = <int, double>{};
    for (final (v, f) in _variants(t, corrected)) {
      final idf = (_idf[v] ?? 1) * f;
      for (final i in _index[v]!) {
        final w = units[i].tokens[v]! * idf;
        if (w > (best[i] ?? 0)) best[i] = w;
      }
    }
    return best;
  }

  /// Finds aliases in the query. Returns matched aliases and the words left over.
  (List<HsnAlias>, List<String>) _matchAliases(String q, Map<String, String> corrected) {
    var words = q.split(' ').where((w) => w.isNotEmpty).toList();
    final found = <HsnAlias>[];
    // Multi-word terms first ("cold drink", "kali mirch").
    for (final al in aliases) {
      for (final term in al.terms.where((t) => t.contains(' '))) {
        final tw = term.split(' ');
        for (var i = 0; i + tw.length <= words.length; i++) {
          var ok = true;
          for (var k = 0; k < tw.length; k++) {
            if (stem(words[i + k]) != stem(tw[k])) ok = false;
          }
          if (ok) {
            if (!found.contains(al)) found.add(al);
            words = [...words.sublist(0, i), ...words.sublist(i + tw.length)];
            break;
          }
        }
      }
    }
    final rest = <String>[];
    for (final w in words) {
      HsnAlias? hit;
      for (final al in aliases) {
        if (al.terms.any((t) => !t.contains(' ') && (t == w || stem(t) == stem(w)))) {
          hit = al;
          break;
        }
      }
      if (hit == null && w.length >= 5) {
        // Typo tolerance for everyday names (e.g. "jeeraa", "haldii").
        for (final al in aliases) {
          final t = al.terms
              .where((t) => !t.contains(' '))
              .firstWhere((t) => t.length >= 4 && _editDistance(w, t, 1) <= 1, orElse: () => '');
          if (t.isNotEmpty) {
            hit = al;
            corrected[w] = t;
            break;
          }
        }
      }
      if (hit != null) {
        if (!found.contains(hit)) found.add(hit);
      } else {
        rest.add(w);
      }
    }
    return (found, rest);
  }

  HsnSearchResult search(String query, {HsnKind? kind, int limit = 60}) {
    final raw = query.trim();
    if (raw.isEmpty) return HsnSearchResult.empty;

    // Code or code prefix.
    final digits = raw.replaceAll(RegExp(r'[\s.]'), '');
    if (RegExp(r'^\d{2,8}$').hasMatch(digits)) {
      final hits = _byPrefix(digits, kind);
      return HsnSearchResult(units: hits.take(limit).toList(), total: hits.length);
    }

    final corrected = <String, String>{};
    final q = normalise(raw);
    final (found, restWords) = _matchAliases(q, corrected);
    final rest = restWords.where((w) => !_stop.contains(w)).map(stem).toList();

    // Text scoring for leftover words.
    Map<int, double>? andScores;
    Map<int, double> orScores = {};
    if (rest.isNotEmpty) {
      final per = rest.map((t) => _tokenScores(t, corrected)).toList();
      andScores = Map.of(per.first);
      for (final p in per.skip(1)) {
        andScores.removeWhere((i, _) => !p.containsKey(i));
        andScores.updateAll((i, s) => s + p[i]!);
      }
      for (final p in per) {
        p.forEach((i, s) => orScores[i] = (orScores[i] ?? 0) + s);
      }
    }

    bool kindOk(HsnUnit u) => kind == null || u.kind == kind;

    final ordered = <HsnUnit>[];
    if (found.isNotEmpty) {
      final aliasUnits = <HsnUnit>[];
      for (final al in found) {
        for (final c in al.codes) {
          for (final u in _byPrefix(c, kind)) {
            if (!aliasUnits.contains(u)) aliasUnits.add(u);
          }
        }
      }
      // If more words were typed, use them to narrow the alias results.
      if (andScores != null) {
        final narrowed = aliasUnits.where((u) => andScores!.containsKey(units.indexOf(u))).toList();
        if (narrowed.isNotEmpty) {
          ordered.addAll(narrowed);
        } else {
          ordered.addAll(aliasUnits);
        }
      } else {
        ordered.addAll(aliasUnits);
      }
      return HsnSearchResult(
        units: ordered.take(limit).toList(),
        total: ordered.length,
        aliasLabels: found.map((a) => a.label).toList(),
        corrected: corrected,
      );
    }

    var closest = false;
    var scores = andScores ?? {};
    if (scores.isEmpty && rest.length > 1) {
      scores = orScores;
      closest = scores.isNotEmpty;
    }
    final idxs = scores.keys.where((i) => kindOk(units[i])).toList()
      ..sort((a, b) {
        final c = scores[b]!.compareTo(scores[a]!);
        return c != 0 ? c : units[a].code.compareTo(units[b].code);
      });
    return HsnSearchResult(
      units: idxs.take(limit).map((i) => units[i]).toList(),
      total: idxs.length,
      corrected: corrected,
      closest: closest,
    );
  }
}
