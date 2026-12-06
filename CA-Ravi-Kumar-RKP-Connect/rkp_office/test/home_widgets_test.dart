import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:rkp_office/data/models.dart';
import 'package:rkp_office/screens/home_screen.dart';
import 'package:shared_preferences/shared_preferences.dart';

void main() {
  const admin = OfficeUser(email: 'a@x.com', displayName: 'Admin One', role: 'admin', active: true);

  testWidgets('home widgets can be removed and added back', (t) async {
    SharedPreferences.setMockInitialValues({});
    t.view.physicalSize = const Size(900, 3000);
    t.view.devicePixelRatio = 1;
    addTearDown(t.view.reset);
    await t.pumpWidget(
      MaterialApp(
        home: Scaffold(
          body: HomeScreen(me: admin, requests: Stream.value(const <OfficeRequest>[])),
        ),
      ),
    );
    await t.pump(const Duration(milliseconds: 300));
    expect(find.text('Tasks'), findsWidgets);
    expect(find.text('Quick tools'), findsNothing); // hidden by default
    // Add "Quick tools".
    await t.tap(find.byTooltip('Add widget'));
    await t.pumpAndSettle();
    await t.tap(find.text('Quick tools'));
    await t.pumpAndSettle();
    expect(find.text('Quick tools'), findsOneWidget);
    // Remove it again from its own card menu.
    final card = find
        .ancestor(of: find.text('Quick tools'), matching: find.byType(Column))
        .evaluate()
        .map((e) => find.byElementPredicate((x) => x == e))
        .firstWhere((f) => find.descendant(of: f, matching: find.byTooltip('Widget options')).evaluate().isNotEmpty);
    await t.tap(find.descendant(of: card, matching: find.byTooltip('Widget options')).first);
    await t.pumpAndSettle();
    await t.tap(find.text('Remove widget'));
    await t.pumpAndSettle();
    expect(find.text('Quick tools'), findsNothing);
  });

  testWidgets('computer layout has two columns without errors', (t) async {
    SharedPreferences.setMockInitialValues({});
    t.view.physicalSize = const Size(1500, 2400);
    t.view.devicePixelRatio = 1;
    addTearDown(t.view.reset);
    await t.pumpWidget(
      MaterialApp(
        home: Scaffold(
          body: HomeScreen(me: admin, requests: Stream.value(const <OfficeRequest>[])),
        ),
      ),
    );
    await t.pump(const Duration(milliseconds: 300));
    expect(find.text('Requests'), findsWidgets);
    expect(find.text('Renewals due'), findsOneWidget);
    expect(find.text('Compliance calendar'), findsOneWidget);
  });

  testWidgets('period picker: monthly, quarterly and financial year', (t) async {
    TaskRange? got;
    await t.pumpWidget(
      MaterialApp(
        home: Scaffold(
          body: Builder(
            builder: (c) => Center(
              child: TextButton(
                onPressed: () async => got = await showPeriodPopover(c, const Offset(10, 10), null),
                child: const Text('open'),
              ),
            ),
          ),
        ),
      ),
    );
    await t.tap(find.text('open'));
    await t.pumpAndSettle();
    await t.tap(find.text('Oct'));
    await t.pump();
    await t.tap(find.text('Apply'));
    await t.pumpAndSettle();
    expect(got!.label, 'Oct - ${DateTime.now().year}');
    expect(got!.start, DateTime(DateTime.now().year, 10));

    await t.tap(find.text('open'));
    await t.pumpAndSettle();
    await t.tap(find.text('Quarterly'));
    await t.pumpAndSettle();
    await t.tap(find.text('Jan-Mar'));
    await t.pump();
    await t.tap(find.text('Apply'));
    await t.pumpAndSettle();
    expect(got!.endExclusive, DateTime(DateTime.now().year, 4));

    await t.tap(find.text('open'));
    await t.pumpAndSettle();
    await t.tap(find.text('Yearly'));
    await t.pumpAndSettle();
    await t.tap(find.text('2026-27'));
    await t.pump();
    await t.tap(find.text('Apply'));
    await t.pumpAndSettle();
    expect(got!.label, 'FY 2026-27');
    expect(got!.start, DateTime(2026, 4));
    expect(got!.endExclusive, DateTime(2027, 4));

    await t.tap(find.text('open'));
    await t.pumpAndSettle();
    await t.tap(find.text('All Time'));
    await t.pumpAndSettle();
    await t.tap(find.text('Apply'));
    await t.pumpAndSettle();
    expect(got!.isAll, isTrue);
  });

  testWidgets('team member does not see the team filter', (t) async {
    SharedPreferences.setMockInitialValues({});
    const member = OfficeUser(email: 'm@x.com', displayName: 'Member', role: 'staff', active: true);
    await t.pumpWidget(
      MaterialApp(
        home: Scaffold(
          body: HomeScreen(me: member, requests: Stream.value(const <OfficeRequest>[])),
        ),
      ),
    );
    await t.pump(const Duration(milliseconds: 300));
    expect(find.textContaining('Showing:'), findsNothing);
  });
}
