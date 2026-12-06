import 'package:cloud_firestore/cloud_firestore.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:rkp_office/data/pm_models.dart';
import 'package:rkp_office/screens/pm/task_actions.dart';
import 'package:rkp_office/screens/pm/task_detail_screen.dart';
import 'package:rkp_office/screens/top_bar.dart';
import 'package:rkp_office/widgets/brand.dart';
import 'package:rkp_office/widgets/toast.dart';

PmTask task(Map<String, dynamic> d) =>
    PmTask('t1', {'clientName': 'Abc Ltd', 'serviceName': 'ITR', 'createdOn': Timestamp.fromDate(DateTime(2025, 8, 20)), ...d});

void main() {
  test('history is newest first and gives the date a status was reached', () {
    final t = task({
      'status': 'hold',
      'history': [
        {
          'a': 'Task Status',
          'd': 'Pending to In Progress',
          'by': 'a@x.com',
          's': 'in_progress',
          'at': Timestamp.fromDate(DateTime(2026, 11, 1)),
        },
        {'a': 'Task Status', 'd': 'In Progress to Hold', 'by': 'a@x.com', 's': 'hold', 'at': Timestamp.fromDate(DateTime(2026, 11, 3))},
      ],
      'verified': true,
      'verifiedAt': Timestamp.fromDate(DateTime(2026, 11, 4)),
      'tags': ['ITR'],
    });
    expect(t.history.first.status, 'hold');
    expect(t.enteredOn('in_progress'), DateTime(2026, 11, 1));
    expect(t.verified, isTrue);
    expect(t.tags, ['ITR']);
  });

  testWidgets('timeline shows Hold and colours reached stages', (tester) async {
    final t = task({
      'status': 'hold',
      'history': [
        {'a': 'Task Status', 'd': '', 'by': '', 's': 'hold', 'at': Timestamp.fromDate(DateTime(2026, 11, 3))},
      ],
    });
    await tester.pumpWidget(
      MaterialApp(
        home: Scaffold(body: TaskTimeline(t: t)),
      ),
    );
    expect(find.text('Created'), findsOneWidget);
    expect(find.text('Hold'), findsOneWidget);
    expect(find.text('03-11-2026'), findsOneWidget);
    final completed = tester.widget<Text>(find.text('Completed'));
    expect(completed.style?.color, isNot(taskStatusColor('completed')));
    final hold = tester.widget<Text>(find.text('Hold'));
    expect(hold.style?.color, taskStatusColor('hold'));
  });

  testWidgets('status pill and verified mark', (tester) async {
    final t = task({'status': 'completed', 'verified': true, 'verifiedAt': Timestamp.fromDate(DateTime(2026, 11, 30))});
    await tester.pumpWidget(
      MaterialApp(
        home: Scaffold(body: Row(children: [const TaskStatusPill('in_progress'), VerifiedMark(t)])),
      ),
    );
    expect(find.text('In Progress'), findsOneWidget);
    expect(find.byTooltip('Verified on 30 Nov 2026'), findsOneWidget);
  });

  testWidgets('toast shows at the top and goes away', (tester) async {
    await tester.pumpWidget(
      MaterialApp(
        home: Scaffold(
          body: Builder(
            builder: (c) => TextButton(onPressed: () => showToast(c, 'Status updated'), child: const Text('go')),
          ),
        ),
      ),
    );
    await tester.tap(find.text('go'));
    await tester.pump(const Duration(milliseconds: 300));
    expect(find.text('Status updated'), findsOneWidget);
    expect(tester.getTopLeft(find.text('Status updated')).dy, lessThan(100));
    await tester.pump(const Duration(seconds: 3));
    expect(find.text('Status updated'), findsNothing);
  });

  test('client search needs 3 characters', () {
    ClientCache.clients.value = [
      Client('1', {'name': 'Amit Kumar', 'pan': 'ABCDE1234F'}),
      Client('2', {'name': 'Namita Kumari'}),
      Client('3', {'name': 'Bihar Electronics'}),
    ];
    expect(ClientCache.search('am'), isEmpty);
    expect(ClientCache.search('ami').map((c) => c.name), ['Amit Kumar', 'Namita Kumari']);
    expect(ClientCache.search('abcde').map((c) => c.id), ['1']);
  });

  testWidgets('Update Checklist keeps ticks, renames, deletes and adds steps', (tester) async {
    List<CheckItem>? got;
    final items = [
      CheckItem('Documents Collected', done: true, by: 'a@x.com', at: DateTime(2026, 11, 1)),
      const CheckItem('ITR Prepared'),
      const CheckItem('Old step'),
    ];
    await tester.pumpWidget(
      MaterialApp(
        home: Scaffold(
          body: Builder(
            builder: (c) => TextButton(
              onPressed: () async => got = await showDialog<List<CheckItem>>(
                context: c,
                builder: (_) => ChecklistDialog(items: items),
              ),
              child: const Text('open'),
            ),
          ),
        ),
      ),
    );
    await tester.tap(find.text('open'));
    await tester.pumpAndSettle();
    await tester.enterText(find.widgetWithText(TextField, 'Documents Collected'), 'Documents Received');
    await tester.tap(find.byTooltip('Delete step').last);
    await tester.pump();
    await tester.tap(find.text('Add Step'));
    await tester.pump();
    await tester.enterText(find.byType(TextField).last, 'Submitted');
    await tester.tap(find.text('Save'));
    await tester.pumpAndSettle();
    expect(got!.map((c) => c.text), ['Documents Received', 'ITR Prepared', 'Submitted']);
    expect(got!.first.done, isTrue);
    expect(got!.first.by, 'a@x.com');
  });

  testWidgets('firm name fits the top bar height', (tester) async {
    await tester.pumpWidget(
      const MaterialApp(
        home: Scaffold(
          body: Center(
            child: SizedBox(height: 50, width: 300, child: FirmSignature(size: 15, align: Alignment.centerRight)),
          ),
        ),
      ),
    );
    expect(tester.takeException(), isNull);
  });
}
