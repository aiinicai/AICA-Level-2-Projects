import 'package:material_ui/material_ui.dart';

import '../../app/format.dart';
import '../../app/lang.dart';
import '../../app/theme.dart';
import '../../widgets/common.dart';
import '../../widgets/inputs.dart';
import '../services_screen.dart' show FilterPill;
import 'tax_calculator_screen.dart' show RegimeCard;
import 'tax_engine.dart';
import 'tax_engine_advanced.dart';

/// Advanced tax calculator: every head of income, old-regime deductions,
/// and a line-by-line old vs new comparison.
class AdvancedTaxView extends StatefulWidget {
  const AdvancedTaxView({super.key, required this.taxYear});
  final bool taxYear;

  @override
  State<AdvancedTaxView> createState() => _AdvancedTaxViewState();
}

class _AdvancedTaxViewState extends State<AdvancedTaxView> {
  AgeGroup _age = AgeGroup.below60;
  HouseType _house = HouseType.none;
  bool _parentsSenior = false;
  final Map<String, double> _v = {};
  final Map<String, TextEditingController> _ctrls = {};

  double _g(String k) => _v[k] ?? 0;

  @override
  void dispose() {
    for (final c in _ctrls.values) {
      c.dispose();
    }
    super.dispose();
  }

  TaxInputs get _inputs => TaxInputs(
    age: _age,
    salary: _g('salary'),
    exemptAllowances: _g('exempt'),
    professionalTax: _g('ptax'),
    employerNps: _g('empNps'),
    houseType: _house,
    rent: _g('rent'),
    municipalTax: _g('municipal'),
    homeLoanInterest: _g('hlInterest'),
    business: _g('business'),
    stcgEquity: _g('stcgEq'),
    ltcgEquity: _g('ltcgEq'),
    ltcgOther: _g('ltcgOther'),
    stcgOther: _g('stcgOther'),
    savingsInterest: _g('sbInt'),
    otherInterest: _g('fdInt'),
    otherIncome: _g('otherInc'),
    d80C: _g('80c'),
    d80CCD1B: _g('80ccd1b'),
    d80DSelf: _g('80dSelf'),
    d80DParents: _g('80dParents'),
    parentsSenior: _parentsSenior,
    d80E: _g('80e'),
    d80G: _g('80g'),
  );

  Widget _field(String key, String label, {String? help}) {
    final c = _ctrls[key] ??= TextEditingController();
    return Padding(
      padding: const EdgeInsets.only(bottom: 12),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          FieldLabel(label),
          AmountField(controller: c, hint: '0', onChanged: (v) => setState(() => _v[key] = v)),
          if (help != null) ...[const SizedBox(height: 4), NoteText(help)],
        ],
      ),
    );
  }

  Widget _section(String title, IconData icon, Accent accent, List<Widget> children, {String? note, bool open = false}) {
    return Padding(
      padding: const EdgeInsets.only(bottom: 10),
      child: AppCard(
        padding: EdgeInsets.zero,
        child: Theme(
          data: Theme.of(context).copyWith(dividerColor: Colors.transparent),
          child: ExpansionTile(
            initiallyExpanded: open,
            tilePadding: const EdgeInsets.fromLTRB(12, 2, 8, 2),
            childrenPadding: const EdgeInsets.fromLTRB(14, 0, 14, 4),
            shape: const RoundedRectangleBorder(),
            leading: IconTile(icon: icon, accent: accent, size: 36),
            title: Text(
              tr(title),
              style: const TextStyle(fontSize: 14.5, fontWeight: FontWeight.w700, color: AppColors.textPrimary),
            ),
            subtitle: note == null ? null : Text(tr(note), style: const TextStyle(fontSize: 12, color: AppColors.textCaption)),
            children: children,
          ),
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final i = _inputs;
    final nr = computeAdvanced(i, newRegime: true);
    final or = computeAdvanced(i, newRegime: false);
    final any = nr.grossTotal > 0 || or.grossTotal > 0;
    final newLower = nr.total <= or.total;
    final saving = (nr.total - or.total).abs();

    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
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
                onTap: () => setState(() => _age = a),
              ),
          ],
        ),
        const SizedBox(height: 14),
        _section('Salary / pension', Icons.badge_outlined, Accent.blue, open: true, [
          _field('salary', 'Gross salary (yearly)', help: 'Standard deduction is applied: ₹75,000 new regime, ₹50,000 old regime.'),
          _field('exempt', 'Exempt allowances: HRA, LTA etc. (old regime only)'),
          _field('ptax', 'Professional tax paid (old regime only)'),
          _field('empNps', "Employer's NPS contribution, 80CCD(2) (both regimes)"),
        ]),
        _section('House property', Icons.home_work_outlined, Accent.green, [
          Wrap(
            spacing: 8,
            runSpacing: 8,
            children: [
              for (final (h, label) in [
                (HouseType.none, 'None'),
                (HouseType.selfOccupied, 'Self-occupied'),
                (HouseType.letOut, 'Let out (on rent)'),
              ])
                FilterPill(label: label, selected: _house == h, onTap: () => setState(() => _house = h)),
            ],
          ),
          const SizedBox(height: 12),
          if (_house == HouseType.letOut) ...[_field('rent', 'Rent received (yearly)'), _field('municipal', 'Municipal tax paid')],
          if (_house != HouseType.none)
            _field(
              'hlInterest',
              'Home loan interest (yearly)',
              help: _house == HouseType.selfOccupied
                  ? 'Self-occupied: up to ₹2 lakh, old regime only.'
                  : 'Loss can be set off up to ₹2 lakh in the old regime only.',
            ),
        ]),
        _section('Business / profession', Icons.storefront_outlined, Accent.orange, [
          _field('business', 'Net profit from business or profession', help: 'Use the profit after expenses (or the presumptive income).'),
        ]),
        _section('Capital gains', Icons.trending_up, Accent.blue, [
          _field('stcgEq', 'Short-term gain on listed shares / equity funds (20%)'),
          _field('ltcgEq', 'Long-term gain on listed shares / equity funds (12.5% above ₹1.25 lakh)'),
          _field('ltcgOther', 'Other long-term gains: property, gold etc. (12.5%)'),
          _field('stcgOther', 'Other short-term gains (taxed at slab rates)'),
        ]),
        _section('Other sources', Icons.savings_outlined, Accent.green, [
          _field('sbInt', 'Savings bank interest'),
          _field('fdInt', 'FD / RD and other interest'),
          _field('otherInc', 'Dividend and other income'),
        ]),
        _section('Deductions', Icons.receipt_long_outlined, Accent.orange, note: 'Old regime only', [
          _field('80c', '80C: PF, PPF, LIC, ELSS, tuition fees, home loan principal', help: 'Up to ₹1.5 lakh.'),
          _field('80ccd1b', '80CCD(1B): own NPS contribution', help: 'Up to ₹50,000.'),
          _field('80dSelf', '80D: health insurance, self and family', help: 'Up to ₹25,000 (₹50,000 if you are 60+).'),
          _field('80dParents', '80D: health insurance, parents'),
          CheckboxListTile(
            value: _parentsSenior,
            onChanged: (v) => setState(() => _parentsSenior = v ?? false),
            contentPadding: EdgeInsets.zero,
            dense: true,
            controlAffinity: ListTileControlAffinity.leading,
            title: Text(tr('Parents are 60 or above (limit ₹50,000)'), style: const TextStyle(fontSize: 13)),
          ),
          const SizedBox(height: 8),
          _field('80e', '80E: education loan interest'),
          _field('80g', '80G: eligible donation amount'),
          NoteText('Savings interest deduction (80TTA ₹10,000, or 80TTB ₹50,000 for 60+) is applied automatically.'),
          const SizedBox(height: 10),
        ]),
        const SizedBox(height: 8),
        IntrinsicHeight(
          child: Row(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              Expanded(
                child: RegimeCard(
                  title: 'New regime',
                  amount: nr.total,
                  lower: any && newLower && saving > 0,
                  selected: newLower,
                  onTap: () {},
                ),
              ),
              const SizedBox(width: 10),
              Expanded(
                child: RegimeCard(
                  title: 'Old regime',
                  amount: or.total,
                  lower: any && !newLower && saving > 0,
                  selected: !newLower,
                  onTap: () {},
                ),
              ),
            ],
          ),
        ),
        const SizedBox(height: 12),
        if (any)
          Container(
            padding: const EdgeInsets.all(14),
            decoration: BoxDecoration(
              color: AppColors.brandGreenSoft,
              borderRadius: BorderRadius.circular(14),
              border: Border.all(color: AppColors.brandGreen.withValues(alpha: 0.2)),
            ),
            child: Text(
              saving == 0
                  ? tr('Both regimes give the same tax.')
                  : l10n(
                      'The ${newLower ? 'new' : 'old'} regime is better for you. You save ${formatInr(saving)}.',
                      '${newLower ? 'नई' : 'पुरानी'} रीजीम आपके लिए बेहतर है। ${formatInr(saving)} की बचत।',
                    ),
              style: const TextStyle(fontSize: 14, height: 1.4, fontWeight: FontWeight.w600, color: AppColors.textPrimary),
            ),
          ),
        const SizedBox(height: 12),
        _Comparison(nr: nr, or: or, taxYear: widget.taxYear),
        const SizedBox(height: 12),
        Text(
          l10n(
            'Estimate only, for resident individuals. Surcharge (income above ₹50 lakh), HRA calculation, set-off of '
                'earlier years\' losses and special cases are not included. Please confirm with our office before filing.',
            'यह सिर्फ अनुमान है, भारत के निवासी व्यक्तियों के लिए। सरचार्ज (₹50 लाख से ऊपर), HRA की गणना, पिछले सालों के '
                'घाटे और खास मामलों को इसमें नहीं लिया गया है। रिटर्न भरने से पहले हमारे ऑफिस से ज़रूर मिलाएं।',
          ),
          style: const TextStyle(fontSize: 12.5, height: 1.5, color: AppColors.textCaption),
        ),
      ],
    );
  }
}

class _Comparison extends StatelessWidget {
  const _Comparison({required this.nr, required this.or, required this.taxYear});
  final AdvancedResult nr, or;
  final bool taxYear;

  @override
  Widget build(BuildContext context) {
    String m(double v) => v == 0 ? '—' : (v < 0 ? '- ${formatInr(-v)}' : formatInr(v));
    final rows = <(String, double, double, bool)>[
      ('Salary', nr.salary, or.salary, false),
      ('House property', nr.house, or.house, false),
      ('Business / profession', nr.business, or.business, false),
      ('Capital gains', nr.capitalGains, or.capitalGains, false),
      ('Other sources', nr.otherSources, or.otherSources, false),
      ('Gross total income', nr.grossTotal, or.grossTotal, true),
      ('Deductions', -nr.deductions, -or.deductions, false),
      ('Total income', nr.totalIncome, or.totalIncome, true),
      ('Tax at slab rates', nr.slabTax, or.slabTax, false),
      ('Tax on capital gains', nr.cgTax, or.cgTax, false),
      (taxYear ? 'Rebate (earlier 87A)' : 'Rebate u/s 87A', -nr.rebate, -or.rebate, false),
      ('Health & education cess 4%', nr.cess, or.cess, false),
      ('Total tax', nr.total, or.total, true),
    ];
    const head = TextStyle(fontSize: 12, fontWeight: FontWeight.w700, color: AppColors.textSecondary);
    return AppCard(
      padding: const EdgeInsets.fromLTRB(14, 12, 14, 6),
      child: Column(
        children: [
          Row(
            children: [
              Expanded(
                child: Text(
                  tr('Old vs new: full comparison'),
                  style: const TextStyle(fontSize: 14.5, fontWeight: FontWeight.w700, color: AppColors.textPrimary),
                ),
              ),
            ],
          ),
          const SizedBox(height: 8),
          Row(
            children: [
              const Expanded(child: SizedBox()),
              SizedBox(
                width: 92,
                child: Text(tr('New'), textAlign: TextAlign.right, style: head),
              ),
              SizedBox(
                width: 92,
                child: Text(tr('Old'), textAlign: TextAlign.right, style: head),
              ),
            ],
          ),
          for (final (label, a, b, bold) in rows)
            Container(
              padding: const EdgeInsets.symmetric(vertical: 8),
              decoration: const BoxDecoration(
                border: Border(top: BorderSide(color: AppColors.cardStroke)),
              ),
              child: Row(
                children: [
                  Expanded(
                    child: Text(
                      tr(label),
                      style: TextStyle(
                        fontSize: 12.5,
                        fontWeight: bold ? FontWeight.w700 : FontWeight.w400,
                        color: bold ? AppColors.textPrimary : AppColors.textSecondary,
                      ),
                    ),
                  ),
                  for (final v in [a, b])
                    SizedBox(
                      width: 92,
                      child: FittedBox(
                        fit: BoxFit.scaleDown,
                        alignment: Alignment.centerRight,
                        child: Text(
                          m(v),
                          style: TextStyle(
                            fontSize: 12.5,
                            fontWeight: bold ? FontWeight.w700 : FontWeight.w500,
                            color: v < 0 ? AppColors.brandGreen : AppColors.textPrimary,
                          ),
                        ),
                      ),
                    ),
                ],
              ),
            ),
        ],
      ),
    );
  }
}
