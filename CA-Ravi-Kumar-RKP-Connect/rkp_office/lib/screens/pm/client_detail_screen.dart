import 'package:material_ui/material_ui.dart';

import '../../app/theme.dart';
import '../../data/models.dart';
import '../../data/pm_models.dart';
import '../../data/pm_repo.dart';
import '../../widgets/common.dart';
import '../../widgets/pm_widgets.dart';
import '../top_bar.dart';
import 'client_docs.dart';
import 'client_edit_screen.dart';
import 'clients_screen.dart';
import 'renewals_screen.dart';
import 'task_detail_screen.dart';
import 'task_edit_screen.dart';
import '../../widgets/toast.dart';

class ClientDetailScreen extends StatelessWidget {
  const ClientDetailScreen({
    super.key,
    required this.me,
    required this.clientId,
  });
  final OfficeUser me;
  final String clientId;

  @override
  Widget build(BuildContext context) => StreamBuilder<Client?>(
    stream: Pm.instance.client(clientId),
    builder: (context, s) {
      final c = s.data;
      if (c == null) {
        return InnerScaffold(
          title: 'Client',
          body: s.connectionState == ConnectionState.waiting
              ? const Center(child: CircularProgressIndicator())
              : const EmptyState(
                  icon: Icons.person_off_outlined,
                  title: 'Client not found',
                ),
        );
      }
      final a = me.isAdmin;
      final edit = me.canOn('client.edit', c.assignedUsers.contains(me.email));
      final tabs = [
        'Details',
        if (edit) 'Services',
        'Tasks',
        'Documents',
        if (a) ...['Ledger', 'Expenses'],
        'Renewals',
        if (a) ...['Quotations', 'App login'],
      ];
      return DefaultTabController(
        length: tabs.length,
        child: InnerScaffold(
          title: c.name,
          actions: [
            if (edit)
              IconButton(
                tooltip: 'Edit client',
                icon: const Icon(Icons.edit_outlined),
                onPressed: () => Navigator.of(context).push(
                  MaterialPageRoute(
                    builder: (_) => ClientEditScreen(client: c),
                  ),
                ),
              ),
          ],
          body: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              TabBar(
                isScrollable: true,
                tabAlignment: TabAlignment.start,
                tabs: [for (final t in tabs) Tab(text: t)],
              ),
              Expanded(
                child: TabBarView(
                  children: [
                    _Details(c: c),
                    if (edit) _ClientServices(me: me, c: c),
                    _ClientTasks(me: me, c: c),
                    ClientDocs(c: c, me: me),
                    if (a) ...[
                      const _Soon(
                        icon: Icons.account_balance_wallet_outlined,
                        title: 'Ledger',
                        what: 'invoices, receipts and the opening balance',
                      ),
                      const _Soon(
                        icon: Icons.receipt_long_outlined,
                        title: 'Expenses',
                        what: 'expenses paid on behalf of this client',
                      ),
                    ],
                    RenewalsList(me: me, client: c),
                    if (a) ...[
                      const _Soon(
                        icon: Icons.request_quote_outlined,
                        title: 'Quotations',
                        what: 'quotations sent to this client',
                      ),
                      _AppLogin(c: c),
                    ],
                  ],
                ),
              ),
            ],
          ),
        ),
      );
    },
  );
}

class _Details extends StatelessWidget {
  const _Details({required this.c});
  final Client c;

  @override
  Widget build(BuildContext context) => ListView(
    padding: const EdgeInsets.all(16),
    children: [
      Wrap(
        spacing: 6,
        runSpacing: 6,
        children: [
          StatusBadge(label: c.type),
          c.active
              ? const StatusBadge(label: 'Active', accent: Accent.green)
              : const StatusBadge(label: 'Inactive', grey: true),
          if (c.allowLogin)
            const StatusBadge(label: 'Login allowed', accent: Accent.green),
          if (c.linkedUids.isNotEmpty)
            const StatusBadge(label: 'Linked to app', accent: Accent.green),
          for (final t in c.tags) StatusBadge(label: t, accent: Accent.orange),
        ],
      ),
      const SizedBox(height: 12),
      AppCard(
        child: Column(
          children: [
            infoRow('Contact person', c.contactPerson),
            if (c.billToClientId.isNotEmpty)
              ValueListenableBuilder<List<Client>>(
                valueListenable: ClientCache.clients,
                builder: (_, all, _) {
                  final b = all
                      .where((x) => x.id == c.billToClientId)
                      .firstOrNull;
                  return infoRow(
                    'Bills go to',
                    b == null ? 'Another client' : clientLabel(b),
                  );
                },
              ),
            infoRow('PAN', c.pan),
            infoRow('GSTIN', c.gstin),
            infoRow('CIN / LLPIN', c.cin),
            infoRow('TAN', c.tan),
            infoRow('Mobile', c.mobile),
            infoRow('Second mobile', c.mobile2),
            infoRow('Email', c.email),
            infoRow('Alternate email (RKP Connect)', c.alternateEmail),
            infoRow('Address', c.address),
            infoRow(
              'City',
              [c.city, c.pincode].where((e) => e.isNotEmpty).join(' '),
            ),
            infoRow('State', c.state),
            infoRow('Group', c.group),
            infoRow('File no.', c.fileNo),
            infoRow('Date of birth', c.dob),
          ],
        ),
      ),
      const SizedBox(height: 12),
      AppCard(
        child: Row(
          children: [
            const Icon(Icons.group_outlined, color: AppColors.textSecondary),
            const SizedBox(width: 10),
            const Text(
              'Assigned users: ',
              style: TextStyle(color: AppColors.textSecondary),
            ),
            Expanded(
              child: StaffNames(
                c.assignedUsers,
                style: const TextStyle(fontWeight: FontWeight.w600),
              ),
            ),
          ],
        ),
      ),
    ],
  );
}

class _ClientTasks extends StatefulWidget {
  const _ClientTasks({required this.me, required this.c});
  final OfficeUser me;
  final Client c;

  @override
  State<_ClientTasks> createState() => _ClientTasksState();
}

class _ClientTasksState extends State<_ClientTasks> {
  late final Stream<List<PmTask>> _s = widget.me.can('task.viewAll')
      ? Pm.instance.clientTasks(widget.c.id)
      : Pm.instance
            .tasks(widget.me)
            .map((l) => l.where((t) => t.clientId == widget.c.id).toList());

  @override
  Widget build(BuildContext context) => StreamBuilder<List<PmTask>>(
    stream: _s,
    builder: (context, s) {
      final list = s.data ?? const <PmTask>[];
      return ListView(
        padding: const EdgeInsets.all(16),
        children: [
          if (widget.me.can('task.create'))
            Align(
              alignment: Alignment.centerLeft,
              child: FilledButton.icon(
                style: compactButton,
                onPressed: () =>
                    showTaskEditor(context, widget.me, client: widget.c),
                icon: const Icon(Icons.add_task),
                label: const Text('New task'),
              ),
            ),
          const SizedBox(height: 12),
          if (!s.hasData && !s.hasError)
            const Center(child: CircularProgressIndicator()),
          if (s.hasError)
            Text(
              'Could not load tasks: ${s.error}',
              style: const TextStyle(color: AppColors.alertRed),
            ),
          if (s.hasData && list.isEmpty)
            const EmptyState(
              icon: Icons.task_alt,
              title: 'No tasks for this client',
            ),
          for (final t in list)
            Padding(
              padding: const EdgeInsets.only(bottom: 8),
              child: TaskTile(
                t: t,
                showClient: false,
                onTap: () => Navigator.of(context).push(
                  MaterialPageRoute(
                    builder: (_) =>
                        TaskDetailScreen(me: widget.me, taskId: t.id),
                  ),
                ),
              ),
            ),
        ],
      );
    },
  );
}

/// Placeholder for a tab that arrives with Finance (Phase 5).
class _Soon extends StatelessWidget {
  const _Soon({required this.icon, required this.title, required this.what});
  final IconData icon;
  final String title, what;

  @override
  Widget build(BuildContext context) => EmptyState(
    icon: icon,
    title: '$title comes with Finance',
    message: 'This tab will show $what.',
  );
}

/// Admin, Practive style: "Availed Services" (services this client has
/// tasks for) and "Recurring Services" (switched on, with the FY they start
/// from). The pencil opens the client form, where they are switched on/off.
class _ClientServices extends StatelessWidget {
  const _ClientServices({required this.me, required this.c});
  final OfficeUser me;
  final Client c;

  @override
  Widget build(BuildContext context) => StreamBuilder<List<Service>>(
    stream: Pm.instance.services(),
    builder: (context, ss) => StreamBuilder<List<PmTask>>(
      stream: Pm.instance.clientTasks(c.id),
      builder: (context, ts) {
        final services = ss.data ?? const <Service>[];
        final byId = {for (final s in services) s.id: s};
        final counts = <String, int>{};
        final names = <String, String>{};
        for (final t in ts.data ?? const <PmTask>[]) {
          final k = t.serviceId.isEmpty ? '' : t.serviceId;
          counts[k] = (counts[k] ?? 0) + 1;
          names[k] =
              byId[k]?.name ??
              (t.serviceName.isEmpty ? 'Other tasks' : t.serviceName);
        }
        final availed = names.keys.toList()
          ..sort(
            (a, b) =>
                names[a]!.toLowerCase().compareTo(names[b]!.toLowerCase()),
          );
        final recurring = services
            .where((s) => s.recurring && s.clientIds.contains(c.id))
            .toList();
        return ListView(
          padding: const EdgeInsets.all(16),
          children: [
            _box(
              'Availed Services',
              null,
              !ts.hasData
                  ? [const Center(child: CircularProgressIndicator())]
                  : availed.isEmpty
                  ? [
                      const Text(
                        'No tasks for this client yet.',
                        style: TextStyle(color: AppColors.textSecondary),
                      ),
                    ]
                  : [
                      for (final k in availed)
                        _line(
                          Text(
                            names[k]!,
                            style: const TextStyle(fontWeight: FontWeight.w600),
                          ),
                          Text(
                            '${counts[k]} task${counts[k] == 1 ? '' : 's'}',
                            style: const TextStyle(
                              color: AppColors.textCaption,
                            ),
                          ),
                        ),
                    ],
            ),
            const SizedBox(height: 14),
            _box(
              'Recurring Services',
              IconButton(
                tooltip: 'Edit recurring services',
                icon: const Icon(Icons.edit_outlined, size: 20),
                onPressed: () => Navigator.of(context).push(
                  MaterialPageRoute(
                    builder: (_) => ClientEditScreen(client: c),
                  ),
                ),
              ),
              !ss.hasData
                  ? [const Center(child: CircularProgressIndicator())]
                  : recurring.isEmpty
                  ? [
                      const Text(
                        'No recurring service is switched on. Tap the pencil to choose them.',
                        style: TextStyle(color: AppColors.textSecondary),
                      ),
                    ]
                  : [
                      for (final s in recurring)
                        _line(
                          Text.rich(
                            TextSpan(
                              text: s.name,
                              style: const TextStyle(
                                fontWeight: FontWeight.w600,
                              ),
                              children: [
                                TextSpan(
                                  text: '  ${s.frequencyLabel}',
                                  style: const TextStyle(
                                    fontWeight: FontWeight.w400,
                                    fontSize: 12,
                                    color: AppColors.textCaption,
                                  ),
                                ),
                              ],
                            ),
                          ),
                          StatusBadge(
                            label: s.clientFrom[c.id] == null
                                ? 'Active'
                                : 'FY ${s.clientFrom[c.id]}',
                            accent: s.enabled ? Accent.green : Accent.orange,
                          ),
                        ),
                    ],
            ),
          ],
        );
      },
    ),
  );

  Widget _box(String title, Widget? action, List<Widget> children) => AppCard(
    child: Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Row(
          children: [
            Expanded(
              child: Text(
                title,
                style: const TextStyle(
                  fontSize: 16,
                  fontWeight: FontWeight.w700,
                ),
              ),
            ),
            ?action,
          ],
        ),
        const SizedBox(height: 8),
        ...children,
      ],
    ),
  );

  Widget _line(Widget left, Widget right) => Container(
    padding: const EdgeInsets.symmetric(vertical: 10),
    decoration: const BoxDecoration(
      border: Border(bottom: BorderSide(color: AppColors.cardStroke)),
    ),
    child: Row(
      children: [
        Expanded(child: left),
        right,
      ],
    ),
  );
}

/// Admin: link this client record to RKP Connect app users (OTP mobile).
class _AppLogin extends StatefulWidget {
  const _AppLogin({required this.c});
  final Client c;

  @override
  State<_AppLogin> createState() => _AppLoginState();
}

class _AppLoginState extends State<_AppLogin> {
  List<({String uid, String name, String phone, String email})>? _found;
  bool _busy = false;

  Future<void> _find() async {
    setState(() => _busy = true);
    try {
      final r = await Pm.instance.appUsersByMobile(widget.c.mobile10);
      if (mounted) setState(() => _found = r);
    } catch (e) {
      if (mounted) showToast(context, 'Could not search: $e');
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final c = widget.c;
    return ListView(
      padding: const EdgeInsets.all(16),
      children: [
        AppCard(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Row(
                children: [
                  Icon(
                    c.linkedUids.isEmpty
                        ? Icons.phone_android
                        : Icons.verified_user_outlined,
                    color: c.linkedUids.isEmpty
                        ? AppColors.textSecondary
                        : AppColors.brandGreen,
                  ),
                  const SizedBox(width: 10),
                  Expanded(
                    child: Text(
                      c.linkedUids.isEmpty
                          ? 'Waiting for app sign-in'
                          : '${c.linkedUids.length} app account${c.linkedUids.length == 1 ? '' : 's'} linked',
                      style: const TextStyle(fontWeight: FontWeight.w700),
                    ),
                  ),
                ],
              ),
              const SizedBox(height: 8),
              const Text(
                'The client signs in with this mobile by OTP. Matching Mobile or Second mobile links automatically within 10 minutes. If the number belongs to multiple client records, the app user can switch between them.',
                style: TextStyle(color: AppColors.textSecondary, height: 1.4),
              ),
              if (c.alternateEmail.isNotEmpty) ...[
                const SizedBox(height: 8),
                Text(
                  'Alternate email: ${c.alternateEmail}',
                  style: const TextStyle(color: AppColors.textSecondary),
                ),
              ],
            ],
          ),
        ),
        const SizedBox(height: 12),
        if (c.linkedUids.isNotEmpty) ...[
          const SectionHeader(title: 'Linked app users'),
          for (final uid in c.linkedUids)
            AppCard(
              padding: const EdgeInsets.all(12),
              child: Row(
                children: [
                  const Icon(Icons.phone_android, color: Color(0xFF2E7D32)),
                  const SizedBox(width: 10),
                  Expanded(
                    child: Text(
                      uid,
                      style: const TextStyle(
                        fontSize: 12.5,
                        color: AppColors.textSecondary,
                      ),
                    ),
                  ),
                  TextButton(
                    onPressed: () async {
                      final ok = await showDialog<bool>(
                        context: context,
                        builder: (d) => AlertDialog(
                          title: const Text('Unlink this app user?'),
                          content: const Text(
                            'They will no longer see this client\'s work in the app.',
                          ),
                          actions: [
                            TextButton(
                              onPressed: () => Navigator.pop(d, false),
                              child: const Text('Cancel'),
                            ),
                            FilledButton(
                              style: compactButton,
                              onPressed: () => Navigator.pop(d, true),
                              child: const Text('Unlink'),
                            ),
                          ],
                        ),
                      );
                      if (ok == true) await Pm.instance.unlink(c.id, uid);
                    },
                    child: const Text('Unlink'),
                  ),
                ],
              ),
            ),
        ],
        const SizedBox(height: 12),
        if (c.mobile10.length != 10)
          const Text(
            'Add the client\'s mobile number (Edit client) to find their app account.',
          )
        else
          FilledButton.icon(
            style: compactButton,
            onPressed: _busy ? null : _find,
            icon: const Icon(Icons.search),
            label: Text('Find app user with +91 ${c.mobile10}'),
          ),
        if (_found != null) ...[
          const SizedBox(height: 12),
          if (_found!.isEmpty)
            const Text(
              'No RKP Connect user has signed in with this mobile yet.',
            )
          else
            for (final u in _found!)
              AppCard(
                padding: const EdgeInsets.all(12),
                child: Row(
                  children: [
                    Expanded(
                      child: Text(
                        '${u.name.isEmpty ? 'App user' : u.name} · ${u.phone}${u.email.isEmpty ? '' : '\nGoogle: ${u.email}'}',
                      ),
                    ),
                    if (u.email.isNotEmpty && u.email != c.email)
                      TextButton(
                        onPressed: () async {
                          await Pm.instance.setAlternateEmail(c.id, u.email);
                          if (!mounted) return;
                          showToast(context, 'Saved as alternate email');
                        },
                        child: Text(
                          u.email == c.alternateEmail
                              ? 'Saved'
                              : 'Save alternate',
                        ),
                      ),
                    if (c.linkedUids.contains(u.uid))
                      const StatusBadge(label: 'Linked', accent: Accent.green)
                    else
                      FilledButton(
                        style: compactButton,
                        onPressed: () =>
                            Pm.instance.link(c.id, u.uid, name: c.name),
                        child: const Text('Link'),
                      ),
                  ],
                ),
              ),
        ],
      ],
    );
  }
}
