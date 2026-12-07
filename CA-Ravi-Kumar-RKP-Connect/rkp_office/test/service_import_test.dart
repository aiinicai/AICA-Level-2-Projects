import 'dart:io';

import 'package:flutter_test/flutter_test.dart';
import 'package:rkp_office/data/service_import.dart';
import 'package:rkp_office/data/sheet_reader.dart';

void main() {
  test('Practive services report', () {
    final rows = readSheet('services-report.csv', File('test/practive_services_report.csv').readAsBytesSync());
    final s = servicesFromSheet(rows);
    expect(s.length, 44);
    final byName = {for (final x in s) x.name: x};
    expect(byName.containsKey('Annual Reconciliation'), isTrue); // trailing space trimmed
    final g = byName['GSTR 3B Quarterly']!;
    expect((g.recurring, g.frequency, g.sac, g.gstPct, g.rate), (true, 'quarterly', '998232', 18.0, 1500.0));
    final itr = byName['ITR']!;
    expect((itr.recurring, itr.frequency, itr.rate), (true, 'yearly', 2000.0));
    expect(byName['GSTR 1 Monthly']!.frequency, 'monthly');
    final abc = byName['ABC']!;
    expect((abc.recurring, abc.rate, abc.enabled), (false, null, true));
    expect(s.where((x) => x.recurring).length, 26);
  });

  test('Practive services import template (with schedules)', () {
    final rows = readSheet('import-services1.xlsx', File('test/practive_services_template.xlsx').readAsBytesSync());
    final s = servicesFromSheet(rows);
    expect(s.length, 29);
    final by = {for (final x in s) x.key: x};
    // CMP-08: last quarter, created 1st of first month, due 18th.
    final cmp = by[serviceKey('CMP-08')]!.schedule!;
    expect((cmp.forCompletedPeriod, cmp.creationDay, cmp.creationMonthOffset, cmp.dueDay, cmp.dueMonthOffset), (true, 1, 0, 18, 0));
    // Advance tax: current quarter, 1st and 15th of the third month.
    final adv = by[serviceKey('ADVANCE TAX')]!.schedule!;
    expect((adv.forCompletedPeriod, adv.creationMonthOffset, adv.dueDay), (false, 2, 15));
    // AOC-4: yearly, created 1 Oct (6 months after April), due 30 Oct.
    final aoc = by[serviceKey('AOC-4')]!.schedule!;
    expect((aoc.creationDay, aoc.creationMonthOffset, aoc.dueDay, aoc.dueMonthOffset), (1, 6, 30, 0));
    // Tax audit: 1 Apr to 30 Sep.
    final ta = by[serviceKey('TAX AUDIT [ IT ACT]')]!;
    expect((ta.schedule!.creationMonthOffset, ta.schedule!.dueMonthOffset, ta.rate), (0, 5, 15000.0));
    // 24Q: due "Last Day" of the first month.
    expect(by[serviceKey('24Q')]!.schedule!.dueDay, 31);
    expect(by[serviceKey('GSTR 3B-Monthly')]!.schedule!.dueDay, 20);
    expect(by[serviceKey('GST REGISTRATION')]!.recurring, isFalse);
    expect(by[serviceKey('GST REGISTRATION')]!.schedule, isNull);
    expect(serviceKey('GSTR 3B-Quarterly'), serviceKey('GSTR 3B Quarterly'));
  });
}
