import 'dart:async';

import 'package:material_ui/material_ui.dart';

import '../app/theme.dart';
import '../data/models.dart';
import '../data/pm_models.dart';
import '../data/repo.dart';
import 'common.dart';

/// Small building blocks shared by the practice-management screens.

/// One live copy of the office team for name lookups in long lists.
class Team {
  Team._();
  static final users = ValueNotifier<List<OfficeUser>>(const []);
  static StreamSubscription<List<OfficeUser>>? _sub;
  static void start() => _sub ??= Repo.instance.staff().listen((l) => users.value = l, onError: (_) {});
  static String nameOf(String email) => users.value.where((u) => u.email == email).firstOrNull?.name ?? email.split('@').first;
}

String dateLabel(DateTime? d) {
  if (d == null) return '—';
  const m = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
  return '${d.day.toString().padLeft(2, '0')} ${m[d.month - 1]} ${d.year}';
}

/// "Due today", "Due in 3 days", "5 days overdue".
String dueText(int? days) {
  if (days == null) return 'No due date';
  if (days == 0) return 'Due today';
  if (days == 1) return 'Due tomorrow';
  if (days > 1) return 'Due in $days days';
  return days == -1 ? '1 day overdue' : '${-days} days overdue';
}

Color dueColor(int? days, {bool open = true}) {
  if (!open || days == null) return AppColors.textSecondary;
  if (days < 0) return AppColors.alertRed;
  if (days <= 2) return AppColors.brandOrange;
  return AppColors.textSecondary;
}

/// A tappable date with a calendar picker. [onChanged] gets null on Clear.
class DateField extends StatelessWidget {
  const DateField({super.key, required this.label, required this.value, required this.onChanged, this.clearable = true});
  final String label;
  final DateTime? value;
  final ValueChanged<DateTime?> onChanged;
  final bool clearable;

  @override
  Widget build(BuildContext context) => InkWell(
    borderRadius: BorderRadius.circular(12),
    onTap: () async {
      final now = DateTime.now();
      final d = await showDatePicker(
        context: context,
        initialDate: value ?? now,
        firstDate: DateTime(now.year - 10),
        lastDate: DateTime(now.year + 15),
      );
      if (d != null) onChanged(d);
    },
    child: InputDecorator(
      decoration: InputDecoration(
        labelText: label,
        suffixIcon: value != null && clearable
            ? IconButton(tooltip: 'Clear', icon: const Icon(Icons.close, size: 18), onPressed: () => onChanged(null))
            : const Icon(Icons.event_outlined),
      ),
      child: Text(dateLabel(value)),
    ),
  );
}

/// Choose one or more office users (active only).
class StaffPicker extends StatelessWidget {
  const StaffPicker({super.key, required this.selected, required this.onChanged, this.label = 'Assigned team members'});
  final List<String> selected;
  final ValueChanged<List<String>> onChanged;
  final String label;

  @override
  Widget build(BuildContext context) => StreamBuilder<List<OfficeUser>>(
    stream: Repo.instance.staff(),
    builder: (context, s) {
      final team = (s.data ?? const <OfficeUser>[]).where((u) => u.active || selected.contains(u.email)).toList();
      String nameOf(String e) => team.where((u) => u.email == e).firstOrNull?.name ?? e;
      return InputDecorator(
        decoration: InputDecoration(labelText: label),
        child: Wrap(
          spacing: 6,
          runSpacing: 6,
          crossAxisAlignment: WrapCrossAlignment.center,
          children: [
            for (final e in selected) InputChip(label: Text(nameOf(e)), onDeleted: () => onChanged([...selected]..remove(e))),
            PopupMenuButton<String>(
              tooltip: 'Add user',
              onSelected: (e) => onChanged([...selected, e]),
              itemBuilder: (_) => [
                for (final u in team.where((u) => !selected.contains(u.email)))
                  PopupMenuItem(value: u.email, child: Text('${u.name}${u.isAdmin ? ' (Admin)' : ''}')),
              ],
              child: const Padding(
                padding: EdgeInsets.symmetric(horizontal: 6, vertical: 4),
                child: Row(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    Icon(Icons.add, size: 18, color: AppColors.brandBlue),
                    SizedBox(width: 4),
                    Text(
                      'Add',
                      style: TextStyle(color: AppColors.brandBlue, fontWeight: FontWeight.w600),
                    ),
                  ],
                ),
              ),
            ),
          ],
        ),
      );
    },
  );
}

/// Names for a list of office emails (falls back to the email).
class StaffNames extends StatelessWidget {
  const StaffNames(this.emails, {super.key, this.style});
  final List<String> emails;
  final TextStyle? style;

  @override
  Widget build(BuildContext context) {
    Team.start();
    return ValueListenableBuilder<List<OfficeUser>>(
      valueListenable: Team.users,
      builder: (context, _, _) => Text(
        emails.isEmpty ? 'Unassigned' : emails.map(Team.nameOf).join(', '),
        style: style,
        maxLines: 1,
        overflow: TextOverflow.ellipsis,
      ),
    );
  }
}

/// One-line task row used in lists.
class TaskTile extends StatelessWidget {
  const TaskTile({super.key, required this.t, required this.onTap, this.showClient = true});
  final PmTask t;
  final VoidCallback onTap;
  final bool showClient;

  @override
  Widget build(BuildContext context) {
    final days = t.daysLeft;
    return AppCard(
      padding: const EdgeInsets.fromLTRB(14, 12, 14, 12),
      onTap: onTap,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Expanded(
                child: Text(
                  showClient ? t.clientName : t.name,
                  style: const TextStyle(fontWeight: FontWeight.w700, color: AppColors.brandBlue),
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                ),
              ),
              const SizedBox(width: 8),
              StatusBadge(label: taskStatusLabel(t.status), accent: taskStatusAccent(t.status)),
            ],
          ),
          const SizedBox(height: 4),
          Text(
            [if (showClient) t.name, if (t.periodLabel.isNotEmpty) t.periodLabel].join(' · '),
            style: const TextStyle(fontSize: 13.5, color: AppColors.textPrimary),
            maxLines: 1,
            overflow: TextOverflow.ellipsis,
          ),
          const SizedBox(height: 4),
          Row(
            children: [
              Icon(Icons.event_outlined, size: 15, color: dueColor(days, open: t.open)),
              const SizedBox(width: 4),
              Text(
                t.open ? '${dateLabel(t.dueDate)} · ${dueText(days)}' : 'Completed ${dateLabel(t.completedDate)}',
                style: TextStyle(fontSize: 12.5, color: dueColor(days, open: t.open)),
              ),
              if (t.checklist.isNotEmpty) ...[
                const SizedBox(width: 10),
                const Icon(Icons.checklist, size: 15, color: AppColors.textCaption),
                const SizedBox(width: 3),
                Text('${t.checklistDone}/${t.checklist.length}', style: const TextStyle(fontSize: 12.5, color: AppColors.textCaption)),
              ],
              const Spacer(),
              const Icon(Icons.person_outline, size: 15, color: AppColors.textCaption),
              const SizedBox(width: 3),
              Flexible(
                child: StaffNames(t.assignees, style: const TextStyle(fontSize: 12.5, color: AppColors.textSecondary)),
              ),
            ],
          ),
        ],
      ),
    );
  }
}

/// Buttons in rows: the app theme makes buttons full width, which squeezes
/// text next to them. Use this style for a button inside a Row.
const compactButton = ButtonStyle(minimumSize: WidgetStatePropertyAll(Size(0, 40)));
