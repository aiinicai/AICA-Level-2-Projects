import 'package:material_ui/material_ui.dart';

import '../app/theme.dart';
import '../data/models.dart';
import '../data/repo.dart';
import '../widgets/common.dart';
import '../widgets/pm_widgets.dart';
import '../widgets/toast.dart';

/// Settings > User Roles as its own page.
class UserRolesPage extends StatelessWidget {
  const UserRolesPage({super.key});

  @override
  Widget build(BuildContext context) => InnerScaffold(
    title: 'User Roles',
    body: StreamBuilder<List<OfficeUser>>(
      stream: Repo.instance.staff(),
      builder: (context, s) => RolesList(team: s.data ?? const []),
    ),
  );
}

/// Admin: User Roles list (Practive style): role name and its users.
class RolesList extends StatefulWidget {
  const RolesList({super.key, required this.team});
  final List<OfficeUser> team;

  @override
  State<RolesList> createState() => _RolesListState();
}

class _RolesListState extends State<RolesList> {
  late final Stream<List<UserRole>> _roles = Repo.instance.roles();

  @override
  void initState() {
    super.initState();
    Repo.instance.ensureDefaultRoles().catchError((_) {});
  }

  void _open(UserRole? r) => Navigator.of(context).push(
    MaterialPageRoute(
      builder: (_) => RoleEditScreen(role: r, team: widget.team),
    ),
  );

  @override
  Widget build(BuildContext context) => StreamBuilder<List<UserRole>>(
    stream: _roles,
    builder: (context, s) {
      final roles = s.data ?? const <UserRole>[];
      final admins = widget.team.where((u) => u.isAdmin).toList();
      return ListView(
        padding: const EdgeInsets.fromLTRB(16, 8, 16, 24),
        children: [
          Row(
            children: [
              const Expanded(
                child: Text(
                  'A role decides what a team member may do beyond their own assigned clients and tasks. Admins can do everything.',
                  style: TextStyle(fontSize: 13, height: 1.45, color: AppColors.textSecondary),
                ),
              ),
              const SizedBox(width: 10),
              FilledButton.icon(
                style: compactButton,
                onPressed: () => _open(null),
                icon: const Icon(Icons.add),
                label: const Text('New role'),
              ),
            ],
          ),
          const SizedBox(height: 12),
          if (s.hasError) Text('Could not load roles: ${s.error}', style: const TextStyle(color: AppColors.alertRed)),
          if (!s.hasData && !s.hasError) const Center(child: CircularProgressIndicator()),
          _row('Admin', admins, null, fixed: true),
          for (final r in roles) _row(r.name, widget.team.where((u) => !u.isAdmin && u.roleId == r.id).toList(), r),
        ],
      );
    },
  );

  Widget _row(String name, List<OfficeUser> users, UserRole? r, {bool fixed = false}) => Padding(
    padding: const EdgeInsets.only(bottom: 8),
    child: AppCard(
      padding: const EdgeInsets.fromLTRB(14, 12, 8, 12),
      onTap: fixed ? null : () => _open(r),
      child: Row(
        children: [
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  name,
                  style: const TextStyle(fontWeight: FontWeight.w700, color: AppColors.brandBlue),
                ),
                const SizedBox(height: 2),
                Text(
                  fixed
                      ? 'Everything. ${users.length} user${users.length == 1 ? '' : 's'}'
                      : '${r!.perms.length} permission${r.perms.length == 1 ? '' : 's'} · ${users.length} user${users.length == 1 ? '' : 's'}',
                  style: const TextStyle(fontSize: 12.5, color: AppColors.textSecondary),
                ),
                if (users.isNotEmpty)
                  Text(
                    users.map((u) => u.name).join(', '),
                    maxLines: 2,
                    overflow: TextOverflow.ellipsis,
                    style: const TextStyle(fontSize: 12.5, color: AppColors.textCaption),
                  ),
              ],
            ),
          ),
          if (!fixed) const Icon(Icons.chevron_right, color: AppColors.textCaption),
        ],
      ),
    ),
  );
}

/// Admin: name a role and tick what it may do. Scoped permissions can be
/// "Everything" or "Assigned only" (clients/tasks assigned to the user).
class RoleEditScreen extends StatefulWidget {
  const RoleEditScreen({super.key, this.role, this.team = const []});
  final UserRole? role;
  final List<OfficeUser> team;

  @override
  State<RoleEditScreen> createState() => _RoleEditScreenState();
}

class _RoleEditScreenState extends State<RoleEditScreen> {
  late final _name = TextEditingController(text: widget.role?.name ?? '');
  late final Map<String, String> _perms = {...?widget.role?.perms};
  bool _busy = false;

  @override
  void dispose() {
    _name.dispose();
    super.dispose();
  }

  Future<void> _save() async {
    if (_name.text.trim().isEmpty) {
      showToast(context, 'Enter the role name.', error: true);
      return;
    }
    setState(() => _busy = true);
    try {
      await Repo.instance.saveRole(widget.role?.id, _name.text, _perms);
      if (mounted) {
        showToast(context, 'Role saved');
        Navigator.of(context).pop();
      }
    } catch (e) {
      if (mounted) showToast(context, 'Could not save: $e', error: true);
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _delete() async {
    final r = widget.role!;
    final used = widget.team.where((u) => !u.isAdmin && u.roleId == r.id).length;
    if (used > 0 || r.id == 'staff') {
      showToast(
        context,
        r.id == 'staff'
            ? 'Staff is the default role and cannot be deleted.'
            : 'Give its $used user${used == 1 ? '' : 's'} another role first.',
        error: true,
      );
      return;
    }
    final ok = await showDialog<bool>(
      context: context,
      builder: (d) => AlertDialog(
        title: Text('Delete ${r.name}?'),
        actions: [
          TextButton(onPressed: () => Navigator.pop(d, false), child: const Text('Cancel')),
          FilledButton(
            style: FilledButton.styleFrom(backgroundColor: AppColors.alertRed),
            onPressed: () => Navigator.pop(d, true),
            child: const Text('Delete'),
          ),
        ],
      ),
    );
    if (ok != true || !mounted) return;
    await Repo.instance.deleteRole(r.id);
    if (mounted) Navigator.of(context).pop();
  }

  Widget _group(String title, List<PermDef> defs) => AppCard(
    padding: const EdgeInsets.fromLTRB(14, 12, 14, 8),
    child: Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Text(title, style: const TextStyle(fontSize: 15.5, fontWeight: FontWeight.w700)),
        const SizedBox(height: 6),
        for (final p in defs)
          Row(
            children: [
              Checkbox(
                value: _perms.containsKey(p.key),
                onChanged: (v) => setState(() => v == true ? _perms[p.key] = 'all' : _perms.remove(p.key)),
              ),
              Expanded(child: Text(p.label)),
              if (p.scoped && _perms.containsKey(p.key))
                DropdownButton<String>(
                  value: _perms[p.key],
                  isDense: true,
                  underline: const SizedBox.shrink(),
                  items: const [
                    DropdownMenuItem(value: 'all', child: Text('Everything')),
                    DropdownMenuItem(value: 'assigned', child: Text('Assigned only')),
                  ],
                  onChanged: (v) => setState(() => _perms[p.key] = v ?? 'all'),
                ),
            ],
          ),
      ],
    ),
  );

  @override
  Widget build(BuildContext context) => InnerScaffold(
    title: widget.role == null ? 'New User Role' : 'Edit User Role',
    actions: [
      if (widget.role != null)
        IconButton(
          tooltip: 'Delete role',
          onPressed: _delete,
          icon: const Icon(Icons.delete_outline, color: AppColors.alertRed),
        ),
      Padding(
        padding: const EdgeInsets.only(right: 12),
        child: FilledButton(style: compactButton, onPressed: _busy ? null : _save, child: Text(_busy ? 'Saving…' : 'Save')),
      ),
    ],
    body: LayoutBuilder(
      builder: (context, c) {
        final cols = c.maxWidth >= 900 ? 2 : 1;
        final w = (c.maxWidth - 32 - 14 * (cols - 1)) / cols;
        return ListView(
          padding: const EdgeInsets.all(16),
          children: [
            AppCard(
              child: TextField(
                controller: _name,
                decoration: const InputDecoration(labelText: 'Role name *'),
              ),
            ),
            const SizedBox(height: 14),
            Wrap(
              spacing: 14,
              runSpacing: 14,
              children: [for (final (t, defs) in permGroups) SizedBox(width: w, child: _group(t, defs))],
            ),
            const SizedBox(height: 14),
            const Text(
              'Invoice, receipt, quotation and expense permissions come with Finance.',
              style: TextStyle(fontSize: 12.5, color: AppColors.textCaption),
            ),
          ],
        );
      },
    ),
  );
}
