/// Services from a Practive "Services report" (Excel or CSV): Service,
/// Status, Recurring, Frequency, SAC, GST Rate (%), Default Billing Rate
/// (task counts and clients are ignored). Also reads Practive's Services
/// import template, which has the due dates and checklists too.
class ImportedService {
  const ImportedService({
    required this.name,
    required this.enabled,
    required this.recurring,
    required this.frequency,
    required this.sac,
    required this.gstPct,
    required this.rate,
    this.schedule,
    this.checklist = const [],
    this.checklistRequired = false,
    this.docRequestText = '',
  });
  final String name;
  final bool enabled, recurring;
  final String frequency; // monthly | quarterly | yearly
  final String sac;
  final double gstPct;
  final double? rate;

  /// From the Practive import template only: when tasks are made and due.
  final ImportedSchedule? schedule;
  final List<String> checklist;
  final bool checklistRequired;

  /// Doc. Collection Request message (template); empty = off.
  final String docRequestText;

  /// Matches names that differ only in spaces, dashes or case
  /// ("GSTR 3B-Quarterly" = "GSTR 3B Quarterly").
  String get key => serviceKey(name);

  Map<String, dynamic> toData() => {
    'name': name,
    'enabled': enabled,
    'recurring': recurring,
    'frequency': frequency,
    'sac': sac,
    'gstPct': gstPct,
    'rate': rate,
    ...?schedule?.toData(),
    if (checklist.isNotEmpty) 'checklist': checklist,
    if (checklistRequired) 'checklistRequired': true,
    if (docRequestText.isNotEmpty) ...{'docRequestAuto': true, 'docRequestText': docRequestText},
  };

  /// Only the schedule and checklist, for a service already in RKP Desk.
  Map<String, dynamic> scheduleData() => {
    ...?schedule?.toData(),
    if (checklist.isNotEmpty) 'checklist': checklist,
    if (checklistRequired) 'checklistRequired': true,
  };
}

String serviceKey(String name) => name.toLowerCase().replaceAll(RegExp(r'[^a-z0-9]'), '');

/// Desk schedule fields (see Schedule in periods.dart).
class ImportedSchedule {
  const ImportedSchedule({
    required this.forCompletedPeriod,
    required this.creationDay,
    required this.creationMonthOffset,
    required this.dueDay,
    required this.dueMonthOffset,
  });
  final bool forCompletedPeriod;
  final int creationDay, creationMonthOffset, dueDay, dueMonthOffset;

  Map<String, dynamic> toData() => {
    'forCompletedPeriod': forCompletedPeriod,
    'creationDay': creationDay,
    'creationMonthOffset': creationMonthOffset,
    'dueDay': dueDay,
    'dueMonthOffset': dueMonthOffset,
  };
}

const _monthNames = ['jan', 'feb', 'mar', 'apr', 'may', 'jun', 'jul', 'aug', 'sep', 'oct', 'nov', 'dec'];

/// "1st", "15th", "Last Day" -> 1, 15, 31 (31 is clamped to the month end).
int? _dayOf(String v) {
  final s = v.toLowerCase().trim();
  if (s.isEmpty) return null;
  if (s.startsWith('last')) return 31;
  final n = int.tryParse(RegExp(r'\d+').firstMatch(s)?.group(0) ?? '');
  return n == null || n < 1 || n > 31 ? null : n;
}

/// "First".."Third" (month of the quarter) -> 0..2.
int? _nthMonth(String v) => switch (v.toLowerCase().trim()) {
  'first' => 0,
  'second' => 1,
  'third' => 2,
  _ => null,
};

/// "01-Oct" (also a date cell like 2026-10-01) -> (day, month).
(int, int)? _dayMonth(String v) {
  final s = v.trim().toLowerCase();
  final m = RegExp(r'^(\d{1,2})[-\s/]([a-z]{3})').firstMatch(s);
  if (m != null) {
    final mo = _monthNames.indexOf(m.group(2)!);
    if (mo >= 0) return (int.parse(m.group(1)!), mo + 1);
  }
  final d = DateTime.tryParse(s);
  return d == null ? null : (d.day, d.month);
}

/// Practive import template: one row per service with the schedule.
ImportedSchedule? _templateSchedule(String freq, String Function(String) c) {
  final last = c('period').toLowerCase() != 'current';
  switch (freq) {
    case 'monthly':
      final cd = _dayOf(c('mCreate')), dd = _dayOf(c('mDue'));
      if (cd == null || dd == null) return null;
      return ImportedSchedule(
        forCompletedPeriod: last,
        creationDay: cd,
        creationMonthOffset: 0,
        dueDay: dd,
        dueMonthOffset: dd < cd ? 1 : 0,
      );
    case 'quarterly':
      final cd = _dayOf(c('qCreate')), dd = _dayOf(c('qDue'));
      final cm = _nthMonth(c('qCreateM')) ?? 0, dm = _nthMonth(c('qDueM')) ?? cm;
      if (cd == null || dd == null) return null;
      var gap = dm - cm;
      if (gap < 0 || (gap == 0 && dd < cd)) gap += 3;
      return ImportedSchedule(forCompletedPeriod: last, creationDay: cd, creationMonthOffset: cm, dueDay: dd, dueMonthOffset: gap);
    case 'yearly':
      final cr = _dayMonth(c('yCreate')), du = _dayMonth(c('yDue'));
      if (cr == null || du == null) return null;
      var gap = (du.$2 - cr.$2 + 12) % 12;
      if (gap == 0 && du.$1 < cr.$1) gap = 12;
      return ImportedSchedule(
        forCompletedPeriod: last,
        creationDay: cr.$1,
        creationMonthOffset: (cr.$2 - 4 + 12) % 12,
        dueDay: du.$1,
        dueMonthOffset: gap,
      );
  }
  return null;
}

/// Practive's Services import template (the sheet used to import services
/// into Practive): "Service Name*", "Is Enabled?*", "Is Recurring?*",
/// schedule columns under Monthly / Quarterly / Half-Yearly / Yearly,
/// "Task Creation Period", SAC, rate, GST %, checklist and doc request.
List<ImportedService> _fromTemplate(List<List<String>> rows, int h) {
  final head = [for (final c in rows[h]) _norm(c)];
  final sub = h + 1 < rows.length ? [for (final c in rows[h + 1]) _norm(c)] : const <String>[];
  int col(bool Function(String) f) => head.indexWhere(f);
  final group = <String, int>{
    for (final g in ['monthly', 'quarterly', 'half yearly', 'yearly']) g: head.indexOf(g),
  };
  String cell(List<String> r, int i) => i < 0 || i >= r.length ? '' : r[i].trim();
  // Sub-columns of a group: Creation Date, (Creation Month), Due Date, (Due Month).
  int subCol(String g, String name) {
    final start = group[g] ?? -1;
    if (start < 0) return -1;
    for (var i = start; i < sub.length && i < start + 4; i++) {
      if (i > start && head[i].isNotEmpty) break;
      if (sub[i] == name) return i;
    }
    return -1;
  }

  final cols = {
    'name': col((h) => h.startsWith('service name')),
    'enabled': col((h) => h.startsWith('is enabled')),
    'recurring': col((h) => h.startsWith('is recurring')),
    'checkReq': col((h) => h.startsWith('is checklist completion required')),
    'freq': col((h) => h.contains('frequency')),
    'period': col((h) => h.startsWith('task creation period')),
    'sac': col((h) => h.startsWith('sac')),
    'rate': col((h) => h.startsWith('default billing rate')),
    'gst': col((h) => h.startsWith('gst')),
    'checklist': col((h) => h == 'checklist'),
    'docReq': col((h) => h.startsWith('create doc')),
    'docMsg': col((h) => h.startsWith('doc collection request default message')),
    'mCreate': subCol('monthly', 'creation date'),
    'mDue': subCol('monthly', 'due date'),
    'qCreate': subCol('quarterly', 'creation date'),
    'qCreateM': subCol('quarterly', 'creation month'),
    'qDue': subCol('quarterly', 'due date'),
    'qDueM': subCol('quarterly', 'due month'),
    'yCreate': subCol('yearly', 'creation date'),
    'yDue': subCol('yearly', 'due date'),
  };
  final out = <ImportedService>[];
  final seen = <String>{};
  for (final r in rows.skip(h + 1)) {
    String c(String k) => cell(r, cols[k] ?? -1);
    final name = c('name').replaceAll(RegExp(r'\s+'), ' ');
    if (name.isEmpty || name.toLowerCase().startsWith('enter ') || !seen.add(serviceKey(name))) continue;
    final f = _norm(c('freq'));
    final freq = f.startsWith('month') ? 'monthly' : (f.startsWith('quarter') ? 'quarterly' : 'yearly');
    final recurring = _norm(c('recurring')) == 'yes';
    out.add(
      ImportedService(
        name: name,
        enabled: _norm(c('enabled')) != 'no',
        recurring: recurring,
        frequency: freq,
        sac: c('sac').replaceAll(RegExp(r'\D'), ''),
        gstPct: double.tryParse(c('gst').replaceAll('%', '')) ?? 18,
        rate: double.tryParse(c('rate').replaceAll(RegExp('[^0-9.]'), '')),
        schedule: recurring && !f.startsWith('half') ? _templateSchedule(freq, c) : null,
        checklist: [
          for (final x in c('checklist').split(','))
            if (x.trim().isNotEmpty) x.trim(),
        ],
        checklistRequired: _norm(c('checkReq')) == 'yes',
        docRequestText: _norm(c('docReq')) == 'yes' ? c('docMsg') : '',
      ),
    );
  }
  return out;
}

String _norm(String s) => s.toLowerCase().replaceAll(RegExp(r'[^a-z0-9]+'), ' ').trim();

/// Throws [FormatException] when the file has no "Service" column.
List<ImportedService> servicesFromSheet(List<List<String>> rows) {
  var h = -1;
  for (var i = 0; i < rows.length && i < 6; i++) {
    if (rows[i].any((c) => _norm(c) == 'service' || _norm(c) == 'service name')) {
      h = i;
      break;
    }
  }
  if (h < 0) throw const FormatException('This file has no "Service" column. Please choose the Services report from Practive.');
  final head = [for (final c in rows[h]) _norm(c)];
  if (head.any((c) => c.startsWith('is recurring'))) return _fromTemplate(rows, h);
  int col(List<String> names) => head.indexWhere(names.contains);
  final cName = col(['service', 'service name']);
  final cStatus = col(['status']);
  final cRec = col(['recurring']);
  final cFreq = col(['frequency']);
  final cSac = col(['sac', 'sac code']);
  final cGst = col(['gst rate', 'gst rate %', 'gst']);
  final cRate = col(['default billing rate', 'billing rate', 'rate', 'fee']);
  String cell(List<String> r, int i) => i < 0 || i >= r.length ? '' : r[i].trim();

  final out = <ImportedService>[];
  final seen = <String>{};
  for (final r in rows.skip(h + 1)) {
    final name = cell(r, cName).replaceAll(RegExp(r'\s+'), ' ');
    if (name.isEmpty || !seen.add(name.toLowerCase())) continue;
    final f = _norm(cell(r, cFreq));
    final freq = f.startsWith('month') ? 'monthly' : (f.startsWith('quarter') ? 'quarterly' : 'yearly');
    final status = _norm(cell(r, cStatus));
    out.add(
      ImportedService(
        name: name,
        enabled: status.isEmpty || status == 'active',
        recurring: _norm(cell(r, cRec)) == 'yes',
        frequency: freq,
        sac: cell(r, cSac).replaceAll(RegExp(r'\D'), ''),
        gstPct: double.tryParse(cell(r, cGst).replaceAll('%', '')) ?? 18,
        rate: double.tryParse(cell(r, cRate).replaceAll(RegExp('[^0-9.]'), '')),
      ),
    );
  }
  return out;
}
