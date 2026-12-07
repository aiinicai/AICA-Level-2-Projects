import 'package:material_ui/material_ui.dart';
import 'package:shared_preferences/shared_preferences.dart';

import '../app/config.dart';
import '../app/theme.dart';
import '../data/models.dart';
import '../data/pm_repo.dart';
import '../data/repo.dart';
import '../widgets/brand.dart';
import '../widgets/pm_widgets.dart';
import 'home_screen.dart';
import 'pm/client_edit_screen.dart';
import 'pm/clients_screen.dart';
import 'pm/renewals_screen.dart';
import 'pm/services_screen.dart';
import 'pm/task_edit_screen.dart';
import 'pm/tasks_screen.dart';
import 'profile_screen.dart';
import 'reports/client_app_report_screen.dart';
import 'reports/document_deletion_report_screen.dart';
import 'requests_screen.dart';
import 'scanner_screen.dart';
import 'settings_screen.dart';
import 'staff_screen.dart';
import 'tools_screen.dart';
import 'top_bar.dart';

enum DeskTab { home, requests, approvals, tasks, services, clients, renewals, staff, reports, clientAppReport, documentDeletionReport, settings, tools, profile }

extension DeskTabInfo on DeskTab {
  String get label => switch (this) {
    DeskTab.home => 'Home',
    DeskTab.requests => 'Requests',
    DeskTab.approvals => 'Approvals',
    DeskTab.tasks => 'Tasks',
    DeskTab.services => 'Services',
    DeskTab.clients => 'Clients',
    DeskTab.renewals => 'Renewals',
    DeskTab.staff => 'Team',
    DeskTab.reports => 'Reports',
    DeskTab.clientAppReport => 'Client app logins',
    DeskTab.documentDeletionReport => 'Deleted documents',
    DeskTab.settings => 'Settings',
    DeskTab.tools => 'Tools',
    DeskTab.profile => 'Profile',
  };
  (IconData, IconData) get icons => switch (this) {
    DeskTab.home => (Icons.home_outlined, Icons.home_rounded),
    DeskTab.requests => (Icons.inbox_outlined, Icons.inbox),
    DeskTab.approvals => (Icons.fact_check_outlined, Icons.fact_check),
    DeskTab.tasks => (Icons.task_alt_outlined, Icons.task_alt),
    DeskTab.services => (Icons.design_services_outlined, Icons.design_services),
    DeskTab.clients => (Icons.business_outlined, Icons.business),
    DeskTab.renewals => (Icons.event_repeat_outlined, Icons.event_repeat),
    DeskTab.staff => (Icons.group_outlined, Icons.group),
    DeskTab.reports => (Icons.assessment_outlined, Icons.assessment),
    DeskTab.clientAppReport => (Icons.phonelink_ring_outlined, Icons.phonelink_ring),
    DeskTab.documentDeletionReport => (Icons.restore_from_trash_outlined, Icons.restore_from_trash),
    DeskTab.settings => (Icons.settings_outlined, Icons.settings),
    DeskTab.tools => (Icons.handyman_outlined, Icons.handyman),
    DeskTab.profile => (Icons.person_outline, Icons.person),
  };
  bool get adminOnly => const {DeskTab.approvals, DeskTab.staff, DeskTab.reports, DeskTab.clientAppReport, DeskTab.documentDeletionReport, DeskTab.settings, DeskTab.services}.contains(this);
}

/// One line of the side menu: a page, or a group that opens in place
/// (chevron) with its own pages. [onAdd] shows a "+" quick add.
class MenuNode {
  const MenuNode({required this.label, required this.icons, this.tab, this.children = const [], this.onAdd, this.addTip, this.badge});
  final String label;
  final (IconData, IconData) icons;
  final DeskTab? tab;
  final List<MenuNode> children;
  final void Function(BuildContext context)? onAdd;
  final String? addTip;
  final Widget? badge;

  bool get isGroup => children.isNotEmpty;
  DeskTab? get firstTab => tab ?? (children.isEmpty ? null : children.first.firstTab);
  bool has(DeskTab t) => tab == t || children.any((c) => c.has(t));

  static MenuNode page(DeskTab t, {String? label, Widget? badge}) =>
      MenuNode(label: label ?? t.label, icons: t.icons, tab: t, badge: badge);
}

/// The Desk menu, the same on phone (drawer) and computer (side bar).
/// Kept ready for the Finance group (Phase 5).
List<MenuNode> deskMenu(OfficeUser me) {
  final admin = me.isAdmin;
  return [
    MenuNode.page(DeskTab.home),
    if (admin)
      MenuNode(
        label: 'Requests',
        icons: DeskTab.requests.icons,
        children: [
          MenuNode.page(DeskTab.requests, label: 'All requests'),
          MenuNode.page(DeskTab.approvals, badge: const ApprovalCount()),
        ],
      )
    else
      MenuNode.page(DeskTab.requests, label: 'My requests'),
    // Practive: Tasks and Clients are direct items with a + to add.
    MenuNode(
      label: me.can('task.viewAll') ? 'Tasks' : 'My tasks',
      icons: DeskTab.tasks.icons,
      tab: DeskTab.tasks,
      addTip: 'New task',
      onAdd: me.can('task.create') ? (c) => showTaskEditor(c, me) : null,
    ),
    MenuNode(
      label: me.can('client.viewAll') ? 'Clients' : 'My clients',
      icons: DeskTab.clients.icons,
      tab: DeskTab.clients,
      addTip: 'New client',
      onAdd: me.can('client.create') ? (c) => DeskNav.openPage(c, const ClientEditScreen()) : null,
    ),
    if (me.can('settings.masters')) MenuNode.page(DeskTab.services),
    MenuNode.page(DeskTab.renewals),
    if (admin) MenuNode.page(DeskTab.staff),
    if (admin)
      MenuNode(
        label: 'Reports',
        icons: DeskTab.reports.icons,
        children: [
          MenuNode.page(DeskTab.clientAppReport),
          MenuNode.page(DeskTab.documentDeletionReport),
        ],
      ),
    MenuNode.page(DeskTab.tools),
    if (admin) MenuNode.page(DeskTab.settings),
    MenuNode.page(DeskTab.profile),
  ];
}

/// Lets any page switch tabs, e.g. a Home card opening Requests with a filter.
class DeskNav extends InheritedWidget {
  const DeskNav({super.key, required this.go, required this.open, required super.child});
  final void Function(DeskTab tab, {String? filter, String? service, TaskRange? period}) go;

  /// Opens a page inside the content area, so the side bar and top bar stay.
  final void Function(Widget page) open;

  static DeskNav? maybeOf(BuildContext context) => context.dependOnInheritedWidgetOfExactType<DeskNav>();

  static void openPage(BuildContext context, Widget page) {
    final nav = context.getInheritedWidgetOfExactType<DeskNav>();
    if (nav != null) {
      nav.open(page);
    } else {
      Navigator.of(context).push(MaterialPageRoute(builder: (_) => page));
    }
  }

  @override
  bool updateShouldNotify(DeskNav oldWidget) => false;
}

/// Computer: side menu that opens wide (groups open in place) or closes to
/// icons. Phone: bottom bar Home, Tasks, Scan, Requests, Clients, and the
/// same menu in a side drawer.
class HomeShell extends StatefulWidget {
  const HomeShell({super.key, required this.me});
  final OfficeUser me;
  @override
  State<HomeShell> createState() => _HomeShellState();
}

class _HomeShellState extends State<HomeShell> {
  static const _railKey = 'desk_rail_open';
  DeskTab _tab = DeskTab.home;
  String _filter = 'open';
  String _taskFilter = 'open';
  String? _taskService;
  String? _clientService;
  TaskRange? _taskPeriod;
  int _navTick = 0;
  var _contentNav = GlobalKey<NavigatorState>();
  final _scaffold = GlobalKey<ScaffoldState>();
  bool _railOpen = true;

  @override
  void initState() {
    super.initState();
    Team.start();
    ClientCache.start(widget.me);
    Pm.nameResolver = Team.nameOf;
    SharedPreferences.getInstance()
        .then((p) {
          final v = p.getBool(_railKey);
          if (v != null && mounted) setState(() => _railOpen = v);
        })
        .catchError((_) {});
  }

  void _go(DeskTab tab, {String? filter, String? service, TaskRange? period}) => setState(() {
    if (tab.adminOnly && !widget.me.isAdmin && !(tab == DeskTab.services && widget.me.can('settings.masters'))) tab = DeskTab.home;
    _tab = tab;
    _contentNav = GlobalKey<NavigatorState>();
    if (tab == DeskTab.clients) _clientService = service;
    if (tab == DeskTab.tasks) {
      _taskService = service;
      _taskPeriod = period;
    }
    if (filter != null) {
      if (tab == DeskTab.tasks) {
        _taskFilter = filter;
      } else {
        _filter = filter;
      }
    }
    _navTick++;
  });

  void _toggleRail() {
    setState(() => _railOpen = !_railOpen);
    SharedPreferences.getInstance().then((p) => p.setBool(_railKey, _railOpen)).catchError((_) => false);
  }

  Widget _page(DeskTab t) {
    final me = widget.me;
    return switch (t) {
      DeskTab.home => HomeScreen(me: me),
      DeskTab.requests => RequestsScreen(key: ValueKey('req$_navTick'), me: me, initialFilter: _filter),
      DeskTab.approvals => RequestsScreen(me: me, approvalsOnly: true),
      DeskTab.tasks => TasksScreen(
        key: ValueKey('task$_navTick'),
        me: me,
        initialFilter: _taskFilter,
        initialService: _taskService,
        initialPeriod: _taskPeriod,
      ),
      DeskTab.services => ServicesScreen(me: me),
      DeskTab.clients => ClientsScreen(key: ValueKey('cl$_navTick'), me: me, initialService: _clientService),
      DeskTab.renewals => RenewalsScreen(me: me),
      DeskTab.staff => StaffScreen(me: me),
      DeskTab.reports => ClientAppReportScreen(me: me),
      DeskTab.clientAppReport => ClientAppReportScreen(me: me),
      DeskTab.documentDeletionReport => const DocumentDeletionReportScreen(),
      DeskTab.settings => SettingsScreen(me: me),
      DeskTab.tools => ToolsScreen(me: me),
      DeskTab.profile => ProfileScreen(me: me),
    };
  }

  void _open(Widget page) => _contentNav.currentState?.push(MaterialPageRoute(builder: (_) => page));

  Widget _content() =>
      InnerNavigator(navKey: _contentNav, atHome: _tab == DeskTab.home, onGoHome: () => _go(DeskTab.home), builder: (_) => _page(_tab));

  @override
  Widget build(BuildContext context) {
    final wide = MediaQuery.sizeOf(context).width >= 900;
    return DeskNav(go: _go, open: _open, child: wide ? _computer() : _phone());
  }

  Widget _topBar(bool wide) => DeskTopBar(
    me: widget.me,
    wide: wide,
    menuTip: wide ? (_railOpen ? 'Close side bar' : 'Open side bar') : 'Menu',
    sideWidth: _railOpen ? 232 : 72,
    onMenu: wide ? _toggleRail : () => _scaffold.currentState?.openDrawer(),
    open: _open,
    onProfile: () => _go(DeskTab.profile),
  );

  Widget _computer() => Scaffold(
    body: Column(
      children: [
        _topBar(true),
        Expanded(
          child: Row(
            children: [
              AnimatedContainer(
                duration: const Duration(milliseconds: 180),
                width: _railOpen ? 232 : 72,
                color: AppColors.surfaceCard,
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.stretch,
                  children: [
                    const SizedBox(height: 8),
                    Expanded(
                      child: DeskMenu(me: widget.me, current: _tab, onGo: _go, compact: !_railOpen),
                    ),
                    Padding(
                      padding: const EdgeInsets.only(bottom: 14, top: 6),
                      child: Text(
                        _railOpen ? '${AppConfig.appName} ${AppConfig.appVersion}' : 'v${AppConfig.appVersion}',
                        textAlign: TextAlign.center,
                        style: const TextStyle(fontSize: 11, color: AppColors.textCaption),
                      ),
                    ),
                  ],
                ),
              ),
              const VerticalDivider(width: 1),
              Expanded(child: _content()),
            ],
          ),
        ),
      ],
    ),
  );

  static const _bar = [DeskTab.home, DeskTab.tasks, null, DeskTab.requests, DeskTab.clients];

  Widget _phone() {
    // Other pages open from the drawer; the bar then shows no tab selected.
    final barIndex = _bar.indexOf(_tab);
    return Scaffold(
      key: _scaffold,
      drawer: DeskDrawer(me: widget.me, current: _tab, onGo: _go),
      body: SafeArea(
        child: Column(
          children: [
            _topBar(false),
            Expanded(child: _content()),
          ],
        ),
      ),
      bottomNavigationBar: NavigationBar(
        selectedIndex: barIndex < 0 ? 0 : barIndex,
        indicatorColor: barIndex < 0 ? Colors.transparent : null,
        onDestinationSelected: (v) {
          final t = _bar[v];
          if (t == null) {
            _open(const ScannerScreen(autoStart: true));
            return;
          }
          _go(t);
        },
        destinations: [
          for (final t in _bar)
            t == null
                ? const NavigationDestination(icon: _ScanIcon(), label: 'Scan', tooltip: 'Document Scanner')
                : NavigationDestination(icon: Icon(t.icons.$1), selectedIcon: Icon(t.icons.$2), label: t.label),
        ],
      ),
    );
  }
}

/// The content area's own navigator: pages open inside it, so the side bar
/// and top bar always stay. Android Back closes the inner page first, then
/// goes to Home, and only leaves the app from Home.
class InnerNavigator extends StatefulWidget {
  const InnerNavigator({super.key, required this.navKey, required this.atHome, required this.onGoHome, required this.builder});
  final GlobalKey<NavigatorState> navKey;
  final bool atHome;
  final VoidCallback onGoHome;
  final WidgetBuilder builder;

  @override
  State<InnerNavigator> createState() => _InnerNavigatorState();
}

class _InnerNavigatorState extends State<InnerNavigator> {
  bool _innerCanPop = false;

  @override
  void didUpdateWidget(InnerNavigator old) {
    super.didUpdateWidget(old);
    if (old.navKey != widget.navKey) _innerCanPop = false;
  }

  @override
  Widget build(BuildContext context) => PopScope<Object?>(
    canPop: !_innerCanPop && widget.atHome,
    onPopInvokedWithResult: (didPop, _) {
      if (didPop) return;
      final nav = widget.navKey.currentState;
      if (nav != null && nav.canPop()) {
        nav.maybePop();
      } else if (!widget.atHome) {
        widget.onGoHome();
      }
    },
    child: NotificationListener<NavigationNotification>(
      onNotification: (n) {
        final can = widget.navKey.currentState?.canPop() ?? false;
        if (can != _innerCanPop) setState(() => _innerCanPop = can);
        return false;
      },
      child: Navigator(
        key: widget.navKey,
        onGenerateRoute: (_) => MaterialPageRoute(builder: widget.builder),
      ),
    ),
  );
}

/// The menu list. Groups open in place with a chevron; "+" adds quickly.
/// [compact]: icons only (closed side bar); a group opens its first page.
class DeskMenu extends StatefulWidget {
  const DeskMenu({super.key, required this.me, required this.current, required this.onGo, this.compact = false, this.inDrawer = false});
  final OfficeUser me;
  final DeskTab current;
  final void Function(DeskTab tab, {String? filter, String? service, TaskRange? period}) onGo;
  final bool compact;
  final bool inDrawer;

  @override
  State<DeskMenu> createState() => _DeskMenuState();
}

class _DeskMenuState extends State<DeskMenu> {
  static const _openKey = 'desk_menu_open';
  final _open = <String>{};

  @override
  void initState() {
    super.initState();
    for (final n in deskMenu(widget.me)) {
      if (n.isGroup && n.has(widget.current)) _open.add(n.label);
    }
    SharedPreferences.getInstance()
        .then((p) {
          final v = p.getStringList(_openKey);
          if (v != null && mounted) setState(() => _open.addAll(v));
        })
        .catchError((_) {});
  }

  void _toggle(String label) {
    setState(() => _open.contains(label) ? _open.remove(label) : _open.add(label));
    SharedPreferences.getInstance().then((p) => p.setStringList(_openKey, _open.toList())).catchError((_) => false);
  }

  void _goTo(DeskTab t) {
    if (widget.inDrawer) Navigator.of(context).pop();
    widget.onGo(t);
  }

  void _add(MenuNode n) {
    // Opens inside the content area (DeskNav), then closes the drawer.
    n.onAdd!(context);
    if (widget.inDrawer) Navigator.of(context).pop();
  }

  @override
  Widget build(BuildContext context) {
    final nodes = deskMenu(widget.me);
    if (widget.compact) {
      return ListView(
        padding: const EdgeInsets.symmetric(vertical: 4),
        children: [
          for (final n in nodes)
            Padding(
              padding: const EdgeInsets.symmetric(vertical: 3),
              child: Tooltip(
                message: n.label,
                child: Center(
                  child: IconButton(
                    isSelected: n.has(widget.current),
                    style: IconButton.styleFrom(
                      backgroundColor: n.has(widget.current) ? AppColors.brandBlueSoft : null,
                      fixedSize: const Size(52, 40),
                    ),
                    icon: Icon(n.icons.$1, color: AppColors.textSecondary),
                    selectedIcon: Icon(n.icons.$2, color: AppColors.brandBlue),
                    onPressed: () => _goTo(n.firstTab!),
                  ),
                ),
              ),
            ),
        ],
      );
    }
    return ListView(
      padding: const EdgeInsets.symmetric(vertical: 4, horizontal: 8),
      children: [
        for (final n in nodes) ...[
          _row(n, level: 0),
          if (n.isGroup)
            AnimatedSize(
              duration: const Duration(milliseconds: 160),
              alignment: Alignment.topCenter,
              child: _open.contains(n.label)
                  ? Column(children: [for (final c in n.children) _row(c, level: 1)])
                  : const SizedBox(width: double.infinity),
            ),
        ],
        if (widget.inDrawer) ...[
          const Divider(),
          ListTile(
            leading: const Icon(Icons.logout, color: AppColors.textSecondary),
            title: const Text('Sign out'),
            onTap: () {
              Navigator.of(context).pop();
              Repo.instance.signOut();
            },
          ),
        ],
      ],
    );
  }

  Widget _row(MenuNode n, {required int level}) {
    final selected = n.tab != null && n.tab == widget.current;
    final open = _open.contains(n.label);
    final color = selected ? AppColors.brandBlue : (n.isGroup && n.has(widget.current) ? AppColors.brandBlue : AppColors.textPrimary);
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 1),
      child: Material(
        color: selected ? AppColors.brandBlueSoft : Colors.transparent,
        borderRadius: BorderRadius.circular(12),
        child: InkWell(
          borderRadius: BorderRadius.circular(12),
          onTap: () => n.isGroup ? _toggle(n.label) : _goTo(n.tab!),
          child: SizedBox(
            height: widget.inDrawer ? (level == 0 ? 54 : 48) : (level == 0 ? 46 : 42),
            child: Row(
              children: [
                SizedBox(width: level == 0 ? 12 : 26),
                Icon(
                  selected ? n.icons.$2 : n.icons.$1,
                  size: level == 0 ? 22 : 20,
                  color: selected ? AppColors.brandBlue : AppColors.textSecondary,
                ),
                const SizedBox(width: 14),
                Expanded(
                  child: Text(
                    n.label,
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                    style: TextStyle(
                      fontSize: widget.inDrawer ? 16 : (level == 0 ? 14.5 : 14),
                      fontWeight: selected || (n.isGroup && n.has(widget.current)) ? FontWeight.w700 : FontWeight.w500,
                      color: color,
                    ),
                  ),
                ),
                ?n.badge,
                if (n.onAdd != null)
                  IconButton(
                    tooltip: n.addTip ?? 'Add',
                    visualDensity: VisualDensity.compact,
                    icon: const Icon(Icons.add_circle_outline, color: AppColors.brandBlue, size: 22),
                    onPressed: () => _add(n),
                  ),
                if (n.isGroup)
                  AnimatedRotation(
                    turns: open ? 0.5 : 0,
                    duration: const Duration(milliseconds: 160),
                    child: const Icon(Icons.expand_more, color: AppColors.textSecondary),
                  ),
                const SizedBox(width: 8),
              ],
            ),
          ),
        ),
      ),
    );
  }
}

/// Phone side drawer: photo, name, role, then the menu.
class DeskDrawer extends StatelessWidget {
  const DeskDrawer({super.key, required this.me, required this.current, required this.onGo});
  final OfficeUser me;
  final DeskTab current;
  final void Function(DeskTab tab, {String? filter, String? service, TaskRange? period}) onGo;

  @override
  // Practive mobile: the menu fills the screen, with a close X.
  Widget build(BuildContext context) => Drawer(
    width: MediaQuery.sizeOf(context).width,
    shape: const RoundedRectangleBorder(),
    backgroundColor: AppColors.surfaceBg,
    child: SafeArea(
      child: Column(
        children: [
          Padding(
            padding: const EdgeInsets.fromLTRB(20, 12, 8, 8),
            child: Row(
              children: [
                const Expanded(
                  child: Align(alignment: Alignment.centerLeft, child: Wordmark()),
                ),
                IconButton(tooltip: 'Close menu', icon: const Icon(Icons.close, size: 28), onPressed: () => Navigator.of(context).pop()),
              ],
            ),
          ),
          Padding(
            padding: const EdgeInsets.fromLTRB(20, 0, 20, 8),
            child: Row(
              children: [
                CircleAvatar(
                  radius: 18,
                  backgroundColor: AppColors.brandBlueSoft,
                  foregroundImage: me.photoUrl != null ? NetworkImage(me.photoUrl!) : null,
                  child: Text(me.name[0].toUpperCase(), style: const TextStyle(color: AppColors.brandBlue)),
                ),
                const SizedBox(width: 10),
                Expanded(
                  child: Text(
                    '${me.name} · ${me.isAdmin ? 'Admin' : 'Member'}',
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                    style: const TextStyle(fontSize: 13, color: AppColors.textSecondary),
                  ),
                ),
              ],
            ),
          ),
          Expanded(
            child: Padding(
              padding: const EdgeInsets.symmetric(horizontal: 8),
              child: DeskMenu(me: me, current: current, onGo: onGo, inDrawer: true),
            ),
          ),
          Padding(
            padding: const EdgeInsets.only(bottom: 12, top: 4),
            child: Text('${AppConfig.appName} ${AppConfig.appVersion}', style: const TextStyle(fontSize: 11, color: AppColors.textCaption)),
          ),
        ],
      ),
    ),
  );
}

/// Orange count of replies waiting for approval (admins).
class ApprovalCount extends StatelessWidget {
  const ApprovalCount({super.key});

  @override
  Widget build(BuildContext context) => StreamBuilder<int>(
    stream: Repo.instance.approvalCount(),
    builder: (context, s) {
      final n = s.data ?? 0;
      if (n == 0) return const SizedBox.shrink();
      return Container(
        padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 2),
        decoration: BoxDecoration(color: AppColors.brandOrange, borderRadius: BorderRadius.circular(12)),
        child: Text(
          '$n',
          style: const TextStyle(color: Colors.white, fontSize: 12, fontWeight: FontWeight.w700),
        ),
      );
    },
  );
}

/// Round blue Scan button in the middle of the bottom bar (as in RKP Connect).
class _ScanIcon extends StatelessWidget {
  const _ScanIcon();

  @override
  Widget build(BuildContext context) => Container(
    width: 44,
    height: 28,
    decoration: BoxDecoration(
      gradient: const LinearGradient(colors: [AppColors.brandBlueBright, AppColors.brandBlue]),
      borderRadius: BorderRadius.circular(14),
      boxShadow: [BoxShadow(color: AppColors.brandBlue.withValues(alpha: 0.25), blurRadius: 8, offset: const Offset(0, 3))],
    ),
    child: const Icon(Icons.document_scanner_outlined, color: Colors.white, size: 19),
  );
}

/// Page header used on every tab: title and actions (the brand and menu
/// are in the top bar).
class PageHeader extends StatelessWidget {
  const PageHeader({super.key, required this.title, this.trailing});
  final String title;
  final Widget? trailing;

  @override
  Widget build(BuildContext context) => Padding(
    padding: const EdgeInsets.fromLTRB(16, 16, 16, 8),
    child: Row(
      children: [
        Expanded(
          child: Text(
            title,
            maxLines: 1,
            softWrap: false,
            overflow: TextOverflow.ellipsis,
            style: const TextStyle(fontSize: 22, fontWeight: FontWeight.w700, color: AppColors.textPrimary),
          ),
        ),
        if (trailing != null) ...[const SizedBox(width: 8), trailing!],
      ],
    ),
  );
}

/// Icon-only action for a [PageHeader] (Import, Export, New...): the name
/// shows as a tooltip (long-press on phones), so titles never wrap.
/// [primary] = filled blue (the main action, e.g. New).
class HeaderAction extends StatelessWidget {
  const HeaderAction({super.key, required this.icon, required this.tooltip, required this.onPressed, this.primary = false});
  final IconData icon;
  final String tooltip;
  final VoidCallback? onPressed;
  final bool primary;

  @override
  Widget build(BuildContext context) => Padding(
    padding: const EdgeInsets.only(left: 6),
    child: primary
        ? IconButton.filled(
            tooltip: tooltip,
            onPressed: onPressed,
            icon: Icon(icon),
            style: IconButton.styleFrom(backgroundColor: AppColors.brandBlue, foregroundColor: Colors.white, fixedSize: const Size(42, 42)),
          )
        : IconButton.outlined(
            tooltip: tooltip,
            onPressed: onPressed,
            icon: Icon(icon),
            style: IconButton.styleFrom(
              foregroundColor: AppColors.brandBlue,
              fixedSize: const Size(42, 42),
              side: const BorderSide(color: AppColors.brandBlue),
            ),
          ),
  );
}
