import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:rkp_connect/backend/demo_backend.dart';
import 'package:rkp_connect/backend/session.dart';
import 'package:rkp_connect/data/account_models.dart';
import 'package:rkp_connect/screens/account/profile_screen.dart';
import 'package:shared_preferences/shared_preferences.dart';

void main() {
  SharedPreferences.setMockInitialValues({});
  const user = AppUser(uid: 'demo-uid', phone: '+919876543210', name: 'Amit Kumar');

  Future<DemoBackend> pump(WidgetTester t, {ClientLinks links = const ClientLinks()}) async {
    final b = DemoBackend(signedIn: true)..demoLinks = links;
    await t.runAsync(() => Session.instance.useForTest(b));
    await t.pumpWidget(
      const MaterialApp(
        home: Scaffold(
          body: SingleChildScrollView(child: ClientLinkCard(user: user)),
        ),
      ),
    );
    await t.pump(const Duration(milliseconds: 100));
    return b;
  }

  testWidgets('not linked: sends a link request, then shows it is waiting', (t) async {
    await pump(t);
    expect(find.text('You are not linked with any client'), findsOneWidget);
    await t.tap(find.text('Send link request'));
    await t.pumpAndSettle();
    await t.tap(find.text('Send request'));
    await t.pumpAndSettle();
    expect(find.textContaining('Waiting for the office'), findsOneWidget);
    expect(find.text('Send link request'), findsNothing);
  });

  testWidgets('linked to two clients: names and a switcher', (t) async {
    await pump(
      t,
      links: const ClientLinks(ids: ['a', 'b'], names: {'a': 'Amit Kumar', 'b': 'Amit Traders'}),
    );
    expect(find.text('Linked to these client records'), findsOneWidget);
    expect(find.text('Amit Traders'), findsOneWidget);
    expect(find.byIcon(Icons.radio_button_checked), findsOneWidget);
    await t.tap(find.text('Amit Traders'));
    await t.pump();
    expect(t.takeException(), isNull);
  });
}
