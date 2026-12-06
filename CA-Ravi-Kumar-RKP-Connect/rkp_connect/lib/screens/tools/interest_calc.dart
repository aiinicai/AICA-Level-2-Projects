/// Pure calculation helpers for the Interest & Late Fee tool.
/// Figures as per law at build time; the firm should review.
library;

DateTime _d(DateTime x) => DateTime(x.year, x.month, x.day);

int daysLate(DateTime due, DateTime actual) {
  final n = _d(actual).difference(_d(due)).inDays;
  return n > 0 ? n : 0;
}

/// Months "or part of a month" after [due] up to [actual] (sec 234A style).
int monthsOrPartAfter(DateTime due, DateTime actual) {
  if (!_d(actual).isAfter(_d(due))) return 0;
  final s = _d(due).add(const Duration(days: 1));
  final e = _d(actual);
  return (e.year - s.year) * 12 + (e.month - s.month) + (e.day >= s.day ? 1 : 0);
}

/// Calendar months touched from [from] to [to] (TRACES method for 201(1A)).
int calendarMonths(DateTime from, DateTime to) {
  if (_d(to).isBefore(_d(from))) return 0;
  return (to.year - from.year) * 12 + (to.month - from.month) + 1;
}

/// GST interest u/s 50(1): 18% p.a. per day of delay.
double gstInterest(double tax, int days) => tax * 0.18 * days / 365;

enum GstTurnover { upTo1_5Cr, upTo5Cr, above5Cr }

/// GSTR-3B / GSTR-1 late fee (CGST + SGST together) per Notifications
/// 19/2021 and 20/2021-CT: ₹50 a day (₹20 for nil), capped by turnover.
double gstLateFee({required int days, required bool nil, required GstTurnover turnover}) {
  final perDay = nil ? 20 : 50;
  final cap = nil
      ? 500
      : switch (turnover) {
          GstTurnover.upTo1_5Cr => 2000,
          GstTurnover.upTo5Cr => 5000,
          GstTurnover.above5Cr => 10000,
        };
  final fee = (days * perDay).toDouble();
  return fee > cap ? cap.toDouble() : fee;
}

/// Sec 234F fee for a return filed after the 139(1) due date.
double itrLateFee({required bool late, required bool incomeUpTo5L}) => !late ? 0 : (incomeUpTo5L ? 1000 : 5000);

/// Sec 234A: 1% per month or part on tax unpaid, from due date to filing.
double interest234A(double taxDue, DateTime due, DateTime filed) => taxDue * 0.01 * monthsOrPartAfter(due, filed);

/// TDS deposit due date: 7th of next month; 30 April for deductions in March.
DateTime tdsDepositDue(DateTime deducted) =>
    deducted.month == 3 ? DateTime(deducted.year, 4, 30) : DateTime(deducted.year, deducted.month + 1, 7);

/// Sec 234E: ₹200 a day, not more than the TDS amount.
double fee234E(int days, double tds) {
  final f = days * 200.0;
  return f > tds ? tds : f;
}
