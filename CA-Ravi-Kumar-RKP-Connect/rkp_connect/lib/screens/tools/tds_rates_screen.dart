import 'package:material_ui/material_ui.dart';

import '../../app/theme.dart';
import '../../data/models.dart';
import '../../data/repository.dart';
import '../../widgets/common.dart';
import '../services_screen.dart' show FilterPill;
import '../../app/lang.dart';

/// TDS Rate Finder: search by section or payment type (rent, contractor...).
class TdsRatesScreen extends StatefulWidget {
  const TdsRatesScreen({super.key});
  @override
  State<TdsRatesScreen> createState() => _TdsRatesScreenState();
}

class _TdsRatesScreenState extends State<TdsRatesScreen> {
  String _q = '';
  String _group = 'All';

  static const _synonyms = {
    'kiraya': 'rent',
    'thekedar': 'contractor',
    'contract': 'contractor',
    'fees': 'professional',
    'fee': 'professional',
    'ca': 'professional',
    'doctor': 'professional',
    'lawyer': 'professional',
    'brokerage': 'commission',
    'fd': 'interest',
    'property': 'immovable',
    'flat': 'immovable',
    'house': 'immovable',
    'plot': 'immovable',
    'crypto': 'crypto',
    'bitcoin': 'crypto',
    'cash': 'cash',
    'salary': 'salary',
    'partner': 'partner',
    'amazon': 'e-commerce',
    'flipkart': 'e-commerce',
    'pan': 'pan',
  };

  bool _match(TdsRate r) {
    if (_group != 'All' && r.group != _group) return false;
    final q = _q.trim().toLowerCase();
    if (q.isEmpty) return true;
    final hay = r.searchText.toLowerCase().replaceAll('-', '');
    return q.split(RegExp(r'\s+')).every((w) {
      final t = w.replaceAll('-', '');
      return hay.contains(t) || hay.contains(_synonyms[t] ?? '\u0000');
    });
  }

  @override
  Widget build(BuildContext context) {
    return InnerScaffold(
      title: 'TDS Rate Finder',
      body: FutureBuilder<(String, List<TdsRate>)>(
        future: Repo.instance.tdsRates(),
        builder: (context, snap) {
          final data = snap.data;
          if (data == null) return const Center(child: CircularProgressIndicator());
          final groups = [
            'All',
            ...{for (final r in data.$2) r.group},
          ];
          final items = data.$2.where(_match).toList();
          return CustomScrollView(
            keyboardDismissBehavior: ScrollViewKeyboardDismissBehavior.onDrag,
            slivers: [
              SliverToBoxAdapter(
                child: Padding(
                  padding: const EdgeInsets.fromLTRB(16, 16, 16, 4),
                  child: TextField(
                    onChanged: (v) => setState(() => _q = v),
                    decoration: InputDecoration(
                      hintText: tr('Search 194J, 393, rent...'),
                      prefixIcon: Icon(Icons.search, color: AppColors.textCaption),
                    ),
                  ),
                ),
              ),
              SliverToBoxAdapter(
                child: SizedBox(
                  height: 50,
                  child: ListView.separated(
                    scrollDirection: Axis.horizontal,
                    padding: const EdgeInsets.fromLTRB(16, 8, 16, 4),
                    itemCount: groups.length,
                    separatorBuilder: (_, _) => const SizedBox(width: 8),
                    itemBuilder: (_, i) =>
                        FilterPill(label: groups[i], selected: groups[i] == _group, onTap: () => setState(() => _group = groups[i])),
                  ),
                ),
              ),
              SliverToBoxAdapter(
                child: Padding(
                  padding: const EdgeInsets.fromLTRB(16, 6, 16, 8),
                  child: Text(tr(data.$1), style: const TextStyle(fontSize: 12.5, color: AppColors.textCaption)),
                ),
              ),
              if (items.isEmpty)
                const SliverToBoxAdapter(
                  child: EmptyState(icon: Icons.search_off, title: 'No section found', message: 'Try a section number or a payment type.'),
                ),
              SliverPadding(
                padding: const EdgeInsets.symmetric(horizontal: 16),
                sliver: SliverList.separated(
                  itemCount: items.length,
                  separatorBuilder: (_, _) => const SizedBox(height: 8),
                  itemBuilder: (_, i) => _TdsCard(r: items[i]),
                ),
              ),
              SliverToBoxAdapter(
                child: Padding(
                  padding: EdgeInsets.fromLTRB(16, 14, 16, 24),
                  child: Text(
                    tr(
                      'Rates for resident payees. Limits are per payee unless stated. Sections are from the Income-tax Act, 2025 (in force from '
                      '1 April 2026), with the old 1961 section shown so you can recognise it. Please confirm with us before deducting.',
                    ),
                    style: TextStyle(fontSize: 12, height: 1.5, color: AppColors.textCaption),
                  ),
                ),
              ),
            ],
          );
        },
      ),
    );
  }
}

class _TdsCard extends StatelessWidget {
  const _TdsCard({required this.r});
  final TdsRate r;

  @override
  Widget build(BuildContext context) {
    return AppCard(
      padding: const EdgeInsets.all(14),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Wrap(
            spacing: 8,
            runSpacing: 6,
            crossAxisAlignment: WrapCrossAlignment.center,
            children: [
              Container(
                padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 4),
                decoration: BoxDecoration(color: AppColors.brandBlueSoft, borderRadius: BorderRadius.circular(8)),
                child: Text(
                  r.newSection.isEmpty ? r.section : '${tr('Sec')} ${r.newSection}',
                  style: const TextStyle(fontSize: 13, fontWeight: FontWeight.w800, color: AppColors.brandBlue),
                ),
              ),
              if (r.newSection.isNotEmpty)
                Container(
                  padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 4),
                  decoration: BoxDecoration(
                    borderRadius: BorderRadius.circular(8),
                    border: Border.all(color: AppColors.cardStroke),
                  ),
                  child: Text(
                    l10n('old ${r.section}', 'पुराना ${r.section}'),
                    style: const TextStyle(fontSize: 12.5, fontWeight: FontWeight.w600, color: AppColors.textSecondary),
                  ),
                ),
            ],
          ),
          const SizedBox(height: 8),
          Text(
            r.nature,
            style: const TextStyle(fontSize: 14, fontWeight: FontWeight.w600, height: 1.35, color: AppColors.textPrimary),
          ),
          const SizedBox(height: 10),
          Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Expanded(child: _kv('Rate', r.rate, AppColors.brandGreen)),
              const SizedBox(width: 12),
              Expanded(child: _kv('Deduct when payment exceeds', r.threshold, AppColors.textPrimary)),
            ],
          ),
          if (r.verify) ...[
            const SizedBox(height: 8),
            Text(tr('Section mapping to be confirmed with us.'), style: const TextStyle(fontSize: 11.5, color: AppColors.brandOrange)),
          ],
        ],
      ),
    );
  }

  Widget _kv(String k, String v, Color c) => Column(
    crossAxisAlignment: CrossAxisAlignment.start,
    children: [
      Text(tr(k), style: const TextStyle(fontSize: 11.5, color: AppColors.textCaption)),
      const SizedBox(height: 2),
      Text(
        v,
        style: TextStyle(fontSize: 13, fontWeight: FontWeight.w600, height: 1.35, color: c),
      ),
    ],
  );
}
