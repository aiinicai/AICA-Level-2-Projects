"""First setup, sign in and password recovery."""
from datetime import date
from pathlib import Path

from PyQt5.QtCore import Qt
from PyQt5.QtGui import QPixmap
from PyQt5.QtWidgets import (QApplication, QCheckBox, QDialog, QFileDialog, QInputDialog,
                             QLineEdit, QVBoxLayout)

from .. import security, starter
from ..service import Problem, previous
from .common import APP, DEMO_PAYROLL, asset, button, demo_note, label, line, row, safely, tell

SHORTEST = 8


def secret_line(hint):
    box = line(hint=hint)
    box.setEchoMode(QLineEdit.Password)
    return box


def check_new(first, second):
    if len(first) < SHORTEST:
        raise Problem(f"Please choose a password of at least {SHORTEST} characters.")
    if first != second:
        raise Problem("The two passwords are not the same.")


class Base(QDialog):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(APP)
        self.setFixedWidth(520)
        self.box = QVBoxLayout(self)
        self.box.setContentsMargins(28, 24, 28, 24)
        self.box.setSpacing(12)
        logo = label("")
        logo.setPixmap(QPixmap(asset("shardul-house-banner.png")).scaledToWidth(390, Qt.SmoothTransformation))
        self.box.addWidget(logo)


class RecoveryKey(QDialog):
    """Shown once. Cannot be closed by mistake before the key is noted."""

    def __init__(self, key):
        super().__init__()
        self.key = key
        self.setWindowTitle(APP)
        self.setWindowFlag(Qt.WindowCloseButtonHint, False)
        box = QVBoxLayout(self)
        box.setContentsMargins(28, 24, 28, 24)
        box.setSpacing(12)
        box.addWidget(label("Your recovery key", "title"))
        box.addWidget(label("If you forget the password, only this key can open your data. "
                            "Write it down or print it, and keep it away from this computer. "
                            "It will not be shown again.", "note"))
        shown = line(key)
        shown.setReadOnly(True)
        box.addWidget(shown)
        self.noted = QCheckBox("I have noted the recovery key")
        box.addWidget(self.noted)
        self.go = button("Continue", self.accept, True)
        self.go.setEnabled(False)
        self.noted.toggled.connect(self.go.setEnabled)
        box.addLayout(row(button("Copy", self.copy), None, self.go))

    def copy(self, *_):
        QApplication.clipboard().setText(self.key)

    def reject(self):
        if self.noted.isChecked():
            super().reject()


class Setup(Base):
    """The first time the software is opened."""

    def __init__(self, db, starter_file):
        super().__init__()
        self.db, self.master = db, None
        self.starter_file = starter_file if starter_file and Path(starter_file).exists() else None
        self.box.addWidget(label("Choose a password", "title"))
        self.box.addWidget(label("It will be asked each time the software opens.", "note"))
        self.first, self.second = secret_line("Password"), secret_line("Type it again")
        self.box.addWidget(self.first)
        self.box.addWidget(self.second)
        self.past = label("", "note")
        self.box.addWidget(self.past)
        self.show_past()
        self.box.addLayout(row(button("Choose starter data...", self.choose),
                               button("Restore a backup...", self.restore), None,
                               button("Start", self.start, True)))

    def show_past(self):
        self.past.setText(f"Past data will be loaded from {Path(self.starter_file).name}." if self.starter_file
                          else "No starter data chosen. You can begin with an empty list of employees.")

    @safely
    def choose(self):
        path, _ = QFileDialog.getOpenFileName(self, "Starter data", "", "Starter data (*.json)")
        if path:
            self.starter_file = path
            self.show_past()

    @safely
    def restore(self):
        """For moving to another computer."""
        path, _ = QFileDialog.getOpenFileName(self, "Restore a backup", "", "Payroll backup (*.db)")
        if path:
            self.db.restore(path)
            tell(self, "The backup has been restored. Open the software again with the password "
                       "used when the backup was made.")
            self.reject()

    @safely
    def start(self):
        check_new(self.first.text(), self.second.text())
        if self.db.employees():
            pass        # an earlier setup was interrupted after loading
        elif self.starter_file:
            starter.load(self.db, self.starter_file)
        else:
            self.db.first_setup()
            self.db.put("start_month", previous(date.today().year, date.today().month))
        stored, self.master, recovery = security.create(self.first.text())
        self.db.put("security", stored)
        RecoveryKey(recovery).exec_()
        self.accept()


class SignIn(Base):
    def __init__(self, db):
        super().__init__()
        self.db, self.master = db, None
        self.box.addWidget(demo_note(DEMO_PAYROLL))
        self.password = secret_line("Password")
        self.box.addWidget(self.password)
        enter = button("Open", self.sign_in, True)
        enter.setDefault(True)
        forgot = button("Forgot password", self.forgot)
        forgot.setAutoDefault(False)
        self.box.addLayout(row(forgot, None, enter))

    @safely
    def sign_in(self):
        self.master = security.open_with_password(self.db.get("security"), self.password.text())
        self.accept()

    @safely
    def forgot(self):
        key, ok = QInputDialog.getText(self, APP, "Type your recovery key:")
        if not ok:
            return
        master = security.open_with_recovery(self.db.get("security"), key)
        new = NewPassword(self.db, master)
        if new.exec_():
            self.master = master
            self.accept()


class NewPassword(QDialog):
    def __init__(self, db, master, ask_old=False):
        super().__init__()
        self.db, self.master = db, master
        self.setWindowTitle(APP)
        self.setMinimumWidth(380)
        box = QVBoxLayout(self)
        box.addWidget(label("New password", "title"))
        self.old = secret_line("Present password") if ask_old else None
        self.first, self.second = secret_line("New password"), secret_line("Type it again")
        for w in (self.old, self.first, self.second):
            if w:
                box.addWidget(w)
        box.addLayout(row(None, button("Cancel", self.reject), button("Save", self.save, True)))

    @safely
    def save(self):
        if self.old:
            security.open_with_password(self.db.get("security"), self.old.text())
        check_new(self.first.text(), self.second.text())
        self.db.put("security", security.change_password(self.db.get("security"), self.master, self.first.text()))
        self.db.log("Password changed")
        tell(self, "The password has been changed. Your recovery key stays the same.")
        self.accept()
