import 'dart:convert';
import 'dart:typed_data';

import 'package:material_ui/material_ui.dart';
import 'package:shared_preferences/shared_preferences.dart';

import '../../app/theme.dart';
import '../../data/models.dart';
import '../../data/pm_models.dart';
import '../../data/pm_repo.dart';
import '../../widgets/common.dart';
import '../../widgets/pm_widgets.dart';
import '../home_screen.dart';
import '../../data/scanner.dart';
import '../shell.dart';
import 'clients_screen.dart';
import 'task_actions.dart';
import 'task_detail_screen.dart';
import 'task_edit_screen.dart';
import '../../widgets/toast.dart';

/// Filters shared by the Tasks page and the Home dashboard.
const taskFilters = [
  ('open', 'Open'),
  ('overdue', 'Overdue'),
  ('today', 'Due today'),
  ('tomorrow', 'Due tomorrow'),
  ('week', 'Next 7 days'),
  ('pending', 'Pending'),
  ('in_progress', 'In Progress'),
  ('hold', 'Hold'),
  ('completed', 'Completed'),
  ('all', 'All'),
];

bool taskMatches(PmTask t, String f) {
  final d = t.daysLeft;
  return switch (f) {
    'open' => t.open,
    'overdue' => t.overdue,
    'today' => t.open && d == 0,
    'tomorrow' => t.open && d == 1,
    'week' => t.open && d != null && d >= 0 && d <= 7,
    'pending' || 'in_progress' || 'hold' || 'completed' => t.status == f,
    _ => true,
  };
}

/// Tasks (Practive style): KPI cards, filter chips, a table with a row
/// menu, and a bulk action bar after ticking rows. Admin sees all tasks,
/// a member only their own.
class TasksScreen extends StatefulWidget {
  const TasksScreen({
    super.key,
    required this.me,
    this.initialFilter = 'open',
    this.initialService,
    this.initialPeriod,
  });
  final OfficeUser me;
  final String initialFilter;

  /// '' = tasks without a service.
  final String? initialService;
  final TaskRange? initialPeriod;

  @override
  State<TasksScreen> createState() => _TasksScreenState();
}

class _TasksScreenState extends State<TasksScreen> {
  late final Stream<List<PmTask>> _tasks = Pm.instance.tasks(widget.me);
  late final Stream<List<Service>> _servicesStream = Pm.instance.services();
  Map<String, Service> _services = const {};
  late String _f = widget.initialFilter;
  final _search = TextEditingController();
  String _q = '';
  String _feeFilter = 'all';
  late String? _service = widget.initialService;
  late TaskRange? _period = widget.initialPeriod;
  String? _user;
  String? _tag;
  bool _creating = false;
  final _selected = <String>{};
  int _page = 0;
  static const _colsKey = 'tasks_hidden_columns';
  Set<String> _hidden = {};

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
                for (var i = 0; i < _cols.length; i++)
                  if (i != 1)
                    CheckboxListTile(
                      dense: true,
                      value: !hidden.contains(_cols[i].$1),
                      title: Text(
                        _cols[i].$1[0] + _cols[i].$1.substring(1).toLowerCase(),
                      ),
                      onChanged: (v) => set(
                        () => v == true
                            ? hidden.remove(_cols[i].$1)
                            : hidden.add(_cols[i].$1),
                      ),
                    ),
              ],
            ),
          ),
          actions: [
            TextButton(
              onPressed: () => Navigator.pop(d, false),
              child: const Text('Cancel'),
            ),
            FilledButton(
              style: compactButton,
              onPressed: () => Navigator.pop(d, true),
              child: const Text('Save'),
            ),
          ],
        ),
      ),
    );
    if (ok != true || !mounted) return;
    setState(() => _hidden = hidden);
    SharedPreferences.getInstance()
        .then((p) => p.setStringList(_colsKey, hidden.toList()))
        .catchError((_) => false);
  }

  static const _perPage = 25;

  @override
  void initState() {
    super.initState();
    if (widget.me.isAdmin) _makeDue();
    SharedPreferences.getInstance()
        .then((p) {
          final v = p.getStringList(_colsKey);
          if (v != null && mounted) setState(() => _hidden = v.toSet());
        })
        .catchError((_) {});
    _servicesStream.first
        .then((l) {
          if (mounted) setState(() => _services = {for (final s in l) s.id: s});
        })
        .catchError((_) {});
  }

  @override
  void dispose() {
    _search.dispose();
    super.dispose();
  }

  Future<void> _makeDue({bool force = false}) async {
    setState(() => _creating = true);
    try {
      final n = await Pm.instance.createDueTasks(force: force);
      if (mounted && (force || n > 0)) {
        showToast(
          context,
          n == 0
              ? 'No new recurring tasks are due.'
              : '$n recurring task${n == 1 ? '' : 's'} created.',
        );
      }
    } catch (e) {
      if (mounted && force) showToast(context, 'Could not create tasks: $e');
    } finally {
      if (mounted) setState(() => _creating = false);
    }
  }

  bool _inPeriod(PmTask t) {
    final p = _period;
    if (p == null) return true;
    final d = t.dueDate ?? t.createdOn;
    return d != null && !d.isBefore(p.start) && d.isBefore(p.endExclusive);
  }

  void _clearFilters() => setState(() {
    _f = 'all';
    _feeFilter = 'all';
    _service = null;
    _period = null;
    _user = null;
    _tag = null;
    _q = '';
    _search.clear();
    _page = 0;
  });

  void _open(PmTask t) => Navigator.of(context).push(
    MaterialPageRoute(
      builder: (_) => TaskDetailScreen(me: widget.me, taskId: t.id),
    ),
  );

  Future<void> _export(List<PmTask> list) async {
    String q(String v) => '"${v.replaceAll('"', '""')}"';
    String d(DateTime? x) => x == null
        ? ''
        : '${x.day.toString().padLeft(2, '0')}-${x.month.toString().padLeft(2, '0')}-${x.year}';
    final rows = [
      [
        'Date',
        'Task',
        'Period',
        'Client',
        'Due date',
        'Target date',
        'Completed on',
        'Users',
        'Tags',
        'Status',
        'Verified',
      ],
      for (final t in list)
        [
          d(t.createdOn),
          t.name,
          t.periodLabel,
          t.clientName,
          d(t.dueDate),
          d(t.targetDate),
          d(t.completedDate),
          t.assignees.map(Team.nameOf).join('; '),
          t.tags.join('; '),
          taskStatusLabel(t.status),
          t.verified ? 'Yes' : '',
        ],
    ];
    final csv = '﻿${rows.map((r) => r.map(q).join(',')).join('\r\n')}\r\n';
    final ok = await DocScanner.save(
      Uint8List.fromList(utf8.encode(csv)),
      'RKP_Tasks_${DocScanner.fileStamp()}.csv',
      'text/csv',
    );
    if (ok && mounted) showToast(context, '${list.length} tasks exported');
  }

  @override
  Widget build(BuildContext context) => StreamBuilder<List<PmTask>>(
    stream: _tasks,
    builder: (context, snap) {
      final all = snap.data ?? const <PmTask>[];
      final services = {
        for (final t in all)
          if (t.serviceName.isNotEmpty) t.serviceName,
      }.toList()..sort((a, b) => a.toLowerCase().compareTo(b.toLowerCase()));
      final users = {for (final t in all) ...t.assignees}.toList()..sort();
      final tags = {for (final t in all) ...t.tags}.toList()..sort();
      final scoped = all.where((t) {
        if (_service != null && t.serviceName != _service) return false;
        if (!_inPeriod(t)) return false;
        if (_user != null && !t.assignees.contains(_user)) return false;
        if (_tag != null && !t.tags.contains(_tag)) return false;
        return _q.isEmpty ||
            t.searchText.contains(_q) ||
            t.tags.any((g) => g.toLowerCase().contains(_q));
      }).toList();
      final list = scoped.where((t) {
        if (!taskMatches(t, _f)) return false;
        if (_feeFilter == 'received') return t.billable && t.feeReceived;
        if (_feeFilter == 'pending') return t.billable && !t.feeReceived;
        return true;
      }).toList();
      final pages = (list.length / _perPage).ceil().clamp(1, 1 << 20);
      final page = _page.clamp(0, pages - 1);
      final shown = list.skip(page * _perPage).take(_perPage).toList();
      _selected.removeWhere((id) => !all.any((t) => t.id == id));
      final picked = all.where((t) => _selected.contains(t.id)).toList();
      final actions = TaskActions(context, widget.me);
      final wide = MediaQuery.sizeOf(context).width >= 1100;
      final filterOn =
          _f != 'all' ||
          _feeFilter != 'all' ||
          _service != null ||
          _period != null ||
          _user != null ||
          _tag != null ||
          _q.isNotEmpty;

      Future<void> act(String a, List<PmTask> ts) async {
        await actions.handle(a, ts, services: _services, knownTags: tags);
        if (a == 'delete' && mounted)
          setState(() => _selected.removeAll(ts.map((t) => t.id)));
      }

      return Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          PageHeader(
            title: widget.me.can('task.viewAll') ? 'Tasks' : 'My tasks',
            trailing: Row(
              mainAxisSize: MainAxisSize.min,
              children: [
                if (widget.me.isAdmin)
                  IconButton(
                    tooltip: 'Create due recurring tasks now',
                    onPressed: _creating ? null : () => _makeDue(force: true),
                    icon: _creating
                        ? const SizedBox(
                            width: 18,
                            height: 18,
                            child: CircularProgressIndicator(strokeWidth: 2),
                          )
                        : const Icon(Icons.autorenew),
                  ),
                if (widget.me.can('data.export'))
                  HeaderAction(
                    icon: Icons.download_outlined,
                    tooltip: 'Export tasks',
                    onPressed: list.isEmpty ? null : () => _export(list),
                  ),
                if (widget.me.can('task.create'))
                  HeaderAction(
                    icon: Icons.add,
                    tooltip: 'New task',
                    primary: true,
                    onPressed: () => showTaskEditor(context, widget.me),
                  ),
              ],
            ),
          ),
          Expanded(
            child: ListView(
              padding: EdgeInsets.zero,
              children: [
                TaskKpiStrip(
                  tasks: scoped,
                  selected: _f,
                  onSelect: (k) => setState(() {
                    _f = k;
                    _page = 0;
                  }),
                ),
                Padding(
                  padding: const EdgeInsets.fromLTRB(16, 0, 16, 10),
                  child: _ChipFlow(
                    wide: wide,
                    children: [
                      SizedBox(
                        width: 220,
                        height: 38,
                        child: TextField(
                          controller: _search,
                          onChanged: (v) => setState(() {
                            _q = v.trim().toLowerCase();
                            _page = 0;
                          }),
                          style: const TextStyle(fontSize: 13.5),
                          decoration: const InputDecoration(
                            isDense: true,
                            hintText: 'Search…',
                            prefixIcon: Icon(Icons.search, size: 19),
                            contentPadding: EdgeInsets.symmetric(vertical: 8),
                          ),
                        ),
                      ),
                      _FilterChip(
                        name: 'Status',
                        value: _f == 'all'
                            ? null
                            : taskFilters
                                  .firstWhere(
                                    (e) => e.$1 == _f,
                                    orElse: () => ('', _f),
                                  )
                                  .$2,
                        options: [for (final f in taskFilters) (f.$1, f.$2)],
                        onPick: (v) => setState(() {
                          _f = v;
                          _page = 0;
                        }),
                        onClear: () => setState(() => _f = 'all'),
                      ),
                      if (widget.me.can('task.billing'))
                        _FilterChip(
                          name: 'Fees',
                          value: _feeFilter == 'all'
                              ? null
                              : (_feeFilter == 'received'
                                    ? 'Received'
                                    : 'Pending'),
                          options: const [
                            ('all', 'All'),
                            ('received', 'Received'),
                            ('pending', 'Pending'),
                          ],
                          onPick: (v) => setState(() {
                            _feeFilter = v;
                            _page = 0;
                          }),
                          onClear: () => setState(() => _feeFilter = 'all'),
                        ),
                      _FilterChip(
                        name: 'Service',
                        value: _service == null
                            ? null
                            : (_service!.isEmpty ? 'No service' : _service),
                        options: [for (final s in services) (s, s)],
                        onPick: (v) => setState(() {
                          _service = v;
                          _page = 0;
                        }),
                        onClear: () => setState(() => _service = null),
                      ),
                      Builder(
                        builder: (c) => _FilterChip(
                          name: 'Period',
                          value: _period?.label,
                          onTap: () async {
                            final box = c.findRenderObject()! as RenderBox;
                            final r = await showPeriodPopover(
                              c,
                              box.localToGlobal(Offset(0, box.size.height + 4)),
                              _period,
                            );
                            if (r != null && mounted) {
                              setState(() {
                                _period = r.isAll ? null : r;
                                _page = 0;
                              });
                            }
                          },
                          onClear: () => setState(() => _period = null),
                        ),
                      ),
                      if (widget.me.can('task.viewAll'))
                        _FilterChip(
                          name: 'User',
                          value: _user == null ? null : Team.nameOf(_user!),
                          options: [for (final u in users) (u, Team.nameOf(u))],
                          onPick: (v) => setState(() {
                            _user = v;
                            _page = 0;
                          }),
                          onClear: () => setState(() => _user = null),
                        ),
                      if (tags.isNotEmpty)
                        _FilterChip(
                          name: 'Tag',
                          value: _tag,
                          options: [for (final g in tags) (g, g)],
                          onPick: (v) => setState(() {
                            _tag = v;
                            _page = 0;
                          }),
                          onClear: () => setState(() => _tag = null),
                        ),
                      if (filterOn)
                        TextButton.icon(
                          style: compactButton,
                          onPressed: _clearFilters,
                          icon: const Icon(
                            Icons.close,
                            size: 16,
                            color: AppColors.alertRed,
                          ),
                          label: const Text(
                            'Clear filters',
                            style: TextStyle(fontSize: 13),
                          ),
                        ),
                    ],
                  ),
                ),
                if (snap.hasError)
                  EmptyState(
                    icon: Icons.error_outline,
                    title: 'Could not load tasks',
                    message: '${snap.error}',
                  )
                else if (!snap.hasData)
                  const Padding(
                    padding: EdgeInsets.all(40),
                    child: Center(child: CircularProgressIndicator()),
                  )
                else if (list.isEmpty)
                  const EmptyState(icon: Icons.task_alt, title: 'No tasks here')
                else
                  Padding(
                    padding: const EdgeInsets.fromLTRB(16, 0, 16, 16),
                    child: Container(
                      decoration: BoxDecoration(
                        color: Colors.white,
                        borderRadius: BorderRadius.circular(12),
                        border: Border.all(color: const Color(0xFFE6E9EF)),
                      ),
                      child: Column(
                        children: [
                          if (wide) ...[
                            _TaskHeaderRow(
                              hidden: _hidden,
                              onGear: _chooseColumns,
                              allOn:
                                  shown.isNotEmpty &&
                                  shown.every((t) => _selected.contains(t.id)),
                              onAll: (v) => setState(
                                () => v
                                    ? _selected.addAll(shown.map((t) => t.id))
                                    : _selected.removeAll(
                                        shown.map((t) => t.id),
                                      ),
                              ),
                            ),
                            for (final t in shown)
                              _TaskRow(
                                hidden: _hidden,
                                t: t,
                                picked: _selected.contains(t.id),
                                onPick: (v) => setState(
                                  () => v
                                      ? _selected.add(t.id)
                                      : _selected.remove(t.id),
                                ),
                                onOpen: () => _open(t),
                                showFeeStatus: widget.me.can('task.billing'),
                                menu: actions.menuItems(t),
                                onMenu: (a) => act(a, [t]),
                              ),
                          ] else
                            PhoneTaskTable(
                              tasks: shown,
                              selected: _selected,
                              hidden: _hidden,
                              onAll: (v) => setState(
                                () => v
                                    ? _selected.addAll(shown.map((t) => t.id))
                                    : _selected.removeAll(
                                        shown.map((t) => t.id),
                                      ),
                              ),
                              onPick: (t, v) => setState(
                                () => v
                                    ? _selected.add(t.id)
                                    : _selected.remove(t.id),
                              ),
                              onOpen: _open,
                              showFeeStatus: widget.me.can('task.billing'),
                              menu: actions.menuItems,
                              onMenu: (a, t) => act(a, [t]),
                              onGear: _chooseColumns,
                            ),
                          Padding(
                            padding: const EdgeInsets.fromLTRB(12, 6, 8, 6),
                            child: Row(
                              mainAxisAlignment: MainAxisAlignment.end,
                              children: [
                                Text(
                                  '${page * _perPage + 1}-${page * _perPage + shown.length} of ${list.length} tasks',
                                  style: const TextStyle(
                                    fontSize: 12.5,
                                    color: AppColors.textCaption,
                                  ),
                                ),
                                IconButton(
                                  tooltip: 'Previous page',
                                  onPressed: page == 0
                                      ? null
                                      : () => setState(() => _page = page - 1),
                                  icon: const Icon(Icons.chevron_left),
                                ),
                                Text(
                                  '${page + 1} / $pages',
                                  style: const TextStyle(fontSize: 12.5),
                                ),
                                IconButton(
                                  tooltip: 'Next page',
                                  onPressed: page >= pages - 1
                                      ? null
                                      : () => setState(() => _page = page + 1),
                                  icon: const Icon(Icons.chevron_right),
                                ),
                              ],
                            ),
                          ),
                        ],
                      ),
                    ),
                  ),
              ],
            ),
          ),
          if (picked.isNotEmpty)
            _BulkBar(
              count: picked.length,
              offered: TaskActions(context, widget.me).offered,
              onAction: (a) => act(a, picked),
              onClear: () => setState(_selected.clear),
            ),
        ],
      );
    },
  );
}

/// "Status: Pending ×  ▾" chip, as on Practive.
class _FilterChip extends StatelessWidget {
  const _FilterChip({
    required this.name,
    required this.value,
    this.options = const [],
    this.onPick,
    this.onTap,
    required this.onClear,
  });
  final String name;
  final String? value;
  final List<(String, String)> options;
  final ValueChanged<String>? onPick;
  final VoidCallback? onTap;
  final VoidCallback onClear;

  @override
  Widget build(BuildContext context) {
    final on = value != null;
    final body = Container(
      height: 36,
      padding: const EdgeInsets.only(left: 10, right: 6),
      decoration: BoxDecoration(
        color: on ? AppColors.brandBlueSoft : Colors.white,
        borderRadius: BorderRadius.circular(8),
        border: Border.all(
          color: on ? AppColors.brandBlueSoft : const Color(0xFFD5DAE3),
        ),
      ),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          Text.rich(
            TextSpan(
              children: [
                TextSpan(
                  text: on ? '$name: ' : name,
                  style: TextStyle(
                    fontWeight: on ? FontWeight.w600 : FontWeight.w400,
                  ),
                ),
                if (on) TextSpan(text: value),
              ],
            ),
            style: TextStyle(
              fontSize: 12.5,
              color: on ? AppColors.brandBlue : AppColors.textSecondary,
            ),
          ),
          if (on)
            InkWell(
              onTap: onClear,
              borderRadius: BorderRadius.circular(10),
              child: const Padding(
                padding: EdgeInsets.all(3),
                child: Icon(
                  Icons.close,
                  size: 15,
                  color: AppColors.textSecondary,
                ),
              ),
            ),
          Icon(
            Icons.keyboard_arrow_down,
            size: 18,
            color: on ? AppColors.brandBlue : AppColors.textCaption,
          ),
        ],
      ),
    );
    if (onTap != null) {
      return InkWell(
        borderRadius: BorderRadius.circular(8),
        onTap: onTap,
        child: body,
      );
    }
    return PopupMenuButton<String>(
      tooltip: name,
      onSelected: onPick,
      itemBuilder: (_) => [
        for (final o in options) PopupMenuItem(value: o.$1, child: Text(o.$2)),
      ],
      child: body,
    );
  }
}

const _cols = <(String, int)>[
  ('DATE', 11),
  ('TASK', 22),
  ('CLIENT', 24),
  ('DUE DATE', 11),
  ('TARGET DATE', 11),
  ('COMPLETED ON', 11),
  ('USERS', 10),
  ('TAGS', 12),
  ('STATUS', 12),
];

String _d(DateTime? x) => x == null
    ? ''
    : '${x.day.toString().padLeft(2, '0')}-${x.month.toString().padLeft(2, '0')}-${x.year}';

/// Column index -> visible? TASK (1) is always shown.
bool _colOn(Set<String> hidden, int i) =>
    i == 1 || !hidden.contains(_cols[i].$1);

/// Phone table: fixed widths (scrolls sideways), fixed row height so the
/// sticky menu column on the right lines up.
const _phoneColW = 8.5;
const _phoneRowH = 76.0;
const _phoneHeadH = 48.0;

double _phoneTableWidth(Set<String> hidden) =>
    72 +
    [
      for (var i = 0; i < _cols.length; i++)
        if (_colOn(hidden, i)) _cols[i].$2 * _phoneColW,
    ].fold(0.0, (a, b) => a + b);

class _TaskHeaderRow extends StatelessWidget {
  const _TaskHeaderRow({
    required this.allOn,
    required this.onAll,
    this.hidden = const {},
    this.onGear,
    this.phone = false,
  });
  final bool allOn;
  final ValueChanged<bool> onAll;
  final Set<String> hidden;
  final VoidCallback? onGear;
  final bool phone;

  @override
  Widget build(BuildContext context) => Container(
    height: phone ? _phoneHeadH : null,
    padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 4),
    decoration: BoxDecoration(
      color: const Color(0xFFF7F8FB),
      borderRadius: phone
          ? null
          : const BorderRadius.vertical(top: Radius.circular(12)),
      border: const Border(bottom: BorderSide(color: Color(0xFFE6E9EF))),
    ),
    child: Row(
      children: [
        Checkbox(value: allOn, onChanged: (v) => onAll(v == true)),
        for (var i = 0; i < _cols.length; i++)
          if (_colOn(hidden, i))
            _cell(_cols[i].$2, Text(_cols[i].$1, style: _headStyle)),
        if (!phone)
          SizedBox(
            width: 40,
            child: onGear == null
                ? null
                : IconButton(
                    tooltip: 'Choose columns',
                    icon: const Icon(Icons.settings_outlined, size: 19),
                    onPressed: onGear,
                  ),
          ),
      ],
    ),
  );

  Widget _cell(int flex, Widget child) => phone
      ? SizedBox(width: flex * _phoneColW, child: child)
      : Expanded(flex: flex, child: child);
}

const _headStyle = TextStyle(
  fontSize: 11.5,
  fontWeight: FontWeight.w600,
  color: AppColors.textSecondary,
  letterSpacing: 0.3,
);

class _TaskRow extends StatelessWidget {
  const _TaskRow({
    required this.t,
    required this.picked,
    required this.onPick,
    required this.onOpen,
    required this.menu,
    required this.onMenu,
    this.showFeeStatus = false,
    this.hidden = const {},
    this.phone = false,
  });
  final PmTask t;
  final bool picked;
  final ValueChanged<bool> onPick;
  final VoidCallback onOpen;
  final List<PopupMenuEntry<String>> menu;
  final ValueChanged<String> onMenu;
  final bool showFeeStatus;
  final Set<String> hidden;

  /// Phone: fixed widths and height, no menu (it sits in the sticky column).
  final bool phone;

  Widget _cell(int i, Widget child) => phone
      ? SizedBox(width: _cols[i].$2 * _phoneColW, child: child)
      : Expanded(flex: _cols[i].$2, child: child);

  @override
  Widget build(BuildContext context) {
    const small = TextStyle(fontSize: 13);
    final cells = <Widget>[
      Text(_d(t.createdOn), style: small),
      Column(
        mainAxisSize: MainAxisSize.min,
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(
            t.name,
            maxLines: phone ? 2 : 1,
            overflow: TextOverflow.ellipsis,
            style: const TextStyle(
              fontSize: 13,
              color: AppColors.brandBlue,
              fontWeight: FontWeight.w500,
            ),
          ),
          if (t.periodLabel.isNotEmpty)
            Text(
              t.periodLabel,
              maxLines: 1,
              overflow: TextOverflow.ellipsis,
              style: const TextStyle(
                fontSize: 12,
                color: AppColors.textSecondary,
              ),
            ),
          if (showFeeStatus && t.billable)
            Text(
              t.feeReceived ? 'Fees received' : 'Fees pending',
              maxLines: 1,
              overflow: TextOverflow.ellipsis,
              style: TextStyle(
                fontSize: 11.5,
                color: t.feeReceived
                    ? const Color(0xFF2E7D32)
                    : AppColors.textCaption,
              ),
            ),
        ],
      ),
      Padding(
        padding: const EdgeInsets.only(right: 8),
        child: Text(
          t.clientName,
          maxLines: phone ? 3 : 2,
          overflow: TextOverflow.ellipsis,
          style: small,
        ),
      ),
      Text(
        _d(t.dueDate),
        style: small.copyWith(color: t.overdue ? AppColors.alertRed : null),
      ),
      Text(_d(t.targetDate), style: small),
      Text(_d(t.completedDate), style: small),
      Align(alignment: Alignment.centerLeft, child: TeamCircles(t.assignees)),
      Align(alignment: Alignment.centerLeft, child: TagChips(t.tags)),
      Row(
        children: [
          TaskStatusPill(t.status),
          if (t.verified) ...[const SizedBox(width: 6), VerifiedMark(t)],
        ],
      ),
    ];
    return Material(
      color: picked ? const Color(0xFFEAF2FE) : Colors.white,
      child: InkWell(
        onTap: onOpen,
        child: Container(
          height: phone ? _phoneRowH : null,
          padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 6),
          decoration: const BoxDecoration(
            border: Border(bottom: BorderSide(color: Color(0xFFEEF0F4))),
          ),
          child: Row(
            children: [
              Checkbox(value: picked, onChanged: (v) => onPick(v == true)),
              for (var i = 0; i < _cols.length; i++)
                if (_colOn(hidden, i)) _cell(i, cells[i]),
              if (!phone)
                SizedBox(
                  width: 40,
                  child: PopupMenuButton<String>(
                    tooltip: 'Task actions',
                    icon: const Icon(Icons.more_vert, size: 20),
                    onSelected: onMenu,
                    itemBuilder: (_) => menu,
                  ),
                ),
            ],
          ),
        ),
      ),
    );
  }
}

/// Phone task table (Practive mobile): scrolls sideways; the gear and each
/// row's ⋮ menu stay fixed on the right.
class PhoneTaskTable extends StatelessWidget {
  const PhoneTaskTable({
    super.key,
    required this.tasks,
    required this.selected,
    required this.hidden,
    required this.onAll,
    required this.onPick,
    required this.onOpen,
    required this.menu,
    required this.onMenu,
    required this.onGear,
    required this.showFeeStatus,
  });
  final List<PmTask> tasks;
  final Set<String> selected, hidden;
  final ValueChanged<bool> onAll;
  final void Function(PmTask, bool) onPick;
  final ValueChanged<PmTask> onOpen;
  final List<PopupMenuEntry<String>> Function(PmTask) menu;
  final void Function(String, PmTask) onMenu;
  final VoidCallback onGear;
  final bool showFeeStatus;

  @override
  Widget build(BuildContext context) => ClipRRect(
    borderRadius: const BorderRadius.vertical(top: Radius.circular(12)),
    child: Row(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Expanded(
          child: SingleChildScrollView(
            scrollDirection: Axis.horizontal,
            child: SizedBox(
              width: _phoneTableWidth(hidden),
              child: Column(
                children: [
                  _TaskHeaderRow(
                    phone: true,
                    hidden: hidden,
                    allOn:
                        tasks.isNotEmpty &&
                        tasks.every((t) => selected.contains(t.id)),
                    onAll: onAll,
                  ),
                  for (final t in tasks)
                    _TaskRow(
                      phone: true,
                      hidden: hidden,
                      t: t,
                      picked: selected.contains(t.id),
                      onPick: (v) => onPick(t, v),
                      onOpen: () => onOpen(t),
                      showFeeStatus: showFeeStatus,
                      menu: const [],
                      onMenu: (_) {},
                    ),
                ],
              ),
            ),
          ),
        ),
        Container(
          width: 46,
          decoration: const BoxDecoration(
            color: Colors.white,
            border: Border(left: BorderSide(color: Color(0xFFE6E9EF))),
            boxShadow: [
              BoxShadow(
                color: Color(0x14000000),
                blurRadius: 6,
                offset: Offset(-2, 0),
              ),
            ],
          ),
          child: Column(
            children: [
              Container(
                height: _phoneHeadH,
                width: 46,
                decoration: const BoxDecoration(
                  color: Color(0xFFEDEFF3),
                  border: Border(bottom: BorderSide(color: Color(0xFFE6E9EF))),
                ),
                child: IconButton(
                  tooltip: 'Choose columns',
                  icon: const Icon(Icons.settings_outlined, size: 20),
                  onPressed: onGear,
                ),
              ),
              for (final t in tasks)
                Container(
                  height: _phoneRowH,
                  decoration: BoxDecoration(
                    color: selected.contains(t.id)
                        ? const Color(0xFFEAF2FE)
                        : Colors.white,
                    border: const Border(
                      bottom: BorderSide(color: Color(0xFFEEF0F4)),
                    ),
                  ),
                  child: PopupMenuButton<String>(
                    tooltip: 'Task actions',
                    icon: const Icon(Icons.more_vert, size: 20),
                    onSelected: (a) => onMenu(a, t),
                    itemBuilder: (_) => menu(t),
                  ),
                ),
            ],
          ),
        ),
      ],
    ),
  );
}

/// Bottom bar after ticking tasks (Practive): bulk actions.
class _BulkBar extends StatelessWidget {
  const _BulkBar({
    required this.count,
    required this.offered,
    required this.onAction,
    required this.onClear,
  });
  final int count;
  final Set<String> offered;
  final ValueChanged<String> onAction;
  final VoidCallback onClear;

  @override
  Widget build(BuildContext context) {
    Widget b(String label, String a, {bool red = false}) => Padding(
      padding: const EdgeInsets.symmetric(horizontal: 3),
      child: TextButton(
        style: TextButton.styleFrom(
          backgroundColor: red
              ? const Color(0xFFFDECEC)
              : AppColors.brandBlueSoft,
          foregroundColor: red ? AppColors.alertRed : AppColors.brandBlue,
          minimumSize: const Size(0, 34),
          padding: const EdgeInsets.symmetric(horizontal: 10),
          textStyle: const TextStyle(fontSize: 12.5),
          shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(6)),
        ),
        onPressed: () => onAction(a),
        child: Text(label),
      ),
    );
    return Material(
      color: Colors.white,
      elevation: 8,
      child: SafeArea(
        top: false,
        child: SingleChildScrollView(
          scrollDirection: Axis.horizontal,
          padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
          child: Row(
            children: [
              b('Change Status', 'status'),
              ...[
                if (offered.contains('due')) ...[
                  b('Change Due Date', 'due'),
                  b('Change Target Date', 'target'),
                ],
                if (offered.contains('tags')) b('Edit Tags', 'tags'),
                if (offered.contains('assign')) b('Assign', 'assign'),
                if (offered.contains('verify')) ...[
                  b('Verify', 'verify'),
                  b('Un-verify', 'unverify'),
                ],
                if (offered.contains('delete'))
                  b('Delete', 'delete', red: true),
              ],
              Padding(
                padding: const EdgeInsets.only(left: 3),
                child: TextButton(
                  style: TextButton.styleFrom(
                    backgroundColor: const Color(0xFFEDEFF3),
                    foregroundColor: AppColors.textPrimary,
                    minimumSize: const Size(0, 34),
                    padding: const EdgeInsets.symmetric(horizontal: 10),
                    textStyle: const TextStyle(fontSize: 12.5),
                    shape: RoundedRectangleBorder(
                      borderRadius: BorderRadius.circular(6),
                    ),
                  ),
                  onPressed: onClear,
                  child: Row(
                    mainAxisSize: MainAxisSize.min,
                    children: [
                      const Text('Clear Selection'),
                      const SizedBox(width: 6),
                      Container(
                        padding: const EdgeInsets.symmetric(
                          horizontal: 6,
                          vertical: 1,
                        ),
                        decoration: BoxDecoration(
                          color: AppColors.brandBlue,
                          borderRadius: BorderRadius.circular(4),
                        ),
                        child: Text(
                          '$count',
                          style: const TextStyle(
                            color: Colors.white,
                            fontSize: 11,
                          ),
                        ),
                      ),
                    ],
                  ),
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

/// KPI cards on top of Tasks (Ravi, 29 Nov 2026): count and share of each
/// filter; tap a card to show those tasks.
class TaskKpiStrip extends StatelessWidget {
  const TaskKpiStrip({
    super.key,
    required this.tasks,
    required this.selected,
    required this.onSelect,
  });
  final List<PmTask> tasks;
  final String selected;
  final ValueChanged<String> onSelect;

  static const cards = <(String, String, IconData, Color)>[
    ('all', 'Total', Icons.inventory_2_outlined, AppColors.brandBlue),
    ('open', 'Open', Icons.pending_actions_outlined, AppColors.brandBlue),
    ('overdue', 'Overdue', Icons.error_outline, AppColors.alertRed),
    ('today', 'Due today', Icons.today_outlined, AppColors.brandOrange),
    (
      'tomorrow',
      'Due tomorrow',
      Icons.event_outlined,
      AppColors.brandBlueBright,
    ),
    (
      'week',
      'Next 7 days',
      Icons.date_range_outlined,
      AppColors.brandBlueBright,
    ),
    ('pending', 'Pending', Icons.priority_high, AppColors.brandOrange),
    ('in_progress', 'In Progress', Icons.autorenew, AppColors.brandBlue),
    ('hold', 'Hold', Icons.pause_circle_outline, AppColors.textSecondary),
    ('completed', 'Completed', Icons.task_alt, Color(0xFF2E7D32)),
  ];

  @override
  Widget build(BuildContext context) {
    final total = tasks.length;
    return SizedBox(
      height: 86,
      child: ListView.separated(
        scrollDirection: Axis.horizontal,
        padding: const EdgeInsets.fromLTRB(16, 2, 16, 10),
        itemCount: cards.length,
        separatorBuilder: (_, _) => const SizedBox(width: 10),
        itemBuilder: (context, i) {
          final (k, label, icon, c) = cards[i];
          final n = tasks.where((t) => taskMatches(t, k)).length;
          final on = k == selected;
          return Material(
            color: on
                ? Color.alphaBlend(c.withValues(alpha: 0.07), Colors.white)
                : Colors.white,
            shape: RoundedRectangleBorder(
              borderRadius: BorderRadius.circular(12),
              side: BorderSide(
                color: on ? c : const Color(0xFFE3E7EE),
                width: on ? 1.6 : 1,
              ),
            ),
            child: InkWell(
              borderRadius: BorderRadius.circular(12),
              onTap: () => onSelect(k),
              child: SizedBox(
                width: 150,
                child: Padding(
                  padding: const EdgeInsets.symmetric(
                    horizontal: 12,
                    vertical: 8,
                  ),
                  child: Row(
                    children: [
                      Icon(icon, color: c, size: 26),
                      const SizedBox(width: 10),
                      Expanded(
                        child: Column(
                          mainAxisAlignment: MainAxisAlignment.center,
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Text(
                              label.toUpperCase(),
                              maxLines: 1,
                              overflow: TextOverflow.ellipsis,
                              style: const TextStyle(
                                fontSize: 10,
                                letterSpacing: 0.4,
                                fontWeight: FontWeight.w700,
                                color: AppColors.textSecondary,
                              ),
                            ),
                            Text(
                              '$n',
                              style: const TextStyle(
                                fontSize: 20,
                                height: 1.25,
                                fontWeight: FontWeight.w800,
                              ),
                            ),
                            if (k != 'all')
                              Text(
                                total == 0
                                    ? '0%'
                                    : '${(n * 100 / total).toStringAsFixed(1)}%',
                                style: TextStyle(
                                  fontSize: 11,
                                  fontWeight: FontWeight.w600,
                                  color: c,
                                ),
                              ),
                          ],
                        ),
                      ),
                    ],
                  ),
                ),
              ),
            ),
          );
        },
      ),
    );
  }
}

/// Home dashboard block: due today / tomorrow / 7 days, overdue, statuses.
class TaskDashboard extends StatelessWidget {
  const TaskDashboard({
    super.key,
    required this.me,
    required this.tasks,
    required this.onOpen,
  });
  final OfficeUser me;
  final List<PmTask> tasks;
  final void Function(String filter) onOpen;

  @override
  Widget build(BuildContext context) {
    int n(String f) => tasks.where((t) => taskMatches(t, f)).length;
    final tiles = [
      ('overdue', 'Overdue', Icons.error_outline, AppColors.alertRed),
      ('today', 'Due today', Icons.today_outlined, AppColors.brandOrange),
      ('tomorrow', 'Due tomorrow', Icons.event_outlined, AppColors.brandBlue),
      ('week', 'Next 7 days', Icons.date_range_outlined, AppColors.brandBlue),
      (
        'pending',
        'Pending',
        Icons.pending_actions_outlined,
        AppColors.brandBlueBright,
      ),
      ('in_progress', 'In Progress', Icons.autorenew, AppColors.brandOrange),
      ('hold', 'Hold', Icons.pause_circle_outline, AppColors.alertRed),
    ];
    return LayoutBuilder(
      builder: (context, c) {
        final cols = c.maxWidth >= 1000 ? 7 : (c.maxWidth >= 640 ? 4 : 2);
        final w = (c.maxWidth - (cols - 1) * 10) / cols;
        return Wrap(
          spacing: 10,
          runSpacing: 10,
          children: [
            for (final (k, l, i, col) in tiles)
              SizedBox(
                width: w,
                child: AppCard(
                  padding: const EdgeInsets.all(12),
                  onTap: () => onOpen(k),
                  child: Row(
                    children: [
                      Icon(i, color: col),
                      const SizedBox(width: 10),
                      Expanded(
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Text(
                              '${n(k)}',
                              style: const TextStyle(
                                fontSize: 20,
                                fontWeight: FontWeight.w800,
                              ),
                            ),
                            Text(
                              l,
                              style: TextStyle(
                                fontSize: 12.5,
                                color: col,
                                fontWeight: FontWeight.w600,
                              ),
                              maxLines: 1,
                              overflow: TextOverflow.ellipsis,
                            ),
                          ],
                        ),
                      ),
                    ],
                  ),
                ),
              ),
          ],
        );
      },
    );
  }
}

/// Search and filter chips: wrap on a computer, scroll sideways on a phone.
class _ChipFlow extends StatelessWidget {
  const _ChipFlow({required this.wide, required this.children});
  final bool wide;
  final List<Widget> children;

  @override
  Widget build(BuildContext context) => wide
      ? Wrap(
          spacing: 8,
          runSpacing: 8,
          crossAxisAlignment: WrapCrossAlignment.center,
          children: children,
        )
      : SingleChildScrollView(
          scrollDirection: Axis.horizontal,
          child: Row(spacing: 8, children: children),
        );
}
