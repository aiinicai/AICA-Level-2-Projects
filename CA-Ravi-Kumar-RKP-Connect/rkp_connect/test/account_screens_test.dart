// Phase 2 screens (verified user) with the in-memory DemoBackend, at 360 dp,
// in English and Hindi. Run with --update-goldens to write screenshots.
import 'dart:io';

import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:rkp_connect/app/lang.dart';
import 'package:rkp_connect/app/theme.dart';
import 'package:rkp_connect/backend/backend.dart';
import 'package:rkp_connect/backend/demo_backend.dart';
import 'package:rkp_connect/backend/session.dart';
import 'package:rkp_connect/data/account_models.dart';
import 'package:rkp_connect/data/repository.dart';
import 'package:rkp_connect/screens/account/otp_screen.dart';
import 'package:rkp_connect/screens/account/request_detail_screen.dart';
import 'package:rkp_connect/screens/account/request_form_screen.dart';
import 'package:rkp_connect/screens/account/requests_screens.dart';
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
  await (FontLoader(
    'BankGothic',
  )..addFont(Future.value(ByteData.view(File('assets/fonts/bankgothic.ttf').readAsBytesSync().buffer)))).load();
  await (FontLoader(
    'Carlito',
  )..addFont(Future.value(ByteData.view(File('assets/fonts/carlito_bold.ttf').readAsBytesSync().buffer)))).load();
  await load('MaterialIcons', ['MaterialIcons-Regular.otf']);
  await (FontLoader(
    'NotoSansDevanagari',
  )..addFont(Future.value(ByteData.view(File('test/fonts/NotoSansDevanagari.ttf').readAsBytesSync().buffer)))).load();
}

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();
  setUpAll(_loadFonts);
  SharedPreferences.setMockInitialValues({});

  Future<void> shot(
    WidgetTester t,
    String name,
    Widget home, {
    double height = 780,
    bool signedIn = true,
    Future<void> Function()? after,
  }) async {
    t.view.physicalSize = Size(360 * 2, height * 2);
    t.view.devicePixelRatio = 2;
    addTearDown(t.view.reset);
    await t.runAsync(() async {
      await Session.instance.useForTest(DemoBackend(signedIn: signedIn, seed: true));
      await t.pumpWidget(MaterialApp(debugShowCheckedModeBanner: false, theme: buildAppTheme(), home: home));
      await Future.delayed(const Duration(milliseconds: 300));
    });
    await t.pump(const Duration(milliseconds: 600));
    if (after != null) await after();
    await t.pump(const Duration(milliseconds: 500));
    await expectLater(find.byType(MaterialApp), matchesGoldenFile('goldens/$name.png'));
  }

  void both(String name, Widget Function() home, {double height = 780, bool signedIn = true, Future<void> Function(WidgetTester)? after}) {
    testWidgets(name, (t) => shot(t, name, home(), height: height, signedIn: signedIn, after: after == null ? null : () => after(t)));
    testWidgets('hi_$name', (t) async {
      Lang.current = AppLang.hi;
      addTearDown(() => Lang.current = AppLang.en);
      await shot(t, 'hi_$name', home(), height: height + 100, signedIn: signedIn, after: after == null ? null : () => after(t));
    });
  }

  both('v_home', () => const AppShell(), height: 1500);
  both('v_requests', () => const AppShell(initialTab: PublicTab.services), height: 900);
  both('v_profile', () => const AppShell(initialTab: PublicTab.signIn), height: 1250);
  both('v_signin_public', () => const AppShell(initialTab: PublicTab.signIn), signedIn: false, height: 1000);
  both('v_detail', () => const RequestDetailScreen(requestId: 'a1b2c3d4'), height: 1300);
  both('v_detail_docs', () => const RequestDetailScreen(requestId: 'e5f6g7h8'), height: 1300);
  both('v_notifications', () => const NotificationsScreen());
  both('v_otp', () => const OtpScreen(), signedIn: false);
  both(
    'v_otp_code',
    () => const OtpScreen(),
    signedIn: false,
    after: (t) async {
      await t.enterText(find.byType(TextField), '9876543210');
      await t.tap(find.byType(FilledButton));
      await t.runAsync(() => Future.delayed(const Duration(milliseconds: 100)));
      await t.pump();
    },
  );
  testWidgets('v_form', (t) async {
    final s = await t.runAsync(() => Repo.instance.services());
    await shot(t, 'v_form', RequestFormScreen(service: s!.first), height: 1250);
  });
  testWidgets('hi_v_form', (t) async {
    Lang.current = AppLang.hi;
    addTearDown(() => Lang.current = AppLang.en);
    final s = await t.runAsync(() => Repo.instance.services());
    await shot(t, 'hi_v_form', RequestFormScreen(service: s!.first), height: 1350);
  });
  both(
    'v_submitted',
    () => RequestSubmittedScreen(
      request: ClientRequest(
        id: 'x1y2z3',
        requestId: 'REQ-2026-0031',
        serviceTitle: 'GST Compliance',
        subject: 'GST registration',
        message: 'Need GST registration for my shop.',
        createdAt: DateTime(2026, 11, 28),
      ),
    ),
  );

  test('attachment rules', () {
    expect(AttachmentRules.validate('a.pdf', 1000), isNull);
    expect(AttachmentRules.validate('a.XLSX', 1000), isNull);
    expect(AttachmentRules.validate('a.exe', 1000), isNotNull);
    expect(AttachmentRules.validate('a.pdf', 11 * 1024 * 1024), contains('10 MB'));
    expect(AttachmentRules.validate('a.pdf', 0), isNotNull);
  });

  test('status labels hide internal approval state', () {
    expect(RequestStatus.from('draft_reply_pending_approval').label, 'Under Review');
    expect(RequestStatus.from('approved_reply_sent').label, 'Answered');
    expect(RequestStatus.from(null).label, 'New');
  });

  test('demo OTP flow signs in', () async {
    final b = DemoBackend();
    await Session.instance.useForTest(b);
    final r = await b.sendOtp('+919876543210');
    expect(r, isA<OtpCodeSent>());
    await b.verifyOtp('x', DemoBackend.demoOtp);
    await Session.instance.completeSignIn();
    expect(Session.instance.state, UserState.verified);
    expect(Session.instance.user!.phone, '+919876543210');
  });
}
