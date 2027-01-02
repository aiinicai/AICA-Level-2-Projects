"""The monthly screens: Attendance, Leave, Shortfall leave and Salary."""
from PyQt5.QtWidgets import (QDialog, QFileDialog, QFormLayout, QGridLayout, QInputDialog, QLineEdit,
                             QVBoxLayout, QWidget)

from .. import attendance_excel as sheet
from .. import past_timings
from ..database import to_date
from ..engine import minutes_to_days, show_minutes
from ..service import KINDS, Problem, month_name, number
from .common import (MonthPicker, ask, button, cell, choose, combo, days, label, line, parse_time, row, rupees,
                     safely, show_time, table, tell, text_at)
from .register import RegisterDialog

GREY, CREAM, ROSE = "#E8EAEE", "#FFF6DF", "#FBE3E0"


class MonthPage(QWidget):
    title = ""

    def __init__(self, window):
        super().__init__()
        self.window_, self.pay = window, window.payroll
        self.box = QVBoxLayout(self)
        self.picker = MonthPicker(*window.month, self.month_changed)
        self.state = label("", "locked")
        self.top = row(label(self.title, "title"), self.picker, self.state, None)
        self.box.addLayout(self.top)
        self.build()

    def month_changed(self, *_):
        self.window_.month = self.picker.value()
        self.refresh()

    @safely
    def refresh(self):
        y, m = self.window_.month
        for box, value in ((self.picker.year, y), (self.picker.month, m)):
            box.blockSignals(True)
            choose(box, value)
            box.blockSignals(False)
        self.y, self.m = y, m
        self.is_locked = self.pay.db.is_locked(y, m)
        self.state.setText("Locked" if self.is_locked else "")
        self.pay.take_times(y, m)       # Day Beginning and Day End, when Employee Services is used
        self.fill()

    def build(self):
        raise NotImplementedError

    def fill(self):
        raise NotImplementedError


def messages(parent, title, lines, question=None):
    """A scrolling list of things to look at. With a question, returns yes or no."""
    box = QDialog(parent)
    box.setWindowTitle(title)
    box.resize(620, 420)
    layout = QVBoxLayout(box)
    t = table(["To check"], stretch=0)
    t.setRowCount(len(lines))
    for r, text in enumerate(lines):
        t.setItem(r, 0, cell(text))
    layout.addWidget(t)
    if question:
        layout.addWidget(label(question, "note"))
        layout.addLayout(row(None, button("No", box.reject), button("Yes", box.accept, True)))
    else:
        layout.addLayout(row(None, button("Close", box.accept, True)))
    return bool(box.exec_())


class AttendancePage(MonthPage):
    title = "Attendance"

    def build(self):
        self.make = button("Make Excel sheet", self.make_sheet)
        self.take = button("Import Excel sheet", self.import_sheet, True)
        self.scan = button("Read handwritten register", self.read_register)
        self.top.addWidget(self.scan)
        self.top.addWidget(button("Import past timings", self.import_past))
        self.top.addWidget(self.make)
        self.top.addWidget(self.take)
        self.who = combo([])
        self.who.currentIndexChanged.connect(self.fill_days)
        self.sum = label("")
        self.save_button = button("Save changes", self.save, True)
        self.box.addLayout(row(label("Employee"), self.who, self.sum, None,
                               button("Check month", self.check), self.save_button))
        self.days_table = table(["Date", "Day", "In", "Out", "Leave days", "Type of leave", "Counted as",
                                 "Extra", "Shortfall", "Note"], stretch=9, editable=True)
        self.box.addWidget(self.days_table)
        self.box.addWidget(label("Times are read as the register writes them: 10:45 in, 6:30 out. "
                                 "Discretionary leave is paid and does not reduce the balance.", "note"))

    def fill(self):
        for b in (self.scan, self.make, self.take, self.save_button):
            b.setEnabled(not self.is_locked)
        keep = self.who.currentData()
        self.who.blockSignals(True)
        self.who.clear()
        for e in self.pay.staff(self.y, self.m):
            self.who.addItem(e["name"], e["id"])
        choose(self.who, keep)
        self.who.blockSignals(False)
        self.fill_days()

    @safely
    def fill_days(self):
        t, emp = self.days_table, self.who.currentData()
        t.setRowCount(0)
        self.sum.setText("")
        if emp is None:
            return
        db, entries = self.pay.db, self.pay.entries(emp, self.y, self.m)
        holidays = {to_date(r["day"]): r["name"] for r in db.rows("SELECT * FROM holidays")}
        types = [(r["name"], r["name"]) for r in db.rows("SELECT name FROM leave_types ORDER BY discretionary, name")]
        known = {name for name, _ in types}
        self.flags = {r["name"]: r["discretionary"] for r in db.rows("SELECT * FROM leave_types")}
        self.dates = self.pay.days(self.y, self.m)
        t.setRowCount(len(self.dates))
        for r, day in enumerate(self.dates):
            x, off = entries.get(day), day.weekday() == 6 or day in holidays
            shade = GREY if off else None
            t.setItem(r, 0, cell(f"{day:%d %b}", shade=shade))
            t.setItem(r, 1, cell(holidays.get(day) or f"{day:%A}", shade=shade))
            t.setItem(r, 2, cell(show_time(x["time_in"]) if x else "", edit=True, shade=shade))
            t.setItem(r, 3, cell(show_time(x["time_out"]) if x else "", edit=True, shade=shade))
            leave = float(x["leave_days"]) if x else 0
            size = combo([("", 0), ("Full day", 1), ("Half day", 0.5)], leave)
            extra = [(x["leave_type"],) * 2] if x and x["leave_type"] and x["leave_type"] not in known else []
            kind = combo(types + extra, x["leave_type"] if x and x["leave_type"] else "Leave")
            counted = combo([("Normal leave", 0), ("Discretionary", 1)], x["discretionary"] if x else 0)
            for w in (kind, counted):
                w.setEnabled(bool(leave))
                size.currentIndexChanged.connect(lambda _, w=w, s=size: w.setEnabled(bool(s.currentData())))
            kind.currentIndexChanged.connect(
                lambda _, k=kind, c=counted: c.setCurrentIndex(self.flags.get(k.currentData(), 0)))
            for c, w in ((4, size), (5, kind), (6, counted)):
                t.setCellWidget(r, c, w)
            h = self.pay.day_hours(emp, day, x)
            t.setItem(r, 7, cell(show_minutes(h.extra) if h and h.extra else "-", right=True, shade=shade))
            t.setItem(r, 8, cell(show_minutes(h.shortfall) if h and h.shortfall else "-", right=True, shade=shade))
            t.setItem(r, 9, cell(x["note"] if x else "", edit=True, shade=shade))
        result = self.pay.result(emp, self.y, self.m)
        if result:
            self.sum.setText("   ".join(filter(None, [
                f"Normal leave: {days(result['normal'])}", f"Discretionary: {days(result['discretionary'])}",
                f"Sundays / holidays worked: {days(result['sundays'])}",
                f"Net extra hours: {show_minutes(net_minutes(result['hours']))}"])))

    @safely
    def save(self):
        t, entries = self.days_table, {}
        if self.who.currentData() is None:
            return
        for r, day in enumerate(self.dates):
            at = f"{day:%d %b}"
            entries[day] = dict(time_in=parse_time(text_at(t, r, 2), False, at + " in time"),
                                time_out=parse_time(text_at(t, r, 3), True, at + " out time"),
                                leave_days=t.cellWidget(r, 4).currentData(),
                                leave_type=t.cellWidget(r, 5).currentData(),
                                discretionary=t.cellWidget(r, 6).currentData(), note=text_at(t, r, 9))
        self.pay.save_attendance(self.who.currentData(), self.y, self.m, entries)
        self.fill_days()
        tell(self, "Saved.")

    @safely
    def import_past(self):
        paths, _ = QFileDialog.getOpenFileNames(self, "Past timings: one or more files", "", "Excel (*.xlsx)")
        if not paths:
            return
        found, notes = past_timings.read(self.pay, *sorted(paths))
        people = len({k[0] for k in found})
        months = sorted({k[1:] for k in found})
        text = (f"Timings found for {people} employees, {month_name(*months[0])} to {month_name(*months[-1])}. Save them? "
                "Salary and leave of the months loaded from your old sheet will not change.")
        if not (messages(self, "Please check", notes, text) if notes else ask(self, text)):
            return
        past_timings.save(self.pay, found)
        self.refresh()
        tell(self, "Saved. See the Extra hours and Shortfall leave reports for these months.")

    @safely
    def read_register(self):
        RegisterDialog(self, self.pay, self.y, self.m).exec_()

    @safely
    def make_sheet(self):
        path, _ = QFileDialog.getSaveFileName(self, "Save attendance sheet",
                                              f"Attendance {month_name(self.y, self.m)}.xlsx", "Excel (*.xlsx)")
        if path:
            sheet.make_template(self.pay, self.y, self.m, path)
            tell(self, "The sheet is ready. Type the register into it, save it, and then import it here.")

    @safely
    def import_sheet(self):
        path, _ = QFileDialog.getOpenFileName(self, "Attendance sheet", "", "Excel (*.xlsx)")
        if not path:
            return
        found, notes = sheet.read_sheet(self.pay, self.y, self.m, path)
        if notes and not messages(self, "Please check", notes, "Import anyway? You can correct these days here afterwards."):
            return
        if not found:
            raise Problem("No employee columns were found in this sheet.")
        if any(self.pay.entries(e, self.y, self.m) for e in found) and not ask(
                self, "Entries already saved for this month will be replaced, including "
                      "your notes and discretionary marks. Continue?"):
            return
        sheet.save_sheet(self.pay, self.y, self.m, found)
        self.fill()
        self.check()

    @safely
    def check(self):
        found = self.pay.check_month(self.y, self.m)
        if found:
            messages(self, "Please check", [f"{name}: {text}" for name, text in found])
        else:
            tell(self, "Nothing to correct in this month.")


def net_minutes(h):
    return h["early_arrival"] + h["late_sitting"] - h["late_arrival"] - h["early_leaving"]


class LeavePage(MonthPage):
    title = "Leave"

    def build(self):
        self.change = button("Adjust or override", self.decide, True)
        self.top.addWidget(self.change)
        self.list = table(["Employee", "Opening", "Allotted", "Sundays / holidays worked", "Adjustment", "Normal leave",
                           "Discretionary", "Proposed unpaid", "Deducted", "Closing", "Paid in cash", "Remark"], stretch=11)
        self.list.doubleClicked.connect(self.decide)
        self.box.addWidget(self.list)
        self.box.addWidget(label("Double-click an employee to add or deduct leave, or to change the unpaid days.", "note"))

    def fill(self):
        self.change.setEnabled(not self.is_locked)
        self.staff = [e for e in self.pay.staff(self.y, self.m)]
        self.list.setRowCount(len(self.staff))
        for r, e in enumerate(self.staff):
            x = self.pay.result(e["id"], self.y, self.m)
            remark = "; ".join(filter(None, ["" if e["leave_on"] else "Salary only", x["adjustment_reason"],
                                             x["deduct_reason"]]))
            shade = CREAM if x["overridden"] else ROSE if x["unpaid"] else None
            self.list.setItem(r, 0, cell(e["name"], shade=shade))
            for c, key in enumerate(("opening", "allotted", "sundays", "adjustment", "normal", "discretionary",
                                     "proposed", "unpaid", "closing", "encash_days"), 1):
                self.list.setItem(r, c, cell(days(x[key]), right=True, shade=shade))
            self.list.setItem(r, 11, cell(remark, shade=shade))

    @safely
    def decide(self):
        r = self.list.currentRow()
        if self.is_locked:
            raise Problem("This month is locked.")
        if r < 0:
            raise Problem("Please choose an employee from the list.")
        if Decision(self, self.pay, self.staff[r], self.y, self.m).exec_():
            self.refresh()


class Decision(QDialog):
    def __init__(self, parent, payroll, employee, year, month):
        super().__init__(parent)
        self.pay, self.e, self.y, self.m = payroll, employee, year, month
        d, x = payroll.decision(employee["id"], year, month), payroll.result(employee["id"], year, month)
        self.setWindowTitle(f"{employee['name']}: {month_name(year, month)}")
        self.setMinimumWidth(480)
        box, form = QVBoxLayout(self), QFormLayout()
        box.addWidget(label(employee["name"], "title"))
        box.addWidget(label(f"Closing balance {days(x['closing'])}. Proposed unpaid days {days(x['proposed'])}.", "note"))
        box.addLayout(form)
        self.adjust = line(d["adjustment"], "2 to add, -2 to deduct")
        self.adjust_why = line(d["adjustment_reason"])
        self.mode = combo([("Accept the proposed unpaid days", 0), ("Decide the unpaid days myself", 1)],
                          int(d["deduct"] is not None))
        self.deduct = line(d["deduct"] if d["deduct"] is not None else "0", "0 to pay full salary")
        self.deduct_why = line(d["deduct_reason"])
        if employee["leave_on"]:
            form.addRow("Add or deduct leave", self.adjust)
            form.addRow("Reason", self.adjust_why)
        form.addRow("Salary deduction", self.mode)
        form.addRow("Unpaid days", self.deduct)
        form.addRow("Reason", self.deduct_why)
        self.carry = combo([("Carry forward to April", 1), ("Make it zero", 0)], d["carry_negative"])
        if month == 3 and employee["leave_on"]:
            form.addRow("Negative balance on 31 March", self.carry)
        self.mode.currentIndexChanged.connect(self.show_mode)
        self.show_mode()
        box.addLayout(row(None, button("Cancel", self.reject), button("Save", self.save, True)))

    def show_mode(self, *_):
        for w in (self.deduct, self.deduct_why):
            w.setEnabled(bool(self.mode.currentData()))

    @safely
    def save(self):
        mine = bool(self.mode.currentData())
        self.pay.save_decision(self.e["id"], self.y, self.m, self.adjust.text(), self.adjust_why.text(),
                               self.deduct.text() if mine else None, self.deduct_why.text() if mine else "",
                               bool(self.carry.currentData()))
        self.accept()


def counter_days(c, key):
    """+1.50 or -0.75, in days."""
    value = minutes_to_days(c[key], c["per_day"])
    return f"{value:+}" if value else "0"


class ShortfallPage(MonthPage):
    """The running counter of extra and short time."""
    title = "Shortfall leave"

    def build(self):
        self.pay_button = button("Give incentive or deduct", self.settle, True)
        self.change = button("Change counter", self.restart)
        self.top.addWidget(self.change)
        self.top.addWidget(self.pay_button)
        self.list = table(["Employee", "Counter at start", "Extra time", "Short time", "Net this month", "Balance in hours",
                           "Balance in days", "What was done", "Carried forward (days)", "Reason"], stretch=9)
        self.list.doubleClicked.connect(self.settle)
        self.box.addWidget(self.list)
        self.box.addWidget(label("Worked out from the in and out times: extra time is plus, short time is minus, and one full "
                                 "working day of time is one day. It carries forward until you give an incentive, make a "
                                 "deduction or change the counter. It is separate from annual leave.", "note"))

    def fill(self):
        for b in (self.pay_button, self.change):
            b.setEnabled(not self.is_locked)
        self.staff = [e for e in self.pay.staff(self.y, self.m) if e["hours_on"]]
        self.list.setRowCount(len(self.staff))
        for r, e in enumerate(self.staff):
            c = self.pay.counter(e["id"], self.y, self.m)
            shade = ROSE if c["balance"] < 0 else None
            values = [e["name"], counter_days(c, "opening"), show_minutes(c["extra"]), show_minutes(c["short"]),
                      show_minutes(c["extra"] - c["short"]), show_minutes(c["balance"]), counter_days(c, "balance"),
                      c["action"] or "Carried forward", counter_days(c, "closing"), c["reason"]]
            for k, v in enumerate(values):
                self.list.setItem(r, k, cell(v, right=k in (1, 2, 3, 4, 5, 6, 8), shade=shade, bold=k == 6))

    def chosen(self):
        r = self.list.currentRow()
        if self.is_locked:
            raise Problem("This month is locked.")
        if r < 0:
            raise Problem("Please choose an employee from the list.")
        return self.staff[r]

    @safely
    def settle(self):
        if Amounts(self, self.pay, self.chosen(), self.y, self.m).exec_():
            self.refresh()

    @safely
    def restart(self):
        e = self.chosen()
        box = Restart(self, self.pay, e, self.y, self.m, "Counter changed")
        if box.exec_():
            self.pay.settle_counter(e["id"], self.y, self.m, *box.answer)
            self.refresh()


class Restart(QDialog):
    """Asks from where the shortfall leave counter should start again."""

    def __init__(self, parent, payroll, employee, year, month, action):
        super().__init__(parent)
        self.pay, self.action, self.answer = payroll, action, None
        self.c = payroll.counter(employee["id"], year, month)
        self.setWindowTitle(f"{employee['name']}: {month_name(year, month)}")
        self.setMinimumWidth(500)
        box, form = QVBoxLayout(self), QFormLayout()
        box.addWidget(label("From where should the counter start again?", "title"))
        box.addWidget(label(f"Balance on the last day of {month_name(year, month)}: {counter_days(self.c, 'balance')} days "
                            f"({show_minutes(self.c['balance'])} hours).", "note"))
        box.addLayout(form)
        self.mode = combo([("Start again from 0", 0), ("Start from another figure", 1),
                           ("Keep the balance and carry it forward", 2)], 0 if action != "Counter changed" else 1)
        start = counter_days(self.c, "closing") if self.c["action"] else "0"
        self.figure = line(start, "2 for extra, -1.5 for short")
        self.why = line(self.c["reason"])
        form.addRow("Counter", self.mode)
        form.addRow("Days", self.figure)
        form.addRow("Reason or note", self.why)
        self.mode.currentIndexChanged.connect(self.show_mode)
        self.show_mode()
        box.addLayout(row(None, button("Cancel", self.reject), button("Save", self.save, True)))

    def show_mode(self, *_):
        self.figure.setEnabled(self.mode.currentData() == 1)

    @safely
    def save(self):
        mode, why = self.mode.currentData(), self.why.text().strip()
        if mode == 2 and self.action == "Counter changed":
            self.answer = ("", 0, "")       # removes an earlier change
        else:
            if self.action == "Counter changed" and not why:
                raise Problem("Please give a reason for changing the counter.")
            days = {0: "0", 1: self.figure.text(), 2: None}[mode]
            number(days or 0, "Days")
            self.answer = (self.action, days, why)
        self.accept()


class SalaryPage(MonthPage):
    title = "Salary"

    def build(self):
        self.enter = button("Enter amounts", self.amounts)
        self.lock_button = button("Lock month", self.lock, True)
        self.open_button = button("Reopen month", self.reopen)
        for b in (self.enter, self.open_button, self.lock_button):
            self.top.addWidget(b)
        self.list = table([])
        self.list.doubleClicked.connect(self.amounts)
        self.box.addWidget(self.list)
        self.box.addWidget(label("Firm columns show salary only. Net extra hours are for deciding the incentive; "
                                 "salary changes only if you enter an amount.", "note"))

    def fill(self):
        self.enter.setEnabled(not self.is_locked)
        self.lock_button.setVisible(not self.is_locked)
        self.open_button.setVisible(self.is_locked)
        firms = self.pay.db.firms()
        heads = (["Employee", "Pay days"] + list(firms.values()) +
                 ["Leave in cash", "Arrears", "Incentive", "LIC / other", "Short hours", "Total",
                  "Net extra hours", "Shortfall leave (days)"])
        self.list.setColumnCount(len(heads))
        self.list.setHorizontalHeaderLabels(heads)
        self.staff = self.pay.staff(self.y, self.m)
        self.list.setRowCount(len(self.staff) + 1)
        totals = [0] * (len(firms) + 6)
        for r, e in enumerate(self.staff):
            x = self.pay.result(e["id"], self.y, self.m)
            p = self.pay.pay(e["id"], self.y, self.m, x)
            values = [p.salary.get(f, 0) for f in firms]
            values += [sum(part.values()) for part in (p.encashment, p.arrears, p.incentive, p.other, p.deduction)]
            values.append(sum(values))
            totals = [a + b for a, b in zip(totals, values)]
            self.list.setItem(r, 0, cell(e["name"]))
            self.list.setItem(r, 1, cell(f"{days(x['pay_days'])} / {x['month_days']}", right=True))
            for c, v in enumerate(values, 2):
                self.list.setItem(r, c, cell(rupees(v), right=True, bold=c == len(values) + 1))
            c_ = self.pay.counter(e["id"], self.y, self.m, None if self.is_locked else x)
            self.list.setItem(r, len(heads) - 2, cell(show_minutes(net_minutes(x["hours"])) if c_ else "-", right=True))
            self.list.setItem(r, len(heads) - 1, cell(counter_days(c_, "balance") if c_ else "-", right=True))
        last = len(self.staff)
        for c, v in enumerate(["Total", ""] + [rupees(v) for v in totals] + ["", ""]):
            self.list.setItem(last, c, cell(v, right=c > 1, shade=CREAM, bold=True))

    @safely
    def amounts(self):
        r = self.list.currentRow()
        if self.is_locked:
            raise Problem("This month is locked.")
        if not 0 <= r < len(self.staff):
            raise Problem("Please choose an employee from the list.")
        if Amounts(self, self.pay, self.staff[r], self.y, self.m).exec_():
            self.refresh()

    @safely
    def lock(self):
        found = self.pay.check_month(self.y, self.m)
        if found and not messages(self, "Please check", [f"{n}: {t}" for n, t in found],
                                  "Some entries need attention. Lock the month anyway?"):
            return
        if not found and not ask(self, f"Lock {month_name(self.y, self.m)}? Its figures will then stay fixed."):
            return
        self.pay.lock_month(self.y, self.m)
        self.refresh()
        try:
            saved = self.window_.backup(f"{self.y}-{self.m:02d}")
        except OSError:
            raise Problem("The month is locked, but the backup could not be saved. "
                          "Please check the backup folder in Settings.")
        tell(self, f"{month_name(self.y, self.m)} is locked.\nBackup saved: {saved}")

    @safely
    def reopen(self):
        password, ok = QInputDialog.getText(self, "Reopen month", "Your password:", QLineEdit.Password)
        if not ok:
            return
        reason, ok = QInputDialog.getText(self, "Reopen month", "Reason:")
        if ok:
            self.pay.unlock_month(self.y, self.m, password, reason)
            self.refresh()


class Amounts(QDialog):
    """Incentive, arrears and other amounts, and any deduction for short hours."""

    def __init__(self, parent, payroll, employee, year, month):
        super().__init__(parent)
        self.pay, self.e, self.y, self.m = payroll, employee, year, month
        self.setWindowTitle(f"{employee['name']}: {month_name(year, month)}")
        box, grid = QVBoxLayout(self), QGridLayout()
        box.addWidget(label(employee["name"], "title"))
        self.result = payroll.result(employee["id"], year, month)
        self.c, h = payroll.counter(employee["id"], year, month, self.result), self.result["hours"]
        self.kinds = [k for k in KINDS if k != "short" or self.c]
        if self.c:
            one = sum(payroll.value_of_days(self.result, 1).values())
            box.addWidget(label(
                f"This month: early arrival {show_minutes(h['early_arrival'])},  late sitting {show_minutes(h['late_sitting'])},  "
                f"late arrival {show_minutes(h['late_arrival'])},  early leaving {show_minutes(h['early_leaving'])}\n"
                f"Shortfall leave balance: {counter_days(self.c, 'balance')} days ({show_minutes(self.c['balance'])} hours)     "
                f"One day's salary: Rs. {rupees(one)}"))
        box.addLayout(grid)
        self.have, self.boxes = payroll.amounts(employee["id"], year, month), {}
        for c, kind in enumerate(self.kinds, 1):
            grid.addWidget(label(KINDS[kind]), 0, c)
        for r, (firm, name) in enumerate(payroll.db.firms().items(), 1):
            grid.addWidget(label(name), r, 0)
            for c, kind in enumerate(self.kinds, 1):
                value = self.have[kind].get(firm, "")
                self.boxes[kind, firm] = line(-value if kind == "short" and value else value, "0", 120)
                grid.addWidget(self.boxes[kind, firm], r, c)
        if self.c and self.c["balance"]:
            plus = self.c["balance"] > 0
            self.target = "incentive" if plus else "short"
            size = minutes_to_days(abs(self.c["balance"]), self.c["per_day"])
            box.addLayout(row(button(f"Fill {'incentive' if plus else 'deduction'} for {size} days", self.fill_days), None))
        box.addWidget(label("Fill works out salary for those days; you can change it to any amount. Enter a deduction as a "
                            "plain figure. Only arrears count towards the yearly bonus.", "note"))
        box.addLayout(row(None, button("Cancel", self.reject), button("Save", self.save, True)))

    def fill_days(self, *_):
        size = minutes_to_days(abs(self.c["balance"]), self.c["per_day"])
        for firm, amount in self.pay.value_of_days(self.result, size).items():
            if (self.target, firm) in self.boxes:
                self.boxes[self.target, firm].setText(str(amount or ""))

    @safely
    def save(self):
        amounts = {k: {} for k in KINDS}
        for (kind, firm), w in self.boxes.items():
            value = number(w.text(), KINDS[kind])
            if kind == "short":
                if value < 0:
                    raise Problem("Please enter the deduction without a minus sign.")
                value = -value
            amounts[kind][firm] = value
        emp, answer = self.e["id"], None
        if self.c:
            def total(source, kind):
                return sum(source[kind].values())
            given, cut = total(amounts, "incentive"), total(amounts, "short")
            if given and cut:
                raise Problem("Please enter either an incentive or a short hours deduction, not both.")
            changed = given != total(self.have, "incentive") or cut != total(self.have, "short")
            if changed and (given or cut):
                ask_ = Restart(self, self.pay, self.e, self.y, self.m, "Incentive given" if given else "Salary deducted")
                if not ask_.exec_():
                    return      # nothing is saved until the counter is decided
                answer = ask_.answer
            elif changed and self.c["action"] in ("Incentive given", "Salary deducted"):
                answer = ("", 0, "")        # the amount was removed, so the counter runs on
        self.pay.save_amounts(emp, self.y, self.m, amounts)
        if answer:
            self.pay.settle_counter(emp, self.y, self.m, *answer)
        self.accept()
