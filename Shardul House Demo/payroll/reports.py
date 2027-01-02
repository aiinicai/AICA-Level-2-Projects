"""The reports. Each function returns a workbook, which is shown on screen or saved."""
from datetime import date

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter as col

from . import engine
from .attendance_excel import show_time
from .database import to_date
from .engine import D
from .service import Problem, month_name

NAVY = "14294B"
LINE = Side(style="thin", color="C9CFDA")
BOX = Border(left=LINE, right=LINE, top=LINE, bottom=LINE)
MONEY, DAYS = "#,##0;-#,##0;-", "0.0;-0.0;-"


class Sheet:
    """A worksheet with the Shardul House heading."""

    def __init__(self, book, name, title, note, heads, widths, first=False):
        self.ws = ws = book.active if first else book.create_sheet()
        ws.title = name
        ws.sheet_view.showGridLines = False
        for cell, text, font in (("A1", "Shardul House", Font(name="Arial", size=10, bold=True, color="B07C1E")),
                                 ("A2", title, Font(name="Arial", size=14, bold=True, color=NAVY)),
                                 ("A3", note, Font(name="Arial", size=10, color="4A5A75"))):
            ws[cell], ws[cell].font = text, font
        self.r = 5
        self.head(heads)
        for i, width in enumerate(widths, 1):
            ws.column_dimensions[col(i)].width = width
        ws.freeze_panes = "B6"
        ws.page_setup.orientation, ws.page_setup.paperSize = "landscape", 9
        ws.page_setup.fitToHeight = 0
        ws.sheet_properties.pageSetUpPr.fitToPage = True
        ws.print_title_rows = "5:5"

    def head(self, heads):
        for c, text in enumerate(heads, 1):
            x = self.ws.cell(self.r, c, text)
            x.font, x.border = Font(name="Arial", size=10, bold=True, color="FFFFFF"), BOX
            x.fill = PatternFill("solid", fgColor=NAVY)
            x.alignment = Alignment(wrap_text=True, vertical="center", horizontal="left" if c == 1 else "center")
        self.ws.row_dimensions[self.r].height = 60
        self.r += 1

    def add(self, values, style=MONEY, bold=False, fill=None):
        """style: one number format, or {column: format}. Returns the row number."""
        for c, v in enumerate(values, 1):
            if hasattr(v, "quantize"):
                v = float(v)
            x = self.ws.cell(self.r, c, v)
            x.font, x.border = Font(name="Arial", size=10, bold=bold), BOX
            if fill:
                x.fill = PatternFill("solid", fgColor=fill)
            if isinstance(v, str) and not v.startswith("="):
                x.alignment = Alignment(wrap_text=True, vertical="top")
            else:
                x.number_format = style.get(c, MONEY) if isinstance(style, dict) else style
                x.alignment = Alignment(vertical="top")
        self.r += 1
        return self.r - 1


def _status(payroll, year, month):
    return "Final: month locked" if payroll.db.is_locked(year, month) else "PROVISIONAL: month not locked yet"


def leave_months(payroll, year, month):
    """From April (or the first month in the software) to the chosen month."""
    first = (engine.leave_year_start(year, month), 4)
    first = max(first, tuple(payroll.db.get("start_month", first)))
    months = []
    y, m = first
    while (y, m) <= (year, month):
        months.append((y, m))
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return months


# -------------------------------------------------------- salary sheet
def salary_sheet(payroll, year, month):
    """Same columns as the earlier Excel sheet; extra payments on their own lines."""
    firms = payroll.db.firms()
    n = len(firms)
    staff = payroll.staff(year, month)
    if not staff:
        raise Problem("There are no employees in this month.")
    heads = (["Name of the employee"] + list(firms.values()) +
             ["Total monthly cash salary", "Monthly LIC premium / reimbursements", "Total monthly benefits",
              "Pay days", "Month days"] + [f"Monthly rate: {x}" for x in firms.values()])
    book = Workbook()
    s = Sheet(book, "Salary", f"Salary sheet: {month_name(year, month)}", _status(payroll, year, month),
              heads, [34] + [15] * n + [15, 17, 15, 9, 9] + [17] * n, True)
    total, lic, all_, pay, days = n + 2, n + 3, n + 4, n + 5, n + 6
    style = {pay: "0.0", days: "0"}
    first = s.r

    def finish(name, by_firm, lic_amount=0, pay_days=None, month_days=None, rate=None):
        r = s.r
        values = [name]
        for i, f in enumerate(firms):
            amount = by_firm.get(f, 0)
            if rate and engine.rupee(D(rate.get(f, 0)) * D(pay_days) / month_days) == amount:
                amount = f"=ROUND({col(days + 1 + i)}{r}/{col(days)}{r}*{col(pay)}{r},0)"
            values.append(amount)
        values += [f"=SUM(B{r}:{col(n + 1)}{r})", lic_amount, f"={col(total)}{r}+{col(lic)}{r}",
                   pay_days if pay_days is not None else "", month_days or ""]
        values += [float(rate.get(f, 0)) for f in firms] if rate else [""] * n
        s.add(values, style)

    for e in staff:
        x, a = payroll.result(e["id"], year, month), payroll.amounts(e["id"], year, month)
        finish(e["name"], x["salary"], sum(a["lic"].values()), x["pay_days"], x["month_days"], x["rate"])
        for text, part in ((f"{e['name']}: leave paid in cash ({float(x['encash_days']):g} days)", x["encashment"]),
                           (f"{e['name']}: arrears", a["arrears"]), (f"{e['name']}: incentive", a["incentive"]),
                           (f"{e['name']}: other amount", a["other"]),
                           (f"{e['name']}: short hours deduction", a["short"])):
            if any(part.values()):
                finish(text, part)
    last = s.r - 1
    s.add(["Total"] + [f"=SUM({col(c)}{first}:{col(c)}{last})" for c in range(2, all_ + 1)], bold=True, fill="FFF6DF")
    return book


# ------------------------------------------------------- leave summary
def leave_summary(payroll, year, month):
    months = leave_months(payroll, year, month)
    data, people = {}, {}
    for y, m in months:
        for e in payroll.staff(y, m):
            if e["leave_on"]:
                people[e["id"]] = e["name"]
                data[e["id"], y, m] = payroll.result(e["id"], y, m)
    if not people:
        raise Problem("There is no leave to report for this period.")
    ids = sorted(people)
    book = Workbook()
    s = Sheet(book, "Leave summary", f"Leave summary: {month_name(*months[0])} to {month_name(*months[-1])}",
              _status(payroll, year, month) + ". Discretionary leave is paid and is not counted in the balance.",
              ["Month", "Particulars"] + [people[i] for i in ids], [16, 32] + [17] * len(ids), True)
    s.ws.freeze_panes = "C6"
    rows = (("Opening leave", "opening"), ("Leave allotted or reversed", "allotted"),
            ("Sundays / holidays worked", "sundays"), ("Adjustment", "adjustment"), ("Leave availed", "normal"),
            ("Unpaid leave", "unpaid"))
    for y, m in months:
        top = s.r
        for k, (text, key) in enumerate(rows):
            s.add([month_name(y, m) if k == 0 else "", text] +
                  [data[i, y, m][key] if (i, y, m) in data else "" for i in ids], DAYS)
        s.add(["", "Closing balance"] +
              [f"={c}{top}+{c}{top + 1}+{c}{top + 2}+{c}{top + 3}-{c}{top + 4}+{c}{top + 5}" if (i, y, m) in data else ""
               for c, i in ((col(k), i) for k, i in enumerate(ids, 3))], DAYS, bold=True, fill="FFF6DF")
        for text, key in (("Paid in cash", "encash_days"), ("Discretionary leave (not counted)", "discretionary")):
            if any(data[i, y, m][key] for i in ids if (i, y, m) in data):
                s.add(["", text] + [data[i, y, m][key] if (i, y, m) in data else "" for i in ids], DAYS)
    return book


# --------------------------------------------------------- extra hours
def hours_report(payroll, year, month):
    clock, day_part = "[h]:mm;-[h]:mm;-", 1440
    staff = [e for e in payroll.staff(year, month) if e["hours_on"]]
    keys = ("early_arrival", "late_sitting", "late_arrival", "early_leaving")
    heads = ["Early arrival", "Late sitting", "Extra time", "Late arrival", "Early leaving", "Shortfall", "Net",
             "Sundays and holidays, not counted"]
    book = Workbook()
    a = Sheet(book, "Summary", f"Extra hours and shortfall: {month_name(year, month)}",
              _status(payroll, year, month) + ". Hours:minutes. For deciding the incentive; salary is not affected.",
              ["Employee"] + heads, [26] + [14] * 8, True)
    b = Sheet(book, "Day by day", f"Extra hours day by day: {month_name(year, month)}", "Hours:minutes",
              ["Employee", "Date", "In", "Out"] + heads, [26, 16, 9, 9] + [14] * 8)
    any_hours = False

    def net(minutes):       # Excel cannot show negative time, so these are written as text
        return engine.show_minutes(minutes) if minutes < 0 else minutes / day_part

    for e in staff:
        total = dict.fromkeys(keys + ("sunday_minutes",), 0)
        entries = payroll.entries(e["id"], year, month)
        for day in sorted(entries):
            x = entries[day]
            h = payroll.day_hours(e["id"], day, x)
            if not h or not (payroll.in_service(e, day)):
                continue
            any_hours = True
            for k in total:
                total[k] += getattr(h, k)
            v = [h.early_arrival, h.late_sitting, h.extra, h.late_arrival, h.early_leaving, h.shortfall]
            b.add([e["name"], f"{day:%d %b, %a}", show_time(x["time_in"]), show_time(x["time_out"])] +
                  [q / day_part for q in v] + [net(h.net), h.sunday_minutes / day_part], clock)
        ea, ls, la, el = (total[k] for k in keys)
        a.add([e["name"]] + [q / day_part for q in (ea, ls, ea + ls, la, el, la + el)] +
              [net(ea + ls - la - el), total["sunday_minutes"] / day_part], clock)
    for s, c in ((a, 8), (b, 11)):
        for r in range(6, s.r):
            s.ws.cell(r, c).alignment = Alignment(horizontal="right", vertical="top")
    if not any_hours:
        raise Problem(f"No in and out times have been entered for {month_name(year, month)}.")
    b.ws.auto_filter.ref = f"A5:L{b.r - 1}"
    return book


# ----------------------------------------------------- shortfall leave
def shortfall_report(payroll, year, month):
    """The running counter of extra and short time, month by month."""
    months = leave_months(payroll, year, month)
    clock, d2 = "[h]:mm;-[h]:mm;-", "0.00;-0.00;-"
    book = Workbook()
    s = Sheet(book, "Shortfall leave", f"Shortfall leave: {month_name(*months[0])} to {month_name(*months[-1])}",
              _status(payroll, year, month) + ". Extra time is plus and short time is minus. Separate from annual leave.",
              ["Employee", "Month", "Counter at start (days)", "Extra time", "Short time", "Hours in one day",
               "Balance (days)", "What was done", "Incentive (Rs.)", "Deduction (Rs.)", "Counter carried forward (days)", "Reason"],
              [26, 18, 13, 11, 11, 11, 12, 20, 13, 13, 15, 36], True)
    people = {e["id"]: e for y, m in months for e in payroll.staff(y, m) if e["hours_on"]}
    for emp in sorted(people):
        for y, m in months:
            if emp not in {e["id"] for e in payroll.staff(y, m)}:
                continue
            c, a = payroll.counter(emp, y, m), payroll.amounts(emp, y, m)
            paid, cut = sum(a["incentive"].values()), -sum(a["short"].values())
            if not (c["opening"] or c["extra"] or c["short"] or c["action"]):
                continue        # nothing recorded, as in the months loaded from the old sheet
            days = [engine.minutes_to_days(c[k], c["per_day"]) for k in ("opening", "balance", "closing")]
            s.add([people[emp]["name"], month_name(y, m), days[0], c["extra"] / 1440, c["short"] / 1440, c["per_day"] / 1440,
                   days[1], c["action"] or "Carried forward", paid, cut, days[2], c["reason"]],
                  {3: d2, 4: clock, 5: clock, 6: clock, 7: d2, 11: d2})
    if s.r == 6:
        raise Problem("No in and out times have been entered for this period.")
    return book


# ------------------------------------------------- management reporting
def _dates(days):
    """15-19, 21-23 September"""
    days = sorted(days)
    runs = []
    for d in days:
        if runs and (d - runs[-1][-1]).days == 1:
            runs[-1].append(d)
        else:
            runs.append([d])
    return ", ".join(f"{r[0].day}-{r[-1].day}" if len(r) > 1 else str(r[0].day) for r in runs) + f" {days[0]:%B}"


def management_report(payroll, year, month):
    """Discretionary leave, and every change you made to leave or deductions."""
    months = leave_months(payroll, year, month)
    period = f"{month_name(*months[0])} to {month_name(*months[-1])}"
    book = Workbook()
    a = Sheet(book, "Discretionary leave", f"Management discretionary leave: {period}",
              "Fully paid and not charged to leave. Cost = monthly salary / days in the month x days.",
              ["Employee", "Month", "Type of leave", "Dates", "Days", "Salary cost (Rs.)"], [26, 18, 22, 34, 9, 16], True)
    b = Sheet(book, "Overrides and adjustments", f"Deductions overridden and leave adjusted: {period}",
              "Entries recorded in the software. Months loaded from the old sheet carry no such record.",
              ["Employee", "Month", "What was changed", "Proposed days", "Decided days", "Reason"],
              [26, 18, 26, 11, 11, 50])
    for y, m in months:
        for e in payroll.staff(y, m):
            x = payroll.result(e["id"], y, m)
            kinds = {}
            for day, kind, size in x["special_days"]:
                kinds.setdefault(kind, []).append((to_date(day), D(size)))
            cost = engine.split_exactly(x["special_cost"], {k: sum(s for _, s in v) for k, v in kinds.items()})
            for kind, v in kinds.items():
                a.add([e["name"], month_name(y, m), kind, _dates([d for d, _ in v]),
                       sum(s for _, s in v), cost[kind]], {5: DAYS})
            if x["overridden"]:
                b.add([e["name"], month_name(y, m), "Salary deduction", x["proposed"], x["unpaid"],
                       x["deduct_reason"]], "0.0")
            if x["adjustment"]:
                b.add([e["name"], month_name(y, m), "Leave added" if x["adjustment"] > 0 else "Leave deducted", "",
                       abs(x["adjustment"]), x["adjustment_reason"]], "0.0")
    if a.r > 6:
        a.add(["Total", "", "", "", f"=SUM(E6:E{a.r - 1})", f"=SUM(F6:F{a.r - 1})"], {5: DAYS}, bold=True, fill="FFF6DF")
    for s in (a, b):
        if s.r == 6:
            s.add(["None in this period"] + [""] * 5)
    return book


# --------------------------------------------------------------- bonus
def bonus_year(year, month):
    return year if month >= 10 else year - 1


def bonus_report(payroll, year, month):
    start = bonus_year(year, month)
    if (start, 10) < tuple(payroll.db.get("start_month", (start, 10))):
        raise Problem(f"The software does not hold all months from October {start}. "
                      f"Please choose October {start + 1} or a later month.")
    lines, ready, period = payroll.bonus(start)
    if not lines:
        raise Problem(f"No month from October {start} to September {start + 1} is locked yet.")
    firms = payroll.db.firms()
    note = ("Final: all 12 months are locked" if len(ready) == 12 else
            f"PROVISIONAL: {len(ready)} of 12 months are locked") + ". Salary and arrears only."
    book = Workbook()
    s = Sheet(book, "Bonus", f"Yearly bonus: October {start} to September {start + 1}", note,
              ["Employee"] + [f"{date(y, m, 1):%b %Y}" for y, m in period] + ["Total paid", "Bonus at 8.33%"] +
              [f"Bonus: {x}" for x in firms.values()], [26] + [10] * 12 + [13, 13] + [15] * len(firms), True)
    for x in lines:
        e, values = x["employee"], []
        for y, m in period:
            result = payroll.result(e["id"], y, m) if (y, m) in ready else None
            values.append(sum(payroll.pay(e["id"], y, m, result).bonus_base().values()) if result else 0)
        r = s.r
        s.add([e["name"]] + values + [f"=SUM(B{r}:M{r})", f"=ROUND(N{r}*8.33/100,0)"] + [x["split"].get(f, 0) for f in firms])
    s.add(["Total"] + [f"=SUM({col(c)}6:{col(c)}{s.r - 1})" for c in range(2, 16 + len(firms))], bold=True, fill="FFF6DF")
    return book
