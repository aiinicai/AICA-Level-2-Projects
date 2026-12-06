/// Income tax estimate for resident individuals, AY 2026-27 (FY 2025-26).
///
/// Figures from the Finance Act 2025 as understood at build time.
/// MUST be re-checked against incometax.gov.in before release.
///
/// New regime (sec 115BAC): 0-4L nil, 4-8L 5%, 8-12L 10%, 12-16L 15%,
/// 16-20L 20%, 20-24L 25%, above 24L 30%. Rebate u/s 87A up to ₹60,000
/// when total income is up to ₹12 lakh, with marginal relief just above.
///
/// Old regime: basic exemption ₹2.5L (below 60), ₹3L (60-79), ₹5L (80+);
/// 5% up to ₹5L, 20% for 5-10L, 30% above 10L. Rebate u/s 87A up to
/// ₹12,500 when total income is up to ₹5 lakh.
///
/// Health & education cess 4%. Surcharge (income above ₹50 lakh) is NOT
/// included; the UI says so.
library;

import '../../app/lang.dart';

enum AgeGroup { below60, from60to80, above80 }

class SlabLine {
  const SlabLine(this.label, this.tax);
  final String label;
  final double tax;
}

class RegimeResult {
  RegimeResult({required this.lines, required this.slabTax, required this.rebate, required this.cess});
  final List<SlabLine> lines;
  final double slabTax;
  final double rebate;
  final double cess;
  double get taxAfterRebate => slabTax - rebate;
  double get total => taxAfterRebate + cess;
}

class _Slab {
  const _Slab(this.from, this.to, this.rate);
  final double from;
  final double? to;
  final double rate;
}

const _newSlabs = [
  _Slab(0, 400000, 0),
  _Slab(400000, 800000, 0.05),
  _Slab(800000, 1200000, 0.10),
  _Slab(1200000, 1600000, 0.15),
  _Slab(1600000, 2000000, 0.20),
  _Slab(2000000, 2400000, 0.25),
  _Slab(2400000, null, 0.30),
];

List<_Slab> _oldSlabs(AgeGroup age) {
  final exempt = switch (age) {
    AgeGroup.below60 => 250000.0,
    AgeGroup.from60to80 => 300000.0,
    AgeGroup.above80 => 500000.0,
  };
  return [
    _Slab(0, exempt, 0),
    if (exempt < 500000) _Slab(exempt, 500000, 0.05),
    const _Slab(500000, 1000000, 0.20),
    const _Slab(1000000, null, 0.30),
  ];
}

String _lakh(double v) {
  final l = v / 100000;
  return l == l.roundToDouble() ? '₹${l.toStringAsFixed(0)}L' : '₹${l.toStringAsFixed(1)}L';
}

RegimeResult _compute(double income, List<_Slab> slabs) {
  final lines = <SlabLine>[];
  var tax = 0.0;
  for (final s in slabs) {
    if (income <= s.from) break;
    final upper = s.to == null ? income : (income < s.to! ? income : s.to!);
    final t = (upper - s.from) * s.rate;
    tax += t;
    final label = s.rate == 0
        ? l10n('Up to ${_lakh(s.to ?? income)}', '${_lakh(s.to ?? income)} तक')
        : s.to == null
        ? l10n('Above ${_lakh(s.from)} at ${(s.rate * 100).round()}%', '${_lakh(s.from)} से ऊपर ${(s.rate * 100).round()}%')
        : l10n(
            '${_lakh(s.from)} to ${_lakh(s.to!)} at ${(s.rate * 100).round()}%',
            '${_lakh(s.from)} से ${_lakh(s.to!)} पर ${(s.rate * 100).round()}%',
          );
    lines.add(SlabLine(label, t));
  }
  return RegimeResult(lines: lines, slabTax: tax, rebate: 0, cess: 0);
}

RegimeResult computeNewRegime(double income) {
  final r = _compute(income, _newSlabs);
  var rebate = 0.0;
  if (income <= 1200000) {
    rebate = r.slabTax < 60000 ? r.slabTax : 60000;
  } else {
    // Marginal relief: tax cannot exceed the income above ₹12 lakh.
    final excess = income - 1200000;
    if (r.slabTax > excess) rebate = r.slabTax - excess;
  }
  final after = r.slabTax - rebate;
  return RegimeResult(lines: r.lines, slabTax: r.slabTax, rebate: rebate, cess: (after * 0.04).roundToDouble());
}

RegimeResult computeOldRegime(double income, AgeGroup age) {
  final r = _compute(income, _oldSlabs(age));
  final rebate = income <= 500000 ? (r.slabTax < 12500 ? r.slabTax : 12500.0) : 0.0;
  final after = r.slabTax - rebate;
  return RegimeResult(lines: r.lines, slabTax: r.slabTax, rebate: rebate, cess: (after * 0.04).roundToDouble());
}

/// Tax on [income] at the regime's slab rates, before rebate and cess.
double slabTax(double income, {required bool newRegime, AgeGroup age = AgeGroup.below60}) =>
    _compute(income, newRegime ? _newSlabs : _oldSlabs(age)).slabTax;

/// Basic exemption limit (income taxed at nil).
double basicExemption({required bool newRegime, AgeGroup age = AgeGroup.below60}) => newRegime
    ? 400000
    : switch (age) {
        AgeGroup.below60 => 250000,
        AgeGroup.from60to80 => 300000,
        AgeGroup.above80 => 500000,
      };
