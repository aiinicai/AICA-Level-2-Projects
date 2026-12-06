import 'package:cloud_firestore/cloud_firestore.dart';
import 'package:material_ui/material_ui.dart';

import '../../app/theme.dart';
import '../../data/models.dart';
import '../../data/periods.dart';
import '../../data/pm_models.dart';
import '../../data/pm_repo.dart';
import '../../widgets/pm_widgets.dart';
import 'clients_screen.dart';
import '../../widgets/toast.dart';

/// Opens New task / Edit task as a popup, like Practive.
Future<void> showTaskEditor(BuildContext context, OfficeUser me, {Client? client, PmTask? task}) => showDialog<void>(
  context: context,
  builder: (_) => Dialog(
    insetPadding: const EdgeInsets.symmetric(horizontal: 16, vertical: 24),
    shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
    child: ConstrainedBox(
      constraints: const BoxConstraints(maxWidth: 520),
      child: TaskEditScreen(me: me, client: client, task: task),
    ),
  ),
);

/// Admin: create a task (one-off or for a period, for one or more clients)
/// or edit its assignment, dates, fee, tags and description. Shown as a popup.
class TaskEditScreen extends StatefulWidget {
  const TaskEditScreen({super.key, required this.me, this.client, this.task});
  final OfficeUser me;
  final Client? client;
  final PmTask? task;

  @override
  State<TaskEditScreen> createState() => _TaskEditScreenState();
}

class _TaskEditScreenState extends State<TaskEditScreen> {
  List<Client> _picked = [];
  Client? get _client => _picked.firstOrNull;
  Service? _service;
  late final _title = TextEditingController(text: widget.task?.title ?? '');
  late final _desc = TextEditingController(text: widget.task?.description ?? '');
  late List<String> _tags = [...?widget.task?.tags];
  late final _fee = TextEditingController(text: widget.task?.fee?.toStringAsFixed(0) ?? '');
  late List<String> _assignees = [...?widget.task?.assignees];
  late DateTime? _due = widget.task?.dueDate;
  late DateTime? _target = widget.task?.targetDate;
  late bool _billable = widget.task?.billable ?? true;

  bool get _mine => widget.task?.assignees.contains(widget.me.email) ?? true;
  bool get _canDates => !_editing || widget.me.canOn('task.dates', _mine);
  bool get _canAssign => widget.me.can('task.assign');
  bool get _canBill => widget.me.can('task.billing');
  Period? _period;
  bool _busy = false;
  List<Client> _clients = const [];
  List<Service> _services = const [];

  bool get _editing => widget.task != null;

  @override
  void initState() {
    super.initState();
    if (widget.client != null) _picked = [widget.client!];
    Pm.instance.clients(widget.me).first.then((l) {
      if (mounted) setState(() => _clients = l);
    });
    Pm.instance.services().first.then((l) {
      if (!mounted) return;
      setState(() {
        _services = l.where((s) => s.enabled).toList();
        final t = widget.task;
        if (t != null) _service = l.where((s) => s.id == t.serviceId).firstOrNull;
      });
    });
  }

  @override
  void dispose() {
    _title.dispose();
    _desc.dispose();
    _fee.dispose();
    super.dispose();
  }

  List<Period> _periodChoices() {
    final f = _service?.recurring == true ? _service!.frequency : Frequency.yearly;
    var p = periodOf(f, DateTime.now());
    for (
      var i = 0;
      i <
          (f == Frequency.monthly
              ? 12
              : f == Frequency.quarterly
              ? 6
              : 3);
      i++
    ) {
      p = previousPeriod(f, p);
    }
    final out = <Period>[];
    for (
      var i = 0;
      i <
          (f == Frequency.monthly
              ? 15
              : f == Frequency.quarterly
              ? 9
              : 5);
      i++
    ) {
      out.add(p);
      p = nextPeriod(f, p);
    }
    return out.reversed.toList();
  }

  void _pickService(Service? s) {
    setState(() {
      _service = s;
      _period = null;
      if (s != null) {
        if (_assignees.isEmpty && _canAssign) {
          _assignees = s.assignToClientUsers && (_client?.assignedUsers.isNotEmpty ?? false)
              ? [..._client!.assignedUsers]
              : [...s.autoAssign];
        }
        if (_fee.text.isEmpty && s.rate != null) _fee.text = s.rate!.toStringAsFixed(0);
        _billable = s.billable;
      }
    });
  }

  void _pickPeriod(Period? p) {
    setState(() {
      _period = p;
      final s = _service;
      if (p != null && s != null && s.recurring) {
        _due = s.schedule.dueDate(p);
        _target = s.schedule.targetDate(p);
      }
    });
  }

  Future<void> _save() async {
    if (!_editing && _client == null) {
      showToast(context, 'Choose at least one client.', error: true);
      return;
    }
    if (!_editing && _service == null && _title.text.trim().isEmpty) {
      showToast(context, 'Choose a service or type a task name.', error: true);
      return;
    }
    setState(() => _busy = true);
    try {
      final fee = double.tryParse(_fee.text.trim());
      if (_editing) {
        await Pm.instance.updateTask(widget.task!.id, {
          'title': _title.text.trim(),
          if (_canAssign) 'assignees': _assignees,
          if (_canDates) ...{
            'dueDate': _due == null ? null : Timestamp.fromDate(_due!),
            'targetDate': _target == null ? null : Timestamp.fromDate(_target!),
          },
          if (_canBill) ...{'fee': fee, 'billable': _billable},
          'description': _desc.text.trim(),
          'tags': _tags,
        }, log: Pm.instance.event('Task Edited', 'Task details edited'));
        final added = _canAssign ? _assignees.where((e) => !widget.task!.assignees.contains(e)).toList() : const <String>[];
        await Pm.instance.notifyAssigned(
          added,
          kind: 'task',
          refId: widget.task!.id,
          title: '${widget.task!.name} · ${widget.task!.clientName}',
        );
      } else {
        for (final c in _picked) {
          await Pm.instance.createTask(
            client: c,
            service: _service,
            title: _title.text.trim(),
            period: _period,
            assignees: _canAssign ? _assignees : [widget.me.email],
            due: _due,
            target: _target,
            extra: {
              if (_canBill) ...{'fee': fee, 'billable': _billable},
              'description': _desc.text.trim(),
              'tags': _tags,
            },
          );
        }
      }
      if (mounted) {
        showToast(context, _editing ? 'Task updated' : (_picked.length == 1 ? 'Task created' : '${_picked.length} tasks created'));
        Navigator.of(context).pop();
      }
    } catch (e) {
      if (mounted) showToast(context, 'Could not save: $e');
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Widget _label(String text, {bool required = false}) => Padding(
    padding: const EdgeInsets.only(bottom: 6, top: 12),
    child: Text.rich(
      TextSpan(
        text: text,
        children: [
          if (required)
            const TextSpan(
              text: ' *',
              style: TextStyle(color: AppColors.alertRed),
            ),
        ],
      ),
      style: const TextStyle(fontSize: 13, fontWeight: FontWeight.w500),
    ),
  );

  Future<void> _addTag() async {
    final c = TextEditingController();
    final v = await showDialog<String>(
      context: context,
      builder: (d) => AlertDialog(
        title: const Text('Add tag'),
        content: TextField(controller: c, autofocus: true, onSubmitted: (x) => Navigator.pop(d, x)),
        actions: [
          TextButton(onPressed: () => Navigator.pop(d), child: const Text('Cancel')),
          FilledButton(onPressed: () => Navigator.pop(d, c.text), child: const Text('Add')),
        ],
      ),
    );
    c.dispose();
    final t = v?.trim() ?? '';
    if (t.isNotEmpty && !_tags.contains(t)) setState(() => _tags = [..._tags, t]);
  }

  @override
  Widget build(BuildContext context) {
    final t = widget.task;
    return Column(
      mainAxisSize: MainAxisSize.min,
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Padding(
          padding: const EdgeInsets.fromLTRB(20, 12, 8, 8),
          child: Row(
            children: [
              Expanded(
                child: Text(_editing ? 'Edit Task' : 'New Task', style: const TextStyle(fontSize: 18, fontWeight: FontWeight.w600)),
              ),
              IconButton(tooltip: 'Close', icon: const Icon(Icons.close), onPressed: () => Navigator.of(context).pop()),
            ],
          ),
        ),
        const Divider(height: 1),
        Flexible(
          child: ListView(
            shrinkWrap: true,
            padding: const EdgeInsets.fromLTRB(20, 4, 20, 16),
            children: [
              if (_editing)
                ListTile(
                  contentPadding: EdgeInsets.zero,
                  title: Text(t!.clientName, style: const TextStyle(fontWeight: FontWeight.w700)),
                  subtitle: Text([t.serviceName, t.periodLabel].where((e) => e.isNotEmpty).join(' · ')),
                )
              else ...[
                _label('Client', required: true),
                InputDecorator(
                  decoration: const InputDecoration(isDense: true),
                  child: Wrap(
                    spacing: 6,
                    runSpacing: 6,
                    crossAxisAlignment: WrapCrossAlignment.center,
                    children: [
                      for (final c in _picked)
                        InputChip(
                          label: Text(c.name, style: const TextStyle(fontSize: 12.5)),
                          onDeleted: widget.client != null ? null : () => setState(() => _picked = [..._picked]..remove(c)),
                          visualDensity: VisualDensity.compact,
                        ),
                      if (widget.client == null)
                        TextButton.icon(
                          style: compactButton,
                          onPressed: () async {
                            final c = await pickClient(context, _clients.where((x) => !_picked.contains(x)).toList());
                            if (c != null) setState(() => _picked = [..._picked, c]);
                          },
                          icon: const Icon(Icons.add, size: 18),
                          label: Text(_picked.isEmpty ? 'Select client(s)' : 'Add client'),
                        ),
                    ],
                  ),
                ),
                _label('Service', required: true),
                DropdownButtonFormField<String?>(
                  initialValue: _service?.id,
                  isExpanded: true,
                  decoration: const InputDecoration(isDense: true, hintText: 'Select service'),
                  items: [
                    const DropdownMenuItem<String?>(value: null, child: Text('No service (one-off task)')),
                    for (final s in _services) DropdownMenuItem<String?>(value: s.id, child: Text(s.name)),
                  ],
                  onChanged: (id) => _pickService(_services.where((s) => s.id == id).firstOrNull),
                ),
                if (_service?.recurring == true) ...[
                  _label('Period'),
                  DropdownButtonFormField<String?>(
                    initialValue: _period?.key,
                    isExpanded: true,
                    decoration: const InputDecoration(isDense: true),
                    items: [
                      const DropdownMenuItem<String?>(value: null, child: Text('No period')),
                      for (final p in _periodChoices()) DropdownMenuItem<String?>(value: p.key, child: Text(p.label)),
                    ],
                    onChanged: (k) => _pickPeriod(_periodChoices().where((p) => p.key == k).firstOrNull),
                  ),
                ],
              ],
              _label(_service == null && !_editing ? 'Task name' : 'Task name (optional)', required: _service == null && !_editing),
              TextField(controller: _title, decoration: const InputDecoration(isDense: true)),
              const SizedBox(height: 12),
              if (_canDates)
                Row(
                  children: [
                    Expanded(
                      child: DateField(label: 'Due date', value: _due, onChanged: (v) => setState(() => _due = v)),
                    ),
                    const SizedBox(width: 12),
                    Expanded(
                      child: DateField(label: 'Target date', value: _target, onChanged: (v) => setState(() => _target = v)),
                    ),
                  ],
                ),
              const SizedBox(height: 12),
              if (_canAssign)
                StaffPicker(selected: _assignees, onChanged: (v) => setState(() => _assignees = v), label: 'Users')
              else if (!_editing)
                const Text('The task is assigned to you.', style: TextStyle(color: AppColors.textSecondary)),
              const SizedBox(height: 8),
              if (_canBill)
                Row(
                  crossAxisAlignment: CrossAxisAlignment.end,
                  children: [
                    Expanded(
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          _label('Is this task billable?'),
                          Row(
                            children: [
                              Switch(value: _billable, onChanged: (v) => setState(() => _billable = v)),
                              const SizedBox(width: 6),
                              Text(_billable ? 'Yes' : 'No'),
                            ],
                          ),
                        ],
                      ),
                    ),
                    const SizedBox(width: 12),
                    Expanded(
                      child: TextField(
                        controller: _fee,
                        enabled: _billable,
                        keyboardType: TextInputType.number,
                        decoration: const InputDecoration(isDense: true, labelText: 'Billable amount', prefixText: '₹ '),
                      ),
                    ),
                  ],
                ),
              _label('Tags'),
              Wrap(
                spacing: 6,
                runSpacing: 6,
                children: [
                  for (final g in _tags)
                    InputChip(
                      label: Text(g, style: const TextStyle(fontSize: 12.5)),
                      onDeleted: () => setState(() => _tags = [..._tags]..remove(g)),
                      visualDensity: VisualDensity.compact,
                    ),
                  ActionChip(avatar: const Icon(Icons.add, size: 16), label: const Text('Add tag'), onPressed: _addTag),
                ],
              ),
              _label('Description'),
              TextField(
                controller: _desc,
                maxLines: 3,
                decoration: const InputDecoration(hintText: 'Enter task description'),
              ),
              const SizedBox(height: 6),
              const Text(
                'Fee and description are office only. Never shown to the client.',
                style: TextStyle(fontSize: 11.5, color: AppColors.textCaption),
              ),
            ],
          ),
        ),
        const Divider(height: 1),
        Padding(
          padding: const EdgeInsets.fromLTRB(20, 12, 20, 14),
          child: Row(
            children: [
              FilledButton(style: compactButton, onPressed: _busy ? null : _save, child: Text(_busy ? 'Saving…' : 'Save')),
              const SizedBox(width: 8),
              TextButton(onPressed: () => Navigator.of(context).pop(), child: const Text('Cancel')),
            ],
          ),
        ),
      ],
    );
  }
}
