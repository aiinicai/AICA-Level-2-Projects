import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:rkp_office/data/models.dart';
import 'package:rkp_office/screens/roles_screen.dart';
import 'package:rkp_office/screens/settings_screen.dart';

void main() {
  const admin = OfficeUser(email: 'a@x.com', displayName: 'A', role: 'admin', active: true);
  const staff = OfficeUser(email: 's@x.com', displayName: 'S', role: 'staff', active: true);

  test('permissions: admin everything, member by role and scope', () {
    expect(admin.can('task.verify'), isTrue);
    expect(admin.canOn('task.delete', false), isTrue);
    final m = staff.withPerms({'task.edit': 'assigned', 'task.viewAll': 'all'});
    expect(m.can('task.edit'), isTrue);
    expect(m.canOn('task.edit', true), isTrue);
    expect(m.canOn('task.edit', false), isFalse);
    expect(m.canAll('task.viewAll'), isTrue);
    expect(m.can('task.verify'), isFalse);
    expect(staff.roleId, 'staff');
    expect(m.signature == staff.signature, isFalse);
  });

  test('role keeps only Everything / Assigned only', () {
    final r = UserRole('x', {
      'name': 'Junior',
      'perms': {'task.edit': 'assigned', 'task.create': 'all', 'odd': 'yes'},
    });
    expect(r.perms['task.edit'], 'assigned');
    expect(r.perms['odd'], 'all');
    expect(defaultRoles.keys, containsAll(['manager', 'staff', 'articled']));
  });

  testWidgets('role editor ticks a permission and shows its scope', (t) async {
    t.view.physicalSize = const Size(1200, 1600);
    t.view.devicePixelRatio = 1;
    addTearDown(t.view.reset);
    await t.pumpWidget(const MaterialApp(home: RoleEditScreen(role: UserRole.blank('j', 'Junior', {}))));
    expect(find.text('Edit tasks (name, description, tags)'), findsOneWidget);
    expect(find.text('Everything'), findsNothing);
    final box = find.descendant(
      of: find.ancestor(of: find.text('Edit tasks (name, description, tags)'), matching: find.byType(Row)).first,
      matching: find.byType(Checkbox),
    );
    await t.tap(box);
    await t.pump();
    expect(find.text('Everything'), findsOneWidget);
    expect(t.takeException(), isNull);
  });

  testWidgets('settings shows grouped tiles on a phone', (t) async {
    t.view.physicalSize = const Size(390, 1600);
    t.view.devicePixelRatio = 1;
    addTearDown(t.view.reset);
    await t.pumpWidget(
      const MaterialApp(
        home: Scaffold(body: SettingsScreen(me: admin)),
      ),
    );
    expect(find.text('User Roles'), findsOneWidget);
    expect(find.text('Users'), findsOneWidget);
    expect(t.takeException(), isNull);
  });
}
