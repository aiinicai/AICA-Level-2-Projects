"""What an employee sees: sign in, the day, past days and corrections."""
from datetime import date, datetime

from PyQt5.QtCore import Qt, QTimer
from PyQt5.QtGui import QPixmap
from PyQt5.QtWidgets import (QComboBox, QDialog, QFormLayout, QGroupBox, QMainWindow,
                             QPlainTextEdit, QTabWidget, QVBoxLayout, QWidget)

from payroll.attendance_excel import show_time
from payroll.service import Problem
from payroll.ui.common import (DEMO_EMPLOYEE, MonthPicker, ask, asset, button, cell, choose, combo, demo_note, label, line, parse_date, parse_time,
                               row, safely, table, tell, warn)
from payroll.ui.login import secret_line

from ..connection import SignInAgain
from ..store import SHORTEST


def spoken(minutes):
    """10:45 am"""
    return f"{show_time(minutes)} {'am' if minutes < 720 else 'pm'}" if minutes is not None else "-"


def nice(day):
    return f"{date.fromisoformat(day):%d %b %Y, %A}"


class EmployeeSignIn(QDialog):
    def __init__(self, connection):
        super().__init__()
        self.connection, self.name = connection, ""
        self.setWindowTitle("Employee Services")
        self.setFixedWidth(520)
        box = QVBoxLayout(self)
        box.setContentsMargins(28, 24, 28, 24)
        box.setSpacing(12)
        logo = label("")
        logo.setPixmap(QPixmap(asset("services-banner.png")).scaledToWidth(390, Qt.SmoothTransformation))
        box.addWidget(logo)
        box.addWidget(demo_note(DEMO_EMPLOYEE))
        self.login, self.password = line(hint="Login name"), secret_line("Password")
        box.addWidget(self.login)
        box.addWidget(self.password)
        enter = button("Sign in", self.enter, True)
        enter.setDefault(True)
        box.addLayout(row(label("Forgot the password? Please ask the office.", "note"), None, enter))

    @safely
    def enter(self):
        self.connection.check()
        answer = self.connection.login(self.login.text(), self.password.text())
        self.name = answer["name"]
        if answer["new_password"] and not OwnPassword(self.connection, self.password.text()).exec_():
            return
        self.accept()


class OwnPassword(QDialog):
    """old is given when a temporary password has just been used."""

    def __init__(self, connection, old=None):
        super().__init__()
        self.connection, self.given = connection, old
        self.setWindowTitle("Employee Services")
        self.setMinimumWidth(400)
        box = QVBoxLayout(self)
        box.addWidget(label("Choose your own password", "title"))
        box.addWidget(label(f"At least {SHORTEST} characters. Please do not share it: Day Beginning and Day End "
                            "marked with it are taken as yours.", "note"))
        self.old = None if old else secret_line("Present password")
        self.first, self.second = secret_line("New password"), secret_line("Type it again")
        for w in (self.old, self.first, self.second):
            if w:
                box.addWidget(w)
        box.addLayout(row(None, button("Cancel", self.reject), button("Save", self.save, True)))

    @safely
    def save(self):
        if self.first.text() != self.second.text():
            raise Problem("The two passwords are not the same.")
        self.connection.ask("password", old=self.old.text() if self.old else self.given, new=self.first.text())
        self.accept()


def search_box(names):
    """A list in which the employee can type a part of the name."""
    box = combo([(n, n) for n in names])
    box.setEditable(True)
    box.setInsertPolicy(QComboBox.NoInsert)
    box.completer().setFilterMode(Qt.MatchContains)
    box.completer().setCaseSensitivity(Qt.CaseInsensitive)
    box.completer().setCompletionMode(box.completer().PopupCompletion)
    box.setMinimumWidth(320)
    box.setCurrentIndex(-1)
    return box


class EmployeeWindow(QMainWindow):
    def __init__(self, connection, name):
        super().__init__()
        self.connection, self.signed_out = connection, False
        self.state = connection.ask("state")
        self.setWindowTitle(f"Employee Services - {name}")
        self.resize(1080, 720)
        page = QWidget()
        box = QVBoxLayout(page)
        box.setContentsMargins(24, 18, 24, 18)
        box.setSpacing(12)
        self.clock = label("")
        box.addLayout(row(label(name, "title"), None, self.clock, button("Change password", self.new_password),
                          button("Sign out", self.leave)))
        tabs = QTabWidget()
        for title, build in (("Today", self.today_tab), ("My past days", self.past_tab),
                             ("Ask for a correction", self.correction_tab)):
            tab = QWidget()
            build(QVBoxLayout(tab))
            tabs.addTab(tab, title)
        box.addWidget(tabs, 1)
        self.setCentralWidget(page)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.timer.start(20_000)
        self.show_state()
        self.load_past()

    def call(self, action, **data):
        try:
            return self.connection.ask(action, **data)
        except SignInAgain as problem:
            self.signed_out = True
            warn(self, str(problem))
            self.close()
            return None

    # ---- today
    def today_tab(self, box):
        self.status = label("", "title")
        self.begin_button = button("Day Beginning", self.begin, True)
        self.finish_button = button("Day End", self.finish, True)
        self.back_button = button("I am back at work", self.back)
        box.addLayout(row(self.status, None, self.begin_button, self.finish_button, self.back_button))
        self.pending = label("", "locked")
        self.pending.setWordWrap(True)
        box.addWidget(self.pending)
        self.entry = QGroupBox("Work done")
        form = QFormLayout()
        self.entry.setLayout(form)
        self.for_day = combo([])
        self.for_day.currentIndexChanged.connect(self.show_works)
        self.client, self.area = search_box(self.state["clients"]), search_box(self.state["areas"])
        self.details = QPlainTextEdit()
        self.details.setFixedHeight(70)
        form.addRow("Day", self.for_day)
        form.addRow("Client", self.client)
        form.addRow("Area of work", self.area)
        form.addRow("Details", self.details)
        form.addRow("", button("Add this work", self.add))
        box.addWidget(self.entry)
        self.works = table(["Client", "Area of work", "Details"], stretch=2)
        box.addWidget(self.works, 1)
        self.remove_button = button("Remove selected entry", self.remove)
        box.addLayout(row(self.remove_button, None))

    def tick(self, *_):
        passed = datetime.now() - self.seen_at
        now = datetime.fromisoformat(self.state["now"]) + passed
        if now.date().isoformat() != self.state["today"]:
            self.new_day()          # the window was left open overnight
            return
        self.clock.setText(f"{now:%d %b %Y, %A   %I:%M %p}")

    @safely
    def new_day(self):
        self.seen_at = datetime.now()
        self.state["today"] = date.today().isoformat()
        self.take(self.call("state"))

    def take(self, state):
        if state:
            self.state = state
            self.show_state()

    def show_state(self):
        s, self.seen_at = self.state, datetime.now()
        self.tick()
        begun, ended = s["begin"] is not None, s["finish"] is not None
        self.status.setText("Good day! Please mark Day Beginning." if not begun else
                            f"Day Beginning {spoken(s['begin'])}" + (f"     Day End {spoken(s['finish'])}" if ended else ""))
        self.begin_button.setVisible(not begun)
        self.finish_button.setVisible(begun and not ended)
        self.back_button.setVisible(ended)
        self.pending.setText("Day End was not marked on " + "; ".join(nice(d) for d in s["pending"]) +
                             ". Please enter the work done on that day. The office will enter the out time."
                             if s["pending"] else "")
        self.pending.setVisible(bool(s["pending"]))
        days = s["pending"] + ([s["today"]] if begun and not ended else [])
        keep = self.for_day.currentData()
        self.for_day.blockSignals(True)
        self.for_day.clear()
        for d in days:
            self.for_day.addItem(nice(d) + (" (today)" if d == s["today"] else ""), d)
        if keep in days:
            choose(self.for_day, keep)
        self.for_day.blockSignals(False)
        for w in (self.entry, self.remove_button):
            w.setEnabled(bool(days))
        self.show_works()

    def show_works(self, *_):
        self.shown = self.state["works"].get(self.for_day.currentData() or self.state["today"], [])
        self.works.setRowCount(len(self.shown))
        for r, w in enumerate(self.shown):
            for c, key in enumerate(("client", "area", "details")):
                self.works.setItem(r, c, cell(w[key]))

    @safely
    def begin(self):
        self.take(self.call("begin"))

    @safely
    def finish(self):
        if ask(self, "Mark Day End now?"):
            self.take(self.call("finish"))
            self.load_past()

    @safely
    def back(self):
        if ask(self, "Continue today's work? You will need to mark Day End again when you leave."):
            self.take(self.call("back"))

    @safely
    def add(self):
        day = self.for_day.currentData()
        if not day:
            raise Problem("Please mark Day Beginning first.")
        state = self.call("add_work", day=day, client=self.client.currentText().strip(),
                          area=self.area.currentText().strip(), details=self.details.toPlainText())
        if state:
            self.details.setPlainText("")
            self.client.setCurrentIndex(-1)
            self.area.setCurrentIndex(-1)
            self.take(state)

    @safely
    def remove(self):
        r = self.works.currentRow()
        if not 0 <= r < len(self.shown):
            raise Problem("Please choose an entry from the list.")
        self.take(self.call("remove_work", id=self.shown[r]["id"]))

    # ---- past days
    def past_tab(self, box):
        today = date.fromisoformat(self.state["today"])
        self.picker = MonthPicker(today.year, today.month, self.load_past)
        box.addLayout(row(self.picker, None))
        self.past_days = table(["Day", "Day Beginning", "Day End", "Work done", "Office note"], stretch=3)
        box.addWidget(self.past_days)

    @safely
    def load_past(self):
        y, m = self.picker.value()
        answer = self.call("past", year=y, month=m)
        if not answer:
            return
        self.past_days.setRowCount(len(answer["days"]))
        for r, d in enumerate(answer["days"]):
            work = "; ".join(f"{w['client']}, {w['area']}: {w['details']}" for w in answer["works"] if w["day"] == d["day"])
            for c, v in enumerate((nice(d["day"]), spoken(d["begin"]), spoken(d["finish"]), work.replace("\n", " "), d["note"])):
                self.past_days.setItem(r, c, cell(v))
        self.asked.setRowCount(len(answer["requests"]))
        for r, q in enumerate(answer["requests"]):
            for c, v in enumerate((nice(q["day"]), spoken(q["begin"]), spoken(q["finish"]), q["reason"], q["status"], q["answer"])):
                self.asked.setItem(r, c, cell(v))

    # ---- corrections
    def correction_tab(self, box):
        box.addWidget(label("Use this for a day worked at a client's office or at home, or for a wrong or missing time. "
                            "It counts only after the office approves it.", "note"))
        self.c_day, self.c_in, self.c_out = line(hint="dd-mm-yyyy"), line(hint="10:30"), line(hint="6:30")
        self.c_why = line(hint="Reason")
        form = QFormLayout()
        for text, w in (("Date", self.c_day), ("In time", self.c_in), ("Out time", self.c_out), ("Reason", self.c_why)):
            form.addRow(text, w)
        box.addLayout(form)
        box.addLayout(row(button("Send request", self.send, True), None))
        self.asked = table(["Day", "In", "Out", "Reason", "Status", "Office's answer"], stretch=3)
        box.addWidget(self.asked)

    @safely
    def send(self):
        day = parse_date(self.c_day.text(), "the date", True)
        begin, finish = parse_time(self.c_in.text(), False, "In time"), parse_time(self.c_out.text(), True, "Out time")
        state = self.call("correction", day=day.isoformat(), begin=begin, finish=finish, reason=self.c_why.text())
        if state:
            for w in (self.c_day, self.c_in, self.c_out, self.c_why):
                w.clear()
            self.load_past()
            tell(self, "The request has been sent to the office.")

    # ---- leaving
    @safely
    def new_password(self):
        if OwnPassword(self.connection).exec_():
            tell(self, "The password has been changed.")

    def leave(self, *_):
        self.close()

    def closeEvent(self, event):
        if not self.signed_out and self.state["begin"] is not None and self.state["finish"] is None and not ask(
                self, "Day End is not marked. If you are only closing this window, sign in again later to mark it. Close now?"):
            event.ignore()
            return
        self.timer.stop()
        if not self.signed_out:
            try:
                self.connection.ask("logout")
            except Problem:
                pass
        super().closeEvent(event)
