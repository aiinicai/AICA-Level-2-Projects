/// Advanced income tax estimate: all heads of income, old-regime deductions
/// and an old vs new comparison. Resident individuals; same slabs and
/// rebates as [computeNewRegime] / [computeOldRegime].
///
/// Rules used (Finance Act 2025, unchanged by Budget 2026):
/// - Salary: standard deduction ₹75,000 (new) / ₹50,000 (old). Old regime
///   also allows exempt allowances (HRA, LTA ...) and professional tax (max ₹2,500).
/// - House property: let-out = rent - municipal tax, less 30%, less home loan
///   interest. Self-occupied: interest up to ₹2 lakh (old only). Loss set off
///   against other income up to ₹2 lakh (old only); nil in the new regime.
/// - Capital gains on listed equity: STCG (111A) 20%; LTCG (112A) 12.5% above
///   ₹1.25 lakh. Other LTCG (112) 12.5%. Other STCG at slab rates. Unused
///   basic exemption is set against these gains.
/// - Deductions (old only): 80C ₹1.5L, 80CCD(1B) ₹50k, 80D ₹25k/₹50k
///   (self, senior) + ₹25k/₹50k (parents), 80E, 80G (eligible amount),
///   80TTA ₹10k (savings interest, below 60) or 80TTB ₹50k (all interest, 60+).
///   Employer NPS 80CCD(2) is allowed in both regimes.
/// - Rebate: new ₹60,000 up to ₹12 lakh total income (not on special-rate
///   gains), with marginal relief; old ₹12,500 up to ₹5 lakh (not on 112A/112).
/// - Cess 4%. Surcharge (above ₹50 lakh) is not included.
library;

import 'dart:math' as math;

import 'tax_engine.dart';

enum HouseType { none, selfOccupied, letOut }

class TaxInputs {
  const TaxInputs({
    this.age = AgeGroup.below60,
    this.salary = 0,
    this.exemptAllowances = 0,
    this.professionalTax = 0,
    this.employerNps = 0,
    this.houseType = HouseType.none,
    this.rent = 0,
    this.municipalTax = 0,
    this.homeLoanInterest = 0,
    this.business = 0,
    this.stcgEquity = 0,
    this.ltcgEquity = 0,
    this.ltcgOther = 0,
    this.stcgOther = 0,
    this.savingsInterest = 0,
    this.otherInterest = 0,
    this.otherIncome = 0,
    this.d80C = 0,
    this.d80CCD1B = 0,
    this.d80DSelf = 0,
    this.d80DParents = 0,
    this.parentsSenior = false,
    this.d80E = 0,
    this.d80G = 0,
  });

  final AgeGroup age;
  final double salary, exemptAllowances, professionalTax, employerNps;
  final HouseType houseType;
  final double rent, municipalTax, homeLoanInterest;
  final double business;
  final double stcgEquity, ltcgEquity, ltcgOther, stcgOther;
  final double savingsInterest, otherInterest, otherIncome;
  final double d80C, d80CCD1B, d80DSelf, d80DParents, d80E, d80G;
  final bool parentsSenior;

  bool get senior => age != AgeGroup.below60;
}

class AdvancedResult {
  AdvancedResult({
    required this.newRegime,
    required this.salary,
    required this.house,
    required this.business,
    required this.otherSources,
    required this.capitalGains,
    required this.deductions,
    required this.taxableNormal,
    required this.totalIncome,
    required this.slabTax,
    required this.cgTax,
    required this.rebate,
    required this.cess,
  });

  final bool newRegime;
  final double salary, house, business, otherSources;

  /// All capital gains (special rate + other STCG).
  final double capitalGains;
  final double deductions;

  /// Income taxed at slab rates, after deductions.
  final double taxableNormal;

  /// Total income (normal + special-rate gains).
  final double totalIncome;
  final double slabTax, cgTax, rebate, cess;

  double get grossTotal => salary + house + business + otherSources + capitalGains;
  double get taxBeforeCess => math.max(0, slabTax + cgTax - rebate);
  double get total => taxBeforeCess + cess;
}

double _min(double a, double b) => a < b ? a : b;
double _pos(double v) => v < 0 ? 0 : v;

AdvancedResult computeAdvanced(TaxInputs i, {required bool newRegime}) {
  // Salary
  final salary = i.salary <= 0
      ? 0.0
      : newRegime
      ? _pos(i.salary - _min(75000, i.salary))
      : _pos(i.salary - i.exemptAllowances - _min(50000, i.salary) - _min(i.professionalTax, 2500));

  // House property
  var house = 0.0;
  switch (i.houseType) {
    case HouseType.none:
      break;
    case HouseType.selfOccupied:
      house = newRegime ? 0 : -_min(i.homeLoanInterest, 200000);
    case HouseType.letOut:
      final nav = _pos(i.rent - i.municipalTax);
      house = nav - nav * 0.30 - i.homeLoanInterest;
  }
  if (house < 0) house = newRegime ? 0 : math.max(house, -200000);

  final business = _pos(i.business);
  final otherSources = _pos(i.savingsInterest) + _pos(i.otherInterest) + _pos(i.otherIncome);

  // Income at slab rates before deductions (other STCG is slab income).
  final gtiNormal = _pos(salary + house + business + otherSources + _pos(i.stcgOther));

  // Deductions
  var ded = _pos(i.employerNps); // 80CCD(2): both regimes
  if (!newRegime) {
    final selfCap = i.senior ? 50000.0 : 25000.0;
    final parentsCap = i.parentsSenior ? 50000.0 : 25000.0;
    final interestDed = i.senior
        ? _min(_pos(i.savingsInterest) + _pos(i.otherInterest), 50000) // 80TTB
        : _min(_pos(i.savingsInterest), 10000); // 80TTA
    ded +=
        _min(_pos(i.d80C), 150000) +
        _min(_pos(i.d80CCD1B), 50000) +
        _min(_pos(i.d80DSelf), selfCap) +
        _min(_pos(i.d80DParents), parentsCap) +
        _pos(i.d80E) +
        _pos(i.d80G) +
        interestDed;
  }
  ded = _min(ded, gtiNormal);
  final taxableNormal = gtiNormal - ded;

  // Special-rate capital gains, with unused basic exemption set against them.
  var a111A = _pos(i.stcgEquity);
  var a112 = _pos(i.ltcgOther);
  var a112A = _pos(i.ltcgEquity - 125000);
  var shortfall = _pos(basicExemption(newRegime: newRegime, age: i.age) - taxableNormal);
  double use(double amount) {
    final u = _min(amount, shortfall);
    shortfall -= u;
    return amount - u;
  }

  a111A = use(a111A);
  a112 = use(a112);
  a112A = use(a112A);

  final specialGross = _pos(i.stcgEquity) + _pos(i.ltcgEquity) + _pos(i.ltcgOther);
  final totalIncome = taxableNormal + specialGross;

  final slab = slabTax(taxableNormal, newRegime: newRegime, age: i.age);
  final tax111A = a111A * 0.20;
  final cgTax = tax111A + (a112 + a112A) * 0.125;

  var rebate = 0.0;
  if (newRegime) {
    if (totalIncome <= 1200000) {
      rebate = _min(slab, 60000);
    } else if (specialGross == 0 && slab > totalIncome - 1200000) {
      rebate = slab - (totalIncome - 1200000); // marginal relief
    }
  } else if (totalIncome <= 500000) {
    rebate = _min(slab + tax111A, 12500);
  }
  final before = _pos(slab + cgTax - rebate);
  return AdvancedResult(
    newRegime: newRegime,
    salary: salary,
    house: house,
    business: business,
    otherSources: otherSources,
    capitalGains: specialGross + _pos(i.stcgOther),
    deductions: ded,
    taxableNormal: taxableNormal,
    totalIncome: totalIncome,
    slabTax: slab,
    cgTax: cgTax,
    rebate: rebate,
    cess: (before * 0.04).roundToDouble(),
  );
}
