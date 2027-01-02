"""The office's side of Employee Services, inside Payroll: times, work done, logins and lists."""
from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import (QApplication, QDialog, QFileDialog, QFormLayout, QInputDialog, QTabWidget,
                             QVBoxLayout, QWidget)

from payroll.attendance_excel import show_time
from payroll.database import to_date
from payroll.reports import Sheet
from payroll.service import Problem, month_name
from payroll.ui.common import (ask, button, cell, combo, label, line, parse_date, parse_time, row, safely, show_date,
                               table, tell)
from payroll.ui.monthly import CREAM, ROSE, MonthPage

from ..server import addresses, connection_code
from ..setup import ensure_server, is_running
from ..store import AREA, CLIENT, OFFICE
from .employee import spoken


class TimesPage(MonthPage):
    title = "Employee times"

    def build(self):
        self.count, self.skip = button("Count this Sunday / holiday", self.approve), button("Do not count", self.refuse)
        self.enter = button("Enter or correct times", self.correct, True)
        for b in (self.count, self.skip, self.enter):
            self.top.addWidget(b)
        self.list = table(["Day", "Employee", "Day Beginning", "Day End", "Begun on computer", "Ended on computer",
                           "Status", "Note"], stretch=7)
        self.list.doubleClicked.connect(self.correct)
        self.box.addWidget(self.list, 2)
        self.box.addWidget(label("Correction requests from employees"))
        self.asked = table(["Employee", "Day", "In", "Out", "Reason"], stretch=4)
        self.box.addWidget(self.asked, 1)
        self.box.addLayout(row(button("Approve request", self.accept_request, True),
                               button("Do not approve", self.reject_request), None))
        self.box.addWidget(label("Times go to Attendance by themselves. A Sunday or holiday goes only after you count it. "
                                 "Times or leave you type in Attendance are never overwritten.", "note"))

    def fill(self):
        store = self.pay.store
        holidays = {r["day"] for r in self.pay.db.rows("SELECT day FROM holidays")}
        self.found = store.month(self.y, self.m)
        for b in (self.count, self.skip, self.enter):
            b.setEnabled(not self.is_locked)
        self.list.setRowCount(len(self.found))
        for r, d in enumerate(self.found):
            day, shade = to_date(d["day"]), None
            self_off = day.weekday() == 6 or d["day"] in holidays
            status = "Complete" if d["finish"] is not None else "At work or Day End not marked"
            if self_off:
                status = {None: "Sunday / holiday: to be decided", 1: "Sunday / holiday: counted",
                          0: "Sunday / holiday: not counted"}[d["approved"]]
            if d["finish"] is None or (self_off and d["approved"] is None):
                shade = CREAM
            for c, v in enumerate((f"{day:%d %b, %a}", d["name"], spoken(d["begin"]), spoken(d["finish"]), d["begin_pc"],
                                   d["finish_pc"], status, d["note"])):
                self.list.setItem(r, c, cell(v, shade=shade))
        self.requests = store.waiting()
        self.asked.setRowCount(len(self.requests))
        for r, q in enumerate(self.requests):
            for c, v in enumerate((q["name"], show_date(to_date(q["day"])), spoken(q["begin"]), spoken(q["finish"]), q["reason"])):
                self.asked.setItem(r, c, cell(v, shade=ROSE if self.pay.db.is_locked(*map(int, q["day"].split("-")[:2])) else None))

    def chosen(self):
        r = self.list.currentRow()
        if not 0 <= r < len(self.found):
            raise Problem("Please choose a line from the list.")
        return self.found[r]

    def _decide(self, count):
        d = self.chosen()
        if to_date(d["day"]).weekday() != 6 and not self.pay.db.one("SELECT 1 FROM holidays WHERE day=?", d["day"]):
            raise Problem("This is an ordinary working day.")
        self.pay.must_be_open(self.y, self.m)
        self.pay.store.approve_day(d["user"], d["day"], count)
        self.refresh()

    @safely
    def approve(self):
        self._decide(True)

    @safely
    def refuse(self):
        self._decide(False)

    @safely
    def correct(self):
        self.pay.must_be_open(self.y, self.m)
        r = self.list.currentRow()
        if Times(self, self.pay, self.y, self.m, self.found[r] if 0 <= r < len(self.found) else None).exec_():
            self.refresh()

    def _request(self):
        r = self.asked.currentRow()
        if not 0 <= r < len(self.requests):
            raise Problem("Please choose a request from the list.")
        return self.requests[r]

    @safely
    def accept_request(self):
        q = self._request()
        self.pay.must_be_open(*map(int, q["day"].split("-")[:2]))
        self.pay.store.answer_request(q["id"], True)
        self.refresh()

    @safely
    def reject_request(self):
        q = self._request()
        why, ok = QInputDialog.getText(self, "Do not approve", "Reason, which the employee will see:")
        if ok:
            self.pay.store.answer_request(q["id"], False, why)
            self.refresh()


class Times(QDialog):
    def __init__(self, parent, payroll, year, month, day=None):
        super().__init__(parent)
        self.pay, self.y, self.m = payroll, year, month
        self.setWindowTitle("Enter or correct times")
        self.setMinimumWidth(460)
        box, form = QVBoxLayout(self), QFormLayout()
        box.addLayout(form)
        users = payroll.store.users()
        self.who = combo([(u["name"], u["id"]) for u in users], day["user"] if day else None)
        self.day = line(show_date(to_date(day["day"])) if day else "", "dd-mm-yyyy")
        finish = (day["finish"] if day["finish"] is not None else day["last_finish"]) if day else None
        self.begin, self.finish = line(show_time(day["begin"]) if day else "", "10:30"), line(show_time(finish), "6:30")
        self.why = line(hint="For example: client visit, forgot Day End")
        for text, w in (("Employee", self.who), ("Date", self.day), ("In time", self.begin), ("Out time", self.finish),
                        ("Reason", self.why)):
            form.addRow(text, w)
        box.addLayout(row(None, button("Cancel", self.reject), button("Save", self.save, True)))

    @safely
    def save(self):
        if self.who.currentData() is None:
            raise Problem("Please add a login first.")
        day = parse_date(self.day.text(), "the date", True)
        self.pay.must_be_open(day.year, day.month)
        self.pay.store.set_day(self.who.currentData(), day.isoformat(), parse_time(self.begin.text(), False, "In time"),
                               parse_time(self.finish.text(), True, "Out time"), self.why.text())
        self.accept()


def work_report(found, title, note):
    from openpyxl import Workbook
    book = Workbook()
    s = Sheet(book, "Work done", title, note, ["Employee", "Date", "Client", "Area of work", "Details"],
              [24, 16, 34, 22, 80], True)
    for w in found:
        r = s.add([w["name"], f"{to_date(w['day']):%d-%m-%Y, %a}", w["client"], w["area"], w["details"]])
        for c in (3, 4, 5):         # typed text starting with = must stay text, never a formula
            s.ws.cell(r, c).data_type = "s"
    s.ws.auto_filter.ref = f"A5:E{s.r - 1}"
    return book


class WorkPage(MonthPage):
    title = "Work done"

    def build(self):
        self.who, self.client, self.area = combo([]), combo([]), combo([])
        for box in (self.who, self.client, self.area):
            box.currentIndexChanged.connect(self.show_rows)
        self.top.addWidget(button("Save as Excel", self.save, True))
        self.box.addLayout(row(label("Employee"), self.who, label("Client"), self.client, label("Area"), self.area, None))
        self.list = table(["Date", "Employee", "Client", "Area of work", "Details"], stretch=4)
        self.box.addWidget(self.list)
        self.total = label("", "note")
        self.box.addWidget(self.total)

    def fill(self):
        self.all = self.pay.store.work_done(self.y, self.m)
        for box, key in ((self.who, "name"), (self.client, "client"), (self.area, "area")):
            keep = box.currentData()
            box.blockSignals(True)
            box.clear()
            names = sorted({w[key] for w in self.all}, key=str.lower)
            for text, value in [("All", None)] + [(n, n) for n in names]:
                box.addItem(text, value)
            box.setCurrentIndex(names.index(keep) + 1 if keep in names else 0)
            box.blockSignals(False)
        self.show_rows()

    def show_rows(self, *_):
        pick = [(k, b.currentData()) for k, b in (("name", self.who), ("client", self.client), ("area", self.area))]
        self.found = [w for w in self.all if all(v is None or w[k] == v for k, v in pick)]
        self.list.setRowCount(len(self.found))
        for r, w in enumerate(self.found):
            for c, v in enumerate((f"{to_date(w['day']):%d %b, %a}", w["name"], w["client"], w["area"], w["details"])):
                self.list.setItem(r, c, cell(v))
        self.total.setText(f"{len(self.found)} entries")

    @safely
    def save(self):
        if not self.found:
            raise Problem("There is no work to save for this choice.")
        name = f"Work done {month_name(self.y, self.m)}"
        path, _ = QFileDialog.getSaveFileName(self, "Save report", f"{name}.xlsx", "Excel (*.xlsx)")
        if path:
            path += "" if path.lower().endswith(".xlsx") else ".xlsx"
            chosen = [b.currentData() for b in (self.who, self.client, self.area) if b.currentData()]
            work_report(self.found, name, ", ".join(chosen) or "All employees, clients and areas").save(path)
            tell(self, f"Saved:\n{path}")


class LoginsPage(QWidget):
    def __init__(self, window):
        super().__init__()
        self.pay, self.store = window.payroll, window.payroll.store
        box = QVBoxLayout(self)
        box.addWidget(label("Employee logins", "title"))
        tabs = QTabWidget()
        self.lists = {}
        for title, build in (("Logins", self.logins_tab), ("Clients", lambda b: self.list_tab(b, CLIENT)),
                             ("Areas of work", lambda b: self.list_tab(b, AREA)), ("Server", self.server_tab)):
            page = QWidget()
            build(QVBoxLayout(page))
            tabs.addTab(page, title)
        box.addWidget(tabs)

    @safely
    def refresh(self):
        self.store.follow_payroll(self.pay.db.employees())
        self.users = self.store.users()
        self.list.setRowCount(len(self.users))
        for r, u in enumerate(self.users):
            for c, v in enumerate((u["name"], u["login"], "Allowed" if u["active"] else "Stopped",
                                   "Temporary password not changed yet" if u["new_password"] else "Own password set")):
                self.list.setItem(r, c, cell(v))
        for kind, t in self.lists.items():
            names = self.store.names(kind)
            t.setRowCount(len(names))
            for r, name in enumerate(names):
                t.setItem(r, 0, cell(name))
        self.show_server()

    # ---- logins
    def logins_tab(self, box):
        self.list = table(["Employee", "Login name", "Login", "Password"], stretch=0)
        box.addWidget(self.list)
        box.addLayout(row(button("Add register staff", self.add_all), button("Add one employee", self.add_one, True),
                          button("Change login name", self.rename),
                          button("New temporary password", self.reset), button("Stop or allow login", self.toggle), None))
        box.addWidget(label("Register staff are the employees with Hours tracking in their profile. A temporary password is "
                            "shown once; the employee must change it at the first sign in.", "note"))

    def _without_login(self, only_hours):
        have = {u["employee"] for u in self.store.users()}
        return [e for e in self.pay.db.employees()
                if e["id"] not in have and not e["left_on"] and (e["hours_on"] or not only_hours)]

    def _show_passwords(self, made):
        tell(self, "Please give each employee these details privately. The passwords will not be shown again.\n\n" +
             "\n".join(f"{name}:  login name  {login}   password  {password}" for name, login, password in made))
        self.refresh()

    @safely
    def add_all(self):
        staff = self._without_login(True)
        if not staff:
            raise Problem("All register staff already have a login.")
        self._show_passwords([(e["name"], *self.store.add_user(e["id"], e["name"])) for e in staff])

    @safely
    def add_one(self):
        staff = self._without_login(False)
        if not staff:
            raise Problem("Every employee already has a login.")
        name, ok = QInputDialog.getItem(self, "Add login", "Employee:", [e["name"] for e in staff], 0, False)
        if ok:
            e = next(e for e in staff if e["name"] == name)
            self._show_passwords([(name, *self.store.add_user(e["id"], name))])
            if not e["hours_on"]:
                tell(self, f"{name} has no Hours tracking. Times will come to Attendance, but extra time and "
                           "shortfall are worked out only if you tick Hours tracking in the profile.")

    def chosen(self):
        r = self.list.currentRow()
        if r < 0:
            raise Problem("Please choose an employee from the list.")
        return self.users[r]

    @safely
    def rename(self):
        u = self.chosen()
        new, ok = QInputDialog.getText(self, "Change login name", f"New login name for {u['name']}:", text=u["login"])
        if ok and new.strip() != u["login"]:
            login = self.store.rename_login(u["id"], new)
            self.refresh()
            tell(self, f"{u['name']} now signs in as {login}. The password is unchanged.")

    @safely
    def reset(self):
        u = self.chosen()
        if ask(self, f"Give {u['name']} a new temporary password?"):
            self._show_passwords([(u["name"], u["login"], self.store.reset_password(u["id"]))])

    @safely
    def toggle(self):
        u = self.chosen()
        if ask(self, f"{'Stop' if u['active'] else 'Allow'} the login of {u['name']}? Past records stay."):
            self.store.set_active(u["id"], not u["active"])
            self.refresh()

    # ---- clients and areas
    def list_tab(self, box, kind):
        what = "client" if kind == CLIENT else "area of work"
        t = self.lists[kind] = table([what.capitalize()], stretch=0)
        box.addWidget(t)
        name = line(hint=f"Name of the {what}")

        def add(_=False):
            self._add_names(kind, name)

        box.addLayout(row(name, button("Add", add, True), button("Import from Excel...", lambda _=False: self._import(kind)),
                          button("Remove", lambda _=False: self._remove(kind))))
        box.addWidget(label("For Excel, keep the names in the first column of the first sheet. A removed name stays in past "
                            "entries.", "note"))

    def _add_names(self, kind, box):
        if self.store.add_names(kind, [box.text()]):
            box.clear()
        self.refresh()

    def _import(self, kind):
        self.kind = kind
        self.import_names()

    def _remove(self, kind):
        self.kind = kind
        self.remove_name()

    @safely
    def import_names(self):
        from openpyxl import load_workbook
        path, _ = QFileDialog.getOpenFileName(self, "Names", "", "Excel (*.xlsx)")
        if not path:
            return
        try:
            ws = load_workbook(path, data_only=True, read_only=True).worksheets[0]
            names = [r[0] for r in ws.iter_rows(max_col=1, values_only=True) if r and r[0] not in (None, "")]
        except Exception:
            raise Problem("This file could not be opened. Please choose an Excel file (.xlsx).")
        heads = ("client", "clients", "client name", "name", "name of client", "name of the client", "area", "area of work")
        if names and str(names[0]).strip().lower() in heads:
            names = names[1:]
        if not names:
            raise Problem("No names were found in the first column.")
        sample = ", ".join(str(n) for n in names[:3])
        if ask(self, f"Add {len(names)} names?\n\nThe first ones are: {sample}"):
            added = self.store.add_names(self.kind, names)
            self.refresh()
            tell(self, f"{added} names added. {len(names) - added} were blank or already in the list.")

    @safely
    def remove_name(self):
        t = self.lists[self.kind]
        r = t.currentRow()
        if r < 0:
            raise Problem("Please choose a name from the list.")
        name = t.item(r, 0).text()
        if self.kind == CLIENT and name == OFFICE:
            raise Problem("This entry is needed for work that belongs to no client.")
        if ask(self, f"Remove {name} from the list?"):
            self.store.remove_name(self.kind, name)
            self.refresh()

    # ---- server
    def server_tab(self, box):
        self.server_state = label("")
        self.server_state.setTextInteractionFlags(Qt.TextSelectableByMouse)
        box.addWidget(self.server_state)
        box.addLayout(row(button("Start or check the server", self.start_server, True), None))
        box.addWidget(label("On each employee's computer, open the software, choose 'Connect to the server' and type this "
                            "computer name and code. The address may change; the name does not. Run '3 Allow office computers' once on this computer, from the software's folder. "
                            "Keep this computer on and signed in to Windows, with sleep turned off, during office hours.", "note"))
        box.addStretch(1)

    def show_server(self):
        folder = self.store.path.parent
        address, name = addresses()
        self.server_state.setText(f"Server:   {'Running' if is_running(folder) else 'NOT RUNNING'}\n\n"
                                  f"Computer name:   {name}     (present address: {address})\n\n"
                                  f"Connection code:   {connection_code(folder)}")

    @safely
    def start_server(self):
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            running = ensure_server(self.store.path.parent, self.store)
        finally:
            QApplication.restoreOverrideCursor()
        self.show_server()
        if not running:
            raise Problem("The server program did not start. Please restart this computer and try again.")
        tell(self, "The server is running.")
