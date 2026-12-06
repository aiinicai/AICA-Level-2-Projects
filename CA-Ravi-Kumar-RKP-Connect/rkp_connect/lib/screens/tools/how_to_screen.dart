import 'package:material_ui/material_ui.dart';

import '../../app/lang.dart';
import '../../app/links.dart';
import '../../app/theme.dart';
import '../../data/howto_feed.dart';
import '../../data/repository.dart';
import '../../widgets/common.dart';

/// How To guides (pay income tax, pay GST, ...): short steps with a video
/// and the official website. Content comes from the office's Google Sheet.
class HowToScreen extends StatefulWidget {
  const HowToScreen({super.key});

  @override
  State<HowToScreen> createState() => _HowToScreenState();
}

class _HowToScreenState extends State<HowToScreen> {
  late Future<List<HowToItem>> _future = Repo.instance.howTos();
  String _category = '';

  Future<void> _refresh() async {
    final f = Repo.instance.howTos(refresh: true);
    setState(() => _future = f);
    await f;
  }

  @override
  Widget build(BuildContext context) {
    return InnerScaffold(
      title: 'How To Guides',
      body: FutureBuilder<List<HowToItem>>(
        future: _future,
        builder: (context, snap) {
          final all = snap.data;
          if (all == null) return const Center(child: CircularProgressIndicator());
          final cats = <String>[];
          for (final h in all) {
            if (!cats.contains(h.categoryEn)) cats.add(h.categoryEn);
          }
          final items = _category.isEmpty ? all : all.where((h) => h.categoryEn == _category).toList();
          return RefreshIndicator(
            onRefresh: _refresh,
            child: ListView(
              physics: const AlwaysScrollableScrollPhysics(),
              padding: const EdgeInsets.fromLTRB(16, 12, 16, 24),
              children: [
                Text(
                  tr('Step-by-step help with videos. Do it yourself, or ask our team.'),
                  style: const TextStyle(fontSize: 13.5, height: 1.45, color: AppColors.textSecondary),
                ),
                if (cats.length > 1) ...[
                  const SizedBox(height: 12),
                  Wrap(
                    spacing: 8,
                    runSpacing: 4,
                    children: [
                      ChoiceChip(label: Text(tr('All')), selected: _category.isEmpty, onSelected: (_) => setState(() => _category = '')),
                      for (final c in cats)
                        ChoiceChip(label: Text(tr(c)), selected: _category == c, onSelected: (_) => setState(() => _category = c)),
                    ],
                  ),
                ],
                const SizedBox(height: 12),
                if (items.isEmpty) const EmptyState(icon: Icons.ondemand_video_outlined, title: 'No guides yet'),
                for (final h in items) ...[HowToCard(item: h), const SizedBox(height: 10)],
              ],
            ),
          );
        },
      ),
    );
  }
}

class HowToCard extends StatelessWidget {
  const HowToCard({super.key, required this.item});
  final HowToItem item;

  @override
  Widget build(BuildContext context) {
    final h = item;
    final steps = h.steps;
    final yt = h.youTubeId;
    return AppCard(
      padding: EdgeInsets.zero,
      child: Theme(
        data: Theme.of(context).copyWith(dividerColor: Colors.transparent),
        child: ExpansionTile(
          tilePadding: const EdgeInsets.fromLTRB(14, 6, 10, 6),
          childrenPadding: const EdgeInsets.fromLTRB(14, 0, 14, 14),
          shape: const RoundedRectangleBorder(),
          leading: IconTile(
            icon: h.videoUrl != null ? Icons.play_circle_outline : Icons.menu_book_outlined,
            accent: h.categoryEn.toLowerCase().contains('gst') ? Accent.blue : Accent.green,
            size: 42,
          ),
          title: Text(
            h.title,
            style: const TextStyle(fontSize: 14.5, height: 1.3, fontWeight: FontWeight.w700, color: AppColors.textPrimary),
          ),
          subtitle: Padding(
            padding: const EdgeInsets.only(top: 4),
            child: Row(
              children: [
                StatusBadge(label: h.categoryEn, accent: h.categoryEn.toLowerCase().contains('gst') ? Accent.blue : Accent.green),
                if (h.videoUrl != null) ...[const SizedBox(width: 6), const StatusBadge(label: 'Video', accent: Accent.orange)],
              ],
            ),
          ),
          children: [
            if (h.videoUrl != null) ...[
              _VideoBox(youTubeId: yt, onTap: () => openExternal(context, h.videoUrl!)),
              const SizedBox(height: 12),
            ],
            for (var i = 0; i < steps.length; i++)
              Padding(
                padding: const EdgeInsets.only(bottom: 8),
                child: Row(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Container(
                      width: 24,
                      height: 24,
                      alignment: Alignment.center,
                      decoration: const BoxDecoration(color: AppColors.brandBlueSoft, shape: BoxShape.circle),
                      child: Text(
                        '${i + 1}',
                        style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w700, color: AppColors.brandBlue),
                      ),
                    ),
                    const SizedBox(width: 10),
                    Expanded(
                      child: Text(steps[i], style: const TextStyle(fontSize: 13.5, height: 1.45, color: AppColors.textPrimary)),
                    ),
                  ],
                ),
              ),
            const SizedBox(height: 4),
            Row(
              children: [
                if (h.siteUrl != null)
                  Expanded(
                    child: OutlinedButton.icon(
                      onPressed: () => openExternal(context, h.siteUrl!),
                      icon: const Icon(Icons.open_in_new, size: 18),
                      label: Text(tr('Open website'), maxLines: 1, overflow: TextOverflow.ellipsis),
                    ),
                  ),
                if (h.siteUrl != null && h.videoUrl != null) const SizedBox(width: 10),
                if (h.videoUrl != null)
                  Expanded(
                    child: FilledButton.icon(
                      onPressed: () => openExternal(context, h.videoUrl!),
                      icon: const Icon(Icons.play_arrow_rounded, size: 20),
                      label: Text(tr('Watch video'), maxLines: 1, overflow: TextOverflow.ellipsis),
                    ),
                  ),
              ],
            ),
          ],
        ),
      ),
    );
  }
}

class _VideoBox extends StatelessWidget {
  const _VideoBox({required this.youTubeId, required this.onTap});
  final String? youTubeId;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final placeholder = Container(color: AppColors.brandBlueDeep);
    return GestureDetector(
      onTap: onTap,
      child: ClipRRect(
        borderRadius: BorderRadius.circular(12),
        child: AspectRatio(
          aspectRatio: 16 / 9,
          child: Stack(
            fit: StackFit.expand,
            children: [
              youTubeId == null
                  ? placeholder
                  : Image.network(
                      'https://img.youtube.com/vi/$youTubeId/hqdefault.jpg',
                      fit: BoxFit.cover,
                      errorBuilder: (_, _, _) => placeholder,
                    ),
              Center(
                child: Container(
                  width: 58,
                  height: 58,
                  decoration: BoxDecoration(color: Colors.red.shade600, shape: BoxShape.circle),
                  child: const Icon(Icons.play_arrow_rounded, color: Colors.white, size: 38),
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

/// Home dashboard card that opens the How To guides.
class HowToBanner extends StatelessWidget {
  const HowToBanner({super.key});

  @override
  Widget build(BuildContext context) {
    return Material(
      color: AppColors.brandOrangeSoft,
      borderRadius: BorderRadius.circular(16),
      child: InkWell(
        borderRadius: BorderRadius.circular(16),
        onTap: () => Navigator.of(context).push(MaterialPageRoute<void>(builder: (_) => const HowToScreen())),
        child: Container(
          padding: const EdgeInsets.fromLTRB(14, 12, 8, 12),
          decoration: BoxDecoration(
            borderRadius: BorderRadius.circular(16),
            border: Border.all(color: AppColors.brandOrange.withValues(alpha: 0.35)),
          ),
          child: Row(
            children: [
              Container(
                width: 46,
                height: 46,
                decoration: const BoxDecoration(color: AppColors.brandOrange, shape: BoxShape.circle),
                child: const Icon(Icons.play_arrow_rounded, color: Colors.white, size: 30),
              ),
              const SizedBox(width: 12),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      tr('How To Guides'),
                      style: const TextStyle(fontSize: 15.5, fontWeight: FontWeight.w700, color: AppColors.textPrimary),
                    ),
                    const SizedBox(height: 2),
                    Text(
                      tr('Pay income tax, GST and more with step-by-step videos.'),
                      style: const TextStyle(fontSize: 12.5, height: 1.35, color: AppColors.textSecondary),
                    ),
                  ],
                ),
              ),
              const Icon(Icons.chevron_right, color: AppColors.brandOrange),
            ],
          ),
        ),
      ),
    );
  }
}
