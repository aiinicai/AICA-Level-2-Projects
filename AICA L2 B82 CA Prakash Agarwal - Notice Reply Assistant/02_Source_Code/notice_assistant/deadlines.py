"""Works out the reply due date and how urgent the notice is.

Order of priority:
  1. A specific date written in the notice ("on or before 26.12.2026")
  2. A period written in the notice ("within 15 days"), counted from the notice date
  3. The statutory period for that form from the knowledge base
  4. Nothing - the user must enter the date manually
"""

from __future__ import annotations

import calendar
from dataclasses import dataclass
from datetime import date, timedelta


@dataclass
class Deadline:
    due_date: date | None
    basis: str
    days_left: int | None
    status: str  # OVERDUE / CRITICAL / URGENT / OK / UNKNOWN
    verify: bool


def add_working_days(start: date, days: int) -> date:
    """Adds working days, skipping Sundays only (conservative - gives the earlier date)."""
    current, added = start, 0
    while added < days:
        current += timedelta(days=1)
        if current.weekday() != 6:
            added += 1
    return current


def add_months(start: date, months: int) -> date:
    month = start.month - 1 + months
    year = start.year + month // 12
    month = month % 12 + 1
    day = min(start.day, calendar.monthrange(year, month)[1])
    return date(year, month, day)


def classify(days_left: int | None) -> str:
    if days_left is None:
        return "UNKNOWN"
    if days_left < 0:
        return "OVERDUE"
    if days_left <= 3:
        return "CRITICAL"
    if days_left <= 7:
        return "URGENT"
    return "OK"


def compute_deadline(facts, rule: dict | None, today: date | None = None,
                     manual_due: date | None = None) -> Deadline:
    today = today or date.today()
    verify = bool(rule and rule.get("verify"))

    if manual_due:
        due, basis = manual_due, "Entered manually by the user"
    elif facts.stated_due_date:
        due, basis = facts.stated_due_date, "Date stated in the notice"
    elif facts.stated_days and facts.notice_date:
        if facts.stated_working_days:
            due = add_working_days(facts.notice_date, facts.stated_days)
            basis = f"{facts.stated_days} working days stated in the notice, counted from the notice date (Sundays excluded)"
            verify = True
        else:
            due = facts.notice_date + timedelta(days=facts.stated_days)
            basis = f"{facts.stated_days} days stated in the notice, counted from the notice date"
    elif rule and rule.get("period_days") and facts.notice_date:
        n, unit = rule["period_days"], rule.get("period_unit")
        if unit == "months":
            due = add_months(facts.notice_date, n)
            basis = f"Statutory period of {n} months from {rule['period_from']} ({rule['legal_basis']})"
        elif unit == "working_days":
            due = add_working_days(facts.notice_date, n)
            basis = f"Statutory period of {n} working days from {rule['period_from']} (Sundays excluded)"
            verify = True
        else:
            due = facts.notice_date + timedelta(days=n)
            basis = f"Statutory period of {n} days from {rule['period_from']}"
        basis += " - counted from the notice date; recount if the date of service was later"
    else:
        return Deadline(None, "Not found - please enter the due date manually", None, "UNKNOWN", True)

    days_left = (due - today).days
    return Deadline(due, basis, days_left, classify(days_left), verify)
