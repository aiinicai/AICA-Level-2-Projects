import 'dart:convert';
import 'dart:typed_data';

import 'package:material_ui/material_ui.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:url_launcher/url_launcher.dart';

import '../../app/theme.dart';
import '../../app/whatsapp.dart';
import '../../data/models.dart';
import '../../data/pm_models.dart';
import '../../data/pm_repo.dart';
import '../../data/scanner.dart';
import '../../widgets/common.dart';
import '../../widgets/pm_widgets.dart';
import '../../widgets/whatsapp_logo.dart';
import '../shell.dart';
import 'client_detail_screen.dart';
import 'client_edit_screen.dart';
import 'import_screen.dart';
import 'link_requests_screen.dart';
import 'task_edit_screen.dart';
import '../../widgets/toast.dart';

/// Clients list (Practive style, Ravi 29 Nov 2026): Photo, File No., Name,
/// Type, Mobile with call and WhatsApp, Group, Tags, Status, Team, row menu.
/// Filters: status, recurring service, type, group; columns can be hidden.
/// Import and Export at the top (Admin). Team members see their own clients.
class ClientsScreen extends StatefulWidget {
  const ClientsScreen({super.key, required this.me, this.initialService});
  final OfficeUser me;

  /// Opens filtered to the clients of this recurring service (service id).
  final String? initialService;

  @override
  State<ClientsScreen> createState() => _ClientsScreenState();
}

/// Columns that can be hidden (Name is always shown).
const clientColumns = <(String, String)>[
  ('photo', 'Photo'),
  ('fileNo', 'File No.'),
  ('type', 'Type'),
  ('mobile', 'Mobile'),
  ('group', 'Group'),
  ('tags', 'Tags'),
  ('status', 'Status'),
  ('team', 'Users'),
];

class _ClientsScreenState extends State<ClientsScreen> {
  static const _colsKey = 'clients_hidden_columns';
  late final Stream<List<Client>> _clients = Pm.instance.clients(widget.me);
  late final Stream<List<Service>> _services = Pm.instance.services();
  final _search = TextEditingController();
  String _q = '';
  String _show = 'active'; // active | inactive | all
  String? _group;
  String? _type;
  late String? _serviceId = widget.initialService;
  Set<String> _hidden = {};

  @override
  void initState() {
    super.initState();
    Team.start();
    SharedPreferences.getInstance()
        .then((p) {
          final v = p.getStringList(_colsKey);
          if (v != null && mounted) setState(() => _hidden = v.toSet());
        })
        .catchError((_) {});
  }

  @override
  void dispose() {
    _search.dispose();
    super.dispose();
  }

  void _open(Client c) => Navigator.of(context).push(
    MaterialPageRoute(
      builder: (_) => ClientDetailScreen(me: widget.me, clientId: c.id),
    ),
  );

  Future<void> _add() async {
    final id = await Navigator.of(context).push<String>(MaterialPageRoute(builder: (_) => const ClientEditScreen()));
    if (id != null && mounted) {
      Navigator.of(context).push(
        MaterialPageRoute(
          builder: (_) => ClientDetailScreen(me: widget.me, clientId: id),
        ),
      );
    }
  }

  Future<void> _export(List<Client> list) async {
    String q(String v) => '"${v.replaceAll('"', '""')}"';
    final rows = [
      [
        'File No.',
        'Name',
        'Type',
        'Contact Person',
        'PAN',
        'GSTIN',
        'CIN',
        'TAN',
        'Mobile',
        'Email',
        'Address',
        'State',
        'Group',
        'Tags', //
        'Status', 'Team',
      ],
      for (final c in list)
        [
          c.fileNo, c.name, c.type, c.contactPerson, c.pan, c.gstin, c.cin, c.tan, c.mobile, c.email, c.address, c.state, c.group, //
          c.tags.join(', '), c.active ? 'Active' : 'Inactive', c.assignedUsers.map(Team.nameOf).join(', '),
        ],
    ];
    final csv = '﻿${rows.map((r) => r.map(q).join(',')).join('\r\n')}\r\n';
    final ok = await DocScanner.save(Uint8List.fromList(utf8.encode(csv)), 'RKP_Clients_${DocScanner.fileStamp()}.csv', 'text/csv');
    if (ok && mounted) {
      showToast(context, '${list.length} clients exported.');
    }
  }

  Future<void> _chooseColumns() async {
    final hidden = {..._hidden};
    final ok = await showDialog<bool>(
      context: context,
      builder: (d) => StatefulBuilder(
        builder: (d, set) => AlertDialog(
          title: const Text('Columns'),
          content: SizedBox(
            width: 300,
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                for (final (k, l) in clientColumns)
                  CheckboxListTile(
                    dense: true,
                    value: !hidden.contains(k),
                    title: Text(l),
                    onChanged: (v) => set(() => v == true ? hidden.remove(k) : hidden.add(k)),
                  ),
              ],
            ),
          ),
          actions: [
            TextButton(onPressed: () => Navigator.pop(d, false), child: const Text('Cancel')),
            FilledButton(style: compactButton, onPressed: () => Navigator.pop(d, true), child: const Text('Save')),
          ],
        ),
      ),
    );
    if (ok != true) return;
    setState(() => _hidden = hidden);
    SharedPreferences.getInstance().then((p) => p.setStringList(_colsKey, hidden.toList())).catchError((_) => false);
  }

  Widget _menuChip<T>({
    required IconData icon,
    required String label,
    required bool active,
    required List<PopupMenuEntry<T?>> items,
    required void Function(T?) onSelected,
  }) => PopupMenuButton<T?>(
    tooltip: label,
    onSelected: onSelected,
    itemBuilder: (_) => items,
    child: Chip(
      avatar: Icon(icon, size: 18, color: active ? AppColors.brandBlue : null),
      label: Text(
        label,
        style: TextStyle(color: active ? AppColors.brandBlue : null, fontWeight: active ? FontWeight.w700 : null),
      ),
      backgroundColor: active ? AppColors.brandBlueSoft : null,
      deleteIcon: const Icon(Icons.expand_more, size: 18),
      onDeleted: null,
    ),
  );

  @override
  Widget build(BuildContext context) => StreamBuilder<List<Service>>(
    stream: _services,
    builder: (context, ss) => StreamBuilder<List<Client>>(
      stream: _clients,
      builder: (context, snap) {
        final all = snap.data ?? const <Client>[];
        final recurring = (ss.data ?? const <Service>[]).where((s) => s.recurring && (s.enabled || s.id == _serviceId)).toList();
        final service = recurring.where((s) => s.id == _serviceId).firstOrNull;
        final filtered = _serviceId != null || _type != null || _group != null || _q.isNotEmpty || _show != 'active';
        final groups = {
          for (final c in all)
            if (c.group.isNotEmpty) c.group,
        }.toList()..sort();
        final types = {for (final c in all) c.type}.toList()..sort();
        final list = all.where((c) {
          if (_show == 'active' && !c.active) return false;
          if (_show == 'inactive' && c.active) return false;
          if (_group != null && c.group != _group) return false;
          if (_type != null && c.type != _type) return false;
          if (_serviceId != null && !(service?.clientIds.contains(c.id) ?? false)) return false;
          return _q.isEmpty || c.searchText.contains(_q);
        }).toList();
        final admin = widget.me.isAdmin;
        return Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            PageHeader(
              title: widget.me.can('client.viewAll') ? 'Clients' : 'My clients',
              trailing: Row(
                mainAxisSize: MainAxisSize.min,
                children: [
                  if (admin)
                    HeaderAction(
                      icon: Icons.upload_file_outlined,
                      tooltip: 'Import clients',
                      onPressed: () => Navigator.of(context).push(MaterialPageRoute(builder: (_) => ImportClientsScreen(me: widget.me))),
                    ),
                  if (widget.me.can('data.export'))
                    HeaderAction(
                      icon: Icons.download_outlined,
                      tooltip: 'Export clients',
                      onPressed: list.isEmpty ? null : () => _export(list),
                    ),
                  if (widget.me.can('client.create')) HeaderAction(icon: Icons.add, tooltip: 'New client', primary: true, onPressed: _add),
                ],
              ),
            ),
            if (admin) const LinkRequestBanner(),
            Padding(
              padding: const EdgeInsets.fromLTRB(16, 0, 16, 8),
              child: TextField(
                controller: _search,
                onChanged: (v) => setState(() => _q = v.trim().toLowerCase()),
                decoration: const InputDecoration(
                  prefixIcon: Icon(Icons.search),
                  hintText: 'Search name, file no., PAN, GSTIN, mobile, tag',
                ),
              ),
            ),
            SingleChildScrollView(
              scrollDirection: Axis.horizontal,
              padding: const EdgeInsets.fromLTRB(16, 0, 16, 8),
              child: Row(
                children: [
                  for (final (k, l) in const [('active', 'Active'), ('inactive', 'Inactive'), ('all', 'All')])
                    Padding(
                      padding: const EdgeInsets.only(right: 8),
                      child: ChoiceChip(label: Text(l), selected: _show == k, onSelected: (_) => setState(() => _show = k)),
                    ),
                  if (recurring.isNotEmpty) ...[
                    _menuChip<Service>(
                      icon: Icons.autorenew,
                      label: service == null ? 'Recurring service' : 'Recurring service: ${service.name}',
                      active: _serviceId != null,
                      onSelected: (v) => setState(() => _serviceId = v?.id),
                      items: [
                        const PopupMenuItem(value: null, child: Text('All services')),
                        for (final s in recurring) PopupMenuItem(value: s, child: Text(s.name)),
                      ],
                    ),
                    const SizedBox(width: 8),
                  ],
                  _menuChip<String>(
                    icon: Icons.category_outlined,
                    label: _type ?? 'Type',
                    active: _type != null,
                    onSelected: (v) => setState(() => _type = v),
                    items: [
                      const PopupMenuItem(value: null, child: Text('All types')),
                      for (final t in types) PopupMenuItem(value: t, child: Text(t)),
                    ],
                  ),
                  if (groups.isNotEmpty) ...[
                    const SizedBox(width: 8),
                    _menuChip<String>(
                      icon: Icons.folder_outlined,
                      label: _group ?? 'Group',
                      active: _group != null,
                      onSelected: (v) => setState(() => _group = v),
                      items: [
                        const PopupMenuItem(value: null, child: Text('All groups')),
                        for (final g in groups) PopupMenuItem(value: g, child: Text(g)),
                      ],
                    ),
                  ],
                  if (filtered)
                    TextButton.icon(
                      onPressed: () => setState(() {
                        _serviceId = null;
                        _type = null;
                        _group = null;
                        _show = 'active';
                        _q = '';
                        _search.clear();
                      }),
                      icon: const Icon(Icons.close, size: 16),
                      label: const Text('Clear filters'),
                    ),
                  IconButton(tooltip: 'Choose columns', icon: const Icon(Icons.view_column_outlined), onPressed: _chooseColumns),
                  Text('${list.length} of ${all.length}', style: const TextStyle(color: AppColors.textCaption)),
                ],
              ),
            ),
            Expanded(
              child: snap.hasError
                  ? EmptyState(icon: Icons.error_outline, title: 'Could not load clients', message: '${snap.error}')
                  : !snap.hasData
                  ? const Center(child: CircularProgressIndicator())
                  : list.isEmpty
                  ? EmptyState(
                      icon: Icons.people_outline,
                      title: all.isEmpty ? 'No clients yet' : 'No client matches',
                      message: all.isEmpty && admin ? 'Tap New to add the first client, or Import to bring them from Practive.' : null,
                    )
                  : LayoutBuilder(
                      builder: (context, c) {
                        final table = c.maxWidth >= 860;
                        return ListView.separated(
                          padding: EdgeInsets.fromLTRB(16, 4, 16, 24),
                          itemCount: list.length + (table ? 1 : 0),
                          separatorBuilder: (_, _) => table ? const Divider(height: 1) : const SizedBox(height: 8),
                          itemBuilder: (context, i) {
                            if (table && i == 0) return _ClientHeaderRow(hidden: _hidden);
                            final cl = list[table ? i - 1 : i];
                            return table
                                ? _ClientRow(c: cl, me: widget.me, hidden: _hidden, onOpen: () => _open(cl))
                                : ClientTile(c: cl, me: widget.me, onTap: () => _open(cl));
                          },
                        );
                      },
                    ),
            ),
          ],
        );
      },
    ),
  );
}

/// Call and WhatsApp buttons for a mobile number (+91 added to 10 digits).
class ContactIcons extends StatelessWidget {
  const ContactIcons({super.key, required this.mobile, this.size = 19});
  final String mobile;
  final double size;

  @override
  Widget build(BuildContext context) {
    final d = mobile.replaceAll(RegExp(r'\D'), '');
    if (d.length < 10) return const SizedBox.shrink();
    final wa = d.length == 10 ? '91$d' : d;
    return Row(
      mainAxisSize: MainAxisSize.min,
      children: [
        IconButton(
          tooltip: 'Call',
          visualDensity: VisualDensity.compact,
          constraints: const BoxConstraints(minWidth: 32, minHeight: 32),
          padding: EdgeInsets.zero,
          icon: Icon(Icons.call, size: size, color: AppColors.brandBlue),
          onPressed: () => launchUrl(Uri.parse('tel:+$wa')),
        ),
        GestureDetector(
          onLongPress: () => openWhatsApp(context, wa, ask: true),
          onSecondaryTap: () => openWhatsApp(context, wa, ask: true),
          child: IconButton(
            tooltip: 'WhatsApp',
            visualDensity: VisualDensity.compact,
            constraints: const BoxConstraints(minWidth: 32, minHeight: 32),
            padding: EdgeInsets.zero,
            icon: WhatsAppLogo(size: size),
            onPressed: () => openWhatsApp(context, wa),
          ),
        ),
      ],
    );
  }
}

/// Small round initials of team members, up to 3 and "+N".
class TeamCircles extends StatelessWidget {
  const TeamCircles(this.emails, {super.key});
  final List<String> emails;

  @override
  Widget build(BuildContext context) => ValueListenableBuilder<List<OfficeUser>>(
    valueListenable: Team.users,
    builder: (context, _, _) {
      if (emails.isEmpty) return const Text('—', style: TextStyle(color: AppColors.textCaption));
      final shown = emails.take(3).toList();
      final extra = emails.length - shown.length;
      Widget dot(String text, {Color bg = const Color(0xFF6B7280), String? tip}) => Tooltip(
        message: tip ?? text,
        child: Container(
          width: 28,
          height: 28,
          alignment: Alignment.center,
          decoration: BoxDecoration(
            color: bg,
            shape: BoxShape.circle,
            border: Border.all(color: Colors.white, width: 2),
          ),
          child: Text(
            text,
            style: const TextStyle(color: Colors.white, fontSize: 11.5, fontWeight: FontWeight.w700),
          ),
        ),
      );
      return SizedBox(
        height: 28,
        width: 28 + 20.0 * (shown.length - 1 + (extra > 0 ? 1 : 0)),
        child: Stack(
          children: [
            for (var i = 0; i < shown.length; i++)
              Positioned(
                left: 20.0 * i,
                child: dot(
                  Team.nameOf(shown[i]).trim().isEmpty ? '?' : Team.nameOf(shown[i]).trim()[0].toUpperCase(),
                  tip: Team.nameOf(shown[i]),
                ),
              ),
            if (extra > 0)
              Positioned(
                left: 20.0 * shown.length,
                child: dot('+$extra', bg: AppColors.textPrimary, tip: emails.skip(3).map(Team.nameOf).join(', ')),
              ),
          ],
        ),
      );
    },
  );
}

/// Coloured tag chips: the first one and "+N".
class TagChips extends StatelessWidget {
  const TagChips(this.tags, {super.key});
  final List<String> tags;

  static const _colors = [Color(0xFF1E6FD9), Color(0xFF2E7D32), Color(0xFF7B3FB5), Color(0xFFE0A100), Color(0xFFD9480F), Color(0xFF0B8A8A)];
  static Color colorOf(String t) => _colors[t.toLowerCase().codeUnits.fold<int>(0, (a, b) => a + b) % _colors.length];

  @override
  Widget build(BuildContext context) {
    if (tags.isEmpty) return const SizedBox.shrink();
    Widget chip(String t, {Color? dot}) => Container(
      margin: const EdgeInsets.only(right: 6),
      padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
      decoration: BoxDecoration(color: const Color(0xFFF1F3F6), borderRadius: BorderRadius.circular(8)),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          if (dot != null) ...[
            Container(
              width: 7,
              height: 7,
              decoration: BoxDecoration(color: dot, shape: BoxShape.circle),
            ),
            const SizedBox(width: 6),
          ],
          ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 84),
            child: Text(
              t,
              maxLines: 1,
              overflow: TextOverflow.ellipsis,
              style: const TextStyle(fontSize: 12, color: AppColors.textSecondary),
            ),
          ),
        ],
      ),
    );
    return Tooltip(
      message: tags.join(', '),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          chip(tags.first, dot: colorOf(tags.first)),
          if (tags.length > 1) chip('+${tags.length - 1}'),
        ],
      ),
    );
  }
}

/// Column widths of the computer table.
const _w = {'photo': 52.0, 'fileNo': 80.0, 'type': 130.0, 'mobile': 170.0, 'group': 110.0, 'tags': 150.0, 'status': 80.0, 'team': 110.0};

class _ClientHeaderRow extends StatelessWidget {
  const _ClientHeaderRow({required this.hidden});
  final Set<String> hidden;

  @override
  Widget build(BuildContext context) {
    Widget h(String t, double? w) {
      final text = Text(
        t.toUpperCase(),
        style: const TextStyle(fontSize: 11.5, fontWeight: FontWeight.w700, color: AppColors.textCaption, letterSpacing: 0.4),
      );
      return w == null ? Expanded(child: text) : SizedBox(width: w, child: text);
    }

    bool on(String k) => !hidden.contains(k);
    return Container(
      color: const Color(0xFFF4F6FA),
      padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 10),
      child: Row(
        children: [
          if (on('photo')) h('Photo', _w['photo']),
          if (on('fileNo')) h('File No.', _w['fileNo']),
          h('Name', null),
          if (on('type')) h('Type', _w['type']),
          if (on('mobile')) h('Mobile', _w['mobile']),
          if (on('group')) h('Group', _w['group']),
          if (on('tags')) h('Tags', _w['tags']),
          if (on('status')) h('Status', _w['status']),
          if (on('team')) h('Users', _w['team']),
          const SizedBox(width: 40),
        ],
      ),
    );
  }
}

class _ClientRow extends StatelessWidget {
  const _ClientRow({required this.c, required this.me, required this.hidden, required this.onOpen});
  final Client c;
  final OfficeUser me;
  final Set<String> hidden;
  final VoidCallback onOpen;

  @override
  Widget build(BuildContext context) {
    bool on(String k) => !hidden.contains(k);
    Widget cell(String k, Widget child) => SizedBox(width: _w[k], child: child);
    const small = TextStyle(fontSize: 13.5, color: AppColors.textPrimary);
    return InkWell(
      onTap: onOpen,
      child: Padding(
        padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 8),
        child: Row(
          children: [
            if (on('photo'))
              cell(
                'photo',
                Align(
                  alignment: Alignment.centerLeft,
                  child: ClientAvatar(c: c),
                ),
              ),
            if (on('fileNo')) cell('fileNo', Text(c.fileNo, style: small, maxLines: 1, overflow: TextOverflow.ellipsis)),
            Expanded(
              child: Padding(
                padding: const EdgeInsets.only(right: 8),
                child: Row(
                  children: [
                    Flexible(
                      child: Text(
                        c.name,
                        maxLines: 2,
                        overflow: TextOverflow.ellipsis,
                        style: TextStyle(fontWeight: FontWeight.w600, color: c.active ? AppColors.brandBlue : AppColors.textCaption),
                      ),
                    ),
                    if (c.linkedUids.isNotEmpty)
                      const Padding(
                        padding: EdgeInsets.only(left: 6),
                        child: Tooltip(
                          message: 'Linked to the RKP Connect app',
                          child: Icon(Icons.phone_android, size: 16, color: Color(0xFF2E7D32)),
                        ),
                      ),
                  ],
                ),
              ),
            ),
            if (on('type')) cell('type', Text(c.type, style: small, maxLines: 1, overflow: TextOverflow.ellipsis)),
            if (on('mobile'))
              cell(
                'mobile',
                Row(
                  children: [
                    Flexible(child: Text(c.mobile10.isEmpty ? c.mobile : c.mobile10, style: small, maxLines: 1)),
                    ContactIcons(mobile: c.mobile),
                  ],
                ),
              ),
            if (on('group')) cell('group', Text(c.group, style: small, maxLines: 1, overflow: TextOverflow.ellipsis)),
            if (on('tags')) cell('tags', Align(alignment: Alignment.centerLeft, child: TagChips(c.tags))),
            if (on('status'))
              cell(
                'status',
                Text(
                  c.active ? 'Active' : 'Inactive',
                  style: TextStyle(fontSize: 13.5, color: c.active ? const Color(0xFF2E7D32) : AppColors.textCaption),
                ),
              ),
            if (on('team')) cell('team', Align(alignment: Alignment.centerLeft, child: TeamCircles(c.assignedUsers))),
            SizedBox(
              width: 40,
              child: ClientRowMenu(c: c, me: me, onOpen: onOpen),
            ),
          ],
        ),
      ),
    );
  }
}

class ClientAvatar extends StatelessWidget {
  const ClientAvatar({super.key, required this.c, this.radius = 18});
  final Client c;
  final double radius;

  @override
  Widget build(BuildContext context) => CircleAvatar(
    radius: radius,
    backgroundColor: c.active ? AppColors.brandBlueSoft : const Color(0xFFEDEDED),
    child: Text(
      clientInitials(c),
      style: TextStyle(color: c.active ? AppColors.brandBlue : AppColors.textCaption, fontWeight: FontWeight.w700),
    ),
  );
}

/// Row menu: open, edit, new task, active / inactive (Admin).
class ClientRowMenu extends StatelessWidget {
  const ClientRowMenu({super.key, required this.c, required this.me, required this.onOpen});
  final Client c;
  final OfficeUser me;
  final VoidCallback onOpen;

  @override
  Widget build(BuildContext context) => PopupMenuButton<String>(
    tooltip: 'More',
    icon: const Icon(Icons.more_vert, color: AppColors.textSecondary),
    onSelected: (v) async {
      final nav = Navigator.of(context);
      switch (v) {
        case 'open':
          onOpen();
        case 'edit':
          nav.push(MaterialPageRoute(builder: (_) => ClientEditScreen(client: c)));
        case 'task':
          showTaskEditor(nav.context, me, client: c);
        case 'active':
          await Pm.instance.setClientActive(c.id, !c.active);
      }
    },
    itemBuilder: (_) => [
      const PopupMenuItem(value: 'open', child: Text('Open')),
      if (me.canOn('client.edit', c.assignedUsers.contains(me.email))) ...[
        const PopupMenuItem(value: 'edit', child: Text('Edit')),
        PopupMenuItem(value: 'active', child: Text(c.active ? 'Mark inactive' : 'Mark active')),
      ],
      if (me.can('task.create')) const PopupMenuItem(value: 'task', child: Text('New task')),
    ],
  );
}

/// Phone card for a client.
class ClientTile extends StatelessWidget {
  const ClientTile({super.key, required this.c, required this.me, required this.onTap});
  final Client c;
  final OfficeUser me;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) => AppCard(
    padding: const EdgeInsets.fromLTRB(14, 10, 4, 10),
    onTap: onTap,
    child: Row(
      children: [
        ClientAvatar(c: c, radius: 20),
        const SizedBox(width: 12),
        Expanded(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(
                c.name,
                maxLines: 1,
                overflow: TextOverflow.ellipsis,
                style: TextStyle(fontWeight: FontWeight.w700, color: c.active ? AppColors.brandBlue : AppColors.textCaption),
              ),
              Text(
                [
                  c.type,
                  if (c.fileNo.isNotEmpty) 'File ${c.fileNo}',
                  if (c.group.isNotEmpty) c.group,
                  if (!c.active) 'Inactive',
                ].join(' · '),
                maxLines: 1,
                overflow: TextOverflow.ellipsis,
                style: const TextStyle(fontSize: 12.5, color: AppColors.textSecondary),
              ),
              if (c.mobile.isNotEmpty || c.tags.isNotEmpty)
                Wrap(
                  crossAxisAlignment: WrapCrossAlignment.center,
                  children: [
                    if (c.mobile.isNotEmpty) ...[
                      Text(c.mobile10.isEmpty ? c.mobile : c.mobile10, style: const TextStyle(fontSize: 13)),
                      ContactIcons(mobile: c.mobile, size: 18),
                    ],
                    TagChips(c.tags),
                  ],
                ),
            ],
          ),
        ),
        if (c.linkedUids.isNotEmpty)
          const Tooltip(
            message: 'Linked to the RKP Connect app',
            child: Icon(Icons.phone_android, size: 18, color: Color(0xFF2E7D32)),
          ),
        ClientRowMenu(c: c, me: me, onOpen: onTap),
      ],
    ),
  );
}

/// Shown on top of Clients when clients asked (in the app) to be linked.
class LinkRequestBanner extends StatelessWidget {
  const LinkRequestBanner({super.key});

  @override
  Widget build(BuildContext context) => StreamBuilder<List<LinkRequest>>(
    stream: Pm.instance.linkRequests(),
    builder: (context, s) {
      final n = s.data?.length ?? 0;
      if (n == 0) return const SizedBox.shrink();
      return Padding(
        padding: const EdgeInsets.fromLTRB(16, 0, 16, 10),
        child: AppCard(
          color: const Color(0xFFFFF4E5),
          padding: const EdgeInsets.all(12),
          onTap: () => Navigator.of(context).push(MaterialPageRoute(builder: (_) => const LinkRequestsScreen())),
          child: Row(
            children: [
              const Icon(Icons.link, color: AppColors.brandOrange),
              const SizedBox(width: 10),
              Expanded(
                child: Text(
                  '$n app user${n == 1 ? '' : 's'} asked to be linked to a client record',
                  style: const TextStyle(fontWeight: FontWeight.w600),
                ),
              ),
              const Icon(Icons.chevron_right),
            ],
          ),
        ),
      );
    },
  );
}

String clientInitials(Client c) => c.name.isEmpty ? '?' : c.name[0].toUpperCase();

/// Text shown for a client in pickers.
String clientLabel(Client c) => [c.name, if (c.fileNo.isNotEmpty) '(${c.fileNo})'].join(' ');

/// Search dialog to pick one client.
Future<Client?> pickClient(BuildContext context, List<Client> clients) => showDialog<Client>(
  context: context,
  builder: (c) {
    var q = '';
    return StatefulBuilder(
      builder: (c, set) {
        final list = clients.where((x) => x.active && (q.isEmpty || x.searchText.contains(q))).take(60).toList();
        return AlertDialog(
          title: const Text('Choose client'),
          content: SizedBox(
            width: 460,
            height: 420,
            child: Column(
              children: [
                TextField(
                  autofocus: true,
                  decoration: const InputDecoration(prefixIcon: Icon(Icons.search), hintText: 'Search'),
                  onChanged: (v) => set(() => q = v.trim().toLowerCase()),
                ),
                const SizedBox(height: 8),
                Expanded(
                  child: ListView(
                    children: [
                      for (final x in list)
                        ListTile(
                          title: Text(clientLabel(x)),
                          subtitle: Text([x.type, if (x.pan.isNotEmpty) x.pan].join(' · ')),
                          onTap: () => Navigator.pop(c, x),
                        ),
                    ],
                  ),
                ),
              ],
            ),
          ),
          actions: [TextButton(onPressed: () => Navigator.pop(c), child: const Text('Cancel'))],
        );
      },
    );
  },
);

/// Used by DateField-like rows in client details.
Widget infoRow(String label, String value) => value.isEmpty
    ? const SizedBox.shrink()
    : Padding(
        padding: const EdgeInsets.symmetric(vertical: 4),
        child: Row(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            SizedBox(
              width: 130,
              child: Text(label, style: const TextStyle(color: AppColors.textSecondary, fontSize: 13.5)),
            ),
            Expanded(
              child: SelectableText(value, style: const TextStyle(fontSize: 13.5, fontWeight: FontWeight.w600)),
            ),
          ],
        ),
      );

String fmtDate(DateTime? d) => dateLabel(d);
