"""Bonus and Settings screens."""
import sqlite3
from datetime import date
from pathlib import Path

from PyQt5.QtCore import Qt, QUrl
from PyQt5.QtGui import QDesktopServices
from PyQt5.QtWidgets import (QApplication, QFileDialog, QInputDialog, QLineEdit, QTabWidget,
                             QVBoxLayout, QWidget)

from .. import register_reader
from ..database import to_date
from ..service import Problem
from .common import (APP, ask, button, cell, combo, label, line, parse_date, parse_time, row, rupees,
                     safely, show_date, show_time, table, tell)
from .login import NewPassword


def holds_services(path):
    """Is this backup file of Employee Services, rather than Payroll?"""
    try:
        file = sqlite3.connect(Path(path).resolve().as_uri() + "?mode=ro", uri=True)
        try:
            return bool(file.execute("SELECT 1 FROM sqlite_master WHERE name='works'").fetchone())
        finally:
            file.close()
    except sqlite3.DatabaseError:
        return False


class BonusPage(QWidget):
    def __init__(self, window):
        super().__init__()
        self.pay = window.payroll
        now = date.today()
        present = now.year if now.month >= 10 else now.year - 1
        self.year = combo([(f"October {y} to September {y + 1}", y) for y in range(2026, max(2026, present) + 2)], present)
        self.year.currentIndexChanged.connect(self.refresh)
        self.note = label("", "note")
        self.list = table([])
        box = QVBoxLayout(self)
        box.addLayout(row(label("Yearly bonus", "title"), self.year, None))
        box.addWidget(self.note)
        box.addWidget(self.list)

    @safely
    def refresh(self):
        lines, ready, period = self.pay.bonus(self.year.currentData())
        firms = self.pay.db.firms()
        heads = ["Employee", "Salary and arrears paid", "Bonus at 8.33%"] + list(firms.values())
        self.list.setColumnCount(len(heads))
        self.list.setHorizontalHeaderLabels(heads)
        self.list.setRowCount(len(lines) + (1 if lines else 0))
        totals = [0] * (len(heads) - 1)
        for r, x in enumerate(lines):
            values = [x["paid"], x["bonus"]] + [x["split"].get(f, 0) for f in firms]
            totals = [a + b for a, b in zip(totals, values)]
            self.list.setItem(r, 0, cell(x["employee"]["name"]))
            for c, v in enumerate(values, 1):
                self.list.setItem(r, c, cell(rupees(v), right=True))
        if lines:
            for c, v in enumerate(["Total"] + [rupees(v) for v in totals]):
                self.list.setItem(len(lines), c, cell(v, right=c > 0, bold=True, shade="#FFF6DF"))
        self.note.setText("All 12 months are locked. This is the final bonus." if len(ready) == 12 else
                          f"So far: {len(ready)} of 12 months are locked. The bonus is final when all 12 are locked.")


class SettingsPage(QWidget):
    def __init__(self, window):
        super().__init__()
        self.window_, self.pay, self.db = window, window.payroll, window.payroll.db
        tabs = QTabWidget()
        for title, build in (("Firms", self.firms_tab), ("Office timings", self.timings_tab),
                             ("Holidays", self.holidays_tab), ("Office closed early", self.early_tab),
                             ("Types of leave", self.types_tab), ("Register reading", self.reader_tab),
                             ("Password and backup", self.safety_tab),
                             ("History", self.history_tab)):
            page = QWidget()
            build(QVBoxLayout(page))
            tabs.addTab(page, title)
        box = QVBoxLayout(self)
        box.addWidget(label("Settings", "title"))
        box.addWidget(tabs)

    def refresh(self, *_):
        self.show_firms()
        self.show_dated()
        self.show_types()
        self.show_key()
        folder = self.db.get("backup_folder")
        self.folder.setText(folder or "Default folder, beside the data")
        rows = self.db.rows("SELECT * FROM history ORDER BY rowid DESC LIMIT 300")
        self.past.setRowCount(len(rows))
        for r, x in enumerate(rows):
            for c, v in enumerate((x["at"].replace("T", "  "), x["action"], x["detail"])):
                self.past.setItem(r, c, cell(v))

    # ---- firms
    def firms_tab(self, box):
        self.firms = table(["Firm"], stretch=0)
        box.addWidget(self.firms)
        box.addLayout(row(button("Rename", self.rename_firm), None, button("Add firm", self.add_firm, True)))

    def show_firms(self):
        self.firm_list = list(self.db.firms().items())
        self.firms.setRowCount(len(self.firm_list))
        for r, (_, name) in enumerate(self.firm_list):
            self.firms.setItem(r, 0, cell(name))

    def _name(self, question, old=""):
        text, ok = QInputDialog.getText(self, APP, question, text=old)
        return text.strip() if ok else ""

    @safely
    def add_firm(self):
        name = self._name("Name of the firm:")
        if name:
            try:
                self.db.run("INSERT INTO firms(name) VALUES(?)", name)
            except sqlite3.IntegrityError:
                raise Problem("This firm already exists.")
            self.refresh()

    @safely
    def rename_firm(self):
        r = self.firms.currentRow()
        if r < 0:
            raise Problem("Please choose a firm.")
        firm, old = self.firm_list[r]
        name = self._name("Name of the firm:", old)
        if name:
            try:
                self.db.run("UPDATE firms SET name=? WHERE id=?", name, firm)
            except sqlite3.IntegrityError:
                raise Problem("This firm already exists.")
            self.refresh()

    # ---- dated lists: timings, holidays, early closing
    def timings_tab(self, box):
        box.addWidget(label("Standard timings for everyone. Special timings are entered in the employee's profile.", "note"))
        self.timings = table(["From", "Opening", "Closing"], stretch=0)
        box.addWidget(self.timings)
        self.t_date, self.t_in, self.t_out = line(hint="From date, dd-mm-yyyy"), line(hint="Opening, 10:30"), line(hint="Closing, 6:30")
        box.addLayout(row(self.t_date, self.t_in, self.t_out, button("Add", self.add_timing, True)))

    def holidays_tab(self, box):
        box.addWidget(label("Enter the office holidays here, for everyone. A holiday for one person only, such as a "
                            "festival, is marked as discretionary leave on the Attendance screen.", "note"))
        self.holidays = table(["Date", "Holiday"], stretch=1)
        box.addWidget(self.holidays)
        self.h_date, self.h_name = line(hint="dd-mm-yyyy"), line(hint="Name of the holiday")
        box.addLayout(row(self.h_date, self.h_name, button("Add", self.add_holiday, True),
                          button("Remove", self.remove_holiday)))

    def early_tab(self, box):
        box.addWidget(label("On these days nobody gets a shortfall for leaving at the early closing time.", "note"))
        self.early = table(["Date", "Closed at"], stretch=1)
        box.addWidget(self.early)
        self.e_date, self.e_time = line(hint="dd-mm-yyyy"), line(hint="Closed at, 4:30")
        box.addLayout(row(self.e_date, self.e_time, button("Add", self.add_early, True),
                          button("Remove", self.remove_early)))

    def show_dated(self):
        rows = self.db.rows("SELECT * FROM timings WHERE employee=0 ORDER BY from_date")
        self.timings.setRowCount(len(rows))
        for r, x in enumerate(rows):
            first = "From the beginning" if x["from_date"] == "2000-01-01" else show_date(to_date(x["from_date"]))
            for c, v in enumerate((first, show_time(x["start"]), show_time(x["finish"]))):
                self.timings.setItem(r, c, cell(v))
        self.h_rows = self.db.rows("SELECT * FROM holidays ORDER BY day DESC")
        self.holidays.setRowCount(len(self.h_rows))
        for r, x in enumerate(self.h_rows):
            self.holidays.setItem(r, 0, cell(f"{to_date(x['day']):%d-%m-%Y, %A}"))
            self.holidays.setItem(r, 1, cell(x["name"]))
        self.e_rows = self.db.rows("SELECT * FROM early_close ORDER BY day DESC")
        self.early.setRowCount(len(self.e_rows))
        for r, x in enumerate(self.e_rows):
            self.early.setItem(r, 0, cell(f"{to_date(x['day']):%d-%m-%Y, %A}"))
            self.early.setItem(r, 1, cell(show_time(x["finish"])))

    def _open_day(self, box, what):
        day = parse_date(box.text(), what, True)
        self.pay.must_be_open(day.year, day.month)
        return day

    @safely
    def add_timing(self):
        day = self._open_day(self.t_date, "the from date")
        start, finish = parse_time(self.t_in.text(), False, "Opening"), parse_time(self.t_out.text(), True, "Closing")
        if start is None or finish is None or finish <= start:
            raise Problem("Please enter the opening and closing times.")
        self.db.run("INSERT OR REPLACE INTO timings VALUES(0,?,?,?)", day.isoformat(), start, finish)
        self.db.log("Office timings changed", f"{show_time(start)} to {show_time(finish)} from {show_date(day)}")
        self.refresh()

    @safely
    def add_holiday(self):
        day = self._open_day(self.h_date, "the date of the holiday")
        if not self.h_name.text().strip():
            raise Problem("Please enter the name of the holiday.")
        self.db.run("INSERT OR REPLACE INTO holidays VALUES(?,?)", day.isoformat(), self.h_name.text().strip())
        self.h_date.clear()
        self.h_name.clear()
        self.refresh()

    @safely
    def add_early(self):
        day = self._open_day(self.e_date, "the date")
        finish = parse_time(self.e_time.text(), True, "Closed at")
        if finish is None:
            raise Problem("Please enter the closing time.")
        self.db.run("INSERT OR REPLACE INTO early_close VALUES(?,?)", day.isoformat(), finish)
        self.e_date.clear()
        self.e_time.clear()
        self.refresh()

    def _remove(self, t, rows, name):
        r = t.currentRow()
        if r < 0:
            raise Problem("Please choose a line to remove.")
        day = to_date(rows[r]["day"])
        self.pay.must_be_open(day.year, day.month)
        self.db.run(f"DELETE FROM {name} WHERE day=?", rows[r]["day"])
        self.refresh()

    @safely
    def remove_holiday(self):
        self._remove(self.holidays, self.h_rows, "holidays")

    @safely
    def remove_early(self):
        self._remove(self.early, self.e_rows, "early_close")

    # ---- types of leave
    def types_tab(self, box):
        box.addWidget(label("This is only the usual treatment. You can change each day on the Attendance screen.", "note"))
        self.types = table(["Type of leave", "Usually counted as"], stretch=0)
        box.addWidget(self.types)
        self.y_name = line(hint="New type of leave")
        self.y_kind = combo([("Normal leave", 0), ("Discretionary", 1)], 1)
        box.addLayout(row(self.y_name, self.y_kind, button("Add or change", self.add_type, True)))

    def show_types(self):
        rows = self.db.rows("SELECT * FROM leave_types ORDER BY discretionary, name")
        self.types.setRowCount(len(rows))
        for r, x in enumerate(rows):
            self.types.setItem(r, 0, cell(x["name"]))
            self.types.setItem(r, 1, cell("Discretionary" if x["discretionary"] else "Normal leave"))

    @safely
    def add_type(self):
        name = self.y_name.text().strip()
        if not name or name.lower() == "half day":
            raise Problem("Please enter a name for the type of leave.")
        same = self.db.one("SELECT name FROM leave_types WHERE name=? COLLATE NOCASE", name)
        self.db.run("INSERT OR REPLACE INTO leave_types VALUES(?,?)", same["name"] if same else name,
                    self.y_kind.currentData())
        self.y_name.clear()
        self.refresh()

    # ---- reading the handwritten register
    def reader_tab(self, box):
        box.addWidget(label("Reads a scanned register into the attendance sheet, using Anthropic's Claude service. "
                            "It needs an API key from platform.claude.com, with its own credit: a Claude "
                            "subscription does not include it. The key is stored encrypted.", "note"))
        self.key = line(hint="API key")
        self.key.setEchoMode(QLineEdit.Password)
        self.model = line()
        box.addLayout(row(label("API key"), self.key))
        box.addLayout(row(label("Model"), self.model))
        self.key_state = label("", "note")
        box.addWidget(self.key_state)
        box.addLayout(row(button("Save and test", self.save_key, True), button("Remove key", self.remove_key), None))
        box.addStretch(1)

    def show_key(self):
        self.key.clear()
        self.model.setText(self.db.get("reader_model") or register_reader.MODEL)
        key = self.pay.api_key()
        self.key_state.setText(f"A key ending in {key[-4:]} is saved." if key else "No key is saved.")

    @safely
    def save_key(self):
        key = self.key.text().strip() or self.pay.api_key()
        model = self.model.text().strip() or register_reader.MODEL
        if not key:
            raise Problem("Please paste the API key.")
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            register_reader.test_connection(key, model)
        finally:
            QApplication.restoreOverrideCursor()
        self.pay.save_api_key(key)
        self.db.put("reader_model", model)
        self.show_key()
        tell(self, "The service is ready. Use 'Read handwritten register' on the Attendance screen.")

    @safely
    def remove_key(self):
        self.pay.save_api_key("")
        self.show_key()

    # ---- password, backup, history
    def safety_tab(self, box):
        box.addLayout(row(label("Password"), button("Change password", self.new_password), None))
        self.folder = label("", "note")
        box.addLayout(row(label("Backup folder:"), self.folder, None))
        box.addLayout(row(button("Choose folder...", self.choose_folder), button("Backup now", self.backup_now, True),
                          button("Restore a backup...", self.restore), None))
        box.addWidget(label("A backup is also saved each time you lock a month. Choose a folder on another drive, "
                            "so that a backup survives if this computer fails.", "note"))
        box.addLayout(row(button("Open data folder", self.open_folder), None))
        box.addStretch(1)

    def history_tab(self, box):
        self.past = table(["When", "What", "Details"], stretch=2)
        box.addWidget(self.past)

    @safely
    def new_password(self):
        NewPassword(self.db, self.pay.master, ask_old=True).exec_()

    @safely
    def choose_folder(self):
        folder = QFileDialog.getExistingDirectory(self, "Backup folder")
        if folder:
            self.db.put("backup_folder", folder)
            self.refresh()

    @safely
    def backup_now(self):
        tell(self, f"Backup saved:\n{self.window_.backup('manual')}")

    @safely
    def restore(self):
        path, _ = QFileDialog.getOpenFileName(self, "Restore a backup", "", "Backup (*.db)")
        services = bool(path) and holds_services(path)
        if services and self.pay.store is None:
            raise Problem("This is a backup of Employee Services, which is not in use on this computer.")
        if path and ask(self, f"All present data of {'Employee Services' if services else 'Payroll'} will be replaced by "
                              "this backup. A copy of the present data will be saved first. Continue?"):
            self.window_.backup("before restore")
            (self.pay.store if services else self.db).restore(path)
            tell(self, "The backup has been restored. The software will now close. "
                       "Open it again with the password used when the backup was made.")
            self.window_.close()

    @safely
    def open_folder(self):
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(Path(self.db.path).parent)))
