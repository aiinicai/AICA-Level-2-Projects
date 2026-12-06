import 'package:material_ui/material_ui.dart';

import '../app/theme.dart';
import '../data/models.dart';

/// One KPI card: what it counts, and how it looks.
class Kpi {
  const Kpi(this.key, this.label, this.icon, this.color, this.test);
  final String key;
  final String label;
  final IconData icon;
  final Color color;
  final bool Function(OfficeRequest r) test;

  static const _blue = AppColors.brandBlueBright;
  static const _orange = AppColors.brandOrange;
  static const _green = AppColors.brandGreen;

  static String _k(OfficeRequest r) => ReqStatus.key(r.status);

  /// Order shown on the Requests page. `open` is the default filter.
  static final all = <Kpi>[
    Kpi('all', 'Total', Icons.inbox_outlined, AppColors.brandBlue, (_) => true),
    Kpi('open', 'Open', Icons.pending_actions_outlined, AppColors.brandBlue, (r) => r.isPending),
    Kpi('new', 'New', Icons.mark_email_unread_outlined, _blue, (r) => _k(r) == 'new'),
    Kpi('assigned', 'Assigned', Icons.person_outline, _blue, (r) => _k(r) == 'assigned'),
    Kpi('under_review', 'Under Review', Icons.play_circle_outline, _orange, (r) => _k(r) == 'under_review'),
    Kpi('awaiting_document', 'Awaiting Doc', Icons.description_outlined, _orange, (r) => _k(r) == 'awaiting_document'),
    Kpi('client_message', 'Client Message', Icons.mark_chat_unread_outlined, _orange, (r) => r.clientFollowUp),
    Kpi('overdue', 'Overdue', Icons.error_outline, AppColors.alertRed, (r) => r.isOverdue),
    Kpi('approved_reply_sent', 'Reply Sent', Icons.check_circle_outline, _green, (r) => _k(r) == 'approved_reply_sent'),
    Kpi('closed', 'Closed', Icons.task_alt, AppColors.firmGreen, (r) => _k(r) == 'closed'),
  ];

  static Kpi byKey(String k) => all.firstWhere((x) => x.key == k, orElse: () => all[1]);
}

/// Live KPI cards over the request list. Tapping a card selects it and the
/// list below shows only its requests. Scrolls sideways on a phone, wraps on
/// a wide screen.
class KpiStrip extends StatelessWidget {
  const KpiStrip({super.key, required this.requests, required this.selected, required this.onSelect});
  final List<OfficeRequest> requests;
  final String selected;
  final ValueChanged<String> onSelect;

  @override
  Widget build(BuildContext context) {
    final total = requests.length;
    final cards = [
      for (final k in Kpi.all)
        _KpiCard(kpi: k, count: requests.where(k.test).length, total: total, selected: k.key == selected, onTap: () => onSelect(k.key)),
    ];
    return LayoutBuilder(
      builder: (context, c) {
        if (c.maxWidth >= 900) {
          return Padding(
            padding: const EdgeInsets.fromLTRB(16, 4, 16, 8),
            child: Wrap(spacing: 10, runSpacing: 10, children: cards),
          );
        }
        return SizedBox(
          height: 84,
          child: ListView.separated(
            scrollDirection: Axis.horizontal,
            padding: const EdgeInsets.fromLTRB(16, 4, 16, 6),
            itemCount: cards.length,
            separatorBuilder: (_, _) => const SizedBox(width: 10),
            itemBuilder: (_, i) => cards[i],
          ),
        );
      },
    );
  }
}

class _KpiCard extends StatelessWidget {
  const _KpiCard({required this.kpi, required this.count, required this.total, required this.selected, required this.onTap});
  final Kpi kpi;
  final int count;
  final int total;
  final bool selected;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final pct = total == 0 ? 0.0 : count * 100 / total;
    final c = kpi.color;
    return Material(
      color: selected ? Color.alphaBlend(c.withValues(alpha: 0.07), Colors.white) : Colors.white,
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(12),
        side: BorderSide(color: selected ? c : const Color(0xFFE3E7EE), width: selected ? 1.6 : 1),
      ),
      child: InkWell(
        borderRadius: BorderRadius.circular(12),
        onTap: onTap,
        child: SizedBox(
          width: 150,
          height: 74,
          child: Padding(
            padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
            child: Row(
              children: [
                Icon(kpi.icon, color: c, size: 26),
                const SizedBox(width: 10),
                Expanded(
                  child: Column(
                    mainAxisAlignment: MainAxisAlignment.center,
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        kpi.label.toUpperCase(),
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
                        '$count',
                        style: const TextStyle(fontSize: 20, height: 1.25, fontWeight: FontWeight.w800, color: AppColors.textPrimary),
                      ),
                      if (kpi.key != 'all')
                        Text(
                          '${pct.toStringAsFixed(1)}%',
                          style: TextStyle(fontSize: 11, fontWeight: FontWeight.w600, color: c),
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
  }
}
