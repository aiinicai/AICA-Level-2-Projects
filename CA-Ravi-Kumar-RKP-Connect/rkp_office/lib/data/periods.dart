/// Period maths for recurring services (Practive-like), Indian financial year
/// (April to March). Pure Dart, no Firebase: unit tested.
library;

enum Frequency { monthly, quarterly, yearly }

Frequency frequencyFrom(String? s) => switch (s) {
  'monthly' => Frequency.monthly,
  'quarterly' => Frequency.quarterly,
  _ => Frequency.yearly,
};

/// One period of work: "Oct 2026", "Q2 2026-27" or "2026-27".
class Period {
  const Period(this.key, this.label, this.start, this.end, this.fy);

  /// Stable id part, e.g. 2026-10, 2026-27-Q2, 2026-27.
  final String key;
  final String label;
  final DateTime start;

  /// Last day of the period.
  final DateTime end;

  /// Financial year the period belongs to, e.g. 2026-27.
  final String fy;

  @override
  String toString() => label;
}

const _months = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
String monthName(int m) => _months[(m - 1) % 12];

/// FY label for a date: 15 May 2026 -> 2026-27, 10 Feb 2027 -> 2026-27.
String fyOf(DateTime d) {
  final y = d.month >= 4 ? d.year : d.year - 1;
  return '$y-${((y + 1) % 100).toString().padLeft(2, '0')}';
}

int fyStartYear(String fy) => int.parse(fy.substring(0, 4));

DateTime _day(int y, int m, int d) {
  // Normalise month overflow, then clamp the day to the month length.
  final first = DateTime(y, m, 1);
  final last = DateTime(first.year, first.month + 1, 0).day;
  return DateTime(first.year, first.month, d.clamp(1, last));
}

/// The period that contains [d].
Period periodOf(Frequency f, DateTime d) {
  switch (f) {
    case Frequency.monthly:
      final s = DateTime(d.year, d.month, 1);
      return Period(
        '${d.year}-${d.month.toString().padLeft(2, '0')}',
        '${monthName(d.month)} ${d.year}',
        s,
        DateTime(d.year, d.month + 1, 0),
        fyOf(s),
      );
    case Frequency.quarterly:
      final fy = fyOf(d);
      final y = fyStartYear(fy);
      final q = ((d.month + 8) % 12) ~/ 3 + 1; // Apr-Jun = 1 ... Jan-Mar = 4
      final s = DateTime(y, 4 + (q - 1) * 3, 1);
      return Period('$fy-Q$q', 'Q$q $fy', s, DateTime(s.year, s.month + 3, 0), fy);
    case Frequency.yearly:
      final fy = fyOf(d);
      final y = fyStartYear(fy);
      return Period(fy, 'FY $fy', DateTime(y, 4, 1), DateTime(y + 1, 3, 31), fy);
  }
}

Period nextPeriod(Frequency f, Period p) => periodOf(f, p.end.add(const Duration(days: 1)));
Period previousPeriod(Frequency f, Period p) => periodOf(f, p.start.subtract(const Duration(days: 1)));

/// When a service's task is created and due, for one period.
///
/// The schedule counts from an anchor month: the period's first month
/// ([forCompletedPeriod] false, "currently running period") or the first month
/// after the period ends (true, "recently completed period"). Creation is on
/// [creationDay] of anchor + [creationMonthOffset] months; due is on [dueDay]
/// of the creation month + [dueMonthOffset] months; target is creation +
/// [targetDays] days (0 = no target).
class Schedule {
  const Schedule({
    required this.frequency,
    this.forCompletedPeriod = true,
    this.creationDay = 1,
    this.creationMonthOffset = 0,
    this.dueDay = 1,
    this.dueMonthOffset = 0,
    this.targetDays = 0,
  });

  final Frequency frequency;
  final bool forCompletedPeriod;
  final int creationDay;
  final int creationMonthOffset;
  final int dueDay;
  final int dueMonthOffset;
  final int targetDays;

  DateTime _anchor(Period p) => forCompletedPeriod ? DateTime(p.end.year, p.end.month + 1, 1) : p.start;

  DateTime creationDate(Period p) {
    final a = _anchor(p);
    return _day(a.year, a.month + creationMonthOffset, creationDay);
  }

  DateTime dueDate(Period p) {
    final c = creationDate(p);
    return _day(c.year, c.month + dueMonthOffset, dueDay);
  }

  DateTime? targetDate(Period p) => targetDays <= 0 ? null : creationDate(p).add(Duration(days: targetDays));

  /// Periods whose creation date falls in [from, to] (both inclusive, dates only).
  List<Period> periodsCreatedBetween(DateTime from, DateTime to) {
    final f = DateTime(from.year, from.month, from.day);
    final t = DateTime(to.year, to.month, to.day);
    // Start a little before: a period's creation can be up to ~2 years after it starts.
    var p = periodOf(frequency, DateTime(f.year - 3, f.month, 1));
    final out = <Period>[];
    for (var i = 0; i < 400; i++) {
      final c = creationDate(p);
      if (c.isAfter(t)) break;
      if (!c.isBefore(f)) out.add(p);
      p = nextPeriod(frequency, p);
    }
    return out;
  }

  /// Yearly UI: creation on (day, month) of every year.
  static int yearlyOffsetForMonth(int month) => (month - 4 + 12) % 12;
  static int monthForYearlyOffset(int offset) => (offset + 3) % 12 + 1;
}
