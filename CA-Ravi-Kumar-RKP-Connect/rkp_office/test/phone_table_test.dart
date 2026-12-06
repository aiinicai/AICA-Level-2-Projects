import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:rkp_office/data/pm_models.dart';
import 'package:rkp_office/screens/pm/tasks_screen.dart';

void main() {
  testWidgets('phone task table scrolls sideways with a fixed menu column', (t) async {
    t.view.physicalSize = const Size(390, 900);
    t.view.devicePixelRatio = 1;
    addTearDown(t.view.reset);
    final tasks = [
      for (var i = 0; i < 3; i++)
        PmTask('t$i', {
          'title': 'GSTR 1 Quarterly',
          'periodLabel': 'Jul-Sep 2026',
          'clientName': 'Ajirti Constructions Private Limited with a very long name',
          'status': 'pending',
          'assignees': ['a@x.com'],
          'tags': ['ROC'],
        }),
    ];
    String? menuFor;
    await t.pumpWidget(
      MaterialApp(
        home: Scaffold(
          body: SingleChildScrollView(
            child: PhoneTaskTable(
              tasks: tasks,
              selected: const {},
              hidden: const {},
              onAll: (_) {},
              onPick: (_, _) {},
              onOpen: (_) {},
              menu: (_) => const [PopupMenuItem(value: 'status', child: Text('Change Status'))],
              onMenu: (a, x) => menuFor = '${x.id}:$a',
              onGear: () {},
            ),
          ),
        ),
      ),
    );
    expect(t.takeException(), isNull);
    expect(find.text('DATE'), findsOneWidget);
    expect(find.byIcon(Icons.settings_outlined), findsOneWidget);
    await t.tap(find.byIcon(Icons.more_vert).at(1));
    await t.pumpAndSettle();
    await t.tap(find.text('Change Status'));
    await t.pumpAndSettle();
    expect(menuFor, 't1:status');
  });
}
