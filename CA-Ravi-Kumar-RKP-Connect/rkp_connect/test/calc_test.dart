import 'package:flutter_test/flutter_test.dart';
import 'package:rkp_connect/screens/tools/interest_calc.dart';

void main() {
  test('234A months or part', () {
    expect(monthsOrPartAfter(DateTime(2026, 7, 31), DateTime(2026, 8, 5)), 1);
    expect(monthsOrPartAfter(DateTime(2026, 7, 31), DateTime(2026, 8, 31)), 1);
    expect(monthsOrPartAfter(DateTime(2026, 7, 31), DateTime(2026, 9, 1)), 2);
    expect(monthsOrPartAfter(DateTime(2026, 9, 15), DateTime(2026, 11, 28)), 3);
    expect(monthsOrPartAfter(DateTime(2026, 7, 31), DateTime(2026, 7, 31)), 0);
  });
  test('TDS calendar months and due date', () {
    expect(calendarMonths(DateTime(2026, 1, 31), DateTime(2026, 2, 8)), 2);
    expect(tdsDepositDue(DateTime(2026, 3, 10)), DateTime(2026, 4, 30));
    expect(tdsDepositDue(DateTime(2026, 12, 10)), DateTime(2027, 1, 7));
    expect(fee234E(100, 5000), 5000);
  });
  test('GST late fee caps', () {
    expect(gstLateFee(days: 10, nil: false, turnover: GstTurnover.upTo1_5Cr), 500);
    expect(gstLateFee(days: 100, nil: false, turnover: GstTurnover.upTo1_5Cr), 2000);
    expect(gstLateFee(days: 100, nil: true, turnover: GstTurnover.above5Cr), 500);
    expect(gstInterest(36500, 10).round(), 180);
  });
}
