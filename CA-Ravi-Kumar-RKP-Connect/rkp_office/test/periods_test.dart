import 'package:flutter_test/flutter_test.dart';
import 'package:rkp_office/data/periods.dart';

void main() {
  test('AOC-4 yearly, completed period: FY 2026-27 created 1 Oct 2027, due 28 Oct', () {
    const s = Schedule(frequency: Frequency.yearly, creationDay: 1, creationMonthOffset: 6, dueDay: 28);
    final p = periodOf(Frequency.yearly, DateTime(2026, 6, 1));
    expect(p.label, 'FY 2026-27');
    expect(s.creationDate(p), DateTime(2027, 10, 1));
    expect(s.dueDate(p), DateTime(2027, 10, 28));
  });
  test('yearly running period is created inside the FY', () {
    const s = Schedule(frequency: Frequency.yearly, forCompletedPeriod: false, creationDay: 1, creationMonthOffset: 6, dueDay: 28);
    expect(s.creationDate(periodOf(Frequency.yearly, DateTime(2026, 6, 1))), DateTime(2026, 10, 1));
  });
  test('monthly GSTR-3B: Oct 2026 created 1 Nov, due 20 Nov', () {
    const s = Schedule(frequency: Frequency.monthly, creationDay: 1, dueDay: 20);
    final p = periodOf(Frequency.monthly, DateTime(2026, 10, 9));
    expect(p.key, '2026-10');
    expect(s.dueDate(p), DateTime(2026, 11, 20));
  });
  test('quarterly TDS return: Q2 2026-27 due 31 Oct', () {
    const s = Schedule(frequency: Frequency.quarterly, creationDay: 1, dueDay: 31);
    final p = periodOf(Frequency.quarterly, DateTime(2026, 8, 1));
    expect(p.label, 'Q2 2026-27');
    expect(s.dueDate(p), DateTime(2026, 10, 31));
    expect(periodOf(Frequency.quarterly, DateTime(2027, 2, 1)).label, 'Q4 2026-27');
  });
  test('day clamps to month end (31 -> 30 Nov)', () {
    const s = Schedule(frequency: Frequency.monthly, creationDay: 1, dueDay: 31);
    expect(s.dueDate(periodOf(Frequency.monthly, DateTime(2026, 10, 1))), DateTime(2026, 11, 30));
  });
  test('periodsCreatedBetween finds each period once', () {
    const s = Schedule(frequency: Frequency.monthly, creationDay: 1, dueDay: 20);
    final ps = s.periodsCreatedBetween(DateTime(2026, 10, 15), DateTime(2027, 1, 2));
    expect(ps.map((p) => p.key), ['2026-10', '2026-11', '2026-12']);
  });
  test('yearly month offset helpers', () {
    expect(Schedule.yearlyOffsetForMonth(10), 6);
    expect(Schedule.monthForYearlyOffset(6), 10);
    expect(Schedule.monthForYearlyOffset(9), 1);
  });
}
