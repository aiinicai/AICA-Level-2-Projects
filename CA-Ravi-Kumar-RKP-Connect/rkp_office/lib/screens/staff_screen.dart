import 'package:material_ui/material_ui.dart';

import '../app/config.dart';
import '../app/theme.dart';
import '../data/models.dart';
import '../data/repo.dart';
import '../widgets/common.dart';
import 'roles_screen.dart';
import 'shell.dart';
import '../widgets/toast.dart';

/// Admin: who can open RKP Desk. Staff sign in with their own Gmail.
class StaffScreen extends StatelessWidget {
  const StaffScreen({super.key, required this.me});
  final OfficeUser me;

  @override
  Widget build(BuildContext context) => StreamBuilder<List<UserRole>>(
    stream: Repo.instance.roles(),
    builder: (context, rs) => StreamBuilder<List<OfficeUser>>(
      stream: Repo.instance.staff(),
      builder: (context, s) {
        final list = s.data ?? const <OfficeUser>[];
        final roles = {for (final r in rs.data ?? const <UserRole>[]) r.id: r.name};
        return DefaultTabController(
          length: 2,
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              PageHeader(
                title: 'Team',
                trailing: HeaderAction(
                  icon: Icons.person_add_alt,
                  tooltip: 'Add team member',
                  primary: true,
                  onPressed: () => _edit(context, null, rs.data ?? const []),
                ),
              ),
              const TabBar(
                isScrollable: true,
                tabAlignment: TabAlignment.start,
                tabs: [
                  Tab(text: 'Users'),
                  Tab(text: 'User Roles'),
                ],
              ),
              Expanded(
                child: TabBarView(
                  children: [
                    !s.hasData
                        ? const Center(child: CircularProgressIndicator())
                        : _UsersTable(
                            me: me,
                            list: list,
                            roleName: (u) => u.isAdmin ? 'Admin' : roles[u.roleId] ?? (u.roleId == 'staff' ? 'Staff' : 'No role'),
                            menu: (u) => _menu(context, u, list, rs.data ?? const []),
                          ),
                    RolesList(team: list),
                  ],
                ),
              ),
            ],
          ),
        );
      },
    ),
  );

  Widget _menu(BuildContext context, OfficeUser u, List<OfficeUser> list, List<UserRole> roles) {
    if (u.email == me.email) {
      return const SizedBox(
        width: 48,
        child: Center(
          child: Text('You', style: TextStyle(fontSize: 12, color: AppColors.textCaption)),
        ),
      );
    }
    final fixedAdmin = AppConfig.adminEmails.contains(u.email);
    return PopupMenuButton<String>(
      onSelected: (v) => switch (v) {
        'edit' => _edit(context, u, roles),
        'disable' => _disable(context, u, list),
        'enable' => Repo.instance.updateStaff(u.email, active: true),
        'delete' => _delete(context, u, list),
        _ => null,
      },
      itemBuilder: (_) => [
        if (!fixedAdmin) const PopupMenuItem(value: 'edit', child: Text('Edit')),
        PopupMenuItem(value: u.active ? 'disable' : 'enable', child: Text(u.active ? 'Disable' : 'Enable')),
        if (!fixedAdmin)
          const PopupMenuItem(
            value: 'delete',
            child: Text('Delete', style: TextStyle(color: AppColors.alertRed)),
          ),
      ],
    );
  }

  Future<void> _disable(BuildContext context, OfficeUser u, List<OfficeUser> team) async {
    final messenger = Toaster.of(context);
    final open = await Repo.instance.openRequestsOf(u.email);
    if (!context.mounted) return;
    final choice = await _handOver(
      context,
      title: 'Disable ${u.name}?',
      intro: '${u.name} will not be able to sign in to RKP Desk until you Enable them again.',
      who: u,
      open: open,
      team: team,
      allowKeep: true,
      action: 'Disable',
    );
    if (choice == null) return;
    try {
      await _applyHandOver(choice, open, team);
      await Repo.instance.updateStaff(u.email, active: false);
      messenger.show('${u.name} disabled.${_doneText(choice, open.length, team)}');
    } catch (e) {
      messenger.show('Could not disable: $e');
    }
  }

  Future<void> _delete(BuildContext context, OfficeUser u, List<OfficeUser> team) async {
    final messenger = Toaster.of(context);
    final open = await Repo.instance.openRequestsOf(u.email);
    if (!context.mounted) return;
    final choice = await _handOver(
      context,
      title: 'Delete ${u.name}?',
      intro:
          '${u.name} (${u.email}) will be removed from RKP Desk for good and can no longer sign in. '
          'Closed requests keep their name for record. To stop access only for a while, use Disable.',
      who: u,
      open: open,
      team: team,
      allowKeep: false,
      action: 'Delete',
      danger: true,
    );
    if (choice == null) return;
    try {
      await _applyHandOver(choice, open, team);
      await Repo.instance.removeStaff(u.email);
      messenger.show('${u.name} deleted.${_doneText(choice, open.length, team)}');
    } catch (e) {
      messenger.show('Could not delete: $e');
    }
  }

  static const _keep = 'keep';
  static const _none = 'unassigned';

  Future<void> _applyHandOver(String choice, List<OfficeRequest> open, List<OfficeUser> team) async {
    if (open.isEmpty || choice == _keep) return;
    if (choice == _none) return Repo.instance.unassign(open);
    final to = team.firstWhere((t) => t.email == choice);
    await Repo.instance.reassignAll(open, to);
  }

  String _doneText(String choice, int n, List<OfficeUser> team) {
    if (n == 0 || choice == _keep) return '';
    final reqs = '$n open request${n == 1 ? '' : 's'}';
    if (choice == _none) return ' $reqs moved to New (unassigned).';
    return ' $reqs given to ${team.firstWhere((t) => t.email == choice).name}.';
  }

  /// Asks what to do with the person's open requests, then confirms.
  /// Returns null on Cancel, else _keep, _none or the new assignee's email.
  Future<String?> _handOver(
    BuildContext context, {
    required String title,
    required String intro,
    required OfficeUser who,
    required List<OfficeRequest> open,
    required List<OfficeUser> team,
    required bool allowKeep,
    required String action,
    bool danger = false,
  }) {
    final others = team.where((t) => t.active && t.email != who.email).toList();
    var choice = open.isEmpty ? _none : (allowKeep ? _keep : _none);
    return showDialog<String>(
      context: context,
      builder: (c) => StatefulBuilder(
        builder: (c, set) => AlertDialog(
          title: Text(title),
          content: SizedBox(
            width: 440,
            child: Column(
              mainAxisSize: MainAxisSize.min,
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(intro, style: const TextStyle(height: 1.45)),
                if (open.isNotEmpty) ...[
                  const SizedBox(height: 14),
                  Text(
                    '${who.name} has ${open.length} open request${open.length == 1 ? '' : 's'}. Give ${open.length == 1 ? 'it' : 'them'} to:',
                    style: const TextStyle(fontWeight: FontWeight.w700),
                  ),
                  const SizedBox(height: 8),
                  DropdownButtonFormField<String>(
                    initialValue: choice,
                    isExpanded: true,
                    items: [
                      if (allowKeep) DropdownMenuItem(value: _keep, child: Text('Keep with ${who.name} (shown as disabled)')),
                      const DropdownMenuItem(value: _none, child: Text('No one for now (back to New)')),
                      for (final t in others) DropdownMenuItem(value: t.email, child: Text('${t.name}${t.isAdmin ? ' (Admin)' : ''}')),
                    ],
                    onChanged: (v) => set(() => choice = v ?? choice),
                  ),
                  const SizedBox(height: 8),
                  const Text('Clients are not told about this change.', style: TextStyle(fontSize: 12.5, color: AppColors.textCaption)),
                ],
              ],
            ),
          ),
          actions: [
            TextButton(onPressed: () => Navigator.pop(c), child: const Text('Cancel')),
            FilledButton(
              style: danger ? FilledButton.styleFrom(backgroundColor: AppColors.alertRed) : null,
              onPressed: () => Navigator.pop(c, choice),
              child: Text(action),
            ),
          ],
        ),
      ),
    );
  }

  /// New user ([u] null) or edit name, mobile and role. Role is "admin" or
  /// a User Role id.
  Future<void> _edit(BuildContext context, OfficeUser? u, List<UserRole> roles) async {
    final email = TextEditingController(text: u?.email ?? '');
    final name = TextEditingController(text: u?.displayName ?? '');
    final mobile = TextEditingController(text: u?.mobile ?? '');
    final ids = [for (final r in roles) r.id];
    var role = u == null ? 'staff' : (u.isAdmin ? 'admin' : u.roleId);
    if (role != 'admin' && !ids.contains(role) && ids.isNotEmpty) role = ids.contains('staff') ? 'staff' : ids.first;
    final ok = await showDialog<bool>(
      context: context,
      builder: (c) => StatefulBuilder(
        builder: (c, set) => AlertDialog(
          title: Text(u == null ? 'New user' : 'Edit ${u.name}'),
          content: SizedBox(
            width: 420,
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                TextField(
                  controller: name,
                  decoration: const InputDecoration(labelText: 'Name'),
                ),
                const SizedBox(height: 10),
                TextField(
                  controller: email,
                  enabled: u == null,
                  keyboardType: TextInputType.emailAddress,
                  decoration: const InputDecoration(labelText: 'Gmail address (used to sign in)'),
                ),
                const SizedBox(height: 10),
                TextField(
                  controller: mobile,
                  keyboardType: TextInputType.phone,
                  decoration: const InputDecoration(labelText: 'Mobile'),
                ),
                const SizedBox(height: 10),
                DropdownButtonFormField<String>(
                  initialValue: role,
                  decoration: const InputDecoration(labelText: 'Role'),
                  isExpanded: true,
                  items: [
                    const DropdownMenuItem(value: 'admin', child: Text('Admin (everything, approves replies)')),
                    for (final r in roles) DropdownMenuItem(value: r.id, child: Text(r.name)),
                    if (roles.isEmpty) const DropdownMenuItem(value: 'staff', child: Text('Staff')),
                  ],
                  onChanged: (v) => set(() => role = v ?? role),
                ),
              ],
            ),
          ),
          actions: [
            TextButton(onPressed: () => Navigator.pop(c, false), child: const Text('Cancel')),
            FilledButton(onPressed: () => Navigator.pop(c, true), child: const Text('Save')),
          ],
        ),
      ),
    );
    if (ok != true) return;
    final e = email.text.trim().toLowerCase();
    final admin = role == 'admin';
    try {
      if (u == null) {
        if (!RegExp(r'^[^@\s]+@[^@\s]+\.[^@\s]+$').hasMatch(e)) {
          if (context.mounted) showToast(context, 'Enter a valid Gmail address.', error: true);
          return;
        }
        await Repo.instance.addStaff(
          email: e,
          name: name.text.trim().isEmpty ? e.split('@').first : name.text,
          role: admin ? 'admin' : 'staff',
          roleId: admin ? 'staff' : role,
          mobile: mobile.text,
        );
        if (context.mounted) showToast(context, '$e can now sign in to RKP Desk');
      } else {
        await Repo.instance.updateStaff(
          u.email,
          name: name.text,
          mobile: mobile.text,
          role: admin ? 'admin' : 'staff',
          roleId: admin ? null : role,
        );
        if (context.mounted) showToast(context, 'Saved');
      }
    } catch (err) {
      if (context.mounted) showToast(context, 'Could not save: $err', error: true);
    }
  }
}

/// Practive-style users table: photo, name, role, mobile, email, status.
class _UsersTable extends StatelessWidget {
  const _UsersTable({required this.me, required this.list, required this.roleName, required this.menu});
  final OfficeUser me;
  final List<OfficeUser> list;
  final String Function(OfficeUser) roleName;
  final Widget Function(OfficeUser) menu;

  static const _head = TextStyle(fontSize: 11.5, fontWeight: FontWeight.w700, color: AppColors.textCaption, letterSpacing: 0.4);

  @override
  Widget build(BuildContext context) => LayoutBuilder(
    builder: (context, c) {
      final wide = c.maxWidth >= 860;
      return ListView(
        padding: const EdgeInsets.fromLTRB(16, 8, 16, 24),
        children: [
          const Text(
            'Each person signs in with their own Gmail. Members always see the requests, clients and tasks assigned to them; '
            'their role adds more. Their replies to clients come to an Admin for approval.',
            style: TextStyle(fontSize: 13, height: 1.45, color: AppColors.textSecondary),
          ),
          const SizedBox(height: 10),
          AppCard(
            padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 4),
            child: Column(
              children: [
                if (wide)
                  const Padding(
                    padding: EdgeInsets.symmetric(vertical: 12),
                    child: Row(
                      children: [
                        SizedBox(width: 52, child: Text('PHOTO', style: _head)),
                        Expanded(flex: 3, child: Text('NAME', style: _head)),
                        Expanded(flex: 2, child: Text('ROLE', style: _head)),
                        Expanded(flex: 2, child: Text('MOBILE', style: _head)),
                        Expanded(flex: 4, child: Text('EMAIL', style: _head)),
                        SizedBox(width: 80, child: Text('STATUS', style: _head)),
                        SizedBox(width: 48),
                      ],
                    ),
                  ),
                for (final u in list)
                  Container(
                    padding: const EdgeInsets.symmetric(vertical: 10),
                    decoration: const BoxDecoration(
                      border: Border(top: BorderSide(color: AppColors.cardStroke)),
                    ),
                    child: Row(
                      children: [
                        SizedBox(
                          width: 52,
                          child: Align(
                            alignment: Alignment.centerLeft,
                            child: CircleAvatar(
                              radius: 18,
                              backgroundColor: AppColors.brandBlueSoft,
                              foregroundImage: u.photoUrl != null ? NetworkImage(u.photoUrl!) : null,
                              child: Text(
                                u.name.isEmpty ? '?' : u.name[0].toUpperCase(),
                                style: const TextStyle(color: AppColors.brandBlue),
                              ),
                            ),
                          ),
                        ),
                        if (wide) ...[
                          Expanded(
                            flex: 3,
                            child: Text(u.name, style: const TextStyle(fontWeight: FontWeight.w600)),
                          ),
                          Expanded(flex: 2, child: Text(roleName(u))),
                          Expanded(flex: 2, child: Text(u.mobile)),
                          Expanded(flex: 4, child: Text(u.email, overflow: TextOverflow.ellipsis)),
                        ] else
                          Expanded(
                            child: Column(
                              crossAxisAlignment: CrossAxisAlignment.start,
                              children: [
                                Text(u.name, style: const TextStyle(fontWeight: FontWeight.w600)),
                                Text(
                                  [roleName(u), if (u.mobile.isNotEmpty) u.mobile, u.email].join(' · '),
                                  style: const TextStyle(fontSize: 12.5, color: AppColors.textSecondary),
                                ),
                              ],
                            ),
                          ),
                        SizedBox(
                          width: wide ? 80 : 64,
                          child: Text(
                            u.active ? 'Active' : 'Disabled',
                            style: TextStyle(color: u.active ? AppColors.brandGreen : AppColors.textCaption, fontWeight: FontWeight.w600),
                          ),
                        ),
                        menu(u),
                      ],
                    ),
                  ),
              ],
            ),
          ),
        ],
      );
    },
  );
}
