"""
Reports.

Every report is a function  f(ctx) -> Table  registered in REPORTS. `ctx` holds the company,
the date range, the filtered employees and a DayData object that loads attendance, stand-up
mentions, daily updates and timesheet hours for the whole range once (fast for ~500 people).

A Table is just a title, column labels and rows of plain values. The same Table is shown on
screen and exported to Excel (reports/views.py), so the two never disagree.

"Expected" (used by the missing / compliance reports and the PowerPoint):
    a working day (not a weekly off or holiday), the employee was on the rolls, and was not
    on full-day leave. Unmarked days and half-day leave still count as expected.
"""
from __future__ import annotations

import datetime
from collections import defaultdict
from dataclasses import dataclass, field
from decimal import Decimal

from django.db.models import Q

from attendance.models import EXCEPTIONAL, PRESENT, AttendanceDay
from core.models import AuditLog
from feeds.compoff import ledger
from feeds.models import CompOffCredit, DailyUpdate, TimesheetDay
from leave.balances import balances, ensure_accruals, quota_types
from leave.calendar import CompanyCalendar
from masters.models import Employee
from standup.models import Discrepancy, ExceptionCase, ImportBatch, StandupRow, standup_done

WORKING_CODES = {PRESENT, EXCEPTIONAL}


@dataclass
class Table:
    title: str
    columns: list
    rows: list = field(default_factory=list)
    note: str = ""
    num_cols: set = field(default_factory=set)       # right-aligned column indexes


# ================================================================ filters
FILTERS = [
    ("department", "Department", "department_id"),
    ("project", "Project", "project_id"),
    ("team", "Team", "team_id"),
    ("team_leader", "Team leader", "team_leader_id"),
    ("reporting_manager", "Reporting manager", "reporting_manager_id"),
    ("designation", "Designation", "designation_id"),
    ("employee_type", "Employee type", "employee_type"),
    ("employee", "Employee", "pk"),
]


def filtered_employees(company, params, start=None, end=None):
    """Employees of the company matching the filters, and on the rolls at some point in the range."""
    qs = Employee.objects.filter(company=company).select_related(
        "department", "project", "team", "designation", "team_leader", "reporting_manager")
    for key, _label, field_name in FILTERS:
        v = params.get(key)
        if v:
            qs = qs.filter(**{field_name: v})
    if start:
        qs = qs.filter(Q(last_working_day__isnull=True) | Q(last_working_day__gte=start))
    if end:
        qs = qs.filter(Q(date_of_joining__isnull=True) | Q(date_of_joining__lte=end))
    return list(qs.order_by("name"))


def days_between(start, end):
    d = start
    while d <= end:
        yield d
        d += datetime.timedelta(days=1)


class DayData:
    """Everything known about each employee-day in a range, loaded in a few queries."""

    def __init__(self, company, employees, start, end):
        self.company, self.start, self.end = company, start, end
        self.employees = employees
        ids = [e.pk for e in employees]
        self.cal = CompanyCalendar(company, start, end)
        self.att = {(a.employee_id, a.date): a for a in AttendanceDay.objects.filter(
            company=company, employee_id__in=ids, date__range=(start, end))}
        self.daily = {(u.employee_id, u.date): u for u in DailyUpdate.objects.filter(
            company=company, employee_id__in=ids, date__range=(start, end))}
        self.hours = {(t.employee_id, t.date): t.hours for t in TimesheetDay.objects.filter(
            company=company, employee_id__in=ids, date__range=(start, end))}
        # chat lines saved by an import + manual marks on the Stand-up grid
        self.standup = standup_done(company, ids, start, end)
        # what the stand-up chat said for the day (P, EL, CL/P …); manual marks show as "Attended (marked)"
        self.standup_said = {}
        for r in StandupRow.objects.filter(
                post__batch__company=company, post__batch__state=ImportBatch.CONFIRMED, employee_id__in=ids,
                post__date__range=(start, end), action=StandupRow.SAVE).exclude(result__startswith="Held back") \
                .values("employee_id", "post__date", "first_half", "second_half"):
            f, sec = r["first_half"], r["second_half"]
            self.standup_said[(r["employee_id"], r["post__date"])] = f if f == sec else f"{f}/{sec}"
        for k in self.standup:
            self.standup_said.setdefault(k, "Attended (marked)")

    def status(self, e, d):
        a = self.att.get((e.pk, d))
        return a.label if a else self.cal.default_status(d)

    def full_leave(self, e, d):
        a = self.att.get((e.pk, d))
        return bool(a) and a.first_half not in WORKING_CODES and a.second_half not in WORKING_CODES

    def present(self, e, d):
        a = self.att.get((e.pk, d))
        return bool(a) and PRESENT in (a.first_half, a.second_half)

    def expected(self, e, d):
        return d >= self.company.tracking_start and self.cal.is_working(d) and e.is_active_on(d) and not self.full_leave(e, d)

    def expected_days(self, e):
        return [d for d in days_between(self.start, self.end) if self.expected(e, d)]


def emp_cols(e):
    return [e.employee_id, e.name + ("*" if e.is_intern else ""), str(e.project or ""),
            e.team_leader.name if e.team_leader_id else ""]


EMP_HEAD = ["Employee ID", "Name", "Project", "Team leader"]


def n(v):
    """Decimals shown without trailing zeros."""
    if isinstance(v, Decimal):
        v = float(v)
    if isinstance(v, float):
        return int(v) if v == int(v) else round(v, 2)
    return v


# ================================================================ reports
def leave_summary(ctx):
    types = quota_types()
    ensure_accruals(ctx.company, min(ctx.end, datetime.date.today()))
    bal = balances(ctx.company, ctx.employees, ctx.end, types)
    cols = EMP_HEAD[:2] + ["Type"]
    t = Table(f"Leave summary as of {ctx.end:%d-%m-%Y}", cols + [
        "Brought forward", "Quota", "Intern additions", "Taken to opening", "Taken since", "Remaining"])
    t.num_cols = set(range(3, 9))
    for e in ctx.employees:
        for ty in types:
            b = bal[e.pk][ty.code]
            t.rows.append(emp_cols(e)[:2] + [ty.code, n(b.brought_forward), n(b.quota), n(b.accrued), n(b.taken_opening),
                                              n(b.taken_since), n(b.remaining)])
    return t


def leave_detail(ctx):
    t = Table("Leave detail", EMP_HEAD + ["Date", "Day", "Status", "Source", "Chat text / remark"])
    for e in ctx.employees:
        for d in days_between(ctx.start, ctx.end):
            a = ctx.data.att.get((e.pk, d))
            if a and (a.first_half not in WORKING_CODES or a.second_half not in WORKING_CODES):
                t.rows.append(emp_cols(e) + [d, d.strftime("%a"), a.label, a.get_source_display(),
                                             (a.chat_text or a.remark)[:500]])
    return t


def negative_balance(ctx):
    types = quota_types()
    bal = balances(ctx.company, ctx.employees, ctx.end, types)
    co = ledger(ctx.company, ctx.employees, ctx.end)
    t = Table(f"Leave over quota (negative balance) as of {ctx.end:%d-%m-%Y}", EMP_HEAD + ["Type", "Entitled", "Taken", "Remaining"],
              note="Consider converting the extra days to UL (unpaid leave).")
    t.num_cols = {5, 6, 7}
    for e in ctx.employees:
        for ty in types:
            b = bal[e.pk][ty.code]
            if b.remaining < 0:
                t.rows.append(emp_cols(e) + [ty.code, n(b.entitlement), n(b.taken), n(b.remaining)])
        if co[e.pk].balance < 0:
            c = co[e.pk]
            t.rows.append(emp_cols(e) + ["CO", n(c.opening + c.earned), n(c.used), n(c.balance)])
    return t


def comp_off_register(ctx):
    co = ledger(ctx.company, ctx.employees, ctx.end)
    t = Table(f"Comp-off register as of {ctx.end:%d-%m-%Y}", EMP_HEAD + [
        "Opening", "Approved", "Used", "Expired", "Balance", "Expiring in 7 days", "Pending approval"])
    t.num_cols = set(range(4, 11))
    for e in ctx.employees:
        c = co[e.pk]
        if any((c.opening, c.earned, c.used, c.expired, c.pending)):
            t.rows.append(emp_cols(e) + [n(c.opening), n(c.earned), n(c.used), n(c.expired), n(c.balance),
                                         n(c.expiring_soon), n(c.pending)])
    credits = CompOffCredit.objects.filter(company=ctx.company, employee__in=ctx.employees,
                                           date__range=(ctx.start, ctx.end)).count()
    t.note = f"{credits} credit(s) dated in the period. Approve or reject them on the Comp-off approvals screen."
    return t


def unmarked(ctx):
    t = Table("Unmarked attendance", EMP_HEAD + ["Date", "Day"])
    for e in ctx.employees:
        for d in days_between(ctx.start, min(ctx.end, datetime.date.today())):
            if d >= ctx.company.tracking_start and ctx.data.cal.is_working(d) and e.is_active_on(d) \
                    and (e.pk, d) not in ctx.data.att:
                t.rows.append(emp_cols(e) + [d, d.strftime("%a")])
    return t


def exceptions(ctx):
    t = Table("Exceptions (EX)", EMP_HEAD + ["Date", "State", "Why", "Chat text", "Final status", "Remark"])
    for x in ExceptionCase.objects.filter(company=ctx.company, employee__in=ctx.employees,
                                          date__range=(ctx.start, ctx.end)).select_related("employee").order_by("date"):
        t.rows.append(emp_cols(x.employee) + [x.date, x.get_state_display(), x.why, x.chat_text[:400], x.final_label, x.remark])
    return t


def discrepancies(ctx):
    t = Table("Yesterday discrepancies", EMP_HEAD + ["Date", "Stored", "Chat says", "State", "Chat text", "Note"])
    for x in Discrepancy.objects.filter(company=ctx.company, employee__in=ctx.employees,
                                        date__range=(ctx.start, ctx.end)).select_related("employee").order_by("date"):
        t.rows.append(emp_cols(x.employee) + [x.date, x.stored_label or "(blank)", x.chat_label, x.get_state_display(),
                                              x.chat_text[:400], x.note])
    return t


def _missing(ctx, title, test, only_present=False):
    t = Table(title, EMP_HEAD + ["Date", "Day", "Attendance"])
    for e in ctx.employees:
        for d in days_between(ctx.start, min(ctx.end, datetime.date.today())):
            if not ctx.data.expected(e, d) or (only_present and not ctx.data.present(e, d)):
                continue
            if not test(e, d):
                t.rows.append(emp_cols(e) + [d, d.strftime("%a"), ctx.data.status(e, d) or "(blank)"])
    return t


def missing_standup(ctx):
    return _missing(ctx, "Missing stand-up", lambda e, d: (e.pk, d) in ctx.data.standup)


def missing_daily(ctx):
    return _missing(ctx, "Missing daily update (present employees)", lambda e, d: (e.pk, d) in ctx.data.daily, True)


def missing_timesheet(ctx):
    return _missing(ctx, "Missing timesheet (present employees)", lambda e, d: (e.pk, d) in ctx.data.hours, True)


def defaulters(ctx):
    t = Table("Combined defaulters list", ["Date", "Day"] + EMP_HEAD + ["Attendance", "Stand-up missing",
                                                                        "Daily update missing", "Timesheet missing"])
    D = ctx.data
    for d in days_between(ctx.start, min(ctx.end, datetime.date.today())):
        for e in ctx.employees:
            if not D.expected(e, d):
                continue
            s, u, h = (e.pk, d) in D.standup, (e.pk, d) in D.daily, (e.pk, d) in D.hours
            if not (s and u and h):
                t.rows.append([d, d.strftime("%a")] + emp_cols(e) + [D.status(e, d) or "(blank)", "" if s else "Yes",
                                                                    "" if u else "Yes", "" if h else "Yes"])
    return t


def _recon(ctx, title, has, what):
    t = Table(title, EMP_HEAD + ["Date", "Day", "Attendance", what, "Issue"])
    D = ctx.data
    for e in ctx.employees:
        for d in days_between(ctx.start, min(ctx.end, datetime.date.today())):
            if d < ctx.company.tracking_start or not e.is_active_on(d):
                continue
            got = has(e, d)
            st = D.status(e, d)
            issue = ""
            if D.present(e, d) and not got:
                issue = f"Present but no {what.lower()}"
            elif got and (D.full_leave(e, d) or (not st and D.cal.is_working(d))):
                issue = f"{'On leave' if st else 'Unmarked'} but {what.lower()} given"
            if issue:
                t.rows.append(emp_cols(e) + [d, d.strftime("%a"), st or "(blank)", got if not isinstance(got, bool) else "Yes" if got else "No", issue])
    return t


def recon_daily(ctx):
    return _recon(ctx, "Reconciliation: attendance vs daily update", lambda e, d: (e.pk, d) in ctx.data.daily, "Daily update")


def _only_issues(ctx):
    return ctx.params.get("show") != "all"


def recon_timesheet(ctx):
    """Attendance sheet against the timesheet, day by day."""
    t = Table("Reconciliation: attendance vs timesheet", EMP_HEAD + ["Date", "Day", "Attendance", "Timesheet hours", "Issue"])
    t.num_cols = {7}
    D = ctx.data
    for e in ctx.employees:
        for d in days_between(ctx.start, min(ctx.end, datetime.date.today())):
            if d < ctx.company.tracking_start or not e.is_active_on(d):
                continue
            st, h = D.status(e, d), D.hours.get((e.pk, d))
            a = D.att.get((e.pk, d))
            issue = ""
            if D.present(e, d) and h is None:
                issue = "Present but no timesheet"
            elif h is not None and D.full_leave(e, d) and st not in ("H", "WO"):
                issue = f"On leave ({st}) but {n(h)} h on the timesheet"
            elif h is not None and not st and D.cal.is_working(d):
                issue = "Attendance not marked, timesheet given"
            elif h is not None and not D.cal.is_working(d) and not D.present(e, d):
                issue = f"Timesheet on a {D.cal.kind(d).replace('_', ' ')} — check comp off"
            elif a and h is not None and a.first_half != a.second_half and PRESENT in (a.first_half, a.second_half) and h > 6:
                issue = f"Half day ({st}) but {n(h)} h"
            elif a and h is not None and a.first_half == a.second_half == PRESENT and h < Decimal("4.5"):
                issue = f"Full day present but only {n(h)} h"
            if issue or (not _only_issues(ctx) and (st or h is not None)):
                t.rows.append(emp_cols(e) + [d, d.strftime("%a"), st or "(blank)", n(h) if h is not None else "", issue])
    return t


def recon_standup(ctx):
    """Attendance sheet against the stand-up (chat lines + manual marks on the Stand-up grid)."""
    t = Table("Reconciliation: attendance vs stand-up", EMP_HEAD + ["Date", "Day", "Attendance", "Stand-up says", "Issue"])
    D = ctx.data
    for e in ctx.employees:
        for d in days_between(ctx.start, min(ctx.end, datetime.date.today())):
            if d < ctx.company.tracking_start or not e.is_active_on(d):
                continue
            st, said = D.status(e, d), D.standup_said.get((e.pk, d), "")
            issue = ""
            chat_present = said.startswith("Attended") or PRESENT in said.split("/")
            if D.present(e, d) and not said:
                issue = "Present but not in the stand-up"
            elif said and not st and D.cal.is_working(d):
                issue = "Attendance not marked; stand-up says " + said
            elif said and st and not said.startswith("Attended") and said != st and st not in ("H", "WO"):
                issue = f"Attendance {st}, stand-up says {said}"
            elif chat_present and D.full_leave(e, d) and st not in ("H", "WO"):
                issue = f"On leave ({st}) but attended the stand-up"
            if issue or (not _only_issues(ctx) and (st or said)):
                t.rows.append(emp_cols(e) + [d, d.strftime("%a"), st or "(blank)", said or "—", issue])
    return t


def three_way(ctx):
    """Attendance, stand-up and timesheet side by side (daily update shown too)."""
    t = Table("Reconciliation: attendance vs stand-up vs timesheet",
              EMP_HEAD + ["Date", "Day", "Attendance", "Stand-up says", "Timesheet hours", "Daily update", "Issues"])
    t.num_cols = {8}
    D = ctx.data
    for e in ctx.employees:
        for d in days_between(ctx.start, min(ctx.end, datetime.date.today())):
            if d < ctx.company.tracking_start or not e.is_active_on(d):
                continue
            st, said = D.status(e, d), D.standup_said.get((e.pk, d), "")
            h, u = D.hours.get((e.pk, d)), (e.pk, d) in D.daily
            exp = D.expected(e, d)
            if not exp and not (said or h is not None or u):
                continue
            issues = []
            if exp and not st:
                issues.append("attendance not marked")
            if exp and not said:
                issues.append("no stand-up")
            if exp and h is None:
                issues.append("no timesheet")
            if not exp and D.full_leave(e, d) and h is not None and st not in ("H", "WO"):
                issues.append(f"on leave but {n(h)} h")
            if said and st and not said.startswith("Attended") and said != st and st not in ("H", "WO"):
                issues.append(f"stand-up says {said}")
            if issues or not _only_issues(ctx):
                t.rows.append(emp_cols(e) + [d, d.strftime("%a"), st or "(blank)", said or "—",
                                             n(h) if h is not None else "", "Yes" if u else "No", "; ".join(issues)])
    return t


# ================================================================ fortnightly / monthly missed count
def period_dates(params, today=None):
    """(start, end, label) from ?month=YYYY-MM&half=first|second|full."""
    today = today or datetime.date.today()
    try:
        y, m = map(int, (params.get("month") or "").split("-"))
        first = datetime.date(y, m, 1)
    except ValueError:
        first = today.replace(day=1)
    last = (first.replace(day=28) + datetime.timedelta(days=4)).replace(day=1) - datetime.timedelta(days=1)
    half = params.get("half") or ("first" if today.day <= 15 and today.replace(day=1) == first else "full")
    if half == "first":
        return first, first.replace(day=15), f"1–15 {first:%B %Y}"
    if half == "second":
        return first.replace(day=16), last, f"16–{last.day} {first:%B %Y}"
    return first, last, f"{first:%B %Y}"


def missed_summary(ctx):
    """
    Employee-wise: on how many expected days in the fortnight / month each person did NOT give the
    stand-up, the daily update or the timesheet (and attendance left blank). Days after today are not counted.
    """
    _s, _e, label = period_dates(ctx.params)
    t = Table(f"Missed days per employee · {label}",
              EMP_HEAD + ["Expected days", "Stand-up missed", "Daily update missed", "Timesheet missed",
                          "Attendance unmarked", "Total missed", "Compliance %"])
    t.num_cols = set(range(4, 11))
    D = ctx.data
    try:
        at_least = int(ctx.params.get("min") or 0)
    except ValueError:
        at_least = 0
    today = datetime.date.today()
    for e in ctx.employees:
        days = [d for d in D.expected_days(e) if d <= today]
        if not days:
            continue
        s = sum(1 for d in days if (e.pk, d) not in D.standup)
        u = sum(1 for d in days if (e.pk, d) not in D.daily)
        h = sum(1 for d in days if (e.pk, d) not in D.hours)
        blank = sum(1 for d in days if not D.status(e, d))
        if max(s, u, h) < at_least:
            continue
        total = s + u + h
        t.rows.append(emp_cols(e) + [len(days), s, u, h, blank, total, round(100 - 100 * total / (3 * len(days)), 1)])
    t.rows.sort(key=lambda r: (-r[9], r[1]))
    t.note = ("Expected day = working day, on the rolls, not on full-day leave."
              + (f" Only people who missed at least {at_least} days of one kind." if at_least else ""))
    return t


def compliance_summary(ctx):
    by = ctx.params.get("group") or "employee"
    label = {"employee": "Employee", "team_leader": "Team leader", "project": "Project"}[by]
    t = Table(f"Compliance summary by {label.lower()}", [label, "People", "Expected days", "Stand-up %", "Daily update %", "Timesheet %"])
    t.num_cols = {1, 2, 3, 4, 5}
    groups = defaultdict(lambda: [set(), 0, 0, 0, 0])
    D = ctx.data
    for e in ctx.employees:
        k = {"employee": f"{e.name}{'*' if e.is_intern else ''} ({e.employee_id})",
             "team_leader": e.team_leader.name if e.team_leader_id else "(none)",
             "project": str(e.project or "(none)")}[by]
        g = groups[k]
        for d in D.expected_days(e):
            if d > datetime.date.today():
                continue
            g[0].add(e.pk)
            g[1] += 1
            g[2] += (e.pk, d) in D.standup
            g[3] += (e.pk, d) in D.daily
            g[4] += (e.pk, d) in D.hours
    for k in sorted(groups):
        people, exp, s, u, h = groups[k]
        if exp:
            t.rows.append([k, len(people), exp, round(100 * s / exp, 1), round(100 * u / exp, 1), round(100 * h / exp, 1)])
    return t


def timesheet(ctx):
    t = Table("Timesheet hours", EMP_HEAD + ["Date", "Day", "Hours", "Attendance", "Jobs"])
    t.num_cols = {6}
    for ts in TimesheetDay.objects.filter(company=ctx.company, employee__in=ctx.employees,
                                          date__range=(ctx.start, ctx.end)).select_related("employee").order_by("employee__name", "date"):
        t.rows.append(emp_cols(ts.employee) + [ts.date, ts.date.strftime("%a"), n(ts.hours),
                                               ctx.data.status(ts.employee, ts.date) or "(blank)", ts.jobs[:300]])
    return t


def import_log(ctx):
    t = Table("Import log", ["Type", "File", "File date", "State", "Rows read", "Matched", "Unmatched", "Flagged",
                             "Saved", "Replaced", "Errors / not counted", "Uploaded by", "Uploaded", "Confirmed by", "Confirmed"])
    t.num_cols = set(range(4, 11))
    qs = ImportBatch.objects.filter(company=ctx.company, created_at__date__range=(ctx.start, ctx.end)).select_related(
        "created_by", "confirmed_by").order_by("-created_at")
    for b in qs:
        c = b.counts or {}
        t.rows.append([b.get_kind_display(), b.file_name, b.file_date, b.get_state_display(), c.get("rows", ""),
                       c.get("matched", ""), c.get("unmatched", ""), c.get("flagged", c.get("blocks", "")),
                       c.get("saved", ""), c.get("replaced", ""), c.get("skipped", ""),
                       str(b.created_by or ""), b.created_at.strftime("%d-%m-%Y %H:%M"), str(b.confirmed_by or ""),
                       b.confirmed_at.strftime("%d-%m-%Y %H:%M") if b.confirmed_at else ""])
    return t


def audit(ctx):
    t = Table("Audit log", ["When", "User", "Action", "What", "Record", "Changes", "Reason"])
    for a in AuditLog.objects.filter(company=ctx.company, at__date__range=(ctx.start, ctx.end)).select_related("user")[:5000]:
        ch = "; ".join(f"{k}: {v[0]} → {v[1]}" if isinstance(v, (list, tuple)) and len(v) == 2 else f"{k}: {v}"
                       for k, v in (a.changes or {}).items())
        t.rows.append([a.at.strftime("%d-%m-%Y %H:%M"), str(a.user or ""), a.get_action_display(), a.model,
                       a.object_repr, ch[:1000], a.reason])
    return t


# code: (title, function, group, needs audit right)
REPORTS = {
    "leave_summary": ("Leave summary (FY)", leave_summary, "Leave"),
    "leave_detail": ("Leave detail", leave_detail, "Leave"),
    "negative_balance": ("Negative balance / over quota", negative_balance, "Leave"),
    "comp_off_register": ("Comp-off register", comp_off_register, "Leave"),
    "unmarked": ("Unmarked attendance", unmarked, "Attendance"),
    "exceptions": ("Exceptions (EX)", exceptions, "Attendance"),
    "discrepancies": ("Yesterday discrepancies", discrepancies, "Attendance"),
    "missing_standup": ("Missing stand-up", missing_standup, "Compliance"),
    "missing_daily": ("Missing daily update", missing_daily, "Compliance"),
    "missing_timesheet": ("Missing timesheet", missing_timesheet, "Compliance"),
    "defaulters": ("Combined defaulters list", defaulters, "Compliance"),
    "missed_fortnight": ("Fortnightly missed days per employee", missed_summary, "Compliance"),
    "missed_month": ("Monthly missed days per employee", missed_summary, "Compliance"),
    "recon_timesheet": ("Attendance vs timesheet", recon_timesheet, "Reconciliation"),
    "recon_standup": ("Attendance vs stand-up", recon_standup, "Reconciliation"),
    "recon_daily": ("Attendance vs daily update", recon_daily, "Reconciliation"),
    "three_way": ("Attendance vs stand-up vs timesheet (all three)", three_way, "Reconciliation"),
    "compliance_summary": ("Compliance summary", compliance_summary, "Compliance"),
    "timesheet": ("Timesheet hours", timesheet, "Attendance"),
    "import_log": ("Import log", import_log, "Logs"),
    "audit": ("Audit log", audit, "Logs"),
}


@dataclass
class Ctx:
    company: object
    start: datetime.date
    end: datetime.date
    employees: list
    params: dict
    data: DayData | None = None


PERIOD_REPORTS = {"missed_fortnight": "first", "missed_month": "full"}


def run(code, company, start, end, params):
    title, fn, _group = REPORTS[code]
    if code in PERIOD_REPORTS:                     # period chosen as month + fortnight, not from/to
        params = dict(params)
        if code == "missed_month":
            params["half"] = "full"
        elif params.get("half") not in ("first", "second"):
            params["half"] = "first" if datetime.date.today().day <= 15 else "second"
        start, end, _label = period_dates(params)
    emps = filtered_employees(company, params, start, end)
    ctx = Ctx(company, start, end, emps, params)
    ctx.data = DayData(company, emps, start, end)
    return fn(ctx)
