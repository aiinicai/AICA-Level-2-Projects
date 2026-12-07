// ignore_for_file: prefer_initializing_formals

import '../app/lang.dart';
import '../app/theme.dart';

String? _s(Map<String, dynamic> j, String k) => j[k] as String?;
List<String> _l(Map<String, dynamic> j, String k) => List<String>.from(j[k] ?? const []);

/// Data with optional Hindi (`<field>_hi`) values. Getters return the
/// Hindi value when the app is in Hindi and the value exists.
class ServiceItem {
  ServiceItem._(this._j, {required this.id, required this.category, required this.iconKey, required this.accent, required this.sortOrder});

  final Map<String, dynamic> _j;
  final String id;
  final String category;
  final String iconKey;
  final Accent accent;
  final int sortOrder;

  String _t(String k, [String fallback = '']) => pick(_s(_j, k) ?? fallback, _s(_j, '${k}_hi'));
  List<String> _list(String k) {
    final en = _l(_j, k);
    final hi = _l(_j, '${k}_hi');
    return Lang.isHi && hi.length == en.length && hi.isNotEmpty ? hi : en;
  }

  String get title => _t('title');

  /// English title (saved on requests, so the office always reads English).
  String get titleEn => _s(_j, 'title') ?? '';
  String get summary => _t('summary');
  String get headline => _s(_j, 'headline') == null ? summary : _t('headline');
  String get timeline => _t('timeline');
  String get description => _t('description');
  List<String> get whoItsFor => _list('whoItsFor');
  List<String> get steps => _list('steps');
  List<String> get documents => _list('documents');

  /// English and Hindi text together, for search in either language.
  String get searchText => [
    for (final k in ['title', 'summary', 'description', 'category']) ...[_s(_j, k) ?? '', _s(_j, '${k}_hi') ?? ''],
  ].join(' ');

  factory ServiceItem.fromJson(Map<String, dynamic> j) => ServiceItem._(
    j,
    id: j['id'] as String,
    category: (j['category'] ?? 'Other') as String,
    iconKey: (j['iconKey'] ?? '') as String,
    accent: accentFromName(j['accent'] as String?),
    sortOrder: (j['sortOrder'] ?? 0) as int,
  );
}

class DueDate {
  DueDate({
    required this.date,
    required String title,
    String? titleHi,
    required this.category,
    required String note,
    String? noteHi,
    this.originalDate,
  }) : _title = title,
       _titleHi = titleHi,
       _note = note,
       _noteHi = noteHi;

  /// Date that applies now (the extended date when there is one).
  final DateTime date;

  /// Set only when the date was extended: the date before the extension.
  final DateTime? originalDate;
  final String _title;
  final String? _titleHi;
  final String category;
  final String _note;
  final String? _noteHi;

  bool get extended => originalDate != null && originalDate != date;
  String get title => pick(_title, _titleHi);
  String get note => pick(_note, _noteHi);

  factory DueDate.fromJson(Map<String, dynamic> j) => DueDate(
    date: DateTime.parse(j['date'] as String),
    originalDate: j['originalDate'] == null ? null : DateTime.parse(j['originalDate'] as String),
    title: j['title'] as String,
    titleHi: _s(j, 'title_hi'),
    category: j['category'] as String,
    note: (j['note'] ?? '') as String,
    noteHi: _s(j, 'note_hi'),
  );

  Map<String, dynamic> toJson() => {
    'date': _iso(date),
    if (originalDate != null) 'originalDate': _iso(originalDate!),
    'title': _title,
    if (_titleHi != null) 'title_hi': _titleHi,
    'category': category,
    'note': _note,
    if (_noteHi != null) 'note_hi': _noteHi,
  };

  Accent get accent => categoryAccent(category);
}

String _iso(DateTime d) => d.toIso8601String().substring(0, 10);

Accent categoryAccent(String category) => switch (category) {
  'GST' => Accent.blue,
  'TDS' => Accent.green,
  'Income Tax' => Accent.orange,
  _ => Accent.blue,
};

class UpdateItem {
  UpdateItem({
    required String title,
    String? titleHi,
    required this.date,
    required String source,
    required String body,
    String? bodyHi,
    required this.iconKey,
    this.url,
  }) : _title = title,
       _titleHi = titleHi,
       _source = source,
       _body = body,
       _bodyHi = bodyHi;
  final String _title;
  final String? _titleHi;
  final DateTime date;
  final String _source;
  final String _body;
  final String? _bodyHi;
  final String iconKey;
  final String? url;

  String get title => pick(_title, _titleHi);
  String get body => pick(_body, _bodyHi);
  String get source => tr(_source);

  factory UpdateItem.fromJson(Map<String, dynamic> j) => UpdateItem(
    title: j['title'] as String,
    titleHi: _s(j, 'title_hi'),
    date: DateTime.parse(j['date'] as String),
    source: (j['source'] ?? 'Firm update') as String,
    body: (j['body'] ?? '') as String,
    bodyHi: _s(j, 'body_hi'),
    iconKey: (j['iconKey'] ?? 'update') as String,
    url: j['url'] as String?,
  );

  Map<String, dynamic> toJson() => {
    'title': _title,
    if (_titleHi != null) 'title_hi': _titleHi,
    'date': date.toIso8601String().substring(0, 10),
    'source': _source,
    'body': _body,
    if (_bodyHi != null) 'body_hi': _bodyHi,
    'iconKey': iconKey,
    if (url != null) 'url': url,
  };
}

class TdsRate {
  TdsRate(this._j);
  final Map<String, dynamic> _j;

  /// Old Income-tax Act, 1961 section (e.g. 194C).
  String get section => _j['section'] as String;

  /// Income-tax Act, 2025 provision (e.g. 393(1) Sl. 6(i)).
  String get newSection => (_j['newSection'] ?? '') as String;

  /// True when sources differ on this row; shown with a "confirm" note.
  bool get verify => _j['verify'] == true;
  String get group => (_j['group'] ?? 'Other') as String;
  String get nature => pick(_j['nature'] as String, _s(_j, 'nature_hi'));
  String get rate => pick(_j['rate'] as String, _s(_j, 'rate_hi'));
  String get threshold => pick(_j['threshold'] as String, _s(_j, 'threshold_hi'));
  String get searchText => '$section $newSection ${_j['nature']} ${_s(_j, 'nature_hi') ?? ''} $group ${_j['rate']}';
  factory TdsRate.fromJson(Map<String, dynamic> j) => TdsRate(j);
}

/// A document checklist (e.g. "ITR: Salaried") with English + Hindi items.
class DocChecklist {
  DocChecklist(this._j);
  final Map<String, dynamic> _j;
  String get id => _j['id'] as String;
  String get iconKey => (_j['iconKey'] ?? '') as String;
  String get title => pick(_j['title'] as String, _s(_j, 'title_hi'));
  List<String> get items {
    final en = _l(_j, 'items');
    final hi = _l(_j, 'items_hi');
    return Lang.isHi && hi.length == en.length && hi.isNotEmpty ? hi : en;
  }

  factory DocChecklist.fromJson(Map<String, dynamic> j) => DocChecklist(j);
}

class Partner {
  Partner(this._j);
  final Map<String, dynamic> _j;
  String get name => (_j['name'] ?? '') as String;
  String get role => pick((_j['role'] ?? '') as String, _s(_j, 'role_hi'));
  String get photo => (_j['photo'] ?? '') as String;

  /// Taller photo shown when the avatar is tapped (falls back to [photo]).
  String get photoFull => (_j['photo_full'] ?? '') as String? ?? '';
  List<String> get credentials {
    final en = _l(_j, 'credentials');
    final hi = _l(_j, 'credentials_hi');
    return Lang.isHi && hi.length == en.length && hi.isNotEmpty ? hi : en;
  }
}

/// About Us content (assets/data/about.json).
class AboutInfo {
  AboutInfo(this._j);
  final Map<String, dynamic> _j;
  String get photo => (_j['photo'] ?? '') as String;
  String get intro => pick((_j['intro'] ?? '') as String, _s(_j, 'intro_hi'));
  String get address => pick((_j['address'] ?? '') as String, _s(_j, 'address_hi'));
  String get hours => pick((_j['hours'] ?? '') as String, _s(_j, 'hours_hi'));
  String get mapQuery => (_j['mapQuery'] ?? '') as String;
  String get teamTitle => pick((_j['teamTitle'] ?? 'Our partners') as String, _s(_j, 'teamTitle_hi'));
  List<Partner> get partners => [for (final p in (_j['partners'] as List? ?? const [])) Partner(p as Map<String, dynamic>)];
}
