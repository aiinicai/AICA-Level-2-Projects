import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:rkp_office/data/models.dart';
import 'package:rkp_office/screens/shell.dart';
import 'package:shared_preferences/shared_preferences.dart';

void main() {
  const staff = OfficeUser(email: 's@x.com', displayName: 'Staff One', role: 'staff', active: true);

  testWidgets('menu groups open in place and go to pages', (t) async {
    SharedPreferences.setMockInitialValues({});
    DeskTab? went;
    await t.pumpWidget(
      MaterialApp(
        home: Scaffold(
          body: SizedBox(
            width: 240,
            child: DeskMenu(me: staff, current: DeskTab.home, onGo: (tab, {filter, service, period}) => went = tab),
          ),
        ),
      ),
    );
    expect(find.text('All requests'), findsNothing);
    expect(find.text('My tasks'), findsOneWidget); // direct item (Practive)
    expect(find.text('Services'), findsNothing); // admin only
    expect(find.byIcon(Icons.add_circle_outline), findsNothing); // + is admin only
    await t.tap(find.text('My tasks'));
    expect(went, DeskTab.tasks);
    expect(t.takeException(), isNull);
  });

  testWidgets('closed side bar shows icons only', (t) async {
    SharedPreferences.setMockInitialValues({});
    await t.pumpWidget(
      MaterialApp(
        home: Scaffold(
          body: SizedBox(
            width: 72,
            child: DeskMenu(me: staff, current: DeskTab.tasks, onGo: (tab, {filter, service, period}) {}, compact: true),
          ),
        ),
      ),
    );
    expect(find.byType(IconButton), findsWidgets);
    expect(t.takeException(), isNull);
  });
}
