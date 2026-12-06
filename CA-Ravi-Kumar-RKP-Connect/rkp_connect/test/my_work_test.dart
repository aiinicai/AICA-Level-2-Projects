// Client portal "My Work" with the in-memory DemoBackend. Run with
// --update-goldens to write the screenshots (360 dp, English and Hindi).
import 'dart:io';

import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:rkp_connect/app/lang.dart';
import 'package:rkp_connect/app/theme.dart';
import 'package:rkp_connect/backend/demo_backend.dart';
import 'package:rkp_connect/backend/session.dart';
import 'package:rkp_connect/data/account_models.dart';
import 'package:rkp_connect/screens/account/my_work_screen.dart';
import 'package:rkp_connect/screens/shell.dart';
import 'package:shared_preferences/shared_preferences.dart';

Future<void> _loadFonts() async {
  final dir = '${Platform.environment['FLUTTER_ROOT']}/bin/cache/artifacts/material_fonts';
  Future<void> load(String family, List<String> files) async {
    final l = FontLoader(family);
    for (final f in files) {
      l.addFont(Future.value(ByteData.view(File('$dir/$f').readAsBytesSync().buffer)));
    }
    await l.load();
  }

  await load('Roboto', ['Roboto-Regular.ttf', 'Roboto-Medium.ttf', 'Roboto-Bold.ttf', 'Roboto-Black.ttf']);
  await load('MaterialIcons', ['MaterialIcons-Regular.otf']);
  await (FontLoader(
    'NotoSansDevanagari',
  )..addFont(Future.value(ByteData.view(File('test/fonts/NotoSansDevanagari.ttf').readAsBytesSync().buffer)))).load();
}

DemoBackend _backend({bool two = true}) {
  final b = DemoBackend(signedIn: true)
    ..demoLinks = ClientLinks(
      ids: two ? const ['c1', 'c2'] : const ['c1'],
      names: two ? const {'c1': 'Amit Kumar', 'c2': 'Amit Traders'} : const {},
    );
  b.demoPortalTasks['c1'] = [
    PortalTask(
      id: 't1',
      clientId: 'c1',
      clientName: 'Amit Kumar',
      name: 'Income Tax Return',
      serviceName: 'Income Tax Return',
      periodLabel: 'AY 2026-27',
      fy: '2025-26',
      status: 'documents_awaited',
      note: 'Please share Form 16 and the FD interest certificate.',
      dueDate: DateTime(2026, 12, 31),
      updatedAt: DateTime(2026, 11, 30),
    ),
    PortalTask(
      id: 't2',
      clientId: 'c1',
      name: 'GSTR-3B',
      periodLabel: 'Oct 2026',
      fy: '2026-27',
      status: 'in_progress',
      dueDate: DateTime(2026, 11, 20),
      updatedAt: DateTime(2026, 11, 29),
    ),
    PortalTask(
      id: 't3',
      clientId: 'c1',
      name: 'GSTR-1',
      serviceName: 'GST Returns',
      periodLabel: 'Oct 2026',
      fy: '2026-27',
      status: 'filed',
      completedDate: DateTime(2026, 11, 11),
      updatedAt: DateTime(2026, 11, 11),
    ),
  ];
  b.demoPortalDocs['c1'] = [
    PortalDoc(
      id: 'd1',
      clientId: 'c1',
      taskId: 't3',
      name: 'GSTR-1 Oct 2026 ARN.pdf',
      sizeBytes: 182000,
      storagePath: 'x',
      createdAt: DateTime(2026, 11, 11),
    ),
    PortalDoc(id: 'd2', clientId: 'c1', name: 'PAN card.pdf', sizeBytes: 98000, storagePath: 'y', createdAt: DateTime(2026, 11, 2)),
  ];
  return b;
}

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();
  setUpAll(_loadFonts);

  Future<void> pump(WidgetTester t, DemoBackend b, {double height = 1300, Widget home = const MyWorkScreen()}) async {
    SharedPreferences.setMockInitialValues({});
    t.view.physicalSize = Size(360 * 2, height * 2);
    t.view.devicePixelRatio = 2;
    addTearDown(t.view.reset);
    await t.runAsync(() async {
      await Session.instance.useForTest(b);
      await t.pumpWidget(MaterialApp(debugShowCheckedModeBanner: false, theme: buildAppTheme(), home: home));
      await Future.delayed(const Duration(milliseconds: 200));
    });
    // Inner streams subscribe after each build: let them deliver.
    for (var i = 0; i < 3; i++) {
      await t.pump(const Duration(milliseconds: 100));
      await t.runAsync(() => Future.delayed(const Duration(milliseconds: 50)));
    }
    await t.pump(const Duration(milliseconds: 300));
  }

  testWidgets('my work: statuses, office message, documents, switcher', (t) async {
    await pump(t, _backend());
    expect(find.text('Documents Awaited'), findsOneWidget);
    expect(find.text('Please share Form 16 and the FD interest certificate.'), findsOneWidget);
    expect(find.text('Filed'), findsOneWidget);
    expect(find.text('PAN card.pdf'), findsOneWidget);
    expect(find.text('GSTR-1 Oct 2026 ARN.pdf'), findsOneWidget);
    expect(find.text('Amit Traders'), findsOneWidget);
    await expectLater(find.byType(MaterialApp), matchesGoldenFile('goldens/v_my_work.png'));
    await t.tap(find.text('Amit Traders'));
    for (var i = 0; i < 3; i++) {
      await t.pump(const Duration(milliseconds: 100));
      await t.runAsync(() => Future.delayed(const Duration(milliseconds: 50)));
    }
    expect(find.text('No work to show yet'), findsOneWidget);
  });

  testWidgets('hi_my_work', (t) async {
    Lang.current = AppLang.hi;
    addTearDown(() => Lang.current = AppLang.en);
    await pump(t, _backend(), height: 1400);
    await expectLater(find.byType(MaterialApp), matchesGoldenFile('goldens/hi_v_my_work.png'));
  });

  testWidgets('one client without a saved name shows the name from its tasks', (t) async {
    await pump(t, _backend(two: false));
    expect(find.text('Amit Kumar'), findsOneWidget);
    expect(find.byType(ChoiceChip), findsNothing);
  });

  testWidgets('my documents: grouped by service', (t) async {
    await pump(t, _backend(), home: const MyDocumentsScreen(), height: 900);
    expect(find.text('GST Returns'), findsOneWidget);
    expect(find.text('Other documents'), findsOneWidget);
    await expectLater(find.byType(MaterialApp), matchesGoldenFile('goldens/v_my_documents.png'));
  });

  testWidgets('linked client: bottom bar shows My Work and My Documents', (t) async {
    await pump(t, _backend(), home: const AppShell(), height: 900);
    expect(find.text('My Work'), findsWidgets);
    expect(find.text('Documents'), findsOneWidget);
    expect(find.descendant(of: find.byType(NavigationBar), matching: find.text('Profile')), findsNothing);
    await t.tap(find.text('Documents'));
    for (var i = 0; i < 3; i++) {
      await t.pump(const Duration(milliseconds: 100));
      await t.runAsync(() => Future.delayed(const Duration(milliseconds: 50)));
    }
    expect(find.text('GST Returns'), findsOneWidget);
  });

  testWidgets('error shows its code', (t) async {
    await t.pumpWidget(
      MaterialApp(home: Scaffold(body: portalError('Could not load your work', Exception('[cloud_firestore/permission-denied] Missing')))),
    );
    expect(find.text('Code: permission-denied'), findsOneWidget);
  });
}
