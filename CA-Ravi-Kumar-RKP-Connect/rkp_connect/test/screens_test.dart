// Renders every Phase 1 screen at 360 dp wide (small phone) and fails on any
// layout overflow. Run with --update-goldens to write screenshots to
// test/goldens/.
import 'dart:io';

import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:rkp_connect/app/lang.dart';
import 'package:rkp_connect/app/theme.dart';
import 'package:rkp_connect/data/gst_rates.dart';
import 'package:rkp_connect/data/hsn_search.dart';
import 'package:rkp_connect/data/repository.dart';
import 'package:rkp_connect/screens/request_gate.dart';
import 'package:rkp_connect/screens/about_screen.dart';
import 'package:rkp_connect/screens/tools/doc_checklist_screen.dart';
import 'package:rkp_connect/screens/service_detail_screen.dart';
import 'package:rkp_connect/screens/shell.dart';
import 'package:rkp_connect/screens/splash_screen.dart';
import 'package:rkp_connect/screens/tools/due_date_calendar_screen.dart';
import 'package:rkp_connect/screens/legal/legal_screen.dart';
import 'package:rkp_connect/screens/tools/how_to_screen.dart';
import 'package:rkp_connect/screens/tools/hsn_finder_screen.dart';
import 'package:rkp_connect/screens/tools/emi_calculator_screen.dart';
import 'package:rkp_connect/screens/tools/gst_calculator_screen.dart';
import 'package:rkp_connect/screens/tools/interest_late_fee_screen.dart';
import 'package:rkp_connect/screens/tools/tds_rates_screen.dart';
import 'package:rkp_connect/screens/tools/latest_updates_screen.dart';
import 'package:rkp_connect/screens/tools/tax_calculator_screen.dart';
import 'package:rkp_connect/screens/welcome_screen.dart';
import 'package:shared_preferences/shared_preferences.dart';

Future<void> _loadFonts() async {
  final dir = '${Platform.environment['FLUTTER_ROOT']}/bin/cache/artifacts/material_fonts';
  Future<void> load(String family, List<String> files) async {
    final l = FontLoader(family);
    for (final f in files) {
      final bytes = File('$dir/$f').readAsBytesSync();
      l.addFont(Future.value(ByteData.view(bytes.buffer)));
    }
    await l.load();
  }

  await load('Roboto', ['Roboto-Regular.ttf', 'Roboto-Medium.ttf', 'Roboto-Bold.ttf', 'Roboto-Black.ttf']);
  final bg = FontLoader('BankGothic')..addFont(Future.value(ByteData.view(File('assets/fonts/bankgothic.ttf').readAsBytesSync().buffer)));
  await bg.load();
  await (FontLoader(
    'Carlito',
  )..addFont(Future.value(ByteData.view(File('assets/fonts/carlito_bold.ttf').readAsBytesSync().buffer)))).load();
  await load('MaterialIcons', ['MaterialIcons-Regular.otf']);
  final deva = FontLoader('NotoSansDevanagari')
    ..addFont(Future.value(ByteData.view(File('test/fonts/NotoSansDevanagari.ttf').readAsBytesSync().buffer)));
  await deva.load();
}

Widget _app(Widget home) => MaterialApp(debugShowCheckedModeBanner: false, theme: buildAppTheme(), home: home);

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();
  setUpAll(_loadFonts);
  SharedPreferences.setMockInitialValues({});

  Future<void> shot(WidgetTester tester, String name, Widget home, {double height = 780, Future<void> Function()? after}) async {
    tester.view.physicalSize = Size(360 * 2, height * 2);
    tester.view.devicePixelRatio = 2;
    addTearDown(tester.view.reset);
    await tester.runAsync(() async {
      await tester.pumpWidget(_app(home));
      await Future.delayed(const Duration(milliseconds: 300));
      for (final e in find.byType(Image).evaluate()) {
        final img = e.widget as Image;
        await precacheImage(img.image, e);
      }
    });
    await tester.pump(const Duration(milliseconds: 1600));
    if (after != null) await after();
    await tester.pump(const Duration(milliseconds: 500));
    await expectLater(find.byType(MaterialApp), matchesGoldenFile('goldens/$name.png'));
  }

  testWidgets('home', (t) => shot(t, 'home', const AppShell(), height: 1180));
  testWidgets('services', (t) => shot(t, 'services', const AppShell(initialTab: PublicTab.services), height: 1000));
  testWidgets('resources', (t) => shot(t, 'resources', const AppShell(initialTab: PublicTab.resources), height: 1400));
  testWidgets('signin', (t) => shot(t, 'signin', const AppShell(initialTab: PublicTab.signIn)));
  testWidgets('welcome', (t) => shot(t, 'welcome', const WelcomeScreen()));
  testWidgets('service_detail', (t) async {
    final s = await t.runAsync(() => Repo.instance.services());
    await shot(t, 'service_detail', ServiceDetailScreen(service: s!.first), height: 1100);
  });
  testWidgets('tax', (t) => shot(t, 'tax', const TaxCalculatorScreen(), height: 1250));
  Future<void> hsn(WidgetTester t, String name, String q) => shot(
    t,
    name,
    const HsnFinderScreen(),
    height: 1100,
    after: () async {
      await t.runAsync(() async {
        await HsnIndex.load();
        await GstRates.load();
        await Future.delayed(const Duration(milliseconds: 300));
      });
      await t.pump();
      if (q.isNotEmpty) {
        await t.enterText(find.byType(TextField), q);
        await t.pump(const Duration(milliseconds: 400));
        await t.tap(find.textContaining('tariff item').first);
        await t.pump();
      }
    },
  );
  testWidgets(
    'tax_advanced',
    (t) => shot(
      t,
      'tax_advanced',
      const TaxCalculatorScreen(),
      height: 2600,
      after: () async {
        await t.tap(find.text('Advanced'));
        await t.pump();
        await t.enterText(find.byType(TextField).first, '1800000');
        await t.pump();
      },
    ),
  );
  testWidgets(
    'how_to',
    (t) => shot(
      t,
      'how_to',
      const HowToScreen(),
      height: 1100,
      after: () async {
        await t.runAsync(() => Future.delayed(const Duration(milliseconds: 300)));
        await t.pump();
        await t.tap(find.textContaining('How to pay GST'));
        await t.pump(const Duration(milliseconds: 400));
      },
    ),
  );
  testWidgets('privacy', (t) => shot(t, 'privacy', const LegalScreen(doc: LegalDoc.privacy), height: 2600));
  testWidgets('terms', (t) => shot(t, 'terms', const LegalScreen(doc: LegalDoc.terms), height: 2400));
  testWidgets('hsn', (t) => hsn(t, 'hsn', ''));
  testWidgets('hsn_jeera', (t) => hsn(t, 'hsn_jeera', 'jeera'));
  testWidgets('hsn_cold_drink', (t) => hsn(t, 'hsn_cold_drink', 'cold drinks'));
  testWidgets('due_dates', (t) => shot(t, 'due_dates', const DueDateCalendarScreen(), height: 1300));
  testWidgets('gst', (t) => shot(t, 'gst', const GstCalculatorScreen(), height: 1150));
  testWidgets('tds', (t) => shot(t, 'tds', const TdsRatesScreen(), height: 1300));
  testWidgets('emi', (t) => shot(t, 'emi', const EmiCalculatorScreen(), height: 1500));
  testWidgets('interest_gst', (t) => shot(t, 'interest_gst', const InterestLateFeeScreen(), height: 1250));
  testWidgets(
    'interest_itr',
    (t) => shot(
      t,
      'interest_itr',
      const InterestLateFeeScreen(),
      height: 1150,
      after: () async {
        await t.tap(find.text('Income Tax'));
        await t.pump();
      },
    ),
  );
  testWidgets(
    'interest_tds',
    (t) => shot(
      t,
      'interest_tds',
      const InterestLateFeeScreen(),
      height: 1400,
      after: () async {
        await t.tap(find.text('TDS'));
        await t.pump();
      },
    ),
  );
  testWidgets('about', (t) => shot(t, 'about', const AboutScreen(), height: 1300));
  testWidgets('docs', (t) => shot(t, 'docs', const DocChecklistScreen(initiallyOpen: 'itr_salaried'), height: 1700));
  testWidgets('updates', (t) => shot(t, 'updates', const LatestUpdatesScreen()));
  testWidgets('splash', (t) async {
    await shot(t, 'splash', const SplashScreen());
    await t.pump(const Duration(seconds: 3));
  });

  group('hindi', () {
    setUp(() => Lang.current = AppLang.hi);
    tearDown(() => Lang.current = AppLang.en);
    testWidgets('hi_home', (t) => shot(t, 'hi_home', const AppShell(), height: 1280));
    testWidgets('hi_services', (t) => shot(t, 'hi_services', const AppShell(initialTab: PublicTab.services), height: 1100));
    testWidgets('hi_resources', (t) => shot(t, 'hi_resources', const AppShell(initialTab: PublicTab.resources), height: 1500));
    testWidgets('hi_signin', (t) => shot(t, 'hi_signin', const AppShell(initialTab: PublicTab.signIn)));
    testWidgets('hi_welcome', (t) => shot(t, 'hi_welcome', const WelcomeScreen()));
    testWidgets('hi_service_detail', (t) async {
      final s = await t.runAsync(() => Repo.instance.services());
      for (final svc in s!) {
        await shot(t, 'hi_service_detail_${svc.id}', ServiceDetailScreen(service: svc), height: 1200);
      }
    });
    testWidgets('hi_tax', (t) => shot(t, 'hi_tax', const TaxCalculatorScreen(), height: 1300));
    testWidgets('hi_gst', (t) => shot(t, 'hi_gst', const GstCalculatorScreen(), height: 1200));
    testWidgets('hi_due_dates', (t) => shot(t, 'hi_due_dates', const DueDateCalendarScreen(), height: 1400));
    testWidgets('hi_tds', (t) => shot(t, 'hi_tds', const TdsRatesScreen(), height: 1500));
    testWidgets('hi_emi', (t) => shot(t, 'hi_emi', const EmiCalculatorScreen(), height: 1600));
    testWidgets('hi_interest_gst', (t) => shot(t, 'hi_interest_gst', const InterestLateFeeScreen(), height: 1350));
    testWidgets(
      'hi_interest_tds',
      (t) => shot(
        t,
        'hi_interest_tds',
        const InterestLateFeeScreen(),
        height: 1500,
        after: () async {
          await t.tap(find.text('TDS'));
          await t.pump();
        },
      ),
    );
    testWidgets('hi_about', (t) => shot(t, 'hi_about', const AboutScreen(), height: 1300));
    testWidgets('hi_docs', (t) => shot(t, 'hi_docs', const DocChecklistScreen(initiallyOpen: 'gst_registration'), height: 1700));
    testWidgets('hi_updates', (t) => shot(t, 'hi_updates', const LatestUpdatesScreen()));
    testWidgets('hi_hsn', (t) => hsn(t, 'hi_hsn', ''));
    testWidgets(
      'hi_request_sheet',
      (t) => shot(
        t,
        'hi_request_sheet',
        Builder(
          builder: (ctx) => Scaffold(
            body: Center(
              child: TextButton(onPressed: () => startRequestAssistance(ctx), child: const Text('open')),
            ),
          ),
        ),
        after: () async {
          await t.tap(find.text('open'));
          await t.pump(const Duration(milliseconds: 600));
        },
      ),
    );
  });
}
