import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:rkp_office/screens/shell.dart';

class _Host extends StatefulWidget {
  const _Host();
  @override
  State<_Host> createState() => _HostState();
}

class _HostState extends State<_Host> {
  String tab = 'tasks';
  var key = GlobalKey<NavigatorState>();

  @override
  Widget build(BuildContext context) => Scaffold(
    body: InnerNavigator(
      navKey: key,
      atHome: tab == 'home',
      onGoHome: () => setState(() {
        tab = 'home';
        key = GlobalKey<NavigatorState>();
      }),
      builder: (c) => Center(
        child: TextButton(
          onPressed: () => Navigator.of(c).push(MaterialPageRoute(builder: (_) => const Scaffold(body: Text('task page')))),
          child: Text('open from $tab'),
        ),
      ),
    ),
  );
}

void main() {
  testWidgets('Back: inner page, then Home, then leave the app', (t) async {
    await t.pumpWidget(const MaterialApp(home: _Host()));
    await t.tap(find.text('open from tasks'));
    await t.pumpAndSettle();
    expect(find.text('task page'), findsOneWidget);

    expect(await t.binding.handlePopRoute(), isTrue);
    await t.pumpAndSettle();
    expect(find.text('open from tasks'), findsOneWidget);

    expect(await t.binding.handlePopRoute(), isTrue);
    await t.pumpAndSettle();
    expect(find.text('open from home'), findsOneWidget);

    await t.tap(find.text('open from home'));
    await t.pumpAndSettle();
    expect(await t.binding.handlePopRoute(), isTrue);
    await t.pumpAndSettle();
    expect(find.text('open from home'), findsOneWidget);

    // At Home with nothing open: Back leaves the app.
    expect(await t.binding.handlePopRoute(), isFalse);
  });
}
