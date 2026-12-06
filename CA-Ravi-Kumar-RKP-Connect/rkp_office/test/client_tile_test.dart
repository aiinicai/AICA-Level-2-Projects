import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:rkp_office/data/models.dart';
import 'package:rkp_office/data/pm_models.dart';
import 'package:rkp_office/screens/pm/clients_screen.dart';

void main() {
  const admin = OfficeUser(email: 'a@x.com', displayName: 'Admin One', role: 'admin', active: true);
  final c = Client('c1', {
    'name': 'A Brothers Traders',
    'type': 'Proprietorship',
    'mobile': '+91 79799 40920',
    'tags': ['GST', 'ITR', 'ROC'],
    'assignedUsers': ['a@x.com', 'b@x.com', 'c@x.com', 'd@x.com'],
    'fileNo': '12',
  });

  testWidgets('phone card shows call and WhatsApp', (t) async {
    await t.pumpWidget(
      MaterialApp(
        home: Scaffold(
          body: SizedBox(
            width: 360,
            child: ClientTile(c: c, me: admin, onTap: () {}),
          ),
        ),
      ),
    );
    expect(find.byTooltip('Call'), findsOneWidget);
    expect(find.byTooltip('WhatsApp'), findsOneWidget);
    expect(find.text('+2'), findsOneWidget);
    expect(t.takeException(), isNull);
  });

  testWidgets('team circles show +N', (t) async {
    await t.pumpWidget(const MaterialApp(home: Scaffold(body: TeamCircles(['a@x.com', 'b@x.com', 'c@x.com', 'd@x.com']))));
    expect(find.text('+1'), findsOneWidget);
  });
}
