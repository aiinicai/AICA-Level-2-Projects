import 'package:cloud_firestore/cloud_firestore.dart';
import 'package:material_ui/material_ui.dart';
import 'package:url_launcher/url_launcher.dart';

import '../../app/theme.dart';
import '../../data/models.dart';
import '../../data/pm_models.dart';
import '../../data/pm_repo.dart';
import '../../widgets/common.dart';
import '../../widgets/pm_widgets.dart';
import '../../widgets/toast.dart';
import 'client_detail_screen.dart';
import 'client_docs.dart';
import 'clients_screen.dart';
import 'task_actions.dart';
import 'task_edit_screen.dart';

const _soft = Color(0xFFF4F6FA);
const _stroke = Color(0xFFE6E9EF);

/// Task Dashboard (Practive style): header with coloured status, Verify and
/// client contact; then tabs Details, Documents, Supporting Files and Task
/// History. A verified task is read-only until an Admin un-verifies it.
class TaskDetailScreen extends StatelessWidget {
  const TaskDetailScreen({super.key, required this.me, required this.taskId});
  final OfficeUser me;
  final String taskId;

  @override
  Widget build(BuildContext context) => StreamBuilder<PmTask?>(
    stream: Pm.instance.task(taskId),
    builder: (context, s) {
      final t = s.data;
      if (t == null) {
        return InnerScaffold(
          title: 'Task',
          body: s.connectionState == ConnectionState.waiting
              ? const Center(child: CircularProgressIndicator())
              : const EmptyState(icon: Icons.task_alt, title: 'Task not found'),
        );
      }
      return Scaffold(
        backgroundColor: _soft,
        body: _TaskBody(key: ValueKey(t.id), me: me, t: t),
      );
    },
  );
}

class _TaskBody extends StatefulWidget {
  const _TaskBody({super.key, required this.me, required this.t});
  final OfficeUser me;
  final PmTask t;

  @override
  State<_TaskBody> createState() => _TaskBodyState();
}

class _TaskBodyState extends State<_TaskBody> {
  late final _note = TextEditingController(text: widget.t.note);
  late final Map<String, TextEditingController> _custom = {};
  late final Stream<Client?> _client = Pm.instance
      .client(widget.t.clientId)
      .handleError((_) {});

  /// A second listener for the Documents tab: a Firestore stream can be
  /// listened to only once (sharing _client left the tab stuck on "loads").
  late final Stream<Client?> _docsClient = Pm.instance
      .client(widget.t.clientId)
      .handleError((_) {});
  Service? _service;
  int _tab = 0;

  @override
  void initState() {
    super.initState();
    if (widget.t.serviceId.isNotEmpty) {
      Pm.instance
          .service(widget.t.serviceId)
          .first
          .then((s) {
            if (mounted) setState(() => _service = s);
          })
          .catchError((_) {});
    }
  }

  @override
  void dispose() {
    _note.dispose();
    for (final c in _custom.values) {
      c.dispose();
    }
    super.dispose();
  }

  PmTask get t => widget.t;
  bool _may(String action) => _actions.allowed(action, t);

  /// Verified, or not my task and my role may not edit it: view only.
  bool get readOnly => locked || !_may('status');
  bool get locked => t.verified;
  TaskActions get _actions => TaskActions(context, widget.me);

  Future<void> _save(
    Map<String, dynamic> data, [
    String? done,
    Map<String, dynamic>? log,
  ]) async {
    if (locked) {
      showToast(
        context,
        'This task is verified. An Admin must un-verify it first.',
        error: true,
      );
      return;
    }
    try {
      await Pm.instance.updateTask(t.id, data, log: log);
      if (done != null && mounted) showToast(context, done);
    } catch (e) {
      if (mounted) showToast(context, 'Could not save: $e');
    }
  }

  Future<void> _receiveFee() async {
    var date = t.feeReceiptDate ?? DateTime.now();
    var mode = t.feeReceiptMode.isEmpty ? 'UPI' : t.feeReceiptMode;
    final result = await showDialog<(DateTime, String)>(
      context: context,
      builder: (dialogContext) => StatefulBuilder(
        builder: (dialogContext, setDialogState) => AlertDialog(
          title: const Text('Record fee receipt'),
          content: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              ListTile(
                contentPadding: EdgeInsets.zero,
                title: const Text('Receipt date'),
                subtitle: Text(dateLabel(date)),
                trailing: const Icon(Icons.calendar_today_outlined),
                onTap: () async {
                  final picked = await showDatePicker(
                    context: dialogContext,
                    initialDate: date,
                    firstDate: DateTime(2000),
                    lastDate: DateTime.now(),
                  );
                  if (picked != null) setDialogState(() => date = picked);
                },
              ),
              DropdownButtonFormField<String>(
                initialValue: mode,
                decoration: const InputDecoration(labelText: 'Payment mode'),
                items: [
                  for (final item in const [
                    'UPI',
                    'Bank transfer',
                    'Cash',
                    'Cheque',
                    'Card',
                    'Other',
                  ])
                    DropdownMenuItem(value: item, child: Text(item)),
                ],
                onChanged: (value) =>
                    setDialogState(() => mode = value ?? mode),
              ),
            ],
          ),
          actions: [
            TextButton(
              onPressed: () => Navigator.pop(dialogContext),
              child: const Text('Cancel'),
            ),
            FilledButton(
              onPressed: () => Navigator.pop(dialogContext, (date, mode)),
              child: const Text('Save'),
            ),
          ],
        ),
      ),
    );
    if (result == null || !mounted) return;
    await _save(
      {
        'feeReceived': true,
        'feeReceiptDate': Timestamp.fromDate(result.$1),
        'feeReceiptMode': result.$2,
      },
      'Fee receipt recorded',
      Pm.instance.event(
        'Fee Receipt',
        'Fee marked received by ${result.$2} on ${dateLabel(result.$1)}',
      ),
    );
  }

  List<Map<String, dynamic>> _toggle(List<CheckItem> list, int i, bool v) =>
      [
        for (var j = 0; j < list.length; j++)
          j == i
              ? CheckItem(
                  list[j].text,
                  done: v,
                  by: v ? widget.me.email : '',
                  at: v ? DateTime.now() : null,
                ).toMap()
              : list[j].toMap(),
      ]..forEach((m) {
        if (m['at'] is DateTime)
          m['at'] = Timestamp.fromDate(m['at'] as DateTime);
      });

  Future<void> _editChecklist() async {
    final list = await showDialog<List<CheckItem>>(
      context: context,
      builder: (_) => ChecklistDialog(items: t.checklist),
    );
    if (list == null || !mounted) return;
    await _save(
      {
        'checklist': [
          for (final c in list)
            {...c.toMap(), if (c.at != null) 'at': Timestamp.fromDate(c.at!)},
        ],
      },
      'Checklist updated',
      Pm.instance.event(
        'Checklist',
        'Checklist updated (${list.length} steps)',
      ),
    );
  }

  // ---------------------------------------------------------------- header

  Widget _breadcrumb() => Padding(
    padding: const EdgeInsets.fromLTRB(16, 14, 16, 10),
    child: Row(
      children: [
        IconButton(
          tooltip: 'Back',
          visualDensity: VisualDensity.compact,
          icon: const Icon(Icons.arrow_back),
          onPressed: () => Navigator.of(context).maybePop(),
        ),
        InkWell(
          onTap: () => Navigator.of(context).maybePop(),
          child: const Text(
            'Tasks',
            style: TextStyle(
              fontSize: 20,
              color: AppColors.brandBlue,
              fontWeight: FontWeight.w500,
            ),
          ),
        ),
        const Icon(Icons.chevron_right, color: AppColors.textSecondary),
        const Expanded(
          child: Text(
            'Task Dashboard',
            maxLines: 1,
            overflow: TextOverflow.ellipsis,
            style: TextStyle(fontSize: 20, fontWeight: FontWeight.w500),
          ),
        ),
        ...[
          if (!locked && _may('tags'))
            IconButton(
              tooltip: 'Edit task',
              icon: const Icon(Icons.edit_outlined),
              onPressed: () => showTaskEditor(context, widget.me, task: t),
            ),
          const SizedBox(width: 4),
          if (_may('delete'))
            TextButton(
              style: TextButton.styleFrom(
                backgroundColor: const Color(0xFFFDECEC),
                foregroundColor: AppColors.alertRed,
                minimumSize: const Size(0, 38),
              ),
              onPressed: locked
                  ? null
                  : () async {
                      final nav = Navigator.of(context);
                      final done = await _actions.delete([t]);
                      if (done) nav.maybePop();
                    },
              child: const Text('Delete'),
            ),
        ],
      ],
    ),
  );

  Widget _statusButton() {
    final c = taskStatusColor(t.status);
    final pill = Container(
      padding: const EdgeInsets.fromLTRB(12, 8, 8, 8),
      decoration: BoxDecoration(
        color: c.withValues(alpha: 0.13),
        borderRadius: BorderRadius.circular(8),
      ),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          Text(
            taskStatusLabel(t.status),
            style: TextStyle(
              fontSize: 14.5,
              fontWeight: FontWeight.w600,
              color: c.withValues(alpha: locked ? 0.6 : 1),
            ),
          ),
          const SizedBox(width: 4),
          Icon(
            Icons.keyboard_arrow_down,
            size: 18,
            color: c.withValues(alpha: locked ? 0.5 : 1),
          ),
        ],
      ),
    );
    if (readOnly)
      return Tooltip(
        message: locked ? 'Verified tasks cannot be changed' : 'View only',
        child: pill,
      );
    return PopupMenuButton<String>(
      tooltip: 'Change status',
      onSelected: (s) async {
        if (s == 'completed' &&
            (_service?.checklistRequired ?? false) &&
            t.checklistDone < t.checklist.length) {
          showToast(
            context,
            'Tick every checklist step before completing this task.',
            error: true,
          );
          return;
        }
        try {
          await Pm.instance.setTaskStatus(t, s);
          if (mounted) showToast(context, 'Status updated');
        } catch (e) {
          if (mounted) showToast(context, 'Could not save: $e');
        }
      },
      itemBuilder: (_) => [
        for (final s in taskStatuses)
          PopupMenuItem(
            value: s,
            child: Row(
              children: [
                Icon(Icons.circle, size: 11, color: taskStatusColor(s)),
                const SizedBox(width: 10),
                Text(taskStatusLabel(s)),
              ],
            ),
          ),
      ],
      child: pill,
    );
  }

  Widget _verifyButton() {
    const green = Color(0xFF2E9E5B);
    if (locked) {
      final mark = Container(
        padding: const EdgeInsets.all(9),
        decoration: BoxDecoration(
          color: green,
          borderRadius: BorderRadius.circular(8),
        ),
        child: const Icon(Icons.check, color: Colors.white, size: 20),
      );
      return Tooltip(
        message:
            'Verified on ${dateLabel(t.verifiedAt)}${t.verifiedBy.isEmpty ? '' : ' by ${Team.nameOf(t.verifiedBy)}'}',
        child: _may('verify')
            ? InkWell(
                borderRadius: BorderRadius.circular(8),
                onTap: () async {
                  final ok = await showDialog<bool>(
                    context: context,
                    builder: (d) => AlertDialog(
                      title: const Text('Un-verify this task?'),
                      content: const Text(
                        'The task can be changed again after this.',
                      ),
                      actions: [
                        TextButton(
                          onPressed: () => Navigator.pop(d, false),
                          child: const Text('Cancel'),
                        ),
                        FilledButton(
                          onPressed: () => Navigator.pop(d, true),
                          child: const Text('Un-verify'),
                        ),
                      ],
                    ),
                  );
                  if (ok == true && mounted) await _actions.verify([t], false);
                },
                child: mark,
              )
            : mark,
      );
    }
    if (!_may('verify')) return const SizedBox.shrink();
    if (t.status != 'completed') {
      return Tooltip(
        message: 'Only a Completed task can be verified',
        child: TextButton(
          style: TextButton.styleFrom(
            minimumSize: const Size(0, 38),
            padding: const EdgeInsets.symmetric(horizontal: 14),
          ),
          onPressed: null,
          child: const Text('Verify'),
        ),
      );
    }
    return TextButton(
      style: TextButton.styleFrom(
        backgroundColor: green.withValues(alpha: 0.12),
        foregroundColor: green,
        minimumSize: const Size(0, 38),
        padding: const EdgeInsets.symmetric(horizontal: 14),
      ),
      onPressed: () => _actions.verify([t], true),
      child: const Text('Verify'),
    );
  }

  Widget _info(String label, Widget value) => Padding(
    padding: const EdgeInsets.symmetric(vertical: 5),
    child: Row(
      crossAxisAlignment: CrossAxisAlignment.center,
      children: [
        SizedBox(
          width: 110,
          child: Text(
            label,
            style: const TextStyle(
              fontSize: 13,
              color: AppColors.textSecondary,
            ),
          ),
        ),
        Expanded(child: value),
      ],
    ),
  );

  Widget _header() => Container(
    margin: const EdgeInsets.symmetric(horizontal: 16),
    padding: const EdgeInsets.fromLTRB(20, 18, 20, 0),
    decoration: BoxDecoration(
      color: Colors.white,
      borderRadius: BorderRadius.circular(12),
      border: Border.all(color: _stroke),
    ),
    child: Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Wrap(
          spacing: 14,
          runSpacing: 10,
          crossAxisAlignment: WrapCrossAlignment.center,
          children: [
            Text(
              t.name,
              style: const TextStyle(fontSize: 22, fontWeight: FontWeight.w600),
            ),
            _statusButton(),
            _verifyButton(),
          ],
        ),
        const SizedBox(height: 12),
        if (t.periodLabel.isNotEmpty)
          _info(
            'Period',
            Text(t.periodLabel, style: const TextStyle(fontSize: 13.5)),
          ),
        if (t.description.isNotEmpty)
          _info(
            'Description',
            Text(t.description, style: const TextStyle(fontSize: 13.5)),
          ),
        StreamBuilder<Client?>(
          stream: _client,
          builder: (context, s) {
            final c = s.data;
            return Column(
              children: [
                _info(
                  'Client',
                  Wrap(
                    spacing: 8,
                    crossAxisAlignment: WrapCrossAlignment.center,
                    children: [
                      InkWell(
                        onTap: () => Navigator.of(context).push(
                          MaterialPageRoute(
                            builder: (_) => ClientDetailScreen(
                              me: widget.me,
                              clientId: t.clientId,
                            ),
                          ),
                        ),
                        child: Text(
                          t.clientName,
                          style: const TextStyle(
                            fontSize: 13.5,
                            color: AppColors.brandBlue,
                          ),
                        ),
                      ),
                      if (c != null && c.mobile.isNotEmpty)
                        ContactIcons(mobile: c.mobile, size: 18),
                    ],
                  ),
                ),
                if (c != null && c.pan.isNotEmpty)
                  _info(
                    'PAN',
                    Text(c.pan, style: const TextStyle(fontSize: 13.5)),
                  ),
                if (c != null && c.gstin.isNotEmpty)
                  _info(
                    'GSTIN',
                    Text(c.gstin, style: const TextStyle(fontSize: 13.5)),
                  ),
              ],
            );
          },
        ),
        if (locked)
          Container(
            margin: const EdgeInsets.only(top: 10),
            padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
            decoration: BoxDecoration(
              color: const Color(0xFFEAF7EF),
              borderRadius: BorderRadius.circular(8),
            ),
            child: Row(
              children: [
                const Icon(
                  Icons.lock_outline,
                  size: 18,
                  color: Color(0xFF2E9E5B),
                ),
                const SizedBox(width: 8),
                Expanded(
                  child: Text(
                    'Verified on ${dateLabel(t.verifiedAt)}. Nothing on this task can be changed until an Admin un-verifies it.',
                    style: const TextStyle(
                      fontSize: 12.5,
                      color: Color(0xFF1F6B3D),
                    ),
                  ),
                ),
              ],
            ),
          ),
        const SizedBox(height: 8),
        const Divider(height: 1, color: _stroke),
        SingleChildScrollView(
          scrollDirection: Axis.horizontal,
          child: Row(
            children: [
              for (final (i, l) in const [
                (0, 'Details'),
                (1, 'Documents'),
                (2, 'Supporting Files'),
                (3, 'Task History'),
              ])
                InkWell(
                  onTap: () => setState(() => _tab = i),
                  child: Container(
                    padding: const EdgeInsets.symmetric(
                      horizontal: 12,
                      vertical: 12,
                    ),
                    decoration: BoxDecoration(
                      border: Border(
                        bottom: BorderSide(
                          color: _tab == i
                              ? AppColors.brandBlue
                              : Colors.transparent,
                          width: 2.5,
                        ),
                      ),
                    ),
                    child: Text(
                      l,
                      style: TextStyle(
                        fontSize: 13.5,
                        color: _tab == i
                            ? AppColors.brandBlue
                            : AppColors.textSecondary,
                        fontWeight: _tab == i
                            ? FontWeight.w600
                            : FontWeight.w400,
                      ),
                    ),
                  ),
                ),
            ],
          ),
        ),
      ],
    ),
  );

  // ---------------------------------------------------------------- details

  Widget _card({String? title, Widget? action, required Widget child}) =>
      Container(
        margin: const EdgeInsets.only(bottom: 16),
        padding: const EdgeInsets.all(18),
        decoration: BoxDecoration(
          color: Colors.white,
          borderRadius: BorderRadius.circular(12),
          border: Border.all(color: _stroke),
        ),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            if (title != null) ...[
              Row(
                children: [
                  Expanded(
                    child: Text(
                      title,
                      style: const TextStyle(
                        fontSize: 16.5,
                        fontWeight: FontWeight.w600,
                      ),
                    ),
                  ),
                  ?action,
                ],
              ),
              const SizedBox(height: 10),
            ],
            child,
          ],
        ),
      );

  /// Message shown to the client in RKP Connect, e.g. which documents to send.
  Future<void> _editClientNote() async {
    final c = TextEditingController(text: t.clientNote);
    final v = await showDialog<String>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('Message for client'),
        content: SizedBox(
          width: 420,
          child: TextField(
            controller: c,
            autofocus: true,
            maxLines: 4,
            maxLength: 500,
            decoration: const InputDecoration(
              hintText: 'e.g. Please share your Form 16 and bank statement.',
              helperText: 'The client sees this in RKP Connect. Do not write fees or internal notes.',
              helperMaxLines: 2,
            ),
          ),
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(ctx),
            child: const Text('Cancel'),
          ),
          FilledButton(
            onPressed: () => Navigator.pop(ctx, c.text.trim()),
            child: const Text('Save'),
          ),
        ],
      ),
    );
    c.dispose();
    if (v == null || v == t.clientNote) return;
    await _save(
      {'clientNote': v},
      'Message for client saved',
      Pm.instance.event('Client Message', v.isEmpty ? 'Message removed' : v),
    );
  }

  Widget _pencil(String tip, VoidCallback onTap) => IconButton(
    tooltip: tip,
    visualDensity: VisualDensity.compact,
    icon: const Icon(Icons.edit, size: 17, color: AppColors.brandBlue),
    onPressed: onTap,
  );

  Widget _row(String label, String value, {Widget? edit, Color? color}) =>
      Padding(
        padding: const EdgeInsets.symmetric(vertical: 3),
        child: Row(
          children: [
            SizedBox(
              width: 150,
              child: Text(
                label,
                style: const TextStyle(
                  fontSize: 13,
                  color: AppColors.textSecondary,
                ),
              ),
            ),
            Flexible(
              child: Text(
                value.isEmpty ? '—' : value,
                style: TextStyle(fontSize: 13.5, color: color),
              ),
            ),
            ?edit,
          ],
        ),
      );

  Widget _details(bool wide) {
    final canDates = _may('due') && !locked;
    final canAssign = _may('assign') && !locked;
    final canTags = _may('tags') && !locked;
    final left = _card(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          TaskTimeline(t: t),
          const SizedBox(height: 16),
          _row(
            'Due date',
            dateLabel(t.dueDate) +
                (t.open && t.dueDate != null
                    ? ' · ${dueText(t.daysLeft)}'
                    : ''),
            color: t.overdue ? AppColors.alertRed : null,
            edit: canDates
                ? _pencil(
                    'Change due date',
                    () => _actions.changeDate([t], 'dueDate'),
                  )
                : null,
          ),
          _row(
            'Target date',
            t.targetDate == null ? '' : dateLabel(t.targetDate),
            edit: canDates
                ? _pencil(
                    'Change target date',
                    () => _actions.changeDate([t], 'targetDate'),
                  )
                : null,
          ),
          _row(
            'Created by',
            t.createdBy == 'auto'
                ? 'Recurring schedule'
                : (t.createdBy.isEmpty ? '' : Team.nameOf(t.createdBy)),
          ),
          _row('Created on', dateLabel(t.createdOn)),
          if (t.completedDate != null)
            _row('Completed on', dateLabel(t.completedDate)),
          _row('FY', t.fy),
          if (widget.me.can('task.billing'))
            _row(
              'Billable amount',
              t.fee == null
                  ? ''
                  : '₹ ${t.fee!.toStringAsFixed(0)}${t.billable ? '' : ' (not billable)'}',
            ),
          if (widget.me.can('task.billing') && t.billable) ...[
            SwitchListTile(
              contentPadding: EdgeInsets.zero,
              dense: true,
              title: const Text(
                'Fees received',
                style: TextStyle(fontSize: 13.5),
              ),
              subtitle: Text(
                t.feeReceived
                    ? 'Receipt details saved'
                    : 'Mark when payment is received',
                style: const TextStyle(fontSize: 12),
              ),
              value: t.feeReceived,
              onChanged: locked
                  ? null
                  : (received) async {
                      if (received) {
                        await _receiveFee();
                      } else {
                        await _save(
                          {
                            'feeReceived': false,
                            'feeReceiptDate': null,
                            'feeReceiptMode': '',
                          },
                          'Fee marked pending',
                          Pm.instance.event(
                            'Fee Receipt',
                            'Fee marked pending',
                          ),
                        );
                      }
                    },
            ),
            if (t.feeReceived) ...[
              _row('Receipt date', dateLabel(t.feeReceiptDate)),
              _row('Payment mode', t.feeReceiptMode),
              Align(
                alignment: Alignment.centerLeft,
                child: TextButton.icon(
                  onPressed: locked ? null : _receiveFee,
                  icon: const Icon(Icons.edit_outlined, size: 16),
                  label: const Text('Edit receipt details'),
                ),
              ),
            ],
          ],
          const SizedBox(height: 12),
          DropdownButtonFormField<String>(
            initialValue: t.clientStatus,
            decoration: const InputDecoration(
              labelText: 'Status shown to the client',
              helperText: 'This is what the client sees in RKP Connect.',
            ),
            items: [
              for (final s in clientStatuses)
                DropdownMenuItem(value: s, child: Text(clientStatusLabel(s))),
            ],
            onChanged: readOnly
                ? null
                : (v) => v == null || v == t.clientStatus
                      ? null
                      : _save(
                          {'clientStatus': v},
                          'Client status updated',
                          Pm.instance.event(
                            'Client Status',
                            'Client status updated from ${clientStatusLabel(t.clientStatus)} to ${clientStatusLabel(v)}',
                          ),
                        ),
          ),
          const SizedBox(height: 8),
          SwitchListTile(
            contentPadding: EdgeInsets.zero,
            dense: true,
            title: const Text(
              'Show this task in the client app',
              style: TextStyle(fontSize: 13.5),
            ),
            subtitle: const Text(
              'Client sees the name, period, dates, client status and message only.',
              style: TextStyle(fontSize: 12),
            ),
            value: t.clientVisible,
            onChanged: readOnly
                ? null
                : (v) => _save(
                    {'clientVisible': v},
                    v
                        ? 'Client can see this task'
                        : 'Task hidden from the client',
                    Pm.instance.event(
                      'Client View',
                      v
                          ? 'Task shown in the client app'
                          : 'Task hidden from the client app',
                    ),
                  ),
          ),
          _row(
            'Message for client',
            t.clientNote,
            edit: readOnly
                ? null
                : _pencil('Write a message for the client', _editClientNote),
          ),
          const Padding(
            padding: EdgeInsets.only(top: 2),
            child: Text(
              'When this task is shown in RKP Connect, status or message changes send the linked client an in-app and phone notification.',
              style: TextStyle(fontSize: 12, color: AppColors.textCaption),
            ),
          ),
          Align(
            alignment: Alignment.centerLeft,
            child: TextButton.icon(
              onPressed: () => setState(() => _tab = 1),
              icon: const Icon(Icons.attach_file, size: 18),
              label: const Text('Attach documents for the client'),
            ),
          ),
          const SizedBox(height: 16),
          _subHead(
            'Users',
            canAssign
                ? _pencil('Assign users', () => _actions.assign([t]))
                : null,
          ),
          Align(
            alignment: Alignment.centerLeft,
            child: t.assignees.isEmpty
                ? const Text(
                    'There are no users',
                    style: TextStyle(
                      fontSize: 13,
                      color: AppColors.textCaption,
                    ),
                  )
                : Wrap(
                    spacing: 10,
                    runSpacing: 6,
                    children: [
                      for (final u in t.assignees)
                        Chip(
                          avatar: CircleAvatar(
                            backgroundColor: AppColors.brandBlueSoft,
                            child: Text(
                              Team.nameOf(u).characters.first.toUpperCase(),
                              style: const TextStyle(fontSize: 11),
                            ),
                          ),
                          label: Text(
                            Team.nameOf(u),
                            style: const TextStyle(fontSize: 12.5),
                          ),
                          visualDensity: VisualDensity.compact,
                        ),
                    ],
                  ),
          ),
          const SizedBox(height: 14),
          _subHead(
            'Tags',
            canTags ? _pencil('Edit tags', () => _actions.editTags([t])) : null,
          ),
          Align(
            alignment: Alignment.centerLeft,
            child: t.tags.isEmpty
                ? const Text(
                    'There are no tags',
                    style: TextStyle(
                      fontSize: 13,
                      color: AppColors.textCaption,
                    ),
                  )
                : TagChips(t.tags),
          ),
        ],
      ),
    );
    final fields = _service?.customFields ?? const <CustomField>[];
    final right = <Widget>[
      _card(
        title: 'Checklist',
        action: readOnly
            ? null
            : IconButton(
                tooltip: 'Update Checklist',
                visualDensity: VisualDensity.compact,
                icon: const Icon(
                  Icons.edit,
                  size: 18,
                  color: AppColors.brandBlue,
                ),
                onPressed: _editChecklist,
              ),
        child: t.checklist.isEmpty
            ? Padding(
                padding: const EdgeInsets.symmetric(vertical: 12),
                child: Text(
                  locked ? 'There is no checklist for this task.' : 'There is no checklist yet. Tap the pencil to add steps.',
                  style: const TextStyle(
                    fontSize: 13,
                    color: AppColors.textCaption,
                  ),
                ),
              )
            : Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  ClipRRect(
                    borderRadius: BorderRadius.circular(6),
                    child: LinearProgressIndicator(
                      value: t.checklistDone / t.checklist.length,
                      minHeight: 8,
                      backgroundColor: const Color(0xFFE8ECF2),
                      color: AppColors.brandBlue,
                    ),
                  ),
                  Padding(
                    padding: const EdgeInsets.only(top: 4, bottom: 4),
                    child: Text(
                      '${t.checklistDone} of ${t.checklist.length} done',
                      style: const TextStyle(
                        fontSize: 12,
                        color: AppColors.textCaption,
                      ),
                    ),
                  ),
                  for (var i = 0; i < t.checklist.length; i++)
                    Container(
                      decoration: const BoxDecoration(
                        border: Border(bottom: BorderSide(color: _stroke)),
                      ),
                      child: CheckboxListTile(
                        contentPadding: EdgeInsets.zero,
                        controlAffinity: ListTileControlAffinity.leading,
                        dense: true,
                        value: t.checklist[i].done,
                        title: Text(
                          t.checklist[i].text,
                          style: const TextStyle(fontSize: 13.5),
                        ),
                        subtitle:
                            t.checklist[i].done && t.checklist[i].by.isNotEmpty
                            ? Row(
                                children: [
                                  CircleAvatar(
                                    radius: 8,
                                    backgroundColor: AppColors.brandBlueSoft,
                                    child: Text(
                                      Team.nameOf(t.checklist[i].by)
                                          .characters
                                          .first
                                          .toUpperCase(),
                                      style: const TextStyle(fontSize: 9),
                                    ),
                                  ),
                                  const SizedBox(width: 5),
                                  Flexible(
                                    child: Text(
                                      Team.nameOf(t.checklist[i].by),
                                      overflow: TextOverflow.ellipsis,
                                      style: const TextStyle(
                                        fontSize: 11.5,
                                        color: AppColors.textCaption,
                                      ),
                                    ),
                                  ),
                                  const SizedBox(width: 10),
                                  const Icon(
                                    Icons.schedule,
                                    size: 12,
                                    color: AppColors.textCaption,
                                  ),
                                  const SizedBox(width: 3),
                                  Text(
                                    dateLabel(t.checklist[i].at),
                                    style: const TextStyle(
                                      fontSize: 11.5,
                                      color: AppColors.textCaption,
                                    ),
                                  ),
                                ],
                              )
                            : null,
                        onChanged: readOnly
                            ? null
                            : (v) => _save({
                                'checklist': _toggle(t.checklist, i, v == true),
                              }),
                      ),
                    ),
                ],
              ),
      ),
      if (t.subtasks.isNotEmpty)
        _card(
          title: 'Subtasks',
          child: Column(
            children: [
              for (var i = 0; i < t.subtasks.length; i++)
                CheckboxListTile(
                  contentPadding: EdgeInsets.zero,
                  controlAffinity: ListTileControlAffinity.leading,
                  dense: true,
                  value: t.subtasks[i].done,
                  title: Text(
                    t.subtasks[i].text,
                    style: const TextStyle(fontSize: 13.5),
                  ),
                  onChanged: readOnly
                      ? null
                      : (v) => _save({
                          'subtasks': _toggle(t.subtasks, i, v == true),
                        }),
                ),
            ],
          ),
        ),
      if (fields.isNotEmpty)
        _card(
          title: 'Custom fields',
          child: Column(
            children: [
              for (final f in fields)
                Padding(
                  padding: const EdgeInsets.only(bottom: 10),
                  child: _customField(f),
                ),
              if (!locked)
                Align(
                  alignment: Alignment.centerRight,
                  child: FilledButton.tonal(
                    style: compactButton,
                    onPressed: () => _save({
                      'customValues': {
                        ...t.customValues,
                        for (final e in _custom.entries)
                          e.key: e.value.text.trim(),
                      },
                    }, 'Details saved'),
                    child: const Text('Save details'),
                  ),
                ),
            ],
          ),
        ),
      _card(
        title: 'Internal note',
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            TextField(
              controller: _note,
              readOnly: locked,
              maxLines: 4,
              decoration: const InputDecoration(
                hintText: 'Office only. Never shown to the client.',
              ),
            ),
            if (!locked) ...[
              const SizedBox(height: 8),
              Align(
                alignment: Alignment.centerRight,
                child: FilledButton.tonal(
                  style: compactButton,
                  onPressed: readOnly
                      ? null
                      : () => _save({'note': _note.text.trim()}, 'Note saved'),
                  child: const Text('Save note'),
                ),
              ),
            ],
          ],
        ),
      ),
    ];
    if (!wide)
      return Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [left, ...right],
      );
    return Row(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Expanded(child: left),
        const SizedBox(width: 16),
        Expanded(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: right,
          ),
        ),
      ],
    );
  }

  Widget _subHead(String title, Widget? action) => Container(
    padding: const EdgeInsets.only(bottom: 6),
    margin: const EdgeInsets.only(bottom: 8),
    decoration: const BoxDecoration(
      border: Border(bottom: BorderSide(color: _stroke)),
    ),
    child: Row(
      children: [
        Expanded(
          child: Text(
            title,
            style: const TextStyle(fontSize: 15, fontWeight: FontWeight.w600),
          ),
        ),
        ?action,
      ],
    ),
  );

  Widget _customField(CustomField f) {
    final c = _custom.putIfAbsent(
      f.name,
      () => TextEditingController(text: t.customValues[f.name] ?? ''),
    );
    if (f.type == 'select' && f.options.isNotEmpty) {
      return DropdownButtonFormField<String>(
        initialValue: f.options.contains(c.text) ? c.text : null,
        decoration: InputDecoration(labelText: f.name),
        items: [
          for (final o in f.options) DropdownMenuItem(value: o, child: Text(o)),
        ],
        onChanged: locked ? null : (v) => c.text = v ?? '',
      );
    }
    return TextField(
      controller: c,
      readOnly: locked,
      keyboardType: f.type == 'number' ? TextInputType.number : null,
      decoration: InputDecoration(
        labelText: f.name,
        hintText: f.type == 'date' ? 'DD-MM-YYYY' : null,
      ),
    );
  }

  // ---------------------------------------------------------------- other tabs

  Widget _documents() => _card(
    title: 'Documents',
    child: StreamBuilder<Client?>(
      stream: _docsClient,
      builder: (context, s) => s.data == null
          ? const Text(
              'Documents show here once the client record loads.',
              style: TextStyle(fontSize: 13),
            )
          : ClientDocs(c: s.data!, me: widget.me, task: t, shrink: true),
    ),
  );

  Widget _supporting() {
    final files = _service?.supportingFiles ?? const <SupportingFile>[];
    return _card(
      title: 'Supporting Files',
      child: files.isEmpty
          ? const Text(
              'No supporting files for this service. Admin can add them in Services.',
              style: TextStyle(fontSize: 13, color: AppColors.textCaption),
            )
          : Column(
              children: [
                for (final f in files)
                  ListTile(
                    contentPadding: EdgeInsets.zero,
                    leading: const Icon(Icons.link, color: AppColors.brandBlue),
                    title: Text(f.name),
                    subtitle: Text(
                      f.url,
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                    ),
                    onTap: () {
                      final u = Uri.tryParse(f.url);
                      if (u != null)
                        launchUrl(u, mode: LaunchMode.externalApplication);
                    },
                  ),
              ],
            ),
    );
  }

  Widget _history(bool wide) {
    String when(DateTime d) {
      final h = d.hour % 12 == 0 ? 12 : d.hour % 12;
      return '${d.day.toString().padLeft(2, '0')}-${d.month.toString().padLeft(2, '0')}-${d.year} '
          '${h.toString().padLeft(2, '0')}:${d.minute.toString().padLeft(2, '0')} ${d.hour < 12 ? 'AM' : 'PM'}';
    }

    const head = TextStyle(
      fontSize: 11.5,
      fontWeight: FontWeight.w600,
      color: AppColors.textSecondary,
      letterSpacing: 0.3,
    );
    final events = t.history;
    return _card(
      child: events.isEmpty
          ? const Text(
              'No history yet. Changes made from now on are listed here.',
              style: TextStyle(fontSize: 13),
            )
          : Column(
              children: [
                if (wide)
                  const Padding(
                    padding: EdgeInsets.only(bottom: 8),
                    child: Row(
                      children: [
                        Expanded(flex: 3, child: Text('ACTIVITY', style: head)),
                        Expanded(flex: 5, child: Text('DETAIL', style: head)),
                        Expanded(flex: 3, child: Text('USER', style: head)),
                        Expanded(
                          flex: 3,
                          child: Text('DATE & TIME', style: head),
                        ),
                      ],
                    ),
                  ),
                for (final e in events)
                  Container(
                    padding: const EdgeInsets.symmetric(vertical: 10),
                    decoration: const BoxDecoration(
                      border: Border(top: BorderSide(color: _stroke)),
                    ),
                    child: wide
                        ? Row(
                            children: [
                              Expanded(
                                flex: 3,
                                child: Text(
                                  e.activity,
                                  style: const TextStyle(fontSize: 13),
                                ),
                              ),
                              Expanded(
                                flex: 5,
                                child: Text(
                                  e.detail,
                                  style: const TextStyle(fontSize: 13),
                                ),
                              ),
                              Expanded(
                                flex: 3,
                                child: Text(
                                  Team.nameOf(e.by),
                                  style: const TextStyle(fontSize: 13),
                                ),
                              ),
                              Expanded(
                                flex: 3,
                                child: Text(
                                  when(e.at),
                                  style: const TextStyle(fontSize: 13),
                                ),
                              ),
                            ],
                          )
                        : Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              Text(
                                e.detail,
                                style: const TextStyle(fontSize: 13.5),
                              ),
                              Text(
                                '${e.activity} · ${Team.nameOf(e.by)} · ${when(e.at)}',
                                style: const TextStyle(
                                  fontSize: 12,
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

  @override
  Widget build(BuildContext context) => LayoutBuilder(
    builder: (context, box) {
      final wide = box.maxWidth >= 900;
      return ListView(
        padding: const EdgeInsets.only(bottom: 24),
        children: [
          _breadcrumb(),
          _header(),
          const SizedBox(height: 16),
          Padding(
            padding: const EdgeInsets.symmetric(horizontal: 16),
            child: switch (_tab) {
              1 => _documents(),
              2 => _supporting(),
              3 => _history(wide),
              _ => _details(wide),
            },
          ),
        ],
      );
    },
  );
}

/// Coloured status line: Created, In Progress, (Hold), Completed with the
/// date each was reached.
class TaskTimeline extends StatelessWidget {
  const TaskTimeline({super.key, required this.t});
  final PmTask t;

  @override
  Widget build(BuildContext context) {
    const order = {'pending': 0, 'in_progress': 1, 'hold': 2, 'completed': 3};
    final cur = order[t.status] ?? 0;
    final showHold = t.status == 'hold' || t.enteredOn('hold') != null;
    final stages = <(String, String, int, DateTime?, Color)>[
      ('created', 'Created', 0, t.createdOn, const Color(0xFF2E9E5B)),
      (
        'in_progress',
        'In Progress',
        1,
        t.enteredOn('in_progress'),
        taskStatusColor('in_progress'),
      ),
      if (showHold)
        ('hold', 'Hold', 2, t.enteredOn('hold'), taskStatusColor('hold')),
      (
        'completed',
        'Completed',
        3,
        t.status == 'completed'
            ? (t.completedDate ?? t.enteredOn('completed'))
            : null,
        taskStatusColor('completed'),
      ),
    ];
    bool reached(int i) =>
        stages[i].$3 <= cur && (stages[i].$1 != 'hold' || cur >= 2);
    String d(DateTime? x) => x == null
        ? ''
        : '${x.day.toString().padLeft(2, '0')}-${x.month.toString().padLeft(2, '0')}-${x.year}';
    return Row(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        for (var i = 0; i < stages.length; i++)
          Expanded(
            child: Column(
              children: [
                SizedBox(
                  height: 16,
                  child: Row(
                    children: [
                      Expanded(
                        child: i == 0
                            ? const SizedBox()
                            : Container(
                                height: 2,
                                color: reached(i)
                                    ? stages[i].$5
                                    : const Color(0xFFC9CED8),
                              ),
                      ),
                      Container(
                        width: 14,
                        height: 14,
                        decoration: BoxDecoration(
                          shape: BoxShape.circle,
                          color: reached(i)
                              ? stages[i].$5
                              : const Color(0xFF8A94A6),
                        ),
                      ),
                      Expanded(
                        child: i == stages.length - 1
                            ? const SizedBox()
                            : Container(
                                height: 2,
                                color: reached(i + 1)
                                    ? stages[i + 1].$5
                                    : const Color(0xFFC9CED8),
                              ),
                      ),
                    ],
                  ),
                ),
                const SizedBox(height: 8),
                Text(
                  stages[i].$2,
                  textAlign: TextAlign.center,
                  style: TextStyle(
                    fontSize: 12.5,
                    color: reached(i) ? stages[i].$5 : AppColors.textSecondary,
                  ),
                ),
                if (reached(i) && stages[i].$4 != null)
                  Text(
                    d(stages[i].$4),
                    style: const TextStyle(
                      fontSize: 11,
                      color: AppColors.textCaption,
                    ),
                  ),
              ],
            ),
          ),
      ],
    );
  }
}

/// "Update Checklist" (Practive): drag to reorder, rename, delete, Add Step.
/// Ticks (who and when) stay with a step while it is renamed or moved.
class ChecklistDialog extends StatefulWidget {
  const ChecklistDialog({super.key, required this.items});
  final List<CheckItem> items;

  @override
  State<ChecklistDialog> createState() => _ChecklistDialogState();
}

class _ChecklistDialogState extends State<ChecklistDialog> {
  late final List<(CheckItem, TextEditingController, Key)> _rows = [
    for (final (i, c) in widget.items.indexed)
      (c, TextEditingController(text: c.text), ValueKey('s$i')),
  ];
  int _next = 1000;

  @override
  void dispose() {
    for (final r in _rows) {
      r.$2.dispose();
    }
    super.dispose();
  }

  void _add() => setState(
    () => _rows.add((
      const CheckItem(''),
      TextEditingController(),
      ValueKey('s${_next++}'),
    )),
  );

  @override
  Widget build(BuildContext context) => AlertDialog(
    titlePadding: const EdgeInsets.fromLTRB(20, 14, 8, 8),
    title: Row(
      children: [
        const Expanded(child: Text('Update Checklist')),
        IconButton(
          tooltip: 'Close',
          icon: const Icon(Icons.close),
          onPressed: () => Navigator.pop(context),
        ),
      ],
    ),
    content: SizedBox(
      width: 460,
      height: (_rows.length * 66.0 + 70).clamp(140.0, 460.0),
      child: Column(
        children: [
          Expanded(
            child: ReorderableListView.builder(
              buildDefaultDragHandles: false,
              itemCount: _rows.length,
              onReorderItem: (a, b) =>
                  setState(() => _rows.insert(b, _rows.removeAt(a))),
              itemBuilder: (context, i) {
                final r = _rows[i];
                return Container(
                  key: r.$3,
                  margin: const EdgeInsets.only(bottom: 8),
                  padding: const EdgeInsets.symmetric(
                    horizontal: 6,
                    vertical: 6,
                  ),
                  decoration: BoxDecoration(
                    color: const Color(0xFFF4F6FA),
                    borderRadius: BorderRadius.circular(8),
                  ),
                  child: Row(
                    children: [
                      ReorderableDragStartListener(
                        index: i,
                        child: const Padding(
                          padding: EdgeInsets.all(6),
                          child: Icon(
                            Icons.drag_handle,
                            color: AppColors.textSecondary,
                          ),
                        ),
                      ),
                      Expanded(
                        child: TextField(
                          controller: r.$2,
                          autofocus: r.$1.text.isEmpty && i == _rows.length - 1,
                          style: const TextStyle(fontSize: 14),
                          decoration: const InputDecoration(
                            isDense: true,
                            hintText: 'Step name',
                            fillColor: Colors.white,
                            filled: true,
                          ),
                        ),
                      ),
                      const SizedBox(width: 6),
                      IconButton(
                        tooltip: 'Delete step',
                        style: IconButton.styleFrom(
                          backgroundColor: const Color(0xFFFDECEC),
                        ),
                        icon: const Icon(
                          Icons.delete_outline,
                          size: 18,
                          color: AppColors.alertRed,
                        ),
                        onPressed: () =>
                            setState(() => _rows.removeAt(i).$2.dispose()),
                      ),
                    ],
                  ),
                );
              },
            ),
          ),
          TextButton.icon(
            style: TextButton.styleFrom(
              backgroundColor: const Color(0xFFEAF7EF),
              foregroundColor: const Color(0xFF2E9E5B),
            ),
            onPressed: _add,
            icon: const Icon(Icons.add, size: 18),
            label: const Text('Add Step'),
          ),
        ],
      ),
    ),
    actionsAlignment: MainAxisAlignment.start,
    actions: [
      FilledButton(
        style: compactButton,
        onPressed: () => Navigator.pop(context, [
          for (final r in _rows)
            if (r.$2.text.trim().isNotEmpty)
              CheckItem(
                r.$2.text.trim(),
                done: r.$1.done,
                by: r.$1.by,
                at: r.$1.at,
              ),
        ]),
        child: const Text('Save'),
      ),
      TextButton(
        onPressed: () => Navigator.pop(context),
        child: const Text('Cancel'),
      ),
    ],
  );
}
