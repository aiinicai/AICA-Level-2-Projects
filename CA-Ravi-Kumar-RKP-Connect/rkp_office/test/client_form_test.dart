import 'package:flutter_test/flutter_test.dart';
import 'package:rkp_office/data/pm_models.dart';
import 'package:rkp_office/screens/pm/client_edit_screen.dart';

void main() {
  test('FY choices run three years back to one ahead', () {
    expect(fyChoices(DateTime(2026, 11, 30)), ['2023-24', '2024-25', '2025-26', '2026-27', '2027-28']);
    expect(fyChoices(DateTime(2027, 2, 1)).last, '2027-28');
  });

  test('service keeps the FY each client starts from', () {
    final s = Service('gst', {
      'name': 'GSTR-1',
      'recurring': true,
      'clientIds': ['a', 'b'],
      'clientFrom': {'a': '2025-26'},
    });
    expect(s.clientFrom['a'], '2025-26');
    expect(s.clientFrom['b'], isNull);
  });

  test('client keeps the opening balance', () {
    final c = Client('x', {'name': 'A', 'openingBalance': 1500, 'openingBalanceType': 'Cr'});
    expect(c.openingBalance, 1500);
    expect(c.openingBalanceType, 'Cr');
    expect(Client('y', {'name': 'B'}).openingBalance, isNull);
  });
}
