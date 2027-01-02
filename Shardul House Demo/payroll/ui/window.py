"""The main window: menu on the left, screens on the right."""
from datetime import date

from PyQt5.QtCore import Qt
from PyQt5.QtGui import QIcon, QPixmap
from PyQt5.QtWidgets import (QButtonGroup, QHBoxLayout, QMainWindow, QPushButton, QStackedWidget,
                             QVBoxLayout, QWidget)

from ..service import Payroll, previous
from .common import APP, asset, label
from .employees import EmployeesPage
from .monthly import AttendancePage, LeavePage, SalaryPage, ShortfallPage
from .others import BonusPage, SettingsPage
from .reports_page import ReportsPage


class MainWindow(QMainWindow):
    def __init__(self, db, master, store=None):
        super().__init__()
        self.payroll = Payroll(db, master)
        self.payroll.store = store
        last = db.one("SELECT year, month FROM locked ORDER BY year DESC, month DESC LIMIT 1")
        self.month = previous(date.today().year, date.today().month)
        if last:        # open on the first month still to be done
            self.month = (last["year"] + last["month"] // 12, last["month"] % 12 + 1)
        self.setWindowTitle(f"{APP} - Shardul House (Demo)")
        self.setWindowIcon(QIcon(asset("logo.ico")))
        self.resize(1280, 760)

        side = QWidget()
        side.setObjectName("side")
        side.setFixedWidth(220)
        menu = QVBoxLayout(side)
        menu.setContentsMargins(0, 20, 0, 16)
        menu.setSpacing(2)
        logo = label("")
        logo.setPixmap(QPixmap(asset("logo.png")).scaledToWidth(64, Qt.SmoothTransformation))
        for w in (logo, label("Shardul House", "brand"), label(APP, "product")):
            w.setContentsMargins(18, 0, 0, 0)
            menu.addWidget(w)
        menu.addSpacing(18)

        self.stack, self.buttons = QStackedWidget(), QButtonGroup(self)
        self.buttons.setExclusive(True)
        pages = [("Employees", EmployeesPage), ("Attendance", AttendancePage), ("Leave", LeavePage),
                 ("Shortfall leave", ShortfallPage), ("Salary", SalaryPage), ("Bonus", BonusPage), ("Reports", ReportsPage)]
        if store is not None:
            from services.ui.admin import LoginsPage, TimesPage, WorkPage
            pages += [("Employee times", TimesPage), ("Work done", WorkPage), ("Employee logins", LoginsPage)]
        for i, (text, page) in enumerate(pages + [("Settings", SettingsPage)]):
            b = QPushButton(text)
            b.setCheckable(True)
            self.buttons.addButton(b, i)
            menu.addWidget(b)
            b.clicked.connect(lambda _=False, i=i: self.show_page(i))
            screen = page(self)
            screen.layout().setContentsMargins(24, 20, 24, 20)
            screen.layout().setSpacing(12)
            self.stack.addWidget(screen)
        menu.addStretch(1)

        middle = QWidget()
        line = QHBoxLayout(middle)
        line.setContentsMargins(0, 0, 0, 0)
        line.setSpacing(0)
        line.addWidget(side)
        line.addWidget(self.stack, 1)
        self.setCentralWidget(middle)
        self.show_page(0)

    def show_page(self, i):
        self.buttons.button(i).setChecked(True)
        self.stack.setCurrentIndex(i)
        self.stack.widget(i).refresh()

    def backup(self, label_):
        db = self.payroll.db
        saved = db.backup(db.get("backup_folder") or db.path.parent / "Backups", label_)
        if self.payroll.store is not None:
            self.payroll.store.backup(saved.with_name(saved.name.replace("Payroll backup", "Employee Services backup")))
        return saved
