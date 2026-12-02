"""Decides whether a task is due on a given date.

freq_type values:
  once      - only on start_date
  daily     - every day
  alternate - every 2nd day from start_date
  weekly    - on chosen weekdays (freq_days = "0,2,4", Mon=0)
  every15   - every 15 days from start_date
  monthly   - same day-of-month as start_date (clamped to month end)
  quarterly - same day-of-month, every 3rd month from start_date
  custom    - every `freq_interval` units of `freq_unit` (days/weeks/months)
"""
from calendar import monthrange
from datetime import date

FREQUENCIES = {
    "daily": "Daily",
    "alternate": "Alternate days",
    "weekly": "Weekly (choose days)",
    "every15": "Every 15 days",
    "monthly": "Monthly",
    "quarterly": "Quarterly (every 3 months)",
    "once": "Only once",
    "custom": "Custom (every N days/weeks/months)",
}


def _months_between(a: date, b: date) -> int:
    return (b.year - a.year) * 12 + (b.month - a.month)


def is_due(task: dict, day: date) -> bool:
    start = date.fromisoformat(task["start_date"])
    if day < start:
        return False
    end = task.get("end_date")
    if end and day > date.fromisoformat(end):
        return False

    ft = task["freq_type"]
    delta = (day - start).days

    if ft == "once":
        return delta == 0
    if ft == "daily":
        return True
    if ft == "alternate":
        return delta % 2 == 0
    if ft == "every15":
        return delta % 15 == 0
    if ft == "weekly":
        days = [int(x) for x in str(task.get("freq_days") or "").split(",") if x != ""]
        if not days:
            days = [start.weekday()]
        return day.weekday() in days
    if ft == "monthly":
        last = monthrange(day.year, day.month)[1]
        return day.day == min(start.day, last)
    if ft == "quarterly":
        last = monthrange(day.year, day.month)[1]
        return _months_between(start, day) % 3 == 0 and day.day == min(start.day, last)
    if ft == "custom":
        n = max(1, int(task.get("freq_interval") or 1))
        unit = task.get("freq_unit") or "days"
        if unit == "days":
            return delta % n == 0
        if unit == "weeks":
            return delta % (7 * n) == 0
        if unit == "months":
            if _months_between(start, day) % n != 0:
                return False
            last = monthrange(day.year, day.month)[1]
            return day.day == min(start.day, last)
    raise ValueError(f"Unknown frequency: {ft}/{task.get('freq_unit')}")
