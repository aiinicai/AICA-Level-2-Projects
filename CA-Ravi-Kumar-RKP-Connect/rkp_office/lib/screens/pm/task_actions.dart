import 'package:material_ui/material_ui.dart';

import '../../app/theme.dart';
import '../../data/models.dart';
import '../../data/pm_models.dart';
import '../../data/pm_repo.dart';
import '../../widgets/pm_widgets.dart';
import '../../widgets/toast.dart';

/// Task actions used by the row menu, the bulk bar and the task page, so
/// they behave the same everywhere. Verified tasks are skipped (locked)
/// except by Verify / Un-verify.
class TaskActions {
  TaskActions(this.context, this.me);
  final BuildContext context;
  final OfficeUser me;

  bool get admin => me.isAdmin;

  /// Permission behind each action (status is always allowed on one's own
  /// tasks; Edit tasks allows it on others).
  static const actionPerm = {
    'status': 'task.edit',
    'due': 'task.dates',
    'target': 'task.dates',
    'tags': 'task.edit',
    'assign': 'task.assign',
    'verify': 'task.verify',
    'unverify': 'task.verify',
    'delete': 'task.delete',
  };

  bool mine(PmTask t) => t.assignees.contains(me.email);

  /// May I do [action] on [t]?
  bool allowed(String action, PmTask t) {
    if (action == 'status' && mine(t)) return true;
    final p = actionPerm[action];
    return p != null && me.canOn(p, mine(t));
  }

  /// Actions to offer in the bulk bar (at least some tasks may allow them).
  Set<String> get offered => {
    for (final e in actionPerm.entries)
      if (e.key == 'status' || me.can(e.value)) e.key,
  };

  Future<void> _run(List<PmTask> tasks, Future<void> Function(PmTask t) f, String done, {bool allowVerified = false}) async {
    final toast = Toaster.of(context);
    final work = allowVerified ? tasks : tasks.where((t) => !t.verified).toList();
    final skipped = tasks.length - work.length;
    if (work.isEmpty) {
      toast.show(
        tasks.length == 1
            ? 'This task is verified. An Admin must un-verify it first.'
            : 'These tasks are verified. An Admin must un-verify them first.',
        error: true,
      );
      return;
    }
    var failed = 0;
    for (final t in work) {
      try {
        await f(t);
      } catch (_) {
        failed++;
      }
    }
    final ok = work.length - failed;
    final parts = <String>[
      if (ok > 0) work.length == 1 ? done : '$done ($ok tasks)',
      if (skipped > 0) '$skipped verified task${skipped == 1 ? '' : 's'} skipped',
      if (failed > 0) 'Could not change $failed',
    ];
    toast.show(parts.join('. '), error: ok == 0);
  }

  /// Practive colours in a small picker.
  Future<void> changeStatus(List<PmTask> tasks, {Map<String, Service> services = const {}}) async {
    final s = await showDialog<String>(
      context: context,
      builder: (d) => SimpleDialog(
        title: const Text('Change status'),
        children: [
          for (final st in taskStatuses)
            SimpleDialogOption(
              onPressed: () => Navigator.pop(d, st),
              child: Row(
                children: [
                  Icon(Icons.circle, size: 12, color: taskStatusColor(st)),
                  const SizedBox(width: 10),
                  Text(taskStatusLabel(st)),
                ],
              ),
            ),
        ],
      ),
    );
    if (s == null || !context.mounted) return;
    var blocked = 0;
    final list = <PmTask>[];
    for (final t in tasks) {
      final needs = s == 'completed' && (services[t.serviceId]?.checklistRequired ?? false) && t.checklistDone < t.checklist.length;
      needs ? blocked++ : list.add(t);
    }
    if (blocked > 0) {
      showToast(context, '$blocked task${blocked == 1 ? '' : 's'} need every checklist step ticked before completing.', error: true);
      if (list.isEmpty) return;
    }
    await _run(list, (t) => Pm.instance.setTaskStatus(t, s), 'Status updated');
  }

  Future<void> changeDate(List<PmTask> tasks, String field) async {
    final first = tasks.length == 1 ? (field == 'dueDate' ? tasks.first.dueDate : tasks.first.targetDate) : null;
    final d = await showDatePicker(
      context: context,
      initialDate: first ?? DateTime.now(),
      firstDate: DateTime(2015),
      lastDate: DateTime(2040),
      helpText: field == 'dueDate' ? 'Due date' : 'Target date',
    );
    if (d == null || !context.mounted) return;
    await _run(tasks, (t) => Pm.instance.setTaskDate(t, field, d), field == 'dueDate' ? 'Due date changed' : 'Target date changed');
  }

  Future<void> editTags(List<PmTask> tasks, {List<String> known = const []}) async {
    final start = tasks.length == 1 ? tasks.first.tags : const <String>[];
    final tags = await showDialog<List<String>>(
      context: context,
      builder: (d) => _TagsDialog(start: start, known: known),
    );
    if (tags == null || !context.mounted) return;
    await _run(tasks, (t) => Pm.instance.setTaskTags(t, tags), 'Tags updated');
  }

  Future<void> assign(List<PmTask> tasks) async {
    var picked = tasks.length == 1 ? [...tasks.first.assignees] : <String>[];
    final ok = await showDialog<bool>(
      context: context,
      builder: (d) => StatefulBuilder(
        builder: (d, set) => AlertDialog(
          title: const Text('Assign team members'),
          content: SizedBox(
            width: 420,
            child: StaffPicker(selected: picked, onChanged: (v) => set(() => picked = v)),
          ),
          actions: [
            TextButton(onPressed: () => Navigator.pop(d, false), child: const Text('Cancel')),
            FilledButton(onPressed: () => Navigator.pop(d, true), child: const Text('Save')),
          ],
        ),
      ),
    );
    if (ok != true || !context.mounted) return;
    await _run(tasks, (t) => Pm.instance.setTaskAssignees(t, picked), 'Team members assigned');
  }

  Future<void> verify(List<PmTask> tasks, bool v) async {
    var list = tasks.where((t) => t.verified != v).toList();
    if (list.isEmpty) {
      showToast(context, v ? 'Already verified' : 'Not verified');
      return;
    }
    if (v) {
      final notDone = list.where((t) => t.status != 'completed').length;
      list = list.where((t) => t.status == 'completed').toList();
      if (notDone > 0) {
        showToast(
          context,
          list.isEmpty
              ? 'Only a Completed task can be verified.'
              : '$notDone task${notDone == 1 ? ' is' : 's are'} not Completed and cannot be verified.',
          error: true,
        );
        if (list.isEmpty) return;
      }
    }
    await _run(list, (t) => Pm.instance.setVerified(t, v), v ? 'Task verified' : 'Task un-verified', allowVerified: true);
  }

  Future<bool> delete(List<PmTask> tasks) async {
    final ok = await showDialog<bool>(
      context: context,
      builder: (d) => AlertDialog(
        title: Text(tasks.length == 1 ? 'Delete this task?' : 'Delete ${tasks.length} tasks?'),
        content: const Text(
          'The task, its checklist and notes are removed. Documents stay with the client. Verified tasks are not deleted.',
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
    if (ok != true || !context.mounted) return false;
    await _run(tasks, (t) => Pm.instance.deleteTask(t.id), 'Task deleted');
    return true;
  }

  /// Items for a row's "⋮" menu (Practive order).
  List<PopupMenuEntry<String>> menuItems(PmTask t) => [
    if (allowed('status', t)) const PopupMenuItem(value: 'status', child: Text('Change Status')),
    if (allowed('due', t)) ...[
      const PopupMenuItem(value: 'due', child: Text('Change Due Date')),
      const PopupMenuItem(value: 'target', child: Text('Change Target Date')),
    ],
    if (allowed('tags', t)) const PopupMenuItem(value: 'tags', child: Text('Edit Tags')),
    if (allowed('assign', t)) const PopupMenuItem(value: 'assign', child: Text('Assign Users')),
    if (allowed('verify', t))
      PopupMenuItem(
        value: t.verified ? 'unverify' : 'verify',
        enabled: t.verified || t.status == 'completed',
        child: Text(t.verified ? 'Un-verify' : 'Verify'),
      ),
    if (allowed('delete', t))
      PopupMenuItem(
        value: 'delete',
        enabled: !t.verified,
        child: const Text('Delete', style: TextStyle(color: AppColors.alertRed)),
      ),
  ];

  Future<void> handle(String action, List<PmTask> tasks, {Map<String, Service> services = const {}, List<String> knownTags = const []}) {
    final ok = tasks.where((t) => allowed(action, t)).toList();
    if (ok.length < tasks.length) {
      final n = tasks.length - ok.length;
      showToast(
        context,
        '$n task${n == 1 ? '' : 's'} skipped: your role does not allow this on ${n == 1 ? 'it' : 'them'}.',
        error: ok.isEmpty,
      );
      if (ok.isEmpty) return Future.value();
    }
    return _handle(action, ok, services: services, knownTags: knownTags);
  }

  Future<void> _handle(String action, List<PmTask> tasks, {Map<String, Service> services = const {}, List<String> knownTags = const []}) =>
      switch (action) {
        'status' => changeStatus(tasks, services: services),
        'due' => changeDate(tasks, 'dueDate'),
        'target' => changeDate(tasks, 'targetDate'),
        'tags' => editTags(tasks, known: knownTags),
        'assign' => assign(tasks),
        'verify' => verify(tasks, true),
        'unverify' => verify(tasks, false),
        'delete' => delete(tasks),
        _ => Future.value(),
      };
}

class _TagsDialog extends StatefulWidget {
  const _TagsDialog({required this.start, required this.known});
  final List<String> start, known;
  @override
  State<_TagsDialog> createState() => _TagsDialogState();
}

class _TagsDialogState extends State<_TagsDialog> {
  late final _tags = [...widget.start];
  final _c = TextEditingController();

  @override
  void dispose() {
    _c.dispose();
    super.dispose();
  }

  void _add(String v) {
    final t = v.trim();
    if (t.isEmpty) return;
    setState(() {
      if (!_tags.any((e) => e.toLowerCase() == t.toLowerCase())) _tags.add(t);
      _c.clear();
    });
  }

  @override
  Widget build(BuildContext context) {
    final suggestions = widget.known.where((k) => !_tags.contains(k)).take(12).toList();
    return AlertDialog(
      title: const Text('Edit tags'),
      content: SizedBox(
        width: 420,
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Wrap(
              spacing: 6,
              runSpacing: 6,
              children: [for (final t in _tags) InputChip(label: Text(t), onDeleted: () => setState(() => _tags.remove(t)))],
            ),
            const SizedBox(height: 8),
            TextField(
              controller: _c,
              decoration: const InputDecoration(hintText: 'Type a tag and press Enter'),
              onSubmitted: _add,
            ),
            if (suggestions.isNotEmpty) ...[
              const SizedBox(height: 10),
              const Text('Used before', style: TextStyle(fontSize: 12, color: AppColors.textCaption)),
              const SizedBox(height: 4),
              Wrap(
                spacing: 6,
                runSpacing: 6,
                children: [for (final k in suggestions) ActionChip(label: Text(k), onPressed: () => _add(k))],
              ),
            ],
          ],
        ),
      ),
      actions: [
        TextButton(onPressed: () => Navigator.pop(context), child: const Text('Cancel')),
        FilledButton(
          onPressed: () {
            _add(_c.text);
            Navigator.pop(context, _tags);
          },
          child: const Text('Save'),
        ),
      ],
    );
  }
}

/// Coloured status pill (Pending amber, In Progress blue, Hold red,
/// Completed green).
class TaskStatusPill extends StatelessWidget {
  const TaskStatusPill(this.status, {super.key, this.big = false});
  final String status;
  final bool big;

  @override
  Widget build(BuildContext context) {
    final c = taskStatusColor(status);
    return Container(
      padding: EdgeInsets.symmetric(horizontal: big ? 12 : 8, vertical: big ? 7 : 3),
      decoration: BoxDecoration(color: c.withValues(alpha: 0.13), borderRadius: BorderRadius.circular(big ? 8 : 5)),
      child: Text(
        taskStatusLabel(status),
        style: TextStyle(fontSize: big ? 14 : 11.5, fontWeight: FontWeight.w600, color: c),
      ),
    );
  }
}

/// Green tick shown for a verified task, with "Verified on (date)".
class VerifiedMark extends StatelessWidget {
  const VerifiedMark(this.t, {super.key, this.size = 16});
  final PmTask t;
  final double size;

  @override
  Widget build(BuildContext context) => Tooltip(
    message: 'Verified on ${dateLabel(t.verifiedAt)}${t.verifiedBy.isEmpty ? '' : ' by ${Team.nameOf(t.verifiedBy)}'}',
    child: Icon(Icons.verified, size: size, color: const Color(0xFF2E9E5B)),
  );
}
