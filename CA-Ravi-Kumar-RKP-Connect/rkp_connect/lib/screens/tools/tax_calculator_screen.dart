import 'package:flutter/services.dart';
import 'package:material_ui/material_ui.dart';

import '../../app/config.dart';
import '../../app/format.dart';
import '../../app/links.dart';
import '../../app/theme.dart';
import '../../widgets/common.dart';
import '../../widgets/inputs.dart';
import '../services_screen.dart' show FilterPill;
import 'advanced_tax_view.dart';
import 'tax_engine.dart';
import '../../app/lang.dart';

class TaxCalculatorScreen extends StatefulWidget {
  const TaxCalculatorScreen({super.key});
  @override
  State<TaxCalculatorScreen> createState() => _TaxCalculatorScreenState();
}

class _TaxCalculatorScreenState extends State<TaxCalculatorScreen> {
  final _ctrl = TextEditingController(text: formatIndianNumber(1500000));
  double _income = 1500000;
  AgeGroup _age = AgeGroup.below60;
  bool? _showNew; // null = show the lower one

  /// true = "Tax Year 2026-27" (Income-tax Act, 2025 term; income of
  /// FY 2026-27). false = "AY 2026-27" (1961 Act term; income of FY 2025-26).
  /// Slabs and the ₹12 lakh rebate are the same for both (Budget 2026 made
  /// no change; firm verified the figures).
  bool _taxYear = true;

  /// Simple (one taxable income) or Advanced (all heads and deductions).
  bool _advanced = false;

  @override
  void dispose() {
    _ctrl.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final nr = computeNewRegime(_income);
    final or = computeOldRegime(_income, _age);
    final newLower = nr.total <= or.total;
    final showNew = _showNew ?? newLower;
    final shown = showNew ? nr : or;
    final saving = (nr.total - or.total).abs();

    return InnerScaffold(
      title: 'Tax Calculator',
      actions: [
        Padding(
          padding: const EdgeInsets.only(right: 16),
          child: Center(child: StatusBadge(label: _taxYear ? 'TY 2026-27' : 'AY 2026-27')),
        ),
      ],
      body: ListView(
        keyboardDismissBehavior: ScrollViewKeyboardDismissBehavior.onDrag,
        padding: const EdgeInsets.fromLTRB(16, 16, 16, 24),
        children: [
          Row(
            children: [
              Expanded(
                child: ChoiceSegment(
                  label: 'Tax Year 2026-27',
                  sub: 'FY 2026-27 · new Act',
                  selected: _taxYear,
                  onTap: () => setState(() => _taxYear = true),
                ),
              ),
              const SizedBox(width: 10),
              Expanded(
                child: ChoiceSegment(
                  label: 'AY 2026-27',
                  sub: 'FY 2025-26 · old Act',
                  selected: !_taxYear,
                  onTap: () => setState(() => _taxYear = false),
                ),
              ),
            ],
          ),
          const SizedBox(height: 6),
          NoteText(
            _taxYear
                ? 'Tax Year 2026-27 is income from 1 April 2026 to 31 March 2027 (earlier called AY 2027-28).'
                : 'AY 2026-27 (old Act) is for income from 1 April 2025 to 31 March 2026.',
          ),
          const SizedBox(height: 14),
          Row(
            children: [
              Expanded(
                child: ChoiceSegment(
                  label: 'Simple',
                  sub: 'One taxable income',
                  selected: !_advanced,
                  onTap: () => setState(() => _advanced = false),
                ),
              ),
              const SizedBox(width: 10),
              Expanded(
                child: ChoiceSegment(
                  label: 'Advanced',
                  sub: 'All incomes and deductions',
                  selected: _advanced,
                  onTap: () => setState(() => _advanced = true),
                ),
              ),
            ],
          ),
          const SizedBox(height: 14),
          if (_advanced)
            AdvancedTaxView(taxYear: _taxYear)
          else ...[
            Text(tr('Taxable income (after deductions)'), style: TextStyle(fontSize: 13, color: AppColors.textSecondary)),
            const SizedBox(height: 8),
            TextField(
              controller: _ctrl,
              keyboardType: TextInputType.number,
              inputFormatters: [FilteringTextInputFormatter.digitsOnly, LengthLimitingTextInputFormatter(11), IndianGroupingFormatter()],
              style: const TextStyle(fontSize: 22, fontWeight: FontWeight.w600, color: AppColors.textPrimary),
              decoration: InputDecoration(
                prefixIcon: Padding(
                  padding: EdgeInsets.only(left: 14, right: 6),
                  child: Text('₹', style: TextStyle(fontSize: 22, color: AppColors.textSecondary)),
                ),
                prefixIconConstraints: BoxConstraints(minWidth: 0, minHeight: 0),
                hintText: tr('Enter amount'),
              ),
              onChanged: (v) => setState(() {
                _income = double.tryParse(v.replaceAll(',', '')) ?? 0;
                _showNew = null;
              }),
            ),
            const SizedBox(height: 12),
            Wrap(
              spacing: 8,
              runSpacing: 8,
              children: [
                for (final a in AgeGroup.values)
                  FilterPill(
                    label: switch (a) {
                      AgeGroup.below60 => 'Individual, below 60',
                      AgeGroup.from60to80 => '60 to 80',
                      AgeGroup.above80 => l10n('80+', '80 से ऊपर'),
                    },
                    selected: a == _age,
                    onTap: () => setState(() {
                      _age = a;
                      _showNew = null;
                    }),
                  ),
              ],
            ),
            const SizedBox(height: 18),
            IntrinsicHeight(
              child: Row(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  Expanded(
                    child: RegimeCard(
                      title: 'New regime',
                      amount: nr.total,
                      lower: newLower && _income > 0 && saving > 0,
                      selected: showNew,
                      onTap: () => setState(() => _showNew = true),
                    ),
                  ),
                  const SizedBox(width: 10),
                  Expanded(
                    child: RegimeCard(
                      title: 'Old regime',
                      amount: or.total,
                      lower: !newLower && _income > 0 && saving > 0,
                      selected: !showNew,
                      onTap: () => setState(() => _showNew = false),
                    ),
                  ),
                ],
              ),
            ),
            const SizedBox(height: 12),
            if (_income > 0)
              Container(
                padding: const EdgeInsets.all(14),
                decoration: BoxDecoration(
                  color: AppColors.brandGreenSoft,
                  borderRadius: BorderRadius.circular(14),
                  border: Border.all(color: AppColors.brandGreen.withValues(alpha: 0.2)),
                ),
                child: Text.rich(
                  saving == 0
                      ? TextSpan(text: tr('Both regimes give the same tax on this income.'))
                      : TextSpan(
                          children: [
                            TextSpan(text: l10n('You save ', 'आपको ')),
                            TextSpan(
                              text: formatInr(saving),
                              style: const TextStyle(fontWeight: FontWeight.w700, color: AppColors.brandGreen),
                            ),
                            TextSpan(
                              text: l10n(
                                ' with the ${newLower ? 'new' : 'old'} regime on this income.',
                                ' की बचत ${newLower ? 'नई' : 'पुरानी'} रीजीम में होगी।',
                              ),
                            ),
                          ],
                        ),
                  style: const TextStyle(fontSize: 14, height: 1.4, color: AppColors.textPrimary),
                ),
              ),
            const SizedBox(height: 12),
            AppCard(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    l10n('${showNew ? 'New' : 'Old'} regime slabs', '${showNew ? 'नई' : 'पुरानी'} रीजीम के स्लैब'),
                    style: const TextStyle(fontSize: 15, fontWeight: FontWeight.w700, color: AppColors.textPrimary),
                  ),
                  const SizedBox(height: 6),
                  for (final l in shown.lines) _row(l.label, l.tax == 0 ? tr('Nil') : formatInr(l.tax)),
                  if (shown.rebate > 0)
                    _row(_taxYear ? 'Rebate (earlier 87A)' : 'Rebate u/s 87A', '- ${formatInr(shown.rebate)}', color: AppColors.brandGreen),
                  _row('Health & education cess 4%', formatInr(shown.cess)),
                  _row('Total tax', formatInr(shown.total), bold: true, last: true),
                ],
              ),
            ),
            const SizedBox(height: 12),
            Text(
              l10n(
                'Estimate only, for resident individuals. Same taxable income is used for both regimes. '
                    'No tax up to ₹12 lakh under the new regime (rebate, earlier u/s 87A). '
                    '${_income > 5000000 ? 'Surcharge applies above ₹50 lakh and is not included here. ' : ''}'
                    'Please confirm figures on the Income Tax Department website.',
                'यह सिर्फ अनुमान है, भारत के निवासी व्यक्तियों के लिए। दोनों रीजीम में एक ही टैक्सेबल आय ली गई है। '
                    'नई रीजीम में ₹12 लाख तक कोई टैक्स नहीं (छूट, पहले 87A)। '
                    '${_income > 5000000 ? '₹50 लाख से ऊपर सरचार्ज लगता है, जो इसमें शामिल नहीं है। ' : ''}'
                    'आंकड़े इनकम टैक्स विभाग की वेबसाइट पर ज़रूर मिलाएं।',
              ),
              style: const TextStyle(fontSize: 12.5, height: 1.5, color: AppColors.textCaption),
            ),
            const SizedBox(height: 16),
            OutlinedButton.icon(
              onPressed: () => openExternal(context, AppConfig.incomeTaxSlabsUrl),
              icon: const Icon(Icons.open_in_new, size: 18),
              label: Text(tr('Official slab rates on incometax.gov.in')),
            ),
          ],
        ],
      ),
    );
  }

  Widget _row(String label, String value, {bool bold = false, bool last = false, Color? color}) {
    final style = TextStyle(
      fontSize: 13.5,
      fontWeight: bold ? FontWeight.w700 : FontWeight.w400,
      color: color ?? (bold ? AppColors.textPrimary : AppColors.textSecondary),
    );
    return Container(
      padding: const EdgeInsets.symmetric(vertical: 9),
      decoration: BoxDecoration(
        border: last ? null : const Border(bottom: BorderSide(color: AppColors.cardStroke)),
      ),
      child: Row(
        children: [
          Expanded(child: Text(tr(label), style: style)),
          Text(value, style: style.copyWith(color: color ?? AppColors.textPrimary)),
        ],
      ),
    );
  }
}

/// One regime's total tax; green with a "Lower tax" tag when it is lower.
class RegimeCard extends StatelessWidget {
  const RegimeCard({
    super.key,
    required this.title,
    required this.amount,
    required this.lower,
    required this.selected,
    required this.onTap,
  });
  final String title;
  final double amount;
  final bool lower;
  final bool selected;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final borderColor = selected ? (lower ? AppColors.brandGreen : AppColors.brandBlue) : AppColors.cardStroke;
    return Stack(
      clipBehavior: Clip.none,
      children: [
        Material(
          color: AppColors.surfaceCard,
          shape: RoundedRectangleBorder(
            borderRadius: BorderRadius.circular(14),
            side: BorderSide(color: borderColor, width: selected ? 1.5 : 1),
          ),
          child: InkWell(
            borderRadius: BorderRadius.circular(14),
            onTap: onTap,
            child: Padding(
              padding: const EdgeInsets.fromLTRB(14, 18, 10, 14),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(tr(title), style: const TextStyle(fontSize: 13, color: AppColors.textSecondary)),
                  const SizedBox(height: 6),
                  FittedBox(
                    fit: BoxFit.scaleDown,
                    alignment: Alignment.centerLeft,
                    child: Text(
                      formatInr(amount),
                      style: TextStyle(
                        fontSize: 22,
                        fontWeight: FontWeight.w700,
                        color: lower ? AppColors.brandGreen : AppColors.textPrimary,
                      ),
                    ),
                  ),
                  const SizedBox(height: 4),
                  Text(tr('incl. 4% cess'), style: TextStyle(fontSize: 12, color: AppColors.textCaption)),
                ],
              ),
            ),
          ),
        ),
        if (lower)
          Positioned(
            top: -10,
            left: 12,
            child: Container(
              padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
              decoration: BoxDecoration(color: AppColors.brandGreen, borderRadius: BorderRadius.circular(8)),
              child: Text(
                tr('Lower tax'),
                style: TextStyle(color: Colors.white, fontSize: 11, fontWeight: FontWeight.w600),
              ),
            ),
          ),
      ],
    );
  }
}
