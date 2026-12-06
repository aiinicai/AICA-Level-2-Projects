import 'dart:async';

import 'package:material_ui/material_ui.dart';
import 'package:shared_preferences/shared_preferences.dart';

import '../app/config.dart';
import '../app/theme.dart';
import '../data/models.dart';
import '../data/pm_models.dart';
import '../data/pm_repo.dart';
import '../data/repo.dart';
import '../widgets/brand.dart';
import '../widgets/pm_widgets.dart';
import 'pm/client_detail_screen.dart';
import 'pm/task_detail_screen.dart';
import 'reports/client_app_report_screen.dart';
import 'request_detail_screen.dart';

/// Every client the signed-in member may see, read once for the search box.
class ClientCache {
  ClientCache._();
  static final clients = ValueNotifier<List<Client>>(const []);
  static StreamSubscription<List<Client>>? _sub;
  static String _who = '';

  static void start(OfficeUser me) {
    if (_sub != null && _who == me.signature) return;
    _sub?.cancel();
    _who = me.signature;
    _sub = Pm.instance.clients(me).listen((l) => clients.value = l, onError: (_) {});
  }

  /// Practive-like: name, PAN, GSTIN, mobile or file number; 3+ characters.
  static List<Client> search(String q, {int limit = 8}) {
    final s = q.trim().toLowerCase();
    if (s.length < 3) return const [];
    final starts = <Client>[], has = <Client>[];
    for (final c in clients.value) {
      if (c.name.toLowerCase().startsWith(s)) {
        starts.add(c);
      } else if (c.searchText.contains(s)) {
        has.add(c);
      }
    }
    return [...starts, ...has].take(limit).toList();
  }
}

/// Top bar shown above every page: menu, brand, client search, firm name,
/// notifications and the profile menu.
class DeskTopBar extends StatelessWidget {
  const DeskTopBar({
    super.key,
    required this.me,
    required this.wide,
    required this.onMenu,
    required this.open,
    required this.onProfile,
    this.menuTip = 'Menu',
    this.sideWidth = 232,
  });

  /// Computer: width of the side bar below, so the menu button sits at its
  /// right edge (logo on the left of it, search to the right).
  final double sideWidth;
  final OfficeUser me;
  final bool wide;
  final VoidCallback onMenu;
  final String menuTip;

  /// Opens a page inside the content area (side bar and top bar stay).
  final void Function(Widget page) open;
  final VoidCallback onProfile;

  @override
  Widget build(BuildContext context) => Material(
    color: Colors.white,
    child: Container(
      height: 58,
      padding: const EdgeInsets.symmetric(horizontal: 8),
      decoration: const BoxDecoration(
        border: Border(bottom: BorderSide(color: Color(0xFFE6E9EF))),
      ),
      child: Row(
        children: [
          if (!wide)
            IconButton(
              tooltip: menuTip,
              icon: const Icon(Icons.menu, color: AppColors.brandBlue),
              onPressed: onMenu,
            ),
          if (wide) ...[
            // Logo and menu button above the side bar; the button lines up
            // with the side bar's right edge (Ravi, 30 Nov 2026).
            AnimatedContainer(
              duration: const Duration(milliseconds: 180),
              width: sideWidth - 8,
              child: Row(
                children: [
                  if (sideWidth > 150)
                    const Expanded(
                      child: Padding(
                        padding: EdgeInsets.only(left: 8),
                        child: FittedBox(fit: BoxFit.scaleDown, alignment: Alignment.centerLeft, child: Wordmark(size: 20)),
                      ),
                    )
                  else
                    const Spacer(),
                  IconButton(
                    tooltip: menuTip,
                    icon: const Icon(Icons.menu, color: AppColors.brandBlue),
                    onPressed: onMenu,
                  ),
                  if (sideWidth <= 150) const Spacer(),
                ],
              ),
            ),
            const SizedBox(width: 16),
            SizedBox(
              width: 320,
              child: ClientSearchBox(
                onPick: (c) => open(ClientDetailScreen(me: me, clientId: c.id)),
              ),
            ),
            const Spacer(),
            const FirmSignature(size: 15, align: Alignment.centerRight),
            const SizedBox(width: 12),
          ] else ...[
            const Expanded(
              child: Align(
                alignment: Alignment.centerLeft,
                child: FittedBox(fit: BoxFit.scaleDown, child: Wordmark(size: 18)),
              ),
            ),
            IconButton(
              tooltip: 'Search clients',
              icon: const Icon(Icons.search, color: AppColors.textSecondary),
              onPressed: () async {
                final c = await showDialog<Client>(
                  context: context,
                  builder: (d) => Dialog(
                    alignment: Alignment.topCenter,
                    insetPadding: const EdgeInsets.fromLTRB(12, 60, 12, 12),
                    child: Padding(
                      padding: const EdgeInsets.all(12),
                      child: ClientSearchBox(autofocus: true, onPick: (c) => Navigator.pop(d, c)),
                    ),
                  ),
                );
                if (c != null) open(ClientDetailScreen(me: me, clientId: c.id));
              },
            ),
          ],
          NotificationBell(me: me, open: open),
          const SizedBox(width: 4),
          ProfileMenu(me: me, onProfile: onProfile),
          const SizedBox(width: 6),
        ],
      ),
    ),
  );
}

/// "Search Clients": suggestions appear after 3 characters.
class ClientSearchBox extends StatelessWidget {
  const ClientSearchBox({super.key, required this.onPick, this.autofocus = false});
  final ValueChanged<Client> onPick;
  final bool autofocus;

  @override
  Widget build(BuildContext context) => LayoutBuilder(
    builder: (context, box) => RawAutocomplete<Client>(
      optionsBuilder: (v) => ClientCache.search(v.text),
      displayStringForOption: (c) => c.name,
      onSelected: (c) {
        onPick(c);
      },
      fieldViewBuilder: (context, controller, focus, submit) => SizedBox(
        height: 40,
        child: TextField(
          controller: controller,
          focusNode: focus,
          autofocus: autofocus,
          onSubmitted: (_) => submit(),
          style: const TextStyle(fontSize: 14),
          decoration: InputDecoration(
            isDense: true,
            hintText: 'Search clients',
            prefixIcon: const Icon(Icons.search, size: 20),
            contentPadding: const EdgeInsets.symmetric(vertical: 8),
            border: OutlineInputBorder(borderRadius: BorderRadius.circular(8)),
            enabledBorder: OutlineInputBorder(
              borderRadius: BorderRadius.circular(8),
              borderSide: const BorderSide(color: Color(0xFFD5DAE3)),
            ),
            helperText: null,
          ),
          onChanged: (_) {},
        ),
      ),
      optionsViewBuilder: (context, select, options) => Align(
        alignment: Alignment.topLeft,
        child: Material(
          elevation: 6,
          color: Colors.white,
          borderRadius: BorderRadius.circular(8),
          child: ConstrainedBox(
            constraints: BoxConstraints(maxWidth: box.maxWidth, maxHeight: 360),
            child: ListView(
              padding: const EdgeInsets.symmetric(vertical: 6),
              shrinkWrap: true,
              children: [
                for (final c in options)
                  InkWell(
                    onTap: () => select(c),
                    child: Padding(
                      padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 9),
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text(c.name, style: const TextStyle(fontSize: 14)),
                          if ([c.pan, c.mobile].any((e) => e.isNotEmpty))
                            Text(
                              [c.pan, c.mobile].where((e) => e.isNotEmpty).join(' · '),
                              style: const TextStyle(fontSize: 12, color: AppColors.textCaption),
                            ),
                        ],
                      ),
                    ),
                  ),
              ],
            ),
          ),
        ),
      ),
    ),
  );
}

/// Bell: tasks and requests assigned to me. Unread = newer than the last
/// time I opened the bell (kept on this device).
class NotificationBell extends StatefulWidget {
  const NotificationBell({super.key, required this.me, required this.open});
  final OfficeUser me;
  final void Function(Widget page) open;

  @override
  State<NotificationBell> createState() => _NotificationBellState();
}

class _NotificationBellState extends State<NotificationBell> {
  late final Stream<List<DeskNote>> _notes = Pm.instance.notes();
  DateTime _seen = DateTime.fromMillisecondsSinceEpoch(0);
  String get _key => 'notes_seen_${widget.me.email}';

  @override
  void initState() {
    super.initState();
    SharedPreferences.getInstance()
        .then((p) {
          final v = p.getInt(_key);
          if (v != null && mounted) setState(() => _seen = DateTime.fromMillisecondsSinceEpoch(v));
        })
        .catchError((_) {});
  }

  void _markSeen() {
    setState(() => _seen = DateTime.now());
    SharedPreferences.getInstance().then((p) => p.setInt(_key, _seen.millisecondsSinceEpoch)).catchError((_) => false);
  }

  static String _ago(DateTime t) {
    final d = DateTime.now().difference(t);
    if (d.inMinutes < 1) return 'just now';
    if (d.inHours < 1) return '${d.inMinutes} min ago';
    if (d.inDays < 1) return '${d.inHours} h ago';
    if (d.inDays < 7) return '${d.inDays} d ago';
    return dateLabel(t);
  }

  @override
  Widget build(BuildContext context) => StreamBuilder<List<DeskNote>>(
    stream: _notes,
    builder: (context, s) {
      final notes = s.data ?? const <DeskNote>[];
      final unread = notes.where((n) => n.at.isAfter(_seen)).length;
      return PopupMenuButton<Object>(
        tooltip: 'Notifications',
        offset: const Offset(0, 48),
        constraints: const BoxConstraints(minWidth: 320, maxWidth: 360),
        onOpened: _markSeen,
        onSelected: (v) {
          if (v == 'clear') {
            for (final n in notes) {
              Pm.instance.deleteNote(n.id).catchError((_) {});
            }
            return;
          }
          if (v is DeskNote) {
            Pm.instance.deleteNote(v.id).catchError((_) {});
            if (v.kind == 'client_login') {
              widget.open(ClientAppReportScreen(me: widget.me));
            } else {
              widget.open(v.kind == 'request' ? RequestDetailScreen(requestId: v.refId) : TaskDetailScreen(me: widget.me, taskId: v.refId));
            }
          }
        },
        itemBuilder: (_) => [
          const PopupMenuItem<Object>(
            enabled: false,
            child: Text(
              'Notifications',
              style: TextStyle(fontWeight: FontWeight.w600, color: AppColors.textPrimary),
            ),
          ),
          if (notes.isEmpty)
            const PopupMenuItem<Object>(
              enabled: false,
              child: Text('Nothing new. Tasks and requests assigned to you show here.', style: TextStyle(fontSize: 13)),
            ),
          for (final n in notes.take(20))
            PopupMenuItem<Object>(
              value: n,
              child: Row(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Padding(
                    padding: const EdgeInsets.only(top: 2),
                    child: Icon(
                      n.kind == 'request'
                          ? Icons.inbox_outlined
                          : n.kind == 'client_login'
                              ? Icons.phone_android
                              : Icons.task_alt,
                      size: 20,
                      color: n.at.isAfter(_seen) ? AppColors.brandBlue : AppColors.textCaption,
                    ),
                  ),
                  const SizedBox(width: 10),
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(
                          n.kind == 'request'
                              ? 'Request assigned to you'
                              : n.kind == 'client_login'
                                  ? 'Client app sign-in'
                                  : 'Task assigned to you',
                          style: const TextStyle(fontSize: 12, color: AppColors.textCaption),
                        ),
                        Text(n.title, maxLines: 2, overflow: TextOverflow.ellipsis, style: const TextStyle(fontSize: 13.5)),
                        Text(
                          'By ${Team.nameOf(n.by)} · ${_ago(n.at)}',
                          style: const TextStyle(fontSize: 11.5, color: AppColors.textCaption),
                        ),
                      ],
                    ),
                  ),
                ],
              ),
            ),
          if (notes.isNotEmpty) ...[
            const PopupMenuDivider(),
            const PopupMenuItem<Object>(
              value: 'clear',
              child: Text('Clear all', style: TextStyle(color: AppColors.brandBlue)),
            ),
          ],
        ],
        child: Padding(
          padding: const EdgeInsets.all(8),
          child: Badge(
            isLabelVisible: unread > 0,
            label: Text(unread > 9 ? '9+' : '$unread'),
            child: const Icon(Icons.notifications_none, color: AppColors.textSecondary),
          ),
        ),
      );
    },
  );
}

/// Round photo / initial with My profile and Sign out.
class ProfileMenu extends StatelessWidget {
  const ProfileMenu({super.key, required this.me, required this.onProfile});
  final OfficeUser me;
  final VoidCallback onProfile;

  @override
  Widget build(BuildContext context) => PopupMenuButton<String>(
    tooltip: 'Profile',
    offset: const Offset(0, 48),
    onSelected: (v) async {
      if (v == 'profile') onProfile();
      if (v == 'out') {
        final ok = await showDialog<bool>(
          context: context,
          builder: (d) => AlertDialog(
            title: const Text('Sign out?'),
            actions: [
              TextButton(onPressed: () => Navigator.pop(d, false), child: const Text('Cancel')),
              FilledButton(onPressed: () => Navigator.pop(d, true), child: const Text('Sign out')),
            ],
          ),
        );
        if (ok == true) await Repo.instance.signOut();
      }
    },
    itemBuilder: (_) => [
      PopupMenuItem<String>(
        enabled: false,
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              me.name,
              style: const TextStyle(fontWeight: FontWeight.w600, color: AppColors.textPrimary),
            ),
            Text(me.email, style: const TextStyle(fontSize: 12, color: AppColors.textCaption)),
            Text(
              '${me.isAdmin ? 'Admin' : 'Member'} · ${AppConfig.appName} ${AppConfig.appVersion}',
              style: const TextStyle(fontSize: 12, color: AppColors.textCaption),
            ),
          ],
        ),
      ),
      const PopupMenuDivider(),
      const PopupMenuItem(
        value: 'profile',
        child: ListTile(dense: true, contentPadding: EdgeInsets.zero, leading: Icon(Icons.person_outline), title: Text('My profile')),
      ),
      const PopupMenuItem(
        value: 'out',
        child: ListTile(dense: true, contentPadding: EdgeInsets.zero, leading: Icon(Icons.logout), title: Text('Sign out')),
      ),
    ],
    child: Padding(
      padding: const EdgeInsets.all(4),
      child: CircleAvatar(
        radius: 16,
        backgroundColor: AppColors.brandBlueSoft,
        foregroundImage: me.photoUrl == null ? null : NetworkImage(me.photoUrl!),
        child: Text(
          me.name.isEmpty ? '?' : me.name.characters.first.toUpperCase(),
          style: const TextStyle(fontSize: 14, fontWeight: FontWeight.w600, color: AppColors.brandBlue),
        ),
      ),
    ),
  );
}
