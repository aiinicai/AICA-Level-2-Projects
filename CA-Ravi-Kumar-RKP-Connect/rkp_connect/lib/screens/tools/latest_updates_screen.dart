import 'package:material_ui/material_ui.dart';

import '../../app/format.dart';
import '../../app/links.dart';
import '../../app/theme.dart';
import '../../data/models.dart';
import '../../data/repository.dart';
import '../../widgets/common.dart';
import '../../app/lang.dart';

/// Spec 11.3 #5: firm / official updates. Loaded from the office's Google
/// Sheet (see UpdatesFeed), with the last copy kept for offline use.
class LatestUpdatesScreen extends StatefulWidget {
  const LatestUpdatesScreen({super.key});

  @override
  State<LatestUpdatesScreen> createState() => _LatestUpdatesScreenState();
}

class _LatestUpdatesScreenState extends State<LatestUpdatesScreen> {
  late Future<List<UpdateItem>> _future = Repo.instance.updates();

  Future<void> _refresh() async {
    final f = Repo.instance.updates(refresh: true);
    setState(() => _future = f);
    await f;
  }

  @override
  Widget build(BuildContext context) {
    return InnerScaffold(
      title: 'Latest Updates',
      body: FutureBuilder<List<UpdateItem>>(
        future: _future,
        builder: (context, snap) {
          final items = snap.data;
          if (items == null) return const Center(child: CircularProgressIndicator());
          return RefreshIndicator(
            onRefresh: _refresh,
            child: items.isEmpty
                ? ListView(
                    children: const [EmptyState(icon: Icons.notifications_none, title: 'No updates yet')],
                  )
                : ListView.separated(
                    physics: const AlwaysScrollableScrollPhysics(),
                    padding: const EdgeInsets.fromLTRB(16, 16, 16, 24),
                    itemCount: items.length,
                    separatorBuilder: (_, _) => const SizedBox(height: 8),
                    itemBuilder: (_, i) => UpdateTile(item: items[i]),
                  ),
          );
        },
      ),
    );
  }
}

class UpdateTile extends StatelessWidget {
  const UpdateTile({super.key, required this.item, this.inGroup = false});
  final UpdateItem item;
  final bool inGroup;

  void _open(BuildContext context) {
    showModalBottomSheet<void>(
      context: context,
      isScrollControlled: true,
      builder: (ctx) => SafeArea(
        child: Padding(
          padding: const EdgeInsets.fromLTRB(20, 0, 20, 20),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text('${item.source} · ${formatDate(item.date)}', style: const TextStyle(fontSize: 12.5, color: AppColors.textCaption)),
              const SizedBox(height: 6),
              Text(
                item.title,
                style: const TextStyle(fontSize: 19, fontWeight: FontWeight.w700, color: AppColors.textPrimary),
              ),
              const SizedBox(height: 10),
              Text(item.body, style: const TextStyle(fontSize: 14, height: 1.55, color: AppColors.textSecondary)),
              if (item.url != null) ...[
                const SizedBox(height: 16),
                OutlinedButton.icon(
                  onPressed: () => openExternal(context, item.url!),
                  icon: const Icon(Icons.open_in_new, size: 18),
                  label: Text(tr('Read more')),
                ),
              ],
            ],
          ),
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final row = Row(
      children: [
        IconTile(icon: iconForKey(item.iconKey), accent: Accent.green, size: 42),
        const SizedBox(width: 12),
        Expanded(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(
                item.title,
                style: const TextStyle(fontSize: 14.5, fontWeight: FontWeight.w600, color: AppColors.textPrimary),
              ),
              const SizedBox(height: 3),
              Text('${item.source} · ${formatDate(item.date)}', style: const TextStyle(fontSize: 12, color: AppColors.textCaption)),
            ],
          ),
        ),
        const Icon(Icons.chevron_right, color: AppColors.textCaption),
      ],
    );
    if (inGroup) {
      return InkWell(
        onTap: () => _open(context),
        child: Padding(padding: const EdgeInsets.all(14), child: row),
      );
    }
    return AppCard(padding: const EdgeInsets.all(14), onTap: () => _open(context), child: row);
  }
}
