"""
Payroll Simplified - calculation rules for Shardul House.

Only calculations live here: no screens, no files, no database.
Every rule approved in the plan is one short function, so it can be
checked and tested on its own.

Days are kept as Decimal so that half days stay exact.
"""
from calendar import monthrange
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal, ROUND_HALF_UP

ANNUAL_LEAVE = Decimal(12)
BONUS_PERCENT = Decimal("8.33")
STANDARD_IN = 10 * 60 + 30      # 10:30 am, in minutes from midnight
STANDARD_OUT = 18 * 60 + 30     # 6:30 pm


def D(value):
    return Decimal(str(value))


def rupee(value):
    """Round to the nearest rupee; 50 paise goes up."""
    return int(D(value).quantize(Decimal(1), rounding=ROUND_HALF_UP))


def month_days(year, month):
    return monthrange(year, month)[1]


def leave_year_start(year, month):
    """The leave year runs from April to March. Returns its first year."""
    return year if month >= 4 else year - 1


# ---------------------------------------------------------------- leave

def _months_from_april(day):
    return (day.month - 4) % 12         # April = 0 ... March = 11


def leave_allotted(joined, start_year):
    """Leave credited for the year: 12, or 1 per month for a mid-year joiner."""
    first, last = date(start_year, 4, 1), date(start_year + 1, 3, 31)
    if joined <= first:
        return ANNUAL_LEAVE
    if joined > last:
        return Decimal(0)
    return ANNUAL_LEAVE - _months_from_april(joined)


def leave_after_resignation(joined, left, start_year):
    """1 day per month worked; joining and last months count in full."""
    first, last = date(start_year, 4, 1), date(start_year + 1, 3, 31)
    if left < first or joined > last or left < joined:
        return Decimal(0)
    begin, end = max(joined, first), min(left, last)
    return Decimal(_months_from_april(end) - _months_from_april(begin) + 1)


def credit_for_month(joined, left, year, month):
    """Leave credited (or reversed) automatically in this month."""
    start_year = leave_year_start(year, month)
    credit = Decimal(0)
    if month == 4 and joined < date(year, 4, 1):
        credit += ANNUAL_LEAVE
    elif (joined.year, joined.month) == (year, month):
        credit += leave_allotted(joined, start_year)
    if left and (left.year, left.month) == (year, month):
        credit += (leave_after_resignation(joined, left, start_year)
                   - leave_allotted(joined, start_year))
    return credit


@dataclass
class LeaveResult:
    opening: Decimal
    allotted: Decimal
    sundays: Decimal
    adjustment: Decimal
    taken: Decimal
    proposed_unpaid: Decimal    # what the software suggests
    unpaid: Decimal             # what is actually deducted
    closing: Decimal

    @property
    def overridden(self):
        return self.unpaid != self.proposed_unpaid


def leave_for_month(opening, allotted=0, sundays=0, adjustment=0, taken=0,
                    deduct=None, resigned=False):
    """
    taken      : normal leave only. Discretionary leave is never passed here.
    adjustment : manual leave added (+) or deducted (-) by management.
    deduct     : None accepts the proposal; any number overrides it.

    A negative balance carried from earlier months is not proposed again:
    only this month's own excess is. On resignation all of it is proposed.
    """
    opening, allotted, sundays = D(opening), D(allotted), D(sundays)
    adjustment, taken = D(adjustment), D(taken)
    if sundays < 0 or taken < 0:
        raise ValueError("Leave taken and Sundays worked cannot be negative.")
    balance = opening + allotted + sundays + adjustment - taken
    shortage = max(Decimal(0), -balance)
    proposed = shortage if resigned else min(shortage, taken)
    unpaid = proposed if deduct is None else D(deduct)
    if unpaid < 0 or unpaid > shortage:
        raise ValueError(f"Deduction must be between 0 and {shortage} days.")
    return LeaveResult(opening, allotted, sundays, adjustment, taken,
                       proposed, unpaid, balance + unpaid)


def close_leave_year(closing, carry_negative=True):
    """On 31 March. Returns (days to encash, opening balance on 1 April)."""
    closing = D(closing)
    if closing >= 0:
        return closing, Decimal(0)
    return Decimal(0), closing if carry_negative else Decimal(0)


# ---------------------------------------------------------------- hours

@dataclass
class DayHours:
    early_arrival: int = 0
    late_sitting: int = 0
    late_arrival: int = 0
    early_leaving: int = 0
    sunday_minutes: int = 0     # shown, never counted

    @property
    def extra(self):
        return self.early_arrival + self.late_sitting

    @property
    def shortfall(self):
        return self.late_arrival + self.early_leaving

    @property
    def net(self):
        return self.extra - self.shortfall


def hours_for_day(time_in, time_out, start=STANDARD_IN, end=STANDARD_OUT,
                  sunday=False, half_day=False):
    """Times are minutes from midnight. There is no grace period."""
    if time_out <= time_in:
        raise ValueError("Out time must be after in time.")
    if sunday:
        return DayHours(sunday_minutes=time_out - time_in)
    if half_day:
        return DayHours()
    return DayHours(early_arrival=max(0, start - time_in),
                    late_sitting=max(0, time_out - end),
                    late_arrival=max(0, time_in - start),
                    early_leaving=max(0, end - time_out))


def minutes_to_days(minutes, per_day):
    """Shortfall leave: 8 extra hours are +1 day, 8 short hours are -1 day."""
    return (D(minutes) / D(per_day)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def show_minutes(minutes):
    sign = "-" if minutes < 0 else ""
    return f"{sign}{abs(minutes) // 60}:{abs(minutes) % 60:02d}"


# --------------------------------------------------------------- salary

def days_employed(joined, left, year, month):
    first = date(year, month, 1)
    last = date(year, month, month_days(year, month))
    begin = max(first, joined)
    end = min(last, left) if left else last
    return max(0, (end - begin).days + 1)


def pay_days(joined, left, year, month, unpaid=0):
    return max(Decimal(0), D(days_employed(joined, left, year, month)) - D(unpaid))


def rate_for_month(rates, year, month):
    """rates = {(year, month): {firm: monthly rate}}; the latest one applies."""
    past = [key for key in rates if key <= (year, month)]
    if not past:
        raise ValueError(f"No salary rate entered for {month:02d}/{year}.")
    return rates[max(past)]


def firm_salary(rate, days, total_days):
    """Each firm: monthly rate / days in month x pay days, to the rupee."""
    return {firm: rupee(D(amount) * D(days) / D(total_days))
            for firm, amount in rate.items()}


@dataclass
class MonthPay:
    salary: dict                                    # firm -> rupees
    encashment: dict = field(default_factory=dict)  # leave paid in cash
    arrears: dict = field(default_factory=dict)
    incentive: dict = field(default_factory=dict)
    other: dict = field(default_factory=dict)       # LIC, reimbursements
    deduction: dict = field(default_factory=dict)   # short hours; kept as minus figures

    def firm_total(self, firm):
        return sum(part.get(firm, 0) for part in
                   (self.salary, self.encashment, self.arrears,
                    self.incentive, self.other, self.deduction))

    def bonus_base(self):
        """Salary and arrears only."""
        firms = set(self.salary) | set(self.arrears)
        return {f: self.salary.get(f, 0) + self.arrears.get(f, 0) for f in firms}


def salary_with_encashment(rate, days, total_days, unused):
    """Unused leave is added to pay days. Kept apart, as bonus excludes it."""
    plain = firm_salary(rate, days, total_days)
    full = firm_salary(rate, D(days) + D(unused), total_days)
    return plain, {firm: full[firm] - plain[firm] for firm in rate}


# ---------------------------------------------------------------- bonus

def split_exactly(total, weights):
    """Split whole rupees in ratio, so that the parts add up to the total."""
    weight_sum = sum(D(w) for w in weights.values())
    if weight_sum == 0:
        return {key: 0 for key in weights}
    exact = {k: D(total) * D(w) / weight_sum for k, w in weights.items()}
    parts = {k: int(v) for k, v in exact.items()}
    left_over = total - sum(parts.values())
    for key in sorted(exact, key=lambda k: exact[k] - parts[k], reverse=True)[:left_over]:
        parts[key] += 1
    return parts


def yearly_bonus(months, percent=BONUS_PERCENT):
    """months = bonus_base() of each month from October to September."""
    paid = {}
    for month in months:
        for firm, amount in month.items():
            paid[firm] = paid.get(firm, 0) + amount
    total = rupee(D(sum(paid.values())) * D(percent) / 100)
    return total, split_exactly(total, paid)
