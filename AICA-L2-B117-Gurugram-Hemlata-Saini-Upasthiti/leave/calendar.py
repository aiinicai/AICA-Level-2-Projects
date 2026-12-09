"""
Working calendar for a company: is a day a holiday, a weekly off or a working day?
"""
import calendar as _cal
import datetime

from .models import Holiday

DAY_INITIALS = ["M", "TU", "W", "TH", "F", "SA", "SU"]     # same as the attendance register


def month_days(year, month):
    n = _cal.monthrange(year, month)[1]
    return [datetime.date(year, month, d) for d in range(1, n + 1)]


def month_start(d: datetime.date) -> datetime.date:
    return d.replace(day=1)


def add_months(d: datetime.date, n: int) -> datetime.date:
    m = d.month - 1 + n
    return datetime.date(d.year + m // 12, m % 12 + 1, 1)


def fy_bounds(company, fy: int):
    start = datetime.date(fy, company.fy_start_month, 1)
    end = add_months(start, 12) - datetime.timedelta(days=1)
    return start, end


class CompanyCalendar:
    """Loads a company's holidays once and answers day questions quickly."""

    def __init__(self, company, start=None, end=None):
        self.company = company
        self.weekly_offs = company.weekly_off_days
        qs = Holiday.objects.filter(company=company)
        if start:
            qs = qs.filter(date__gte=start)
        if end:
            qs = qs.filter(date__lte=end)
        self.holidays = {h.date: h.name for h in qs}

    def kind(self, day: datetime.date) -> str:
        """'holiday', 'weekly_off' or 'working'."""
        if day in self.holidays:
            return "holiday"
        if day.weekday() in self.weekly_offs:
            return "weekly_off"
        return "working"

    def is_working(self, day) -> bool:
        return self.kind(day) == "working"

    def default_status(self, day) -> str:
        """Status shown when nothing is marked: H, WO or '' (unmarked)."""
        k = self.kind(day)
        return "H" if k == "holiday" else ("WO" if k == "weekly_off" else "")

    def previous_working_day(self, day, max_back=15):
        d = day - datetime.timedelta(days=1)
        for _ in range(max_back):
            if self.is_working(d):
                return d
            d -= datetime.timedelta(days=1)
        return None
