import 'dart:async';

import 'package:flutter/services.dart';
import 'package:material_ui/material_ui.dart';

import '../../app/theme.dart';
import '../../data/gst_rates.dart';
import '../../data/hsn_search.dart';
import '../../widgets/common.dart';
import '../services_screen.dart' show FilterPill;
import '../../app/lang.dart';

/// HSN Code & Rate: HSN / SAC finder over the official GST portal master
/// list, with the GST rate for goods from the Gazette rate notifications.
/// Search by code, English, Hindi or Hinglish name (jeera, makka, cold drink).
class HsnFinderScreen extends StatefulWidget {
  const HsnFinderScreen({super.key});
  @override
  State<HsnFinderScreen> createState() => _HsnFinderScreenState();
}

class _HsnFinderScreenState extends State<HsnFinderScreen> {
  static const _suggestions = ['jeera', 'cold drink', 'makka', 'mobile', 'cement', 'kapda', 'atta', 'CA services'];
  final _ctrl = TextEditingController();
  HsnIndex? _index;
  GstRates? _rates;
  Object? _loadError;
  HsnKind? _kind;
  HsnSearchResult _result = HsnSearchResult.empty;
  Timer? _debounce;

  @override
  void initState() {
    super.initState();
    GstRates.load().then((r) {
      if (mounted) setState(() => _rates = r);
    }, onError: (_) {});
    HsnIndex.load().then(
      (i) {
        if (mounted) setState(() => _index = i);
        _run();
      },
      onError: (Object e) {
        if (mounted) setState(() => _loadError = e);
      },
    );
  }

  @override
  void dispose() {
    _debounce?.cancel();
    _ctrl.dispose();
    super.dispose();
  }

  void _onChanged(String _) {
    _debounce?.cancel();
    _debounce = Timer(const Duration(milliseconds: 220), _run);
    setState(() {});
  }

  void _run() {
    final idx = _index;
    if (idx == null || !mounted) return;
    setState(() => _result = idx.search(_ctrl.text, kind: _kind));
  }

  void _setQuery(String q) {
    _ctrl.text = q;
    _ctrl.selection = TextSelection.collapsed(offset: q.length);
    _run();
  }

  @override
  Widget build(BuildContext context) {
    final query = _ctrl.text.trim();
    return InnerScaffold(
      title: 'HSN Code & Rate',
      body: CustomScrollView(
        keyboardDismissBehavior: ScrollViewKeyboardDismissBehavior.onDrag,
        slivers: [
          SliverToBoxAdapter(
            child: Padding(
              padding: const EdgeInsets.fromLTRB(16, 16, 16, 4),
              child: TextField(
                controller: _ctrl,
                onChanged: _onChanged,
                textInputAction: TextInputAction.search,
                onSubmitted: (_) => _run(),
                decoration: InputDecoration(
                  hintText: tr('Code, product or Hindi name'),
                  prefixIcon: const Icon(Icons.search, color: AppColors.textCaption),
                  suffixIcon: query.isEmpty
                      ? null
                      : IconButton(icon: const Icon(Icons.close, size: 20), tooltip: tr('Clear'), onPressed: () => _setQuery('')),
                ),
              ),
            ),
          ),
          SliverToBoxAdapter(
            child: SizedBox(
              height: 50,
              child: ListView(
                scrollDirection: Axis.horizontal,
                padding: const EdgeInsets.fromLTRB(16, 8, 16, 4),
                children: [
                  for (final (label, k) in [('All', null), ('Goods (HSN)', HsnKind.goods), ('Services (SAC)', HsnKind.services)]) ...[
                    FilterPill(
                      label: label,
                      selected: _kind == k,
                      onTap: () {
                        setState(() => _kind = k);
                        _run();
                      },
                    ),
                    const SizedBox(width: 8),
                  ],
                ],
              ),
            ),
          ),
          if (_loadError != null)
            const SliverToBoxAdapter(
              child: EmptyState(icon: Icons.error_outline, title: 'Could not load the HSN list'),
            )
          else if (_index == null)
            const SliverToBoxAdapter(
              child: Padding(
                padding: EdgeInsets.all(40),
                child: Center(child: CircularProgressIndicator()),
              ),
            )
          else if (query.isEmpty)
            SliverToBoxAdapter(
              child: _Intro(onPick: _setQuery, index: _index!, suggestions: _suggestions),
            )
          else ...[
            SliverToBoxAdapter(child: _ResultHeader(result: _result)),
            if (_result.units.isEmpty)
              const SliverToBoxAdapter(
                child: EmptyState(
                  icon: Icons.search_off,
                  title: 'No match found',
                  message:
                      'Try another word, the English name, or the first 4 digits of the code. You can also ask us to classify it for you.',
                ),
              )
            else
              SliverPadding(
                padding: const EdgeInsets.fromLTRB(16, 0, 16, 8),
                sliver: SliverList.separated(
                  itemCount: _result.units.length,
                  separatorBuilder: (_, _) => const SizedBox(height: 8),
                  itemBuilder: (_, i) =>
                      _UnitCard(unit: _result.units[i], rates: _rates, key: ValueKey(_result.units[i].code + _result.units[i].kind.name)),
                ),
              ),
            const SliverToBoxAdapter(child: _Footnote()),
          ],
        ],
      ),
    );
  }
}

class _Intro extends StatelessWidget {
  const _Intro({required this.onPick, required this.index, required this.suggestions});
  final ValueChanged<String> onPick;
  final HsnIndex index;
  final List<String> suggestions;

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.fromLTRB(16, 8, 16, 24),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(tr('Try searching'), style: TextStyle(fontSize: 13, color: AppColors.textSecondary)),
          const SizedBox(height: 8),
          Wrap(
            spacing: 8,
            runSpacing: 8,
            children: [
              for (final s in suggestions)
                ActionChip(
                  label: Text(s),
                  onPressed: () => onPick(s),
                  backgroundColor: AppColors.surfaceCard,
                  side: const BorderSide(color: Color(0xFFDDE3EC)),
                  labelStyle: const TextStyle(fontSize: 13, color: AppColors.brandBlue, fontWeight: FontWeight.w500),
                ),
            ],
          ),
          const SizedBox(height: 18),
          AppCard(
            color: AppColors.brandBlueSoft,
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  tr('How to search'),
                  style: TextStyle(fontSize: 14.5, fontWeight: FontWeight.w700, color: AppColors.brandBlue),
                ),
                const SizedBox(height: 8),
                for (final t in const [
                  'Type a product in English, Hindi or Hinglish: cumin, jeera, जीरा.',
                  'Or type a code: 0909, 090931 or 09093111.',
                  'Results show the 6-digit code. Tap a result to see its 8-digit tariff items. Tap a code to copy it.',
                ])
                  Padding(
                    padding: const EdgeInsets.only(bottom: 6),
                    child: Row(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        const Padding(
                          padding: EdgeInsets.only(top: 2),
                          child: Icon(Icons.check, size: 16, color: AppColors.brandGreen),
                        ),
                        const SizedBox(width: 8),
                        Expanded(
                          child: Text(t, style: const TextStyle(fontSize: 13, height: 1.45, color: AppColors.textSecondary)),
                        ),
                      ],
                    ),
                  ),
              ],
            ),
          ),
          const SizedBox(height: 12),
          Text(
            l10n(
              '${index.goodsCount} goods and ${index.units.length - index.goodsCount} service codes from the GST portal\'s official HSN/SAC list.',
              'GST पोर्टल की आधिकारिक HSN/SAC लिस्ट से ${index.goodsCount} सामान और ${index.units.length - index.goodsCount} सर्विस कोड।',
            ),
            style: const TextStyle(fontSize: 12, color: AppColors.textCaption),
          ),
        ],
      ),
    );
  }
}

class _ResultHeader extends StatelessWidget {
  const _ResultHeader({required this.result});
  final HsnSearchResult result;

  @override
  Widget build(BuildContext context) {
    final parts = <Widget>[];
    if (result.aliasLabels.isNotEmpty) {
      parts.add(
        Container(
          width: double.infinity,
          margin: const EdgeInsets.only(bottom: 8),
          padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 10),
          decoration: BoxDecoration(color: AppColors.brandGreenSoft, borderRadius: BorderRadius.circular(12)),
          child: Text.rich(
            TextSpan(
              children: [
                TextSpan(text: l10n('Showing codes for ', 'इनके कोड: ')),
                TextSpan(
                  text: result.aliasLabels.join(', '),
                  style: const TextStyle(fontWeight: FontWeight.w700),
                ),
              ],
            ),
            style: const TextStyle(fontSize: 13, height: 1.4, color: AppColors.brandGreen),
          ),
        ),
      );
    } else if (result.corrected.isNotEmpty) {
      parts.add(
        Padding(
          padding: const EdgeInsets.only(bottom: 6),
          child: Text(
            l10n('Showing matches for "${result.corrected.values.join(' ')}"', '"${result.corrected.values.join(' ')}" के नतीजे'),
            style: const TextStyle(fontSize: 12.5, color: AppColors.brandOrange, fontWeight: FontWeight.w500),
          ),
        ),
      );
    }
    if (result.closest) {
      parts.add(
        Padding(
          padding: EdgeInsets.only(bottom: 6),
          child: Text(
            tr('No exact match for all words. Closest matches:'),
            style: TextStyle(fontSize: 12.5, color: AppColors.brandOrange, fontWeight: FontWeight.w500),
          ),
        ),
      );
    }
    final n = result.total;
    parts.add(
      Text(
        n > result.units.length
            ? l10n('Top ${result.units.length} of $n results', '$n में से पहले ${result.units.length} नतीजे')
            : l10n('$n result${n == 1 ? '' : 's'}', '$n नतीजे'),
        style: const TextStyle(fontSize: 12.5, color: AppColors.textCaption),
      ),
    );
    return Padding(
      padding: const EdgeInsets.fromLTRB(16, 8, 16, 8),
      child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: parts),
    );
  }
}

String _fmt(String code) {
  // 09093111 -> 0909 31 11, 090931 -> 0909 31
  final b = StringBuffer(code.substring(0, code.length.clamp(0, 4)));
  for (var i = 4; i < code.length; i += 2) {
    b.write(' ${code.substring(i, (i + 2).clamp(0, code.length))}');
  }
  return b.toString();
}

void _copy(BuildContext context, String code, String what) {
  Clipboard.setData(ClipboardData(text: code));
  ScaffoldMessenger.of(context)
    ..hideCurrentSnackBar()
    ..showSnackBar(SnackBar(content: Text(l10n('$what $code copied', '$what $code कॉपी हुआ')), duration: const Duration(seconds: 2)));
}

class _UnitCard extends StatefulWidget {
  const _UnitCard({super.key, required this.unit, required this.rates});
  final HsnUnit unit;
  final GstRates? rates;
  @override
  State<_UnitCard> createState() => _UnitCardState();
}

class _UnitCardState extends State<_UnitCard> {
  bool _open = false;

  @override
  Widget build(BuildContext context) {
    final u = widget.unit;
    final isService = u.kind == HsnKind.services;
    final accent = isService ? Accent.green : Accent.blue;
    final hasLines = u.lines.isNotEmpty;
    final label = isService ? 'SAC' : 'HSN';
    final info = isService ? GstRateInfo.none : (widget.rates?.forCode(u.code) ?? GstRateInfo.none);

    return AppCard(
      padding: EdgeInsets.zero,
      onTap: hasLines || info.entries.isNotEmpty ? () => setState(() => _open = !_open) : null,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Padding(
            padding: const EdgeInsets.fromLTRB(14, 12, 6, 12),
            child: Row(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Row(
                        children: [
                          StatusBadge(label: l10n('$label ${u.code.length}-digit', '$label ${u.code.length} अंक'), accent: accent),
                          const SizedBox(width: 8),
                          Flexible(
                            child: Text(
                              _fmt(u.code),
                              style: TextStyle(
                                fontSize: 19,
                                fontWeight: FontWeight.w800,
                                letterSpacing: 0.6,
                                color: accent.color,
                                fontFeatures: const [FontFeature.tabularFigures()],
                              ),
                            ),
                          ),
                        ],
                      ),
                      const SizedBox(height: 6),
                      Text(
                        u.title,
                        style: const TextStyle(fontSize: 14, fontWeight: FontWeight.w600, height: 1.35, color: AppColors.textPrimary),
                      ),
                      if (u.headingTitle.isNotEmpty) ...[
                        const SizedBox(height: 4),
                        Text(
                          '${u.headingCode} · ${u.headingTitle}',
                          maxLines: _open ? 6 : 2,
                          overflow: TextOverflow.ellipsis,
                          style: const TextStyle(fontSize: 12, height: 1.4, color: AppColors.textCaption),
                        ),
                      ],
                      const SizedBox(height: 8),
                      isService
                          ? _RateNote(
                              text: l10n(
                                'GST rate: most services are 18%, but many have special rates. Please confirm with us.',
                                'GST रेट: ज़्यादातर सर्विस पर 18% है, पर कई सर्विस के अलग रेट हैं। कृपया हमसे पूछ लें।',
                              ),
                            )
                          : widget.rates == null
                          ? const SizedBox.shrink()
                          : _RateRow(info: info),
                    ],
                  ),
                ),
                IconButton(
                  tooltip: tr('Copy code'),
                  icon: const Icon(Icons.copy_rounded, size: 19, color: AppColors.textCaption),
                  onPressed: () => _copy(context, u.code, label),
                ),
              ],
            ),
          ),
          if (_open && info.entries.isNotEmpty) ...[const Divider(), _RateEntries(info: info)],
          if (hasLines) ...[
            const Divider(),
            InkWell(
              onTap: () => setState(() => _open = !_open),
              child: Padding(
                padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 10),
                child: Row(
                  children: [
                    Text(
                      l10n(
                        '${u.lines.length} tariff item${u.lines.length == 1 ? '' : 's'} (8-digit)',
                        '${u.lines.length} टैरिफ आइटम (8 अंक)',
                      ),
                      style: const TextStyle(fontSize: 12.5, fontWeight: FontWeight.w600, color: AppColors.brandBlue),
                    ),
                    const Spacer(),
                    Icon(_open ? Icons.expand_less : Icons.expand_more, size: 20, color: AppColors.brandBlue),
                  ],
                ),
              ),
            ),
            if (_open)
              Padding(
                padding: const EdgeInsets.fromLTRB(8, 0, 8, 8),
                child: Column(
                  children: [
                    for (final l in u.lines)
                      InkWell(
                        borderRadius: BorderRadius.circular(8),
                        onTap: () => _copy(context, l.code, 'HSN'),
                        child: Padding(
                          padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 7),
                          child: Row(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              SizedBox(
                                width: 92,
                                child: Text(
                                  _fmt(l.code),
                                  style: const TextStyle(
                                    fontSize: 13,
                                    fontWeight: FontWeight.w700,
                                    color: AppColors.textPrimary,
                                    fontFeatures: [FontFeature.tabularFigures()],
                                  ),
                                ),
                              ),
                              Expanded(
                                child: Text(
                                  l.description,
                                  style: const TextStyle(fontSize: 12.5, height: 1.4, color: AppColors.textSecondary),
                                ),
                              ),
                              if (widget.rates != null && !isService) ...[
                                const SizedBox(width: 6),
                                _RateChips(rates: widget.rates!.forCode(l.code).rates, small: true),
                              ],
                            ],
                          ),
                        ),
                      ),
                  ],
                ),
              ),
          ],
        ],
      ),
    );
  }
}

class _Footnote extends StatelessWidget {
  const _Footnote();
  @override
  Widget build(BuildContext context) => Padding(
    padding: EdgeInsets.fromLTRB(16, 8, 16, 24),
    child: Text(
      tr(
        'Codes and descriptions are from the GST portal\'s official HSN/SAC list. Hindi and everyday names are our own mapping. '
        'GST rates for goods are from the rate notifications in the Gazette of India (09/2025 and 10/2025-Central Tax (Rate), '
        'with amendments up to 1 Nov 2026). One code can have different rates depending on the exact item, and service rates are not shown. '
        'Please confirm the right classification and GST rate with us before invoicing.',
      ),
      style: TextStyle(fontSize: 12, height: 1.5, color: AppColors.textCaption),
    ),
  );
}

/// "GST rate: 5%" or "GST rate: 5% / 18%" with a hint when it depends on the item.
class _RateRow extends StatelessWidget {
  const _RateRow({required this.info});
  final GstRateInfo info;

  @override
  Widget build(BuildContext context) {
    if (info.rates.isEmpty) {
      return _RateNote(text: tr('GST rate: please confirm with us.'));
    }
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Row(
          children: [
            Text(
              tr('GST rate'),
              style: const TextStyle(fontSize: 12.5, fontWeight: FontWeight.w600, color: AppColors.textSecondary),
            ),
            const SizedBox(width: 8),
            Flexible(child: _RateChips(rates: info.rates)),
          ],
        ),
        if (!info.single) ...[
          const SizedBox(height: 4),
          Text(
            tr('Rate depends on the exact item. Tap to see the official entries.'),
            style: const TextStyle(fontSize: 11.5, height: 1.35, color: AppColors.brandOrange),
          ),
        ],
      ],
    );
  }
}

class _RateChips extends StatelessWidget {
  const _RateChips({required this.rates, this.small = false});
  final List<num> rates;
  final bool small;

  @override
  Widget build(BuildContext context) {
    if (rates.isEmpty) return const SizedBox.shrink();
    return Wrap(
      spacing: 4,
      runSpacing: 4,
      children: [
        for (final r in rates)
          Container(
            padding: EdgeInsets.symmetric(horizontal: small ? 6 : 9, vertical: small ? 2 : 3),
            decoration: BoxDecoration(
              color: r == 0 ? AppColors.brandGreenSoft : (r >= 28 ? const Color(0xFFFDECEC) : AppColors.brandOrangeSoft),
              borderRadius: BorderRadius.circular(20),
            ),
            child: Text(
              r == 0 ? tr('Nil') : rateLabel(r),
              style: TextStyle(
                fontSize: small ? 11 : 13,
                fontWeight: FontWeight.w800,
                color: r == 0 ? AppColors.brandGreen : (r >= 28 ? const Color(0xFFC62828) : const Color(0xFFB4540A)),
              ),
            ),
          ),
      ],
    );
  }
}

class _RateNote extends StatelessWidget {
  const _RateNote({required this.text});
  final String text;
  @override
  Widget build(BuildContext context) => Text(text, style: const TextStyle(fontSize: 12, height: 1.4, color: AppColors.textCaption));
}

/// The notification entries behind the rate(s), most specific first.
class _RateEntries extends StatelessWidget {
  const _RateEntries({required this.info});
  final GstRateInfo info;

  @override
  Widget build(BuildContext context) {
    final shown = info.entries.take(6).toList();
    return Padding(
      padding: const EdgeInsets.fromLTRB(14, 10, 14, 6),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(
            tr('Rate entries (Gazette notifications)'),
            style: const TextStyle(fontSize: 12.5, fontWeight: FontWeight.w700, color: AppColors.brandBlue),
          ),
          const SizedBox(height: 6),
          for (final e in shown)
            Padding(
              padding: const EdgeInsets.only(bottom: 8),
              child: Row(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  SizedBox(width: 52, child: _RateChips(rates: [e.rate], small: true)),
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(
                          e.description,
                          maxLines: 4,
                          overflow: TextOverflow.ellipsis,
                          style: const TextStyle(fontSize: 12.5, height: 1.4, color: AppColors.textPrimary),
                        ),
                        const SizedBox(height: 2),
                        Text(
                          info.residual && e.anyChapter ? tr('Not listed in any schedule, so 18% applies') : e.reference,
                          style: const TextStyle(fontSize: 11, color: AppColors.textCaption),
                        ),
                      ],
                    ),
                  ),
                ],
              ),
            ),
          if (info.entries.length > shown.length)
            Text(
              l10n('+ ${info.entries.length - shown.length} more entries', '+ ${info.entries.length - shown.length} और एंट्री'),
              style: const TextStyle(fontSize: 11.5, color: AppColors.textCaption),
            ),
        ],
      ),
    );
  }
}
