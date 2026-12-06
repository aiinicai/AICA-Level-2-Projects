import 'package:intl/intl.dart';
import 'package:material_ui/material_ui.dart';

import '../app/format.dart';
import '../app/theme.dart';
import '../data/models.dart';
import '../data/repository.dart';
import '../widgets/common.dart';
import 'tools/latest_updates_screen.dart';
import 'tools/tools.dart';
import '../app/lang.dart';

/// Spec 7 #13: hub for the five tools.
class ResourcesScreen extends StatelessWidget {
  const ResourcesScreen({super.key});

  @override
  Widget build(BuildContext context) {
    const gridTools = hubTools;
    return CustomScrollView(
      slivers: [
        const SliverToBoxAdapter(child: TabTitle('Tools')),
        const SliverPadding(
          padding: EdgeInsets.symmetric(horizontal: 16),
          sliver: SliverToBoxAdapter(child: _NextDueBanner()),
        ),
        const SliverToBoxAdapter(child: SizedBox(height: 12)),
        SliverPadding(
          padding: const EdgeInsets.symmetric(horizontal: 16),
          sliver: SliverToBoxAdapter(
            child: Column(
              children: [
                for (var i = 0; i < gridTools.length; i++) ...[
                  if (i > 0) const SizedBox(height: 10),
                  _ToolTile(tool: gridTools[i]),
                ],
              ],
            ),
          ),
        ),
        SliverToBoxAdapter(
          child: SectionHeader(
            title: 'Latest Updates',
            actionLabel: 'View All',
            onAction: () => openTool(context, ToolKind.latestUpdates),
          ),
        ),
        SliverPadding(
          padding: const EdgeInsets.symmetric(horizontal: 16),
          sliver: SliverToBoxAdapter(
            child: FutureBuilder<List<UpdateItem>>(
              future: Repo.instance.updates(),
              builder: (context, snap) {
                final items = (snap.data ?? const <UpdateItem>[])
                    .take(2)
                    .toList();
                if (items.isEmpty) return const SizedBox(height: 60);
                return AppCard(
                  padding: EdgeInsets.zero,
                  child: Column(
                    children: [
                      for (var i = 0; i < items.length; i++) ...[
                        if (i > 0) const Divider(),
                        UpdateTile(item: items[i], inGroup: true),
                      ],
                    ],
                  ),
                );
              },
            ),
          ),
        ),
        const SliverToBoxAdapter(child: SizedBox(height: 6)),
        const SliverToBoxAdapter(child: FooterLinks()),
        const SliverToBoxAdapter(child: SizedBox(height: 8)),
      ],
    );
  }
}

class _ToolTile extends StatelessWidget {
  const _ToolTile({required this.tool});
  final ToolKind tool;

  @override
  Widget build(BuildContext context) {
    return AppCard(
      onTap: () => openTool(context, tool),
      padding: const EdgeInsets.all(14),
      child: Row(
        children: [
          IconTile(icon: tool.icon, accent: tool.accent, size: 42),
          const SizedBox(width: 14),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  tool.title,
                  style: const TextStyle(
                    fontSize: 14.5,
                    fontWeight: FontWeight.w600,
                    color: AppColors.textPrimary,
                  ),
                ),
                const SizedBox(height: 4),
                Text(
                  tool.subtitle,
                  style: const TextStyle(
                    fontSize: 12.5,
                    height: 1.35,
                    color: AppColors.textSecondary,
                  ),
                ),
              ],
            ),
          ),
          const SizedBox(width: 10),
          const Icon(Icons.chevron_right, color: AppColors.textCaption),
        ],
      ),
    );
  }
}

class _NextDueBanner extends StatelessWidget {
  const _NextDueBanner();

  @override
  Widget build(BuildContext context) {
    return FutureBuilder<DueDate?>(
      future: Repo.instance.nextDueDate(),
      builder: (context, snap) {
        final d = snap.data;
        if (d == null) return const SizedBox.shrink();
        final days = d.date.difference(todayDate()).inDays;
        final when = days == 0
            ? l10n('today', 'आज')
            : days == 1
            ? l10n('tomorrow', 'कल')
            : l10n('in $days days', '$days दिन में');
        return Material(
          color: Colors.transparent,
          child: InkWell(
            borderRadius: BorderRadius.circular(18),
            onTap: () => openTool(context, ToolKind.dueDates),
            child: Ink(
              padding: const EdgeInsets.all(18),
              decoration: BoxDecoration(
                gradient: AppColors.heroGradient,
                borderRadius: BorderRadius.circular(18),
              ),
              child: Row(
                children: [
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(
                          tr('NEXT DUE DATE'),
                          style: TextStyle(
                            fontSize: 11.5,
                            letterSpacing: 1.2,
                            color: Colors.white.withValues(alpha: 0.8),
                          ),
                        ),
                        const SizedBox(height: 6),
                        Text(
                          d.title,
                          maxLines: 2,
                          overflow: TextOverflow.ellipsis,
                          style: const TextStyle(
                            fontSize: 17,
                            height: 1.25,
                            fontWeight: FontWeight.w700,
                            color: Colors.white,
                          ),
                        ),
                        const SizedBox(height: 4),
                        Text(
                          '${formatDate(d.date)} · $when',
                          style: TextStyle(
                            fontSize: 13,
                            color: Colors.white.withValues(alpha: 0.85),
                          ),
                        ),
                      ],
                    ),
                  ),
                  const SizedBox(width: 12),
                  Container(
                    width: 58,
                    padding: const EdgeInsets.symmetric(vertical: 8),
                    decoration: BoxDecoration(
                      color: Colors.white,
                      borderRadius: BorderRadius.circular(12),
                    ),
                    child: Column(
                      children: [
                        Text(
                          '${d.date.day}',
                          style: const TextStyle(
                            fontSize: 22,
                            height: 1.1,
                            fontWeight: FontWeight.w800,
                            color: AppColors.brandBlue,
                          ),
                        ),
                        Text(
                          DateFormat('MMM').format(d.date).toUpperCase(),
                          style: const TextStyle(
                            fontSize: 11,
                            fontWeight: FontWeight.w600,
                            color: AppColors.brandBlue,
                          ),
                        ),
                      ],
                    ),
                  ),
                ],
              ),
            ),
          ),
        );
      },
    );
  }
}
