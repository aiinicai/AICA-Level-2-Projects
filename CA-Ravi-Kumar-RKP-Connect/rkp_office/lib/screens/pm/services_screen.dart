import 'package:material_ui/material_ui.dart';

import '../../app/theme.dart';
import '../../data/models.dart';
import '../../data/periods.dart';
import '../../data/pm_models.dart';
import '../../data/pm_repo.dart';
import '../../widgets/common.dart';
import '../../widgets/pm_widgets.dart';
import '../shell.dart';
import 'import_screen.dart';
import '../../widgets/toast.dart';

/// Services list (Admin manages; staff can look).
class ServicesScreen extends StatelessWidget {
  const ServicesScreen({super.key, required this.me});
  final OfficeUser me;

  Future<void> _new(BuildContext context) async {
    final name = TextEditingController();
    final ok = await showDialog<bool>(
      context: context,
      builder: (d) => AlertDialog(
        title: const Text('New service'),
        content: SizedBox(
          width: 400,
          child: TextField(
            controller: name,
            autofocus: true,
            decoration: const InputDecoration(labelText: 'Service name'),
            onSubmitted: (_) => Navigator.pop(d, true),
          ),
        ),
        actions: [
          TextButton(onPressed: () => Navigator.pop(d, false), child: const Text('Cancel')),
          FilledButton(style: compactButton, onPressed: () => Navigator.pop(d, true), child: const Text('Next')),
        ],
      ),
    );
    if (ok != true || name.text.trim().isEmpty) return;
    final id = await Pm.instance.createService(name.text);
    if (context.mounted) Navigator.of(context).push(MaterialPageRoute(builder: (_) => ServiceEditScreen(serviceId: id)));
  }

  @override
  Widget build(BuildContext context) => StreamBuilder<List<Service>>(
    stream: Pm.instance.services(),
    builder: (context, s) {
      final list = s.data ?? const <Service>[];
      return Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          PageHeader(
            title: 'Services',
            trailing: me.can('settings.masters')
                ? Row(
                    mainAxisSize: MainAxisSize.min,
                    children: [
                      HeaderAction(
                        icon: Icons.upload_file_outlined,
                        tooltip: 'Import services',
                        onPressed: () => Navigator.of(context).push(MaterialPageRoute(builder: (_) => const ImportServicesScreen())),
                      ),
                      HeaderAction(icon: Icons.add, tooltip: 'New service', primary: true, onPressed: () => _new(context)),
                    ],
                  )
                : null,
          ),
          Expanded(
            child: s.hasError
                ? EmptyState(icon: Icons.error_outline, title: 'Could not load services', message: '${s.error}')
                : !s.hasData
                ? const Center(child: CircularProgressIndicator())
                : list.isEmpty
                ? const EmptyState(
                    icon: Icons.design_services_outlined,
                    title: 'No services yet',
                    message: 'Add services like GSTR-3B, ITR, AOC-4, Tax Audit, or tap Import at the top to bring them from Practive.',
                  )
                : _ServiceTable(me: me, list: list),
          ),
        ],
      );
    },
  );
}

/// Practive-style services list: Service, Recurring, Assigned clients
/// (tap the number to see those clients) and Status, with a search box.
class _ServiceTable extends StatefulWidget {
  const _ServiceTable({required this.me, required this.list});
  final OfficeUser me;
  final List<Service> list;

  @override
  State<_ServiceTable> createState() => _ServiceTableState();
}

class _ServiceTableState extends State<_ServiceTable> {
  String _q = '';
  static const _head = TextStyle(fontSize: 11.5, fontWeight: FontWeight.w700, color: AppColors.textCaption, letterSpacing: 0.4);

  void _edit(Service x) => Navigator.of(context).push(MaterialPageRoute(builder: (_) => ServiceEditScreen(serviceId: x.id)));

  void _clients(Service x) => DeskNav.maybeOf(context)?.go(DeskTab.clients, service: x.id);

  @override
  Widget build(BuildContext context) {
    final list = widget.list.where((x) => _q.isEmpty || x.name.toLowerCase().contains(_q)).toList();
    final admin = widget.me.can('settings.masters');
    return LayoutBuilder(
      builder: (context, c) {
        final wide = c.maxWidth >= 700;
        return ListView(
          padding: const EdgeInsets.fromLTRB(16, 4, 16, 24),
          children: [
            Align(
              alignment: Alignment.centerLeft,
              child: SizedBox(
                width: 320,
                child: TextField(
                  onChanged: (v) => setState(() => _q = v.trim().toLowerCase()),
                  decoration: const InputDecoration(prefixIcon: Icon(Icons.search), hintText: 'Search services'),
                ),
              ),
            ),
            const SizedBox(height: 10),
            AppCard(
              padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 4),
              child: Column(
                children: [
                  if (wide)
                    const Padding(
                      padding: EdgeInsets.symmetric(vertical: 12),
                      child: Row(
                        children: [
                          Expanded(child: Text('SERVICE', style: _head)),
                          SizedBox(width: 130, child: Text('RECURRING', style: _head)),
                          SizedBox(width: 150, child: Text('ASSIGNED CLIENTS', style: _head)),
                          SizedBox(width: 90, child: Text('STATUS', style: _head)),
                        ],
                      ),
                    ),
                  for (final x in list)
                    InkWell(
                      onTap: admin ? () => _edit(x) : null,
                      child: Container(
                        padding: const EdgeInsets.symmetric(vertical: 12),
                        decoration: const BoxDecoration(
                          border: Border(top: BorderSide(color: AppColors.cardStroke)),
                        ),
                        child: Row(
                          children: [
                            Expanded(
                              child: Column(
                                crossAxisAlignment: CrossAxisAlignment.start,
                                children: [
                                  Text(
                                    x.name,
                                    style: const TextStyle(fontWeight: FontWeight.w600, color: AppColors.brandBlue),
                                  ),
                                  if (!wide && x.recurring)
                                    Text(x.frequencyLabel, style: const TextStyle(fontSize: 12.5, color: AppColors.textSecondary)),
                                ],
                              ),
                            ),
                            if (wide) SizedBox(width: 130, child: Text(x.recurring ? x.frequencyLabel : '')),
                            SizedBox(
                              width: wide ? 150 : 70,
                              child: x.recurring
                                  ? Align(
                                      alignment: Alignment.centerLeft,
                                      child: TextButton(
                                        style: TextButton.styleFrom(
                                          minimumSize: const Size(36, 32),
                                          padding: const EdgeInsets.symmetric(horizontal: 8),
                                        ),
                                        onPressed: () => _clients(x),
                                        child: Text(
                                          wide ? '${x.clientIds.length}' : '${x.clientIds.length} clients',
                                          style: const TextStyle(fontWeight: FontWeight.w700),
                                        ),
                                      ),
                                    )
                                  : const SizedBox.shrink(),
                            ),
                            SizedBox(
                              width: wide ? 90 : 60,
                              child: Text(
                                x.enabled ? 'Active' : 'Off',
                                style: TextStyle(
                                  color: x.enabled ? AppColors.brandGreen : AppColors.textCaption,
                                  fontWeight: FontWeight.w600,
                                ),
                              ),
                            ),
                          ],
                        ),
                      ),
                    ),
                  if (list.isEmpty) const Padding(padding: EdgeInsets.all(20), child: Text('No service matches')),
                ],
              ),
            ),
          ],
        );
      },
    );
  }
}

/// Admin: one service with tabs like Practive.
class ServiceEditScreen extends StatelessWidget {
  const ServiceEditScreen({super.key, required this.serviceId});
  final String serviceId;

  @override
  Widget build(BuildContext context) => StreamBuilder<Service?>(
    stream: Pm.instance.service(serviceId),
    builder: (context, s) {
      final x = s.data;
      if (x == null) {
        return InnerScaffold(
          title: 'Service',
          body: s.connectionState == ConnectionState.waiting
              ? const Center(child: CircularProgressIndicator())
              : const EmptyState(icon: Icons.error_outline, title: 'Service not found'),
        );
      }
      const tabs = ['Settings', 'Checklist', 'Subtasks', 'Custom fields', 'Clients', 'Supporting files'];
      return DefaultTabController(
        length: tabs.length,
        child: InnerScaffold(
          title: x.name,
          actions: [
            IconButton(
              tooltip: 'Delete service',
              icon: const Icon(Icons.delete_outline),
              onPressed: () async {
                final ok = await showDialog<bool>(
                  context: context,
                  builder: (d) => AlertDialog(
                    title: Text('Delete ${x.name}?'),
                    content: const Text(
                      'Existing tasks stay. No new recurring tasks will be made. To pause instead, turn the service off.',
                    ),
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
                if (ok == true) {
                  await Pm.instance.deleteService(x.id);
                  if (context.mounted) Navigator.of(context).pop();
                }
              },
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
                    _Settings(key: ValueKey('set${x.id}'), x: x),
                    _Steps(x: x, field: 'checklist', hint: 'e.g. Form filled, Checked, Submitted, Challan paid'),
                    _Steps(x: x, field: 'subtasks', hint: 'e.g. Collect bank statement'),
                    _CustomFields(x: x),
                    _Clients(x: x),
                    _Files(x: x),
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

class _Settings extends StatefulWidget {
  const _Settings({super.key, required this.x});
  final Service x;

  @override
  State<_Settings> createState() => _SettingsState();
}

class _SettingsState extends State<_Settings> {
  late final _name = TextEditingController(text: widget.x.name);
  late final _sac = TextEditingController(text: widget.x.sac);
  late final _rate = TextEditingController(text: widget.x.rate?.toStringAsFixed(0) ?? '');
  late final _target = TextEditingController(text: widget.x.targetDays == 0 ? '' : '${widget.x.targetDays}');
  late final _docText = TextEditingController(text: widget.x.docRequestText);
  late bool _enabled = widget.x.enabled, _checkReq = widget.x.checklistRequired, _recurring = widget.x.recurring;
  late Frequency _freq = widget.x.frequency;
  late bool _completed = widget.x.forCompletedPeriod;
  late int _cDay = widget.x.creationDay, _cOff = widget.x.creationMonthOffset, _dDay = widget.x.dueDay, _dOff = widget.x.dueMonthOffset;
  late bool _assignClientUsers = widget.x.assignToClientUsers, _billable = widget.x.billable, _docAuto = widget.x.docRequestAuto;
  late List<String> _auto = [...widget.x.autoAssign];
  late double _gst = widget.x.gstPct;
  bool _busy = false;

  // Yearly: creation/due given as calendar day + month.
  int get _cMonth => Schedule.monthForYearlyOffset(_cOff);
  int get _dMonth => ((_cMonth - 1 + _dOff) % 12) + 1;

  Schedule get _schedule => Schedule(
    frequency: _freq,
    forCompletedPeriod: _completed,
    creationDay: _cDay,
    creationMonthOffset: _cOff,
    dueDay: _dDay,
    dueMonthOffset: _dOff,
    targetDays: int.tryParse(_target.text) ?? 0,
  );

  Future<void> _save() async {
    setState(() => _busy = true);
    final scheduleChanged =
        _recurring != widget.x.recurring ||
        _freq != widget.x.frequency ||
        _completed != widget.x.forCompletedPeriod ||
        _cDay != widget.x.creationDay ||
        _cOff != widget.x.creationMonthOffset;
    try {
      await Pm.instance.updateService(widget.x.id, {
        'name': _name.text.trim(),
        'enabled': _enabled,
        'checklistRequired': _checkReq,
        'recurring': _recurring,
        'frequency': _freq.name,
        'forCompletedPeriod': _completed,
        'creationDay': _cDay,
        'creationMonthOffset': _cOff,
        'dueDay': _dDay,
        'dueMonthOffset': _dOff,
        'targetDays': int.tryParse(_target.text.trim()) ?? 0,
        'assignToClientUsers': _assignClientUsers,
        'autoAssign': _auto,
        'sac': _sac.text.trim(),
        'gstPct': _gst,
        'rate': double.tryParse(_rate.text.trim()),
        'billable': _billable,
        'docRequestAuto': _docAuto,
        'docRequestText': _docText.text.trim(),
        // A new schedule starts from tomorrow: never back-fill old periods.
        if (scheduleChanged) 'activeFrom': DateTime.now().add(const Duration(days: 1)),
      });
      if (mounted) showToast(context, 'Service saved.');
    } catch (e) {
      if (mounted) showToast(context, 'Could not save: $e');
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Widget _dayBox(String label, int value, ValueChanged<int> on) => SizedBox(
    width: 110,
    child: DropdownButtonFormField<int>(
      initialValue: value.clamp(1, 31),
      decoration: InputDecoration(labelText: label),
      items: [for (var d = 1; d <= 31; d++) DropdownMenuItem(value: d, child: Text('$d'))],
      onChanged: (v) => setState(() => on(v ?? value)),
    ),
  );

  Widget _monthBox(String label, int month, ValueChanged<int> on) => SizedBox(
    width: 140,
    child: DropdownButtonFormField<int>(
      initialValue: month,
      decoration: InputDecoration(labelText: label),
      items: [for (var m = 1; m <= 12; m++) DropdownMenuItem(value: m, child: Text(monthName(m)))],
      onChanged: (v) => setState(() => on(v ?? month)),
    ),
  );

  Widget _offsetBox(String label, int value, List<String> names, ValueChanged<int> on) => SizedBox(
    width: 200,
    child: DropdownButtonFormField<int>(
      initialValue: value.clamp(0, names.length - 1),
      decoration: InputDecoration(labelText: label),
      items: [for (var i = 0; i < names.length; i++) DropdownMenuItem(value: i, child: Text(names[i]))],
      onChanged: (v) => setState(() => on(v ?? value)),
    ),
  );

  List<Widget> _scheduleFields() {
    switch (_freq) {
      case Frequency.yearly:
        return [
          Wrap(
            spacing: 12,
            runSpacing: 12,
            children: [
              _dayBox('Creation day', _cDay, (v) => _cDay = v),
              _monthBox('Creation month', _cMonth, (m) {
                final due = _dMonth;
                _cOff = Schedule.yearlyOffsetForMonth(m);
                _dOff = (due - m + 12) % 12;
              }),
              _dayBox('Due day', _dDay, (v) => _dDay = v),
              _monthBox('Due month', _dMonth, (m) => _dOff = (m - _cMonth + 12) % 12),
            ],
          ),
        ];
      case Frequency.quarterly:
        return [
          Wrap(
            spacing: 12,
            runSpacing: 12,
            children: [
              _dayBox('Creation day', _cDay, (v) => _cDay = v),
              _offsetBox('Creation month', _cOff, [
                _completed ? '1st month after quarter' : '1st month of quarter',
                _completed ? '2nd month after quarter' : '2nd month of quarter',
                _completed ? '3rd month after quarter' : '3rd month of quarter',
              ], (v) => _cOff = v),
              _dayBox('Due day', _dDay, (v) => _dDay = v),
              _offsetBox('Due month', _dOff, [
                'Same month as creation',
                'Next month',
                '2 months later',
                '3 months later',
              ], (v) => _dOff = v),
            ],
          ),
        ];
      case Frequency.monthly:
        return [
          Wrap(
            spacing: 12,
            runSpacing: 12,
            children: [
              _dayBox('Creation day', _cDay, (v) => _cDay = v),
              _dayBox('Due day', _dDay, (v) => _dDay = v),
              _offsetBox('Due month', _dOff, ['Same month as creation', 'Next month'], (v) => _dOff = v),
            ],
          ),
        ];
    }
  }

  Widget _example() {
    final s = _schedule;
    var p = periodOf(_freq, DateTime.now());
    final rows = <Period>[];
    for (var i = 0; i < 3; i++) {
      rows.add(p);
      p = nextPeriod(_freq, p);
    }
    return AppCard(
      color: const Color(0xFFFFF4E5),
      padding: const EdgeInsets.all(12),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          const Text(
            'Example',
            style: TextStyle(fontWeight: FontWeight.w700, color: AppColors.brandOrange),
          ),
          const SizedBox(height: 6),
          Table(
            columnWidths: const {0: FlexColumnWidth(1.2), 1: FlexColumnWidth(), 2: FlexColumnWidth()},
            children: [
              const TableRow(
                children: [
                  Text('Task', style: TextStyle(fontWeight: FontWeight.w600)),
                  Text('Created on', style: TextStyle(fontWeight: FontWeight.w600)),
                  Text('Due on', style: TextStyle(fontWeight: FontWeight.w600)),
                ],
              ),
              for (final r in rows) TableRow(children: [Text(r.label), Text(dateLabel(s.creationDate(r))), Text(dateLabel(s.dueDate(r)))]),
            ],
          ),
        ],
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final wide = MediaQuery.sizeOf(context).width >= 1000;
    final basic = <Widget>[
      const SectionHeader(title: 'Basic details'),
      TextField(
        controller: _name,
        decoration: const InputDecoration(labelText: 'Service name'),
      ),
      SwitchListTile(
        contentPadding: EdgeInsets.zero,
        title: const Text('Enabled'),
        value: _enabled,
        onChanged: (v) => setState(() => _enabled = v),
      ),
      SwitchListTile(
        contentPadding: EdgeInsets.zero,
        title: const Text('Checklist must be complete before the task is completed'),
        value: _checkReq,
        onChanged: (v) => setState(() => _checkReq = v),
      ),
      SwitchListTile(
        contentPadding: EdgeInsets.zero,
        title: const Text('Recurring'),
        value: _recurring,
        onChanged: (v) => setState(() => _recurring = v),
      ),
      if (_recurring) ...[
        DropdownButtonFormField<Frequency>(
          initialValue: _freq,
          decoration: const InputDecoration(labelText: 'Auto task creation frequency'),
          items: const [
            DropdownMenuItem(value: Frequency.monthly, child: Text('Monthly')),
            DropdownMenuItem(value: Frequency.quarterly, child: Text('Quarterly')),
            DropdownMenuItem(value: Frequency.yearly, child: Text('Yearly (financial year)')),
          ],
          onChanged: (v) => setState(() {
            _freq = v ?? _freq;
            _cOff = 0;
            _dOff = 0;
          }),
        ),
        const SizedBox(height: 12),
        ..._scheduleFields(),
        const SizedBox(height: 12),
        SizedBox(
          width: 200,
          child: TextField(
            controller: _target,
            keyboardType: TextInputType.number,
            decoration: const InputDecoration(labelText: 'Target date: creation + days'),
            onChanged: (_) => setState(() {}),
          ),
        ),
        const SizedBox(height: 8),
        RadioGroup<bool>(
          groupValue: _completed,
          onChanged: (v) => setState(() => _completed = v ?? _completed),
          child: const Column(
            children: [
              RadioListTile<bool>(
                contentPadding: EdgeInsets.zero,
                value: true,
                title: Text('Create tasks for the recently completed period'),
              ),
              RadioListTile<bool>(
                contentPadding: EdgeInsets.zero,
                value: false,
                title: Text('Create tasks for the currently running period'),
              ),
            ],
          ),
        ),
        _example(),
        const SizedBox(height: 8),
        const Text(
          'Tasks are created only for dates after you save this schedule; old periods are not filled in.',
          style: TextStyle(fontSize: 12.5, color: AppColors.textCaption),
        ),
        const SizedBox(height: 8),
        SwitchListTile(
          contentPadding: EdgeInsets.zero,
          title: const Text('Assign auto tasks to the users of each client'),
          subtitle: const Text('Falls back to the users below when a client has no assigned user.'),
          value: _assignClientUsers,
          onChanged: (v) => setState(() => _assignClientUsers = v),
        ),
        StaffPicker(selected: _auto, onChanged: (v) => setState(() => _auto = v), label: 'Assign auto tasks to'),
      ],
    ];
    final billing = <Widget>[
      const SectionHeader(title: 'Billing settings'),
      Row(
        children: [
          Expanded(
            child: TextField(
              controller: _sac,
              decoration: const InputDecoration(labelText: 'SAC code'),
            ),
          ),
          const SizedBox(width: 12),
          SizedBox(
            width: 120,
            child: DropdownButtonFormField<double>(
              initialValue: const [0.0, 5.0, 12.0, 18.0, 28.0].contains(_gst) ? _gst : 18,
              decoration: const InputDecoration(labelText: 'GST %'),
              items: [
                for (final g in const [0.0, 5.0, 12.0, 18.0, 28.0]) DropdownMenuItem(value: g, child: Text('${g.toStringAsFixed(0)}%')),
              ],
              onChanged: (v) => setState(() => _gst = v ?? _gst),
            ),
          ),
        ],
      ),
      const SizedBox(height: 12),
      TextField(
        controller: _rate,
        keyboardType: TextInputType.number,
        decoration: const InputDecoration(labelText: 'Default billing rate (₹, excluding tax)'),
      ),
      SwitchListTile(
        contentPadding: EdgeInsets.zero,
        title: const Text('Mark its tasks billable by default'),
        value: _billable,
        onChanged: (v) => setState(() => _billable = v),
      ),
      const SectionHeader(title: 'Document collection request'),
      SwitchListTile(
        contentPadding: EdgeInsets.zero,
        title: const Text('Ask the client for documents automatically'),
        subtitle: const Text('When a task is created, the linked client sees this request in RKP Connect.'),
        value: _docAuto,
        onChanged: (v) => setState(() => _docAuto = v),
      ),
      if (_docAuto)
        TextField(
          controller: _docText,
          maxLines: 3,
          decoration: const InputDecoration(labelText: 'What to send (shown to the client)'),
        ),
    ];
    return ListView(
      padding: const EdgeInsets.all(16),
      children: [
        if (wide)
          Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Expanded(
                child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: basic),
              ),
              const SizedBox(width: 24),
              Expanded(
                child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: billing),
              ),
            ],
          )
        else ...[
          ...basic,
          ...billing,
        ],
        const SizedBox(height: 16),
        Align(
          alignment: Alignment.centerLeft,
          child: FilledButton(style: compactButton, onPressed: _busy ? null : _save, child: Text(_busy ? 'Saving…' : 'Save')),
        ),
      ],
    );
  }
}

/// Checklist or subtasks: ordered list of steps.
class _Steps extends StatefulWidget {
  const _Steps({required this.x, required this.field, required this.hint});
  final Service x;
  final String field;
  final String hint;

  @override
  State<_Steps> createState() => _StepsState();
}

class _StepsState extends State<_Steps> {
  late List<TextEditingController> _c = [
    for (final s in widget.field == 'checklist' ? widget.x.checklist : widget.x.subtasks) TextEditingController(text: s),
  ];

  @override
  void dispose() {
    for (final c in _c) {
      c.dispose();
    }
    super.dispose();
  }

  @override
  Widget build(BuildContext context) => ListView(
    padding: const EdgeInsets.all(16),
    children: [
      Text(
        widget.field == 'checklist'
            ? 'Steps ticked off on every task of this service.'
            : 'Smaller jobs added to every task of this service.',
        style: const TextStyle(color: AppColors.textSecondary),
      ),
      const SizedBox(height: 10),
      ReorderableListView(
        shrinkWrap: true,
        physics: const NeverScrollableScrollPhysics(),
        buildDefaultDragHandles: false,
        onReorderItem: (a, b) => setState(() => _c.insert(b, _c.removeAt(a))),
        children: [
          for (var i = 0; i < _c.length; i++)
            Padding(
              key: ObjectKey(_c[i]),
              padding: const EdgeInsets.only(bottom: 8),
              child: Row(
                children: [
                  ReorderableDragStartListener(
                    index: i,
                    child: const Icon(Icons.drag_handle, color: AppColors.textCaption),
                  ),
                  const SizedBox(width: 8),
                  Expanded(
                    child: TextField(
                      controller: _c[i],
                      decoration: InputDecoration(hintText: widget.hint),
                    ),
                  ),
                  IconButton(
                    tooltip: 'Remove',
                    icon: const Icon(Icons.delete_outline, color: AppColors.alertRed),
                    onPressed: () => setState(() => _c = [..._c]..removeAt(i)),
                  ),
                ],
              ),
            ),
        ],
      ),
      Row(
        children: [
          OutlinedButton.icon(
            style: compactButton,
            onPressed: () => setState(() => _c = [..._c, TextEditingController()]),
            icon: const Icon(Icons.add),
            label: const Text('Add step'),
          ),
          const SizedBox(width: 12),
          FilledButton(
            style: compactButton,
            onPressed: () async {
              await Pm.instance.updateService(widget.x.id, {
                widget.field: [
                  for (final c in _c)
                    if (c.text.trim().isNotEmpty) c.text.trim(),
                ],
              });
              if (context.mounted) {
                showToast(context, 'Saved. New tasks get these steps.');
              }
            },
            child: const Text('Save'),
          ),
        ],
      ),
    ],
  );
}

class _CustomFields extends StatelessWidget {
  const _CustomFields({required this.x});
  final Service x;

  Future<void> _edit(BuildContext context, {int? index}) async {
    final f = index == null ? null : x.customFields[index];
    final name = TextEditingController(text: f?.name ?? '');
    final options = TextEditingController(text: f?.options.join(', ') ?? '');
    var type = f?.type ?? 'text';
    final ok = await showDialog<bool>(
      context: context,
      builder: (d) => StatefulBuilder(
        builder: (d, set) => AlertDialog(
          title: Text(f == null ? 'New custom field' : 'Edit custom field'),
          content: SizedBox(
            width: 400,
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                TextField(
                  controller: name,
                  decoration: const InputDecoration(labelText: 'Field name (e.g. SRN, CIN)'),
                ),
                const SizedBox(height: 10),
                DropdownButtonFormField<String>(
                  initialValue: type,
                  decoration: const InputDecoration(labelText: 'Field type'),
                  items: const [
                    DropdownMenuItem(value: 'text', child: Text('Input')),
                    DropdownMenuItem(value: 'number', child: Text('Number')),
                    DropdownMenuItem(value: 'date', child: Text('Date')),
                    DropdownMenuItem(value: 'select', child: Text('Choice')),
                  ],
                  onChanged: (v) => set(() => type = v ?? type),
                ),
                if (type == 'select') ...[
                  const SizedBox(height: 10),
                  TextField(
                    controller: options,
                    decoration: const InputDecoration(labelText: 'Options, separated by commas'),
                  ),
                ],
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
    if (ok != true || name.text.trim().isEmpty) return;
    final nf = CustomField(
      name.text.trim(),
      type: type,
      options: type == 'select'
          ? [
              for (final o in options.text.split(','))
                if (o.trim().isNotEmpty) o.trim(),
            ]
          : const [],
    );
    final list = [...x.customFields];
    index == null ? list.add(nf) : list[index] = nf;
    await Pm.instance.updateService(x.id, {
      'customFields': [for (final c in list) c.toMap()],
    });
  }

  @override
  Widget build(BuildContext context) => ListView(
    padding: const EdgeInsets.all(16),
    children: [
      Align(
        alignment: Alignment.centerLeft,
        child: FilledButton.icon(
          style: compactButton,
          onPressed: () => _edit(context),
          icon: const Icon(Icons.add),
          label: const Text('New'),
        ),
      ),
      const SizedBox(height: 10),
      if (x.customFields.isEmpty) const Text('No custom fields. Add fields like SRN or CIN that team members fill on each task.'),
      for (var i = 0; i < x.customFields.length; i++)
        ListTile(
          contentPadding: EdgeInsets.zero,
          title: Text(x.customFields[i].name),
          subtitle: Text(switch (x.customFields[i].type) {
            'number' => 'Number',
            'date' => 'Date',
            'select' => 'Choice: ${x.customFields[i].options.join(', ')}',
            _ => 'Input',
          }),
          trailing: Row(
            mainAxisSize: MainAxisSize.min,
            children: [
              IconButton(
                tooltip: 'Edit',
                icon: const Icon(Icons.edit_outlined),
                onPressed: () => _edit(context, index: i),
              ),
              IconButton(
                tooltip: 'Delete',
                icon: const Icon(Icons.delete_outline, color: AppColors.alertRed),
                onPressed: () => Pm.instance.updateService(x.id, {
                  'customFields': [
                    for (var j = 0; j < x.customFields.length; j++)
                      if (j != i) x.customFields[j].toMap(),
                  ],
                }),
              ),
            ],
          ),
        ),
    ],
  );
}

/// Which clients take this service (recurring tasks are made for them).
class _Clients extends StatefulWidget {
  const _Clients({required this.x});
  final Service x;

  @override
  State<_Clients> createState() => _ClientsState();
}

class _ClientsState extends State<_Clients> {
  String _q = '';
  bool _onlyChosen = false;

  @override
  Widget build(BuildContext context) => StreamBuilder<OfficeUser?>(
    stream: Pm.instance.me(),
    builder: (context, me) => me.data == null
        ? const Center(child: CircularProgressIndicator())
        : StreamBuilder<List<Client>>(
            stream: Pm.instance.clients(me.data!),
            builder: (context, s) {
              final ids = widget.x.clientIds.toSet();
              final list = (s.data ?? const <Client>[])
                  .where((c) => c.active && (!_onlyChosen || ids.contains(c.id)) && (_q.isEmpty || c.searchText.contains(_q)))
                  .toList();
              return ListView(
                padding: const EdgeInsets.all(16),
                children: [
                  Text('${ids.length} clients take this service.', style: const TextStyle(fontWeight: FontWeight.w600)),
                  const SizedBox(height: 8),
                  Row(
                    children: [
                      Expanded(
                        child: TextField(
                          decoration: const InputDecoration(prefixIcon: Icon(Icons.search), hintText: 'Search clients'),
                          onChanged: (v) => setState(() => _q = v.trim().toLowerCase()),
                        ),
                      ),
                      const SizedBox(width: 10),
                      FilterChip(
                        label: const Text('Only ticked'),
                        selected: _onlyChosen,
                        onSelected: (v) => setState(() => _onlyChosen = v),
                      ),
                    ],
                  ),
                  for (final c in list.take(300))
                    CheckboxListTile(
                      value: ids.contains(c.id),
                      title: Text(c.name),
                      subtitle: Text([c.type, if (c.fileNo.isNotEmpty) 'File ${c.fileNo}'].join(' · ')),
                      onChanged: (v) => Pm.instance.updateService(widget.x.id, {
                        'clientIds': v == true ? [...ids, c.id] : ([...ids]..remove(c.id)),
                      }),
                    ),
                ],
              );
            },
          ),
  );
}

class _Files extends StatelessWidget {
  const _Files({required this.x});
  final Service x;

  Future<void> _add(BuildContext context) async {
    final name = TextEditingController();
    final url = TextEditingController();
    final ok = await showDialog<bool>(
      context: context,
      builder: (d) => AlertDialog(
        title: const Text('Add supporting file'),
        content: SizedBox(
          width: 420,
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              TextField(
                controller: name,
                decoration: const InputDecoration(labelText: 'Name (e.g. AOC-4 format)'),
              ),
              const SizedBox(height: 10),
              TextField(
                controller: url,
                decoration: const InputDecoration(labelText: 'Link (Drive or website)'),
              ),
            ],
          ),
        ),
        actions: [
          TextButton(onPressed: () => Navigator.pop(d, false), child: const Text('Cancel')),
          FilledButton(style: compactButton, onPressed: () => Navigator.pop(d, true), child: const Text('Add')),
        ],
      ),
    );
    if (ok != true || name.text.trim().isEmpty) return;
    await Pm.instance.updateService(x.id, {
      'supportingFiles': [for (final f in x.supportingFiles) f.toMap(), SupportingFile(name.text.trim(), url.text.trim()).toMap()],
    });
  }

  @override
  Widget build(BuildContext context) => ListView(
    padding: const EdgeInsets.all(16),
    children: [
      const Text(
        'Formats, guides or links team members need for this service. Shown on each task.',
        style: TextStyle(color: AppColors.textSecondary),
      ),
      const SizedBox(height: 10),
      Align(
        alignment: Alignment.centerLeft,
        child: FilledButton.icon(
          style: compactButton,
          onPressed: () => _add(context),
          icon: const Icon(Icons.add_link),
          label: const Text('Add'),
        ),
      ),
      for (var i = 0; i < x.supportingFiles.length; i++)
        ListTile(
          contentPadding: EdgeInsets.zero,
          leading: const Icon(Icons.link),
          title: Text(x.supportingFiles[i].name),
          subtitle: Text(x.supportingFiles[i].url),
          trailing: IconButton(
            icon: const Icon(Icons.delete_outline, color: AppColors.alertRed),
            onPressed: () => Pm.instance.updateService(x.id, {
              'supportingFiles': [
                for (var j = 0; j < x.supportingFiles.length; j++)
                  if (j != i) x.supportingFiles[j].toMap(),
              ],
            }),
          ),
        ),
    ],
  );
}
