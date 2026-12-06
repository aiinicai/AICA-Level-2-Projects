import 'dart:math' as math;

import 'package:material_ui/material_ui.dart';

import '../../app/format.dart';
import '../../app/theme.dart';
import '../../widgets/common.dart';
import '../../widgets/inputs.dart';
import '../services_screen.dart' show FilterPill;
import '../../app/lang.dart';

/// EMI / loan calculator with a yearly breakdown.
class EmiCalculatorScreen extends StatefulWidget {
  const EmiCalculatorScreen({super.key});
  @override
  State<EmiCalculatorScreen> createState() => _EmiCalculatorScreenState();
}

class _EmiCalculatorScreenState extends State<EmiCalculatorScreen> {
  final _amount = TextEditingController(text: formatIndianNumber(1000000));
  final _rate = TextEditingController(text: '9');
  final _tenure = TextEditingController(text: '10');
  double _p = 1000000;
  double _r = 9;
  double _t = 10;
  bool _years = true;

  @override
  void dispose() {
    _amount.dispose();
    _rate.dispose();
    _tenure.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final n = (_years ? _t * 12 : _t).round();
    final i = _r / 12 / 100;
    double emi = 0;
    if (n > 0 && _p > 0) {
      emi = i == 0 ? _p / n : _p * i * math.pow(1 + i, n) / (math.pow(1 + i, n) - 1);
    }
    final totalPay = emi * n;
    final totalInt = totalPay - _p;
    final intShare = totalPay > 0 ? totalInt / totalPay : 0.0;

    // Yearly schedule.
    final rows = <(int, double, double, double)>[];
    var bal = _p;
    for (var y = 0; y * 12 < n && n <= 600 && emi > 0; y++) {
      double pr = 0, inr = 0;
      for (var m = 0; m < 12 && y * 12 + m < n; m++) {
        final it = bal * i;
        final pp = emi - it;
        inr += it;
        pr += pp;
        bal -= pp;
      }
      rows.add((y + 1, pr, inr, bal < 1 ? 0 : bal));
    }

    return InnerScaffold(
      title: 'EMI / Loan Calculator',
      body: ListView(
        keyboardDismissBehavior: ScrollViewKeyboardDismissBehavior.onDrag,
        padding: const EdgeInsets.fromLTRB(16, 16, 16, 24),
        children: [
          const FieldLabel('Loan amount'),
          AmountField(controller: _amount, large: true, onChanged: (v) => setState(() => _p = v)),
          const SizedBox(height: 14),
          Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    const FieldLabel('Interest rate (yearly)'),
                    NumberField(controller: _rate, suffix: '%', onChanged: (v) => setState(() => _r = v)),
                  ],
                ),
              ),
              const SizedBox(width: 10),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    FieldLabel(l10n('Tenure (${_years ? 'years' : 'months'})', 'अवधि (${_years ? 'साल' : 'महीने'})')),
                    NumberField(controller: _tenure, decimals: false, onChanged: (v) => setState(() => _t = v)),
                  ],
                ),
              ),
            ],
          ),
          const SizedBox(height: 10),
          Wrap(
            spacing: 8,
            children: [
              FilterPill(label: 'Years', selected: _years, onTap: () => setState(() => _years = true)),
              FilterPill(label: 'Months', selected: !_years, onTap: () => setState(() => _years = false)),
            ],
          ),
          const SizedBox(height: 18),
          HighlightFigure(label: 'Monthly EMI', value: formatInr(emi), caption: l10n('$n monthly instalments', '$n मासिक किस्तें')),
          const SizedBox(height: 12),
          AppCard(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                ClipRRect(
                  borderRadius: BorderRadius.circular(6),
                  child: SizedBox(
                    height: 10,
                    child: Row(
                      children: [
                        Expanded(
                          flex: ((1 - intShare) * 1000).round().clamp(1, 1000),
                          child: Container(color: AppColors.brandBlue),
                        ),
                        Expanded(
                          flex: (intShare * 1000).round().clamp(1, 1000),
                          child: Container(color: AppColors.brandOrange),
                        ),
                      ],
                    ),
                  ),
                ),
                const SizedBox(height: 10),
                _legend(AppColors.brandBlue, 'Principal', formatInr(_p)),
                _legend(AppColors.brandOrange, 'Total interest', formatInr(totalInt)),
                const Divider(height: 18),
                _legend(null, 'Total amount payable', formatInr(totalPay), bold: true),
              ],
            ),
          ),
          if (rows.isNotEmpty) ...[
            const SizedBox(height: 16),
            Text(
              tr('Year-wise breakdown'),
              style: TextStyle(fontSize: 15, fontWeight: FontWeight.w700, color: AppColors.textPrimary),
            ),
            const SizedBox(height: 8),
            AppCard(
              padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
              child: Column(
                children: [
                  _row('Year', 'Principal', 'Interest', 'Balance', header: true),
                  for (final r in rows) _row('${r.$1}', _short(r.$2), _short(r.$3), _short(r.$4)),
                ],
              ),
            ),
          ],
          const SizedBox(height: 12),
          NoteText(
            tr(
              'Estimate with monthly reducing balance. Actual EMI can differ slightly based on the lender\'s method and processing charges.',
            ),
          ),
        ],
      ),
    );
  }

  String _short(double v) {
    if (v >= 10000000) return '₹${(v / 10000000).toStringAsFixed(2)} Cr';
    if (v >= 100000) return '₹${(v / 100000).toStringAsFixed(2)} L';
    return formatInr(v);
  }

  Widget _legend(Color? c, String l, String v, {bool bold = false}) => Padding(
    padding: const EdgeInsets.symmetric(vertical: 4),
    child: Row(
      children: [
        if (c != null) ...[
          Container(
            width: 10,
            height: 10,
            decoration: BoxDecoration(color: c, shape: BoxShape.circle),
          ),
          const SizedBox(width: 8),
        ],
        Expanded(
          child: Text(
            tr(l),
            style: TextStyle(
              fontSize: 13.5,
              fontWeight: bold ? FontWeight.w700 : FontWeight.w400,
              color: bold ? AppColors.textPrimary : AppColors.textSecondary,
            ),
          ),
        ),
        Text(
          v,
          style: TextStyle(fontSize: 13.5, fontWeight: bold ? FontWeight.w700 : FontWeight.w600, color: AppColors.textPrimary),
        ),
      ],
    ),
  );

  Widget _row(String a, String b, String c, String d, {bool header = false}) {
    final st = TextStyle(
      fontSize: 12.5,
      fontWeight: header ? FontWeight.w600 : FontWeight.w400,
      color: header ? AppColors.textCaption : AppColors.textPrimary,
    );
    return Container(
      padding: const EdgeInsets.symmetric(vertical: 7),
      decoration: const BoxDecoration(
        border: Border(bottom: BorderSide(color: AppColors.cardStroke)),
      ),
      child: Row(
        children: [
          SizedBox(width: 40, child: Text(tr(a), style: st)),
          Expanded(
            child: Text(tr(b), style: st, textAlign: TextAlign.right),
          ),
          Expanded(
            child: Text(tr(c), style: st, textAlign: TextAlign.right),
          ),
          Expanded(
            child: Text(d, style: st, textAlign: TextAlign.right),
          ),
        ],
      ),
    );
  }
}
