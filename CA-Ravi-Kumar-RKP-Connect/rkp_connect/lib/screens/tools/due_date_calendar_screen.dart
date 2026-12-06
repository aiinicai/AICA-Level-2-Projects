import 'package:intl/intl.dart';
import 'package:material_ui/material_ui.dart';

import '../../app/theme.dart';
import '../../data/models.dart';
import '../../data/repository.dart';
import '../../widgets/common.dart';
import '../services_screen.dart' show FilterPill;
import '../../app/format.dart';
import '../../app/lang.dart';
import '../account/profile_screen.dart' show DueReminderCard;
import '../../app/assets.dart';

/// Spec 11.3 #3: month grid + filter + list. Data: assets/data/due_dates.json.
class DueDateCalendarScreen extends StatefulWidget {
  const DueDateCalendarScreen({super.key});
  @override
  State<DueDateCalendarScreen> createState() => _DueDateCalendarScreenState();
}

class _DueDateCalendarScreenState extends State<DueDateCalendarScreen> {
  static const _filters = ['All', 'GST', 'TDS', 'Income Tax', 'ROC'];
  late DateTime _month = DateTime(todayDate().year, todayDate().month);
  String _filter = 'All';
  int? _selectedDay;

  void _shiftMonth(int delta) => setState(() {
    _month = DateTime(_month.year, _month.month + delta);
    _selectedDay = null;
  });

  @override
  Widget build(BuildContext context) {
    return InnerScaffold(
      title: 'Due Date Calendar',
      actions: [
        IconButton(
          tooltip: tr('Go to this month'),
          icon: const Icon(Icons.calendar_today_outlined, size: 22),
          onPressed: () => setState(() {
            _month = DateTime(todayDate().year, todayDate().month);
            _selectedDay = null;
          }),
        ),
      ],
      body: FutureBuilder<List<DueDate>>(
        future: Repo.instance.dueDates(),
        builder: (context, snap) {
          final all = snap.data;
          if (all == null) return const Center(child: CircularProgressIndicator());
          final today = todayDate();
          final filtered = all.where((d) => _filter == 'All' || d.category == _filter).toList();
          final inMonth = filtered.where((d) => d.date.year == _month.year && d.date.month == _month.month).toList();
          final next = filtered.where((d) => !d.date.isBefore(today)).firstOrNull;
          final byDay = <int, List<DueDate>>{};
          for (final d in inMonth) {
            byDay.putIfAbsent(d.date.day, () => []).add(d);
          }
          final listItems = _selectedDay == null ? inMonth : (byDay[_selectedDay] ?? const <DueDate>[]);
          final minMonth = all.isEmpty ? _month : DateTime(all.first.date.year, all.first.date.month);
          final maxMonth = all.isEmpty ? _month : DateTime(all.last.date.year, all.last.date.month);

          return ListView(
            padding: const EdgeInsets.fromLTRB(16, 12, 16, 24),
            children: [
              if (SharedTools.showReminders) const DueReminderCard(),
              const SizedBox(height: 12),
              AppCard(
                padding: const EdgeInsets.fromLTRB(8, 6, 8, 10),
                child: Column(
                  children: [
                    Row(
                      children: [
                        IconButton(
                          tooltip: tr('Previous month'),
                          onPressed: _month.isAfter(minMonth) ? () => _shiftMonth(-1) : null,
                          icon: const Icon(Icons.chevron_left),
                        ),
                        Expanded(
                          child: Text(
                            monthYear(_month),
                            textAlign: TextAlign.center,
                            style: const TextStyle(fontSize: 16, fontWeight: FontWeight.w700, color: AppColors.textPrimary),
                          ),
                        ),
                        IconButton(
                          tooltip: tr('Next month'),
                          onPressed: _month.isBefore(maxMonth) ? () => _shiftMonth(1) : null,
                          icon: const Icon(Icons.chevron_right),
                        ),
                      ],
                    ),
                    _MonthGrid(
                      month: _month,
                      today: today,
                      byDay: byDay,
                      nextDue: next?.date,
                      selectedDay: _selectedDay,
                      onTapDay: (d) => setState(() => _selectedDay = _selectedDay == d ? null : d),
                    ),
                  ],
                ),
              ),
              const SizedBox(height: 12),
              SizedBox(
                height: 38,
                child: ListView.separated(
                  scrollDirection: Axis.horizontal,
                  itemCount: _filters.length,
                  separatorBuilder: (_, _) => const SizedBox(width: 8),
                  itemBuilder: (_, i) => FilterPill(
                    label: _filters[i],
                    selected: _filters[i] == _filter,
                    onTap: () => setState(() {
                      _filter = _filters[i];
                      _selectedDay = null;
                    }),
                  ),
                ),
              ),
              const SizedBox(height: 12),
              if (listItems.isEmpty)
                const EmptyState(icon: Icons.event_available_outlined, title: 'No due dates', message: 'Nothing listed for this selection.')
              else
                AppCard(
                  padding: EdgeInsets.zero,
                  child: Column(
                    children: [
                      for (var i = 0; i < listItems.length; i++) ...[
                        if (i > 0) const Divider(),
                        _DueRow(item: listItems[i], highlight: next != null && listItems[i] == next),
                      ],
                    ],
                  ),
                ),
              const SizedBox(height: 12),
              Text(
                tr('Dates are kept up to date by our office, including government extensions. Please confirm with us before filing.'),
                style: TextStyle(fontSize: 12, height: 1.5, color: AppColors.textCaption),
              ),
            ],
          );
        },
      ),
    );
  }
}

class _MonthGrid extends StatelessWidget {
  const _MonthGrid({
    required this.month,
    required this.today,
    required this.byDay,
    required this.nextDue,
    required this.selectedDay,
    required this.onTapDay,
  });
  final DateTime month;
  final DateTime today;
  final Map<int, List<DueDate>> byDay;
  final DateTime? nextDue;
  final int? selectedDay;
  final ValueChanged<int> onTapDay;

  @override
  Widget build(BuildContext context) {
    final daysInMonth = DateTime(month.year, month.month + 1, 0).day;
    final leading = DateTime(month.year, month.month, 1).weekday - 1; // Monday first
    final cells = leading + daysInMonth;
    final rows = (cells / 7).ceil();
    const heads = ['M', 'T', 'W', 'T', 'F', 'S', 'S'];

    return Column(
      children: [
        Row(
          children: [
            for (final h in heads)
              Expanded(
                child: Center(
                  child: Padding(
                    padding: const EdgeInsets.symmetric(vertical: 6),
                    child: Text(h, style: const TextStyle(fontSize: 12, color: AppColors.textCaption)),
                  ),
                ),
              ),
          ],
        ),
        for (var r = 0; r < rows; r++)
          Row(
            children: [
              for (var c = 0; c < 7; c++)
                Expanded(
                  child: Builder(
                    builder: (context) {
                      final day = r * 7 + c - leading + 1;
                      if (day < 1 || day > daysInMonth) return const SizedBox(height: 40);
                      final date = DateTime(month.year, month.month, day);
                      final entries = byDay[day];
                      final isNext = nextDue != null && date == nextDue;
                      final isToday = date == today;
                      final isSel = selectedDay == day;
                      Color? bg;
                      Color fg = AppColors.textPrimary;
                      if (isNext) {
                        bg = AppColors.brandBlue;
                        fg = Colors.white;
                      } else if (entries != null) {
                        final a = entries.first.accent;
                        bg = a.soft;
                        fg = a.color;
                      }
                      return Padding(
                        padding: const EdgeInsets.all(2),
                        child: Material(
                          color: bg ?? Colors.transparent,
                          shape: RoundedRectangleBorder(
                            borderRadius: BorderRadius.circular(10),
                            side: isSel
                                ? const BorderSide(color: AppColors.brandBlue, width: 1.5)
                                : isToday
                                ? const BorderSide(color: AppColors.brandGreen, width: 1.2)
                                : BorderSide.none,
                          ),
                          child: InkWell(
                            borderRadius: BorderRadius.circular(10),
                            onTap: entries == null ? null : () => onTapDay(day),
                            child: SizedBox(
                              height: 36,
                              child: Center(
                                child: Text(
                                  '$day',
                                  style: TextStyle(
                                    fontSize: 13.5,
                                    fontWeight: entries != null || isToday ? FontWeight.w700 : FontWeight.w400,
                                    color: fg,
                                  ),
                                ),
                              ),
                            ),
                          ),
                        ),
                      );
                    },
                  ),
                ),
            ],
          ),
      ],
    );
  }
}

class _DueRow extends StatelessWidget {
  const _DueRow({required this.item, required this.highlight});
  final DueDate item;
  final bool highlight;

  @override
  Widget build(BuildContext context) {
    final a = item.accent;
    return Container(
      color: highlight ? AppColors.brandBlueSoft.withValues(alpha: 0.6) : null,
      padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 12),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.center,
        children: [
          SizedBox(
            width: 44,
            child: Column(
              children: [
                Text(
                  DateFormat('dd').format(item.date),
                  style: TextStyle(fontSize: 20, fontWeight: FontWeight.w700, color: a.color),
                ),
                Text(DateFormat('MMM').format(item.date).toUpperCase(), style: const TextStyle(fontSize: 11, color: AppColors.textCaption)),
              ],
            ),
          ),
          const SizedBox(width: 12),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  item.title,
                  style: const TextStyle(fontSize: 14, fontWeight: FontWeight.w600, height: 1.3, color: AppColors.textPrimary),
                ),
                if (item.note.isNotEmpty || highlight) ...[
                  const SizedBox(height: 3),
                  Text(
                    [if (item.note.isNotEmpty) item.note, if (highlight) tr('next due')].join(' · '),
                    style: const TextStyle(fontSize: 12, color: AppColors.textCaption),
                  ),
                ],
                if (item.extended) ...[
                  const SizedBox(height: 4),
                  Row(
                    children: [
                      const Icon(Icons.update, size: 14, color: AppColors.brandOrange),
                      const SizedBox(width: 4),
                      Flexible(
                        child: Text(
                          l10n('Extended from ${formatDate(item.originalDate!)}', '${formatDate(item.originalDate!)} से बढ़ाई गई'),
                          style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w600, color: AppColors.brandOrange),
                        ),
                      ),
                    ],
                  ),
                ],
              ],
            ),
          ),
          const SizedBox(width: 8),
          StatusBadge(label: item.category, accent: a),
        ],
      ),
    );
  }
}
