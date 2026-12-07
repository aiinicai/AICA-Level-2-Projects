import 'dart:async';

import 'package:cloud_firestore/cloud_firestore.dart';
import 'package:material_ui/material_ui.dart';
import 'package:rkp_connect/data/models.dart' as cm;
import 'package:rkp_connect/data/repository.dart' as cr;
import 'package:rkp_connect/screens/tools/tools.dart' as tools;
import 'package:shared_preferences/shared_preferences.dart';

import '../app/theme.dart';
import '../data/models.dart';
import '../data/periods.dart';
import '../data/pm_models.dart';
import '../data/pm_repo.dart';
import '../data/repo.dart';
import '../widgets/kpi_cards.dart';
import '../widgets/pm_widgets.dart';
import 'pm/clients_screen.dart';
import 'request_detail_screen.dart';
import 'scanner_screen.dart';
import 'shell.dart';
import '../widgets/toast.dart';

/// Desk Home: a calm dashboard of widgets (Practive style, Ravi 29 Nov 2026).
/// Each widget can be removed ("…" menu) and added back (Add widget); the
/// choice is saved per team member. Computer: two columns. Phone: one.
class HomeScreen extends StatefulWidget {
  const HomeScreen({super.key, required this.me, this.requests});
  final OfficeUser me;

  /// Tests pass their own list (and nothing is read from the database).
  final Stream<List<OfficeRequest>>? requests;

  @override
  State<HomeScreen> createState() => _HomeScreenState();
}

/// Light card used by every Home widget.
const _stroke = Color(0xFFE6E9EF);
const _soft = Color(0xFFF4F6FA);

class _HomeScreenState extends State<HomeScreen> {
  /// Home widgets in order: id, title.
  static const widgets = <(String, String)>[
    ('due_strip', 'Due dates'),
    ('tasks', 'Tasks'),
    ('requests', 'Requests'),
    ('renewals', 'Renewals due'),
    ('compliance', 'Compliance calendar'),
    ('request_counts', 'Request counts'),
    ('new_clients', 'New clients'),
    ('tools', 'Quick tools'),
  ];

  /// Hidden until added with Add widget.
  static const _defaultHidden = {'request_counts', 'new_clients', 'tools'};

  /// Saved lists carry this marker; older saves (before this layout) are
  /// ignored so everyone starts from the calm default.
  static const _version = 'v2';

  // Each list is read once and shared by the widgets that show it.
  late _Live<List<OfficeRequest>> _requests = _live(
    widget.requests ?? Repo.instance.requests(widget.me),
  );
  late _Live<List<PmTask>> _tasks = _live(
    _test ? Stream.value(const <PmTask>[]) : Pm.instance.tasks(widget.me),
  );
  late final _Live<List<Renewal>> _renewals = _live(
    _test ? Stream.value(const <Renewal>[]) : Pm.instance.renewals(),
  );
  late final _Live<List<Client>> _clients = _live(
    _test ? Stream.value(const <Client>[]) : Pm.instance.clients(widget.me),
  );
  late final Future<List<cm.DueDate>> _due = cr.Repo.instance
      .dueDates()
      .catchError((_) => const <cm.DueDate>[]);

  Set<String> _hidden = {..._defaultHidden};
  String _reqView = 'nonclients';

  bool get _test => widget.requests != null;
  String get _prefsKey => 'home_hidden_${widget.me.email}';

  _Live<T> _live<T>(Stream<T> s) => _Live<T>(s, () {
    if (mounted) setState(() {});
  });

  void _useSaved(List<dynamic>? v) {
    if (v == null || !v.contains(_version) || !mounted) return;
    setState(() => _hidden = {for (final x in v) '$x'}..remove(_version));
  }

  @override
  void initState() {
    super.initState();
    if (!_test) Team.start();
    SharedPreferences.getInstance()
        .then((p) => _useSaved(p.getStringList(_prefsKey)))
        .catchError((_) {});
    if (!_test) {
      FirebaseFirestore.instance
          .collection('office_users')
          .doc(widget.me.email)
          .get()
          .then((d) => _useSaved(d.data()?['homeHidden'] as List?))
          .catchError((_) {});
    }
  }

  @override
  void didUpdateWidget(covariant HomeScreen old) {
    super.didUpdateWidget(old);
    // Admin sees everything, a team member only their own: follow a role change.
    if (old.me.signature != widget.me.signature) {
      _requests.dispose();
      _tasks.dispose();
      _requests = _live(widget.requests ?? Repo.instance.requests(widget.me));
      _tasks = _live(
        _test ? Stream.value(const <PmTask>[]) : Pm.instance.tasks(widget.me),
      );
    }
  }

  @override
  void dispose() {
    _requests.dispose();
    _tasks.dispose();
    _renewals.dispose();
    _clients.dispose();
    super.dispose();
  }

  void _setHidden(Set<String> h) {
    setState(() => _hidden = h);
    final saved = [...h, _version];
    SharedPreferences.getInstance()
        .then((p) => p.setStringList(_prefsKey, saved))
        .catchError((_) => false);
    if (!_test) {
      FirebaseFirestore.instance
          .collection('office_users')
          .doc(widget.me.email)
          .update({'homeHidden': saved})
          .catchError((_) {});
    }
  }

  Future<void> _addWidget() async {
    final removed = [
      for (final w in widgets)
        if (_hidden.contains(w.$1)) w,
    ];
    if (removed.isEmpty) {
      showToast(context, 'All widgets are on the page.');
      return;
    }
    final id = await showDialog<String>(
      context: context,
      builder: (d) => SimpleDialog(
        title: const Text('Add widget'),
        children: [
          for (final w in removed)
            SimpleDialogOption(
              onPressed: () => Navigator.pop(d, w.$1),
              child: ListTile(
                leading: const Icon(
                  Icons.add_circle_outline,
                  color: AppColors.brandBlue,
                ),
                title: Text(w.$2),
              ),
            ),
        ],
      ),
    );
    if (id != null) _setHidden({..._hidden}..remove(id));
  }

  // The dashboard is personal: show work assigned to the signed-in user.
  // Admins can review all work from the Tasks and Requests sections.
  List<PmTask> _mine(List<PmTask> all) =>
      all.where((t) => t.assignees.contains(widget.me.email)).toList();
  List<OfficeRequest> _mineReq(List<OfficeRequest> all) =>
      all.where((r) => r.assignedTo == widget.me.email).toList();

  // ---- frame ----

  Widget _menu(String id, {Color? color}) => PopupMenuButton<String>(
    tooltip: 'Widget options',
    padding: EdgeInsets.zero,
    icon: Icon(
      Icons.more_horiz,
      color: color ?? AppColors.textSecondary,
      size: 20,
    ),
    onSelected: (_) => _setHidden({..._hidden, id}),
    itemBuilder: (_) => const [
      PopupMenuItem(
        value: 'remove',
        child: Row(
          children: [
            Icon(
              Icons.remove_circle_outline,
              color: AppColors.alertRed,
              size: 20,
            ),
            SizedBox(width: 10),
            Text('Remove widget'),
          ],
        ),
      ),
    ],
  );

  /// A white card with a small heading, optional header controls and a menu.
  Widget _card(
    String id,
    String title,
    Widget child, {
    List<Widget> actions = const [],
    String? viewAll,
    VoidCallback? onViewAll,
  }) => Container(
    margin: const EdgeInsets.only(bottom: 16),
    padding: const EdgeInsets.fromLTRB(16, 10, 6, 14),
    decoration: BoxDecoration(
      color: Colors.white,
      borderRadius: BorderRadius.circular(12),
      border: Border.all(color: _stroke),
    ),
    child: Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Row(
          children: [
            Expanded(
              child: Text(
                title,
                style: const TextStyle(
                  fontSize: 15.5,
                  fontWeight: FontWeight.w600,
                  color: AppColors.textPrimary,
                ),
              ),
            ),
            ...actions,
            if (viewAll != null)
              IconButton(
                tooltip: viewAll,
                visualDensity: VisualDensity.compact,
                icon: const Icon(
                  Icons.arrow_forward,
                  size: 19,
                  color: AppColors.brandBlue,
                ),
                onPressed: onViewAll,
              ),
            _menu(id),
          ],
        ),
        const SizedBox(height: 8),
        Padding(padding: const EdgeInsets.only(right: 10), child: child),
      ],
    ),
  );

  Widget _loading() => const Padding(
    padding: EdgeInsets.all(16),
    child: Center(child: CircularProgressIndicator()),
  );

  Widget _note(String t, {bool error = false}) => Padding(
    padding: const EdgeInsets.symmetric(vertical: 14),
    child: Center(
      child: Text(
        t,
        style: TextStyle(
          color: error ? AppColors.alertRed : AppColors.textCaption,
          fontSize: 13,
        ),
      ),
    ),
  );

  // ---- widgets ----

  /// One strip like Practive: due today, tomorrow, in 7 days, overdue.
  Widget _dueStrip(DeskNav? nav) {
    final s = _tasks.snap;
    final all = s.hasData
        ? _mine(s.data!).where((t) => t.open).toList()
        : const <PmTask>[];
    int n(bool Function(int d) f) =>
        all.where((t) => t.daysLeft != null && f(t.daysLeft!)).length;
    final items = <(int, String, String, Color, String)>[
      (n((d) => d == 0), 'Due', 'Today', AppColors.brandOrange, 'today'),
      (n((d) => d == 1), 'Due', 'Tomorrow', AppColors.brandBlue, 'tomorrow'),
      (
        n((d) => d >= 2 && d <= 7),
        'Due',
        'In 7 days',
        const Color(0xFF2E7D32),
        'week',
      ),
      (
        n((d) => d < 0 && d >= -7),
        'Overdue',
        'Up to 7 days',
        const Color(0xFFE8833A),
        'overdue',
      ),
      (
        n((d) => d < -7),
        'Overdue',
        'More than 7 days',
        AppColors.alertRed,
        'overdue',
      ),
    ];
    return Container(
      margin: const EdgeInsets.only(bottom: 16),
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.circular(12),
        border: Border.all(color: _stroke),
      ),
      child: LayoutBuilder(
        builder: (context, c) {
          final wide = c.maxWidth >= 860;
          Widget cell((int, String, String, Color, String) x) => InkWell(
            onTap: () => nav?.go(DeskTab.tasks, filter: x.$5),
            child: Padding(
              padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 12),
              child: Row(
                children: [
                  Text(
                    s.hasData ? '${x.$1}' : '–',
                    style: TextStyle(
                      fontSize: 26,
                      fontWeight: FontWeight.w600,
                      color: x.$4,
                    ),
                  ),
                  const SizedBox(width: 8),
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.end,
                      children: [
                        Text(
                          x.$2,
                          maxLines: 1,
                          overflow: TextOverflow.ellipsis,
                          style: const TextStyle(
                            fontSize: 13,
                            fontWeight: FontWeight.w600,
                          ),
                        ),
                        Text(
                          x.$3,
                          maxLines: 1,
                          overflow: TextOverflow.ellipsis,
                          style: const TextStyle(
                            fontSize: 11.5,
                            color: AppColors.textCaption,
                          ),
                        ),
                      ],
                    ),
                  ),
                ],
              ),
            ),
          );
          if (!wide) {
            // Phone (Practive mobile): the counts scroll sideways.
            return SizedBox(
              height: 72,
              child: Row(
                children: [
                  Expanded(
                    child: ListView.separated(
                      scrollDirection: Axis.horizontal,
                      itemCount: items.length,
                      separatorBuilder: (_, _) => const VerticalDivider(
                        width: 1,
                        color: _stroke,
                        indent: 16,
                        endIndent: 16,
                      ),
                      itemBuilder: (_, i) =>
                          SizedBox(width: 168, child: cell(items[i])),
                    ),
                  ),
                  _menu('due_strip'),
                ],
              ),
            );
          }
          return IntrinsicHeight(
            child: Row(
              children: [
                for (var i = 0; i < items.length; i++) ...[
                  if (i > 0)
                    const VerticalDivider(
                      width: 1,
                      color: _stroke,
                      indent: 12,
                      endIndent: 12,
                    ),
                  Expanded(child: cell(items[i])),
                ],
                _menu('due_strip'),
              ],
            ),
          );
        },
      ),
    );
  }

  Widget _requestsList(OfficeUser me) {
    final rs = _requests.snap, cs = _clients.snap;
    if (rs.hasError)
      return _note('Could not load requests. ${rs.error}', error: true);
    if (!rs.hasData) return _loading();
    final clients = cs.data ?? const <Client>[];
    final uids = {for (final c in clients) ...c.linkedUids};
    final mobiles = {
      for (final c in clients)
        if (c.mobile10.isNotEmpty) c.mobile10,
    };
    String m10(String p) {
      final d = p.replaceAll(RegExp(r'\D'), '');
      return d.length > 10 ? d.substring(d.length - 10) : d;
    }

    bool nonClient(OfficeRequest r) =>
        !uids.contains(r.appUserId) && !mobiles.contains(m10(r.clientPhone));
    final all = _mineReq(rs.data!);
    final list = switch (_reqView) {
      'approval' => all.where((r) => r.awaitingApproval).toList(),
      'open' => all.where((r) => r.isPending).toList(),
      _ => all.where((r) => r.isPending && nonClient(r)).toList(),
    }..sort((a, b) => b.createdAt.compareTo(a.createdAt));
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        _Tabs(
          value: _reqView,
          options: [
            ('nonclients', 'Non-clients'),
            ('open', 'All open'),
            if (me.isAdmin) ('approval', 'Approval'),
          ],
          onChanged: (v) => setState(() => _reqView = v),
        ),
        const SizedBox(height: 6),
        if (list.isEmpty)
          _note(switch (_reqView) {
            'approval' => 'No reply is waiting for approval.',
            'open' => 'No open requests.',
            _ => 'No open requests from non-clients.',
          })
        else
          for (final r in list.take(6))
            InkWell(
              onTap: () => Navigator.of(context).push(
                MaterialPageRoute(
                  builder: (_) => RequestDetailScreen(requestId: r.id),
                ),
              ),
              child: Container(
                padding: const EdgeInsets.symmetric(vertical: 9),
                decoration: const BoxDecoration(
                  border: Border(bottom: BorderSide(color: _stroke)),
                ),
                child: Row(
                  children: [
                    Expanded(
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text(
                            r.clientName.isEmpty ? r.clientPhone : r.clientName,
                            maxLines: 1,
                            overflow: TextOverflow.ellipsis,
                            style: const TextStyle(
                              fontSize: 13.5,
                              fontWeight: FontWeight.w500,
                            ),
                          ),
                          const SizedBox(height: 2),
                          Text(
                            [
                              r.serviceTitle,
                              dateLabel(r.createdAt),
                            ].where((e) => e.isNotEmpty).join(' · '),
                            maxLines: 1,
                            overflow: TextOverflow.ellipsis,
                            style: const TextStyle(
                              fontSize: 12,
                              color: AppColors.textCaption,
                            ),
                          ),
                        ],
                      ),
                    ),
                    ContactIcons(mobile: r.clientPhone, size: 17),
                  ],
                ),
              ),
            ),
        if (list.length > 6)
          Padding(
            padding: const EdgeInsets.only(top: 8),
            child: Text(
              'and ${list.length - 6} more',
              style: const TextStyle(
                fontSize: 12,
                color: AppColors.textCaption,
              ),
            ),
          ),
      ],
    );
  }

  Widget _renewalsList() {
    final s = _renewals.snap;
    if (!s.hasData)
      return s.hasError
          ? _note('Could not load renewals.', error: true)
          : _loading();
    final due = s.data!.where((r) => r.due).toList()
      ..sort((a, b) => (a.daysLeft ?? 0).compareTo(b.daysLeft ?? 0));
    if (due.isEmpty) return _note('No renewal is due.');
    return Column(
      children: [
        for (final r in due.take(5))
          _DatedRow(
            date: r.expiry,
            red: (r.daysLeft ?? 0) <= 7,
            title: r.type,
            sub: r.clientName,
          ),
      ],
    );
  }

  Widget _complianceList() => FutureBuilder<List<cm.DueDate>>(
    future: _due,
    builder: (context, s) {
      if (!s.hasData) return _loading();
      final today = DateUtils.dateOnly(DateTime.now());
      final next = s.data!
          .where((d) => !d.date.isBefore(today))
          .take(5)
          .toList();
      if (next.isEmpty) return _note('No due dates in the list.');
      return Column(
        children: [
          for (final d in next)
            _DatedRow(
              date: d.date,
              red: d.date.difference(today).inDays <= 3,
              title: d.title,
              sub: d.note,
            ),
        ],
      );
    },
  );

  Widget _requestCounts(OfficeUser me, DeskNav? nav) {
    final s = _requests.snap;
    if (!s.hasData)
      return s.hasError
          ? _note('Could not load requests.', error: true)
          : _loading();
    final all = _mineReq(s.data!);
    int n(String k) => all.where(Kpi.byKey(k).test).length;
    final items = [
      ('Open', n('open'), 'open', AppColors.brandBlue),
      ('New', n('new'), 'new', AppColors.brandBlueBright),
      ('Overdue', n('overdue'), 'overdue', AppColors.alertRed),
      (
        'Messages',
        n('client_message'),
        'client_message',
        AppColors.brandOrange,
      ),
    ];
    return Row(
      children: [
        for (final (l, c, f, col) in items)
          Expanded(
            child: InkWell(
              borderRadius: BorderRadius.circular(8),
              onTap: () => nav?.go(DeskTab.requests, filter: f),
              child: Padding(
                padding: const EdgeInsets.symmetric(vertical: 6),
                child: Column(
                  children: [
                    Text(
                      '$c',
                      style: TextStyle(
                        fontSize: 22,
                        fontWeight: FontWeight.w600,
                        color: col,
                      ),
                    ),
                    Text(
                      l,
                      style: const TextStyle(
                        fontSize: 12,
                        color: AppColors.textSecondary,
                      ),
                    ),
                  ],
                ),
              ),
            ),
          ),
      ],
    );
  }

  Widget _newClients() {
    final s = _clients.snap;
    if (!s.hasData)
      return s.hasError
          ? _note('Could not load clients.', error: true)
          : _loading();
    final since = DateTime.now().subtract(const Duration(days: 30));
    final list =
        s.data!
            .where((c) => c.createdAt != null && c.createdAt!.isAfter(since))
            .toList()
          ..sort((a, b) => b.createdAt!.compareTo(a.createdAt!));
    if (list.isEmpty) return _note('No new clients in the last 30 days.');
    return Column(
      children: [
        for (final c in list.take(5))
          _DatedRow(date: c.createdAt, red: false, title: c.name, sub: c.type),
      ],
    );
  }

  Widget _tools() => Row(
    children: [
      for (final (icon, label, onTap) in <(IconData, String, VoidCallback)>[
        (
          Icons.document_scanner_outlined,
          'Scan',
          () => Navigator.of(context).push(
            MaterialPageRoute(
              builder: (_) => const ScannerScreen(autoStart: true),
            ),
          ),
        ),
        (
          Icons.calculate_outlined,
          'Tax Calculator',
          () => tools.openTool(context, tools.ToolKind.taxCalculator),
        ),
        (
          Icons.search,
          'HSN & Rate',
          () => tools.openTool(context, tools.ToolKind.hsnFinder),
        ),
        (
          Icons.calendar_month_outlined,
          'Due Dates',
          () => tools.openTool(context, tools.ToolKind.dueDates),
        ),
      ])
        Expanded(
          child: InkWell(
            borderRadius: BorderRadius.circular(10),
            onTap: onTap,
            child: Padding(
              padding: const EdgeInsets.symmetric(vertical: 8),
              child: Column(
                children: [
                  Icon(icon, color: AppColors.brandBlue),
                  const SizedBox(height: 6),
                  Text(
                    label,
                    textAlign: TextAlign.center,
                    style: const TextStyle(fontSize: 12),
                  ),
                ],
              ),
            ),
          ),
        ),
    ],
  );

  Widget _section(String id, OfficeUser me, DeskNav? nav) => switch (id) {
    'due_strip' => _dueStrip(nav),
    'tasks' => _card(
      id,
      'My tasks',
      Builder(
        builder: (context) {
          final s = _tasks.snap;
          if (s.hasError)
            return _note('Could not load tasks. ${s.error}', error: true);
          if (!s.hasData) return _loading();
          return TasksByService(
            tasks: _mine(s.data!),
            onOpen: (status, {service, period}) => nav?.go(
              DeskTab.tasks,
              filter: status,
              service: service,
              period: period,
            ),
          );
        },
      ),
      viewAll: 'Open tasks',
      onViewAll: () => nav?.go(DeskTab.tasks, filter: 'open'),
    ),
    'requests' => _card(
      id,
      'Requests',
      _requestsList(me),
      viewAll: 'Open requests',
      onViewAll: () => nav?.go(DeskTab.requests, filter: 'open'),
    ),
    'renewals' => _card(
      id,
      'Renewals due',
      _renewalsList(),
      viewAll: 'Open renewals',
      onViewAll: () => nav?.go(DeskTab.renewals),
    ),
    'compliance' => _card(
      id,
      'Compliance calendar',
      _complianceList(),
      viewAll: 'Open due dates',
      onViewAll: () => tools.openTool(context, tools.ToolKind.dueDates),
    ),
    'request_counts' => _card(id, 'Request counts', _requestCounts(me, nav)),
    'new_clients' => _card(
      id,
      'New clients',
      _newClients(),
      viewAll: 'Open clients',
      onViewAll: () => nav?.go(DeskTab.clients),
    ),
    'tools' => _card(
      id,
      'Quick tools',
      _tools(),
      viewAll: 'Open tools',
      onViewAll: () => nav?.go(DeskTab.tools),
    ),
    _ => const SizedBox.shrink(),
  };

  static String _greeting() {
    final h = DateTime.now().hour;
    return h < 12
        ? 'Good morning'
        : (h < 17 ? 'Good afternoon' : 'Good evening');
  }

  @override
  Widget build(BuildContext context) {
    final me = widget.me;
    final nav = DeskNav.maybeOf(context);
    final on = [
      for (final w in widgets)
        if (!_hidden.contains(w.$1)) w.$1,
    ];
    return ColoredBox(
      color: _soft,
      child: ListView(
        padding: const EdgeInsets.only(bottom: 32),
        children: [
          PageHeader(
            title: 'Home',
            trailing: Row(
              mainAxisSize: MainAxisSize.min,
              children: [
                HeaderAction(
                  icon: Icons.add,
                  tooltip: 'Add widget',
                  primary: true,
                  onPressed: _addWidget,
                ),
              ],
            ),
          ),
          Padding(
            padding: const EdgeInsets.fromLTRB(16, 0, 16, 12),
            child: Text(
              '${_greeting()}, ${me.name}. Here is the work for ${dateLabel(DateTime.now())}.',
              style: const TextStyle(
                fontSize: 13,
                color: AppColors.textSecondary,
              ),
            ),
          ),
          Padding(
            padding: const EdgeInsets.symmetric(horizontal: 16),
            child: LayoutBuilder(
              builder: (context, c) {
                if (on.isEmpty) {
                  return Padding(
                    padding: const EdgeInsets.only(top: 24),
                    child: Center(
                      child: FilledButton.tonalIcon(
                        style: compactButton,
                        onPressed: _addWidget,
                        icon: const Icon(Icons.add),
                        label: const Text('Add widget'),
                      ),
                    ),
                  );
                }
                if (c.maxWidth < 1000) {
                  return Column(
                    crossAxisAlignment: CrossAxisAlignment.stretch,
                    children: [for (final id in on) _section(id, me, nav)],
                  );
                }
                // Computer: strip on top, then a wide left and a narrow right column.
                const full = {'due_strip'};
                const left = {'tasks', 'request_counts', 'compliance'};
                return Column(
                  crossAxisAlignment: CrossAxisAlignment.stretch,
                  children: [
                    for (final id in on.where(full.contains))
                      _section(id, me, nav),
                    Row(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Expanded(
                          flex: 3,
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.stretch,
                            children: [
                              for (final id in on.where(left.contains))
                                _section(id, me, nav),
                            ],
                          ),
                        ),
                        const SizedBox(width: 16),
                        Expanded(
                          flex: 2,
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.stretch,
                            children: [
                              for (final id in on.where(
                                (x) => !full.contains(x) && !left.contains(x),
                              ))
                                _section(id, me, nav),
                            ],
                          ),
                        ),
                      ],
                    ),
                  ],
                );
              },
            ),
          ),
        ],
      ),
    );
  }
}

/// Small outlined pill used in the Home header.
class _Pill extends StatelessWidget {
  const _Pill({required this.icon, required this.text});
  final IconData icon;
  final String text;

  @override
  Widget build(BuildContext context) => Container(
    padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 7),
    decoration: BoxDecoration(
      color: Colors.white,
      borderRadius: BorderRadius.circular(8),
      border: Border.all(color: _stroke),
    ),
    child: Row(
      mainAxisSize: MainAxisSize.min,
      children: [
        Icon(icon, size: 16, color: AppColors.textSecondary),
        if (text.isNotEmpty) ...[
          const SizedBox(width: 6),
          Text(
            text,
            style: TextStyle(
              fontSize: 12.5,
              color: AppColors.textSecondary,
              fontWeight: FontWeight.w500,
            ),
          ),
        ],
      ],
    ),
  );
}

/// Grey pill tabs (Pending | Hold | ...), as on the Practive dashboard.
class _Tabs extends StatelessWidget {
  const _Tabs({
    required this.value,
    required this.options,
    required this.onChanged,
  });
  final String value;
  final List<(String, String)> options;
  final ValueChanged<String> onChanged;

  @override
  Widget build(BuildContext context) => Container(
    padding: const EdgeInsets.all(3),
    decoration: BoxDecoration(
      color: const Color(0xFFEDEFF3),
      borderRadius: BorderRadius.circular(22),
    ),
    child: Row(
      children: [
        for (final (k, l) in options)
          Expanded(
            child: GestureDetector(
              onTap: () => onChanged(k),
              child: AnimatedContainer(
                duration: const Duration(milliseconds: 150),
                padding: const EdgeInsets.symmetric(vertical: 7),
                decoration: BoxDecoration(
                  color: k == value ? Colors.white : Colors.transparent,
                  borderRadius: BorderRadius.circular(20),
                  boxShadow: k == value
                      ? const [
                          BoxShadow(
                            color: Color(0x14000000),
                            blurRadius: 4,
                            offset: Offset(0, 1),
                          ),
                        ]
                      : null,
                ),
                child: Text(
                  l,
                  textAlign: TextAlign.center,
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                  style: TextStyle(
                    fontSize: 12.5,
                    fontWeight: k == value ? FontWeight.w600 : FontWeight.w400,
                    color: k == value
                        ? AppColors.textPrimary
                        : AppColors.textSecondary,
                  ),
                ),
              ),
            ),
          ),
      ],
    ),
  );
}

/// Row with a coloured date on the left and a title on the right.
class _DatedRow extends StatelessWidget {
  const _DatedRow({
    required this.date,
    required this.red,
    required this.title,
    required this.sub,
  });
  final DateTime? date;
  final bool red;
  final String title;
  final String sub;

  @override
  Widget build(BuildContext context) => Container(
    padding: const EdgeInsets.symmetric(vertical: 9),
    decoration: const BoxDecoration(
      border: Border(
        bottom: BorderSide(color: _stroke, style: BorderStyle.solid),
      ),
    ),
    child: Row(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        SizedBox(
          width: 92,
          child: Text(
            dateLabel(date),
            style: TextStyle(
              fontSize: 12.5,
              color: red ? AppColors.alertRed : const Color(0xFF2E7D32),
            ),
          ),
        ),
        Expanded(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.end,
            children: [
              Text(
                title,
                textAlign: TextAlign.right,
                maxLines: 1,
                overflow: TextOverflow.ellipsis,
                style: const TextStyle(
                  fontSize: 13,
                  fontWeight: FontWeight.w500,
                ),
              ),
              if (sub.isNotEmpty)
                Text(
                  sub,
                  textAlign: TextAlign.right,
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                  style: const TextStyle(
                    fontSize: 11.5,
                    color: AppColors.textCaption,
                  ),
                ),
            ],
          ),
        ),
      ],
    ),
  );
}

/// Tasks widget: period, tasks per service for one status, and a summary
/// whose rows open the task list (Practive dashboard style).
class TasksByService extends StatefulWidget {
  const TasksByService({super.key, required this.tasks, required this.onOpen});
  final List<PmTask> tasks;

  /// Opens Tasks filtered to a status, and to one service when a service
  /// row is tapped ('' = tasks without a service), for the chosen period.
  final void Function(String status, {String? service, TaskRange? period})
  onOpen;

  @override
  State<TasksByService> createState() => _TasksByServiceState();
}

class _TasksByServiceState extends State<TasksByService> {
  String _status = 'pending';
  TaskRange? _range; // null = all time

  bool _inPeriod(PmTask t) {
    final p = _range;
    if (p == null) return true;
    final d = t.dueDate ?? t.createdOn;
    if (d == null) return false;
    return !d.isBefore(p.start) && d.isBefore(p.endExclusive);
  }

  Widget _periodPicker() => Builder(
    builder: (ctx) => InkWell(
      borderRadius: BorderRadius.circular(8),
      onTap: () async {
        final box = ctx.findRenderObject()! as RenderBox;
        final at = box.localToGlobal(Offset(0, box.size.height + 4));
        final r = await showPeriodPopover(ctx, at, _range);
        if (r != null && mounted) setState(() => _range = r.isAll ? null : r);
      },
      child: _Pill(
        icon: Icons.calendar_today_outlined,
        text: _range?.label ?? 'All time',
      ),
    ),
  );

  @override
  Widget build(BuildContext context) {
    final tasks = widget.tasks.where(_inPeriod).toList();
    final counts = <String, int>{
      for (final s in taskStatuses) s: tasks.where((t) => t.status == s).length,
    };
    final per = <String, int>{};
    for (final t in tasks.where((t) => t.status == _status)) {
      final k = t.serviceName.isEmpty ? 'Other tasks' : t.serviceName;
      per[k] = (per[k] ?? 0) + 1;
    }
    final rows = per.entries.toList()
      ..sort((a, b) => a.key.toLowerCase().compareTo(b.key.toLowerCase()));
    final max = rows.fold<int>(1, (m, e) => e.value > m ? e.value : m);
    const icons = {
      'pending': (Icons.priority_high, Color(0xFFE0A100)),
      'hold': (Icons.pause, Color(0xFF8A94A6)),
      'in_progress': (Icons.schedule, AppColors.brandBlue),
      'completed': (Icons.check, Color(0xFF2E7D32)),
    };
    final open =
        (counts['pending'] ?? 0) +
        (counts['in_progress'] ?? 0) +
        (counts['hold'] ?? 0);

    final list = Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        _Tabs(
          value: _status,
          options: [for (final s in taskStatuses) (s, taskStatusLabel(s))],
          onChanged: (v) => setState(() => _status = v),
        ),
        const SizedBox(height: 6),
        if (rows.isEmpty) const _Empty('No tasks here.'),
        // Only the number opens the task list (Practive), not the whole row.
        for (final e in rows.take(12))
          Container(
            padding: const EdgeInsets.symmetric(vertical: 4),
            decoration: const BoxDecoration(
              border: Border(bottom: BorderSide(color: _stroke)),
            ),
            child: Row(
              children: [
                Expanded(
                  flex: 5,
                  child: Text(
                    e.key,
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                    style: const TextStyle(fontSize: 13),
                  ),
                ),
                SizedBox(
                  width: 56,
                  child: InkWell(
                    borderRadius: BorderRadius.circular(6),
                    onTap: () => widget.onOpen(
                      _status,
                      service: e.key == 'Other tasks' ? '' : e.key,
                      period: _range,
                    ),
                    child: Padding(
                      padding: const EdgeInsets.symmetric(vertical: 8),
                      child: Text(
                        '${e.value}',
                        textAlign: TextAlign.center,
                        style: const TextStyle(
                          fontSize: 14,
                          fontWeight: FontWeight.w700,
                          color: AppColors.brandBlue,
                          decoration: TextDecoration.underline,
                          decorationColor: Color(0x660D4B8F),
                        ),
                      ),
                    ),
                  ),
                ),
                Expanded(
                  flex: 4,
                  child: ClipRRect(
                    borderRadius: BorderRadius.circular(4),
                    child: LinearProgressIndicator(
                      value: e.value / max,
                      minHeight: 5,
                      backgroundColor: const Color(0xFFE8ECF2),
                      color: AppColors.brandBlue,
                    ),
                  ),
                ),
              ],
            ),
          ),
        if (rows.length > 12)
          Padding(
            padding: const EdgeInsets.only(top: 8),
            child: Text(
              'and ${rows.length - 12} more services',
              style: const TextStyle(
                fontSize: 12,
                color: AppColors.textCaption,
              ),
            ),
          ),
      ],
    );

    final summary = Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        const Text(
          'Task summary',
          style: TextStyle(fontSize: 13.5, fontWeight: FontWeight.w600),
        ),
        const SizedBox(height: 6),
        for (final s in taskStatuses)
          InkWell(
            borderRadius: BorderRadius.circular(8),
            onTap: () => widget.onOpen(s, period: _range),
            child: Padding(
              padding: const EdgeInsets.symmetric(vertical: 6),
              child: Row(
                children: [
                  Container(
                    width: 30,
                    height: 30,
                    decoration: BoxDecoration(
                      color: icons[s]!.$2.withValues(alpha: 0.12),
                      borderRadius: BorderRadius.circular(8),
                    ),
                    child: Icon(icons[s]!.$1, size: 17, color: icons[s]!.$2),
                  ),
                  const SizedBox(width: 10),
                  Expanded(
                    child: Text(
                      taskStatusLabel(s),
                      style: const TextStyle(
                        fontSize: 12.5,
                        color: AppColors.textSecondary,
                      ),
                    ),
                  ),
                  Text(
                    '${counts[s]}',
                    style: const TextStyle(
                      fontSize: 14,
                      fontWeight: FontWeight.w600,
                    ),
                  ),
                  const Icon(
                    Icons.chevron_right,
                    size: 18,
                    color: AppColors.textCaption,
                  ),
                ],
              ),
            ),
          ),
        const SizedBox(height: 8),
        InkWell(
          borderRadius: BorderRadius.circular(22),
          onTap: () => widget.onOpen('open', period: _range),
          child: Container(
            padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 10),
            decoration: BoxDecoration(
              color: AppColors.brandBlueSoft,
              borderRadius: BorderRadius.circular(22),
            ),
            child: Row(
              children: [
                const Expanded(
                  child: Text(
                    'Tasks to complete',
                    style: TextStyle(
                      fontSize: 12.5,
                      color: AppColors.textSecondary,
                    ),
                  ),
                ),
                Text(
                  '$open',
                  style: const TextStyle(
                    fontSize: 17,
                    fontWeight: FontWeight.w700,
                    color: AppColors.brandBlue,
                  ),
                ),
              ],
            ),
          ),
        ),
      ],
    );

    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Align(alignment: Alignment.centerLeft, child: _periodPicker()),
        const SizedBox(height: 10),
        LayoutBuilder(
          builder: (context, c) => c.maxWidth >= 620
              ? Row(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Expanded(flex: 3, child: list),
                    const SizedBox(width: 24),
                    Expanded(flex: 2, child: summary),
                  ],
                )
              : Column(
                  crossAxisAlignment: CrossAxisAlignment.stretch,
                  children: [summary, const SizedBox(height: 14), list],
                ),
        ),
      ],
    );
  }
}

class _Empty extends StatelessWidget {
  const _Empty(this.text);
  final String text;

  @override
  Widget build(BuildContext context) => Padding(
    padding: const EdgeInsets.symmetric(vertical: 14),
    child: Center(
      child: Text(
        text,
        style: const TextStyle(color: AppColors.textCaption, fontSize: 13),
      ),
    ),
  );
}

/// Latest value of a stream, read once and shared.
class _Live<T> {
  _Live(Stream<T> s, this._changed) {
    _sub = s.listen(
      (v) {
        _value = v;
        _error = null;
        _has = true;
        _changed();
      },
      onError: (Object e) {
        _error = e;
        _changed();
      },
    );
  }
  final VoidCallback _changed;
  late final StreamSubscription<T> _sub;
  T? _value;
  Object? _error;
  bool _has = false;

  AsyncSnapshot<T> get snap => _error != null
      ? AsyncSnapshot<T>.withError(ConnectionState.active, _error!)
      : _has
      ? AsyncSnapshot<T>.withData(ConnectionState.active, _value as T)
      : AsyncSnapshot<T>.waiting();

  void dispose() => _sub.cancel();
}

/// A period chosen in the Tasks widget. [isAll] means All time.
class TaskRange {
  const TaskRange(this.kind, this.label, this.start, this.endExclusive);
  static final all = TaskRange(
    'all',
    'All time',
    DateTime(1900),
    DateTime(3000),
  );
  final String kind; // monthly, quarterly, yearly, all
  final String label;
  final DateTime start;
  final DateTime endExclusive;
  bool get isAll => kind == 'all';

  static TaskRange month(int y, int m) => TaskRange(
    'monthly',
    '${monthName(m)} - $y',
    DateTime(y, m),
    DateTime(y, m + 1),
  );
  static TaskRange quarter(int y, int q) => TaskRange(
    'quarterly',
    '${_quarterNames[q]} $y',
    DateTime(y, q * 3 + 1),
    DateTime(y, q * 3 + 4),
  );

  /// Financial year starting 1 April [y].
  static TaskRange fy(int y) => TaskRange(
    'yearly',
    'FY ${fyLabel(y)}',
    DateTime(y, 4),
    DateTime(y + 1, 4),
  );
}

const _quarterNames = ['Jan-Mar', 'Apr-Jun', 'Jul-Sep', 'Oct-Dec'];
String fyLabel(int y) => '$y-${((y + 1) % 100).toString().padLeft(2, '0')}';

/// Practive-style popover: Monthly | Quarterly | Yearly | All Time, a year
/// with arrows, a grid to pick from and an Apply button.
Future<TaskRange?> showPeriodPopover(
  BuildContext context,
  Offset at,
  TaskRange? current,
) => showDialog<TaskRange>(
  context: context,
  barrierColor: Colors.transparent,
  builder: (d) {
    final size = MediaQuery.sizeOf(d);
    const w = 300.0;
    final left = (at.dx).clamp(
      8.0,
      (size.width - w - 8).clamp(8.0, double.infinity),
    );
    final top = at.dy.clamp(
      8.0,
      (size.height - 300).clamp(8.0, double.infinity),
    );
    return Stack(
      children: [
        Positioned(
          left: left,
          top: top,
          width: w,
          child: Material(
            color: Colors.white,
            elevation: 6,
            shadowColor: Colors.black26,
            borderRadius: BorderRadius.circular(12),
            child: PeriodPicker(current: current),
          ),
        ),
      ],
    );
  },
);

class PeriodPicker extends StatefulWidget {
  const PeriodPicker({super.key, this.current, this.now});
  final TaskRange? current;
  final DateTime? now;
  @override
  State<PeriodPicker> createState() => _PeriodPickerState();
}

class _PeriodPickerState extends State<PeriodPicker> {
  late final DateTime _now = widget.now ?? DateTime.now();
  late String _kind = widget.current?.kind ?? 'monthly';
  late int _year = (widget.current == null || widget.current!.isAll)
      ? _now.year
      : widget.current!.start.year;
  late int _fyBlock = _blockOf(
    widget.current?.kind == 'yearly'
        ? widget.current!.start.year
        : _fyStart(_now),
  );
  late TaskRange? _picked = widget.current;

  static int _fyStart(DateTime d) => d.month >= 4 ? d.year : d.year - 1;
  static int _blockOf(int y) => 2017 + ((y - 2017) / 12).floor() * 12;

  Widget _tab(String k, String label) {
    final on = _kind == k;
    return Expanded(
      child: InkWell(
        borderRadius: BorderRadius.circular(6),
        onTap: () => setState(() {
          _kind = k;
          if (k == 'all') _picked = TaskRange.all;
        }),
        child: Container(
          padding: const EdgeInsets.symmetric(vertical: 8),
          decoration: BoxDecoration(
            color: on ? AppColors.brandBlueSoft : null,
            borderRadius: BorderRadius.circular(6),
          ),
          alignment: Alignment.center,
          child: Text(
            label,
            style: TextStyle(
              fontSize: 12.5,
              fontWeight: on ? FontWeight.w600 : FontWeight.w400,
              color: on ? AppColors.brandBlue : null,
            ),
          ),
        ),
      ),
    );
  }

  Widget _cell(String label, TaskRange r, {bool current = false}) {
    final on =
        _picked != null && _picked!.kind == r.kind && _picked!.start == r.start;
    return InkWell(
      borderRadius: BorderRadius.circular(6),
      onTap: () => setState(() => _picked = r),
      child: Container(
        margin: const EdgeInsets.all(3),
        padding: const EdgeInsets.symmetric(vertical: 6),
        alignment: Alignment.center,
        decoration: BoxDecoration(
          color: on ? AppColors.brandBlue : null,
          borderRadius: BorderRadius.circular(6),
        ),
        child: Text(
          label,
          style: TextStyle(
            fontSize: 13,
            color: on ? Colors.white : AppColors.textSecondary,
            fontWeight: on || current ? FontWeight.w700 : FontWeight.w400,
          ),
        ),
      ),
    );
  }

  Widget _grid(int cols, List<Widget> cells) => Column(
    children: [
      for (var i = 0; i < cells.length; i += cols)
        Row(
          children: [
            for (var j = i; j < i + cols; j++)
              Expanded(child: j < cells.length ? cells[j] : const SizedBox()),
          ],
        ),
    ],
  );

  @override
  Widget build(BuildContext context) {
    final yearly = _kind == 'yearly';
    final title = yearly ? '$_fyBlock - ${_fyBlock + 11}' : '$_year';
    Widget body;
    switch (_kind) {
      case 'monthly':
        body = _grid(3, [
          for (var m = 1; m <= 12; m++)
            _cell(
              monthName(m),
              TaskRange.month(_year, m),
              current: _year == _now.year && m == _now.month,
            ),
        ]);
      case 'quarterly':
        body = _grid(3, [
          for (var q = 0; q < 4; q++)
            _cell(
              _quarterNames[q],
              TaskRange.quarter(_year, q),
              current: _year == _now.year && (_now.month - 1) ~/ 3 == q,
            ),
        ]);
      case 'yearly':
        body = _grid(3, [
          for (var y = _fyBlock; y < _fyBlock + 12; y++)
            _cell(fyLabel(y), TaskRange.fy(y), current: y == _fyStart(_now)),
        ]);
      default:
        body = const Padding(
          padding: EdgeInsets.symmetric(vertical: 24),
          child: Text(
            'Shows tasks of every date.',
            style: TextStyle(color: AppColors.textCaption, fontSize: 13),
          ),
        );
    }
    return Padding(
      padding: const EdgeInsets.all(10),
      child: Column(
        mainAxisSize: MainAxisSize.min,
        children: [
          Row(
            children: [
              _tab('monthly', 'Monthly'),
              _tab('quarterly', 'Quarterly'),
              _tab('yearly', 'Yearly'),
              _tab('all', 'All Time'),
            ],
          ),
          const Divider(height: 14, color: _stroke),
          if (_kind != 'all')
            Row(
              children: [
                IconButton(
                  tooltip: 'Previous',
                  icon: const Icon(Icons.chevron_left),
                  onPressed: () =>
                      setState(() => yearly ? _fyBlock -= 12 : _year--),
                ),
                Expanded(
                  child: Text(
                    title,
                    textAlign: TextAlign.center,
                    style: const TextStyle(
                      fontSize: 15,
                      fontWeight: FontWeight.w500,
                    ),
                  ),
                ),
                IconButton(
                  tooltip: 'Next',
                  icon: const Icon(Icons.chevron_right),
                  onPressed: () =>
                      setState(() => yearly ? _fyBlock += 12 : _year++),
                ),
              ],
            ),
          body,
          const SizedBox(height: 8),
          Align(
            alignment: Alignment.centerRight,
            child: FilledButton(
              style: compactButton,
              onPressed:
                  _picked == null || (_kind != 'all' && _picked!.kind != _kind)
                  ? null
                  : () => Navigator.pop(context, _picked),
              child: const Text('Apply'),
            ),
          ),
        ],
      ),
    );
  }
}
