"""TDB Application Assistant - client edition.

Clients prepare applications to the Technology Development Board (TDB); the CA office
reviews and approves them. Users sign in; data is encrypted; every action is logged
in a tamper-evident audit trail.
"""
import csv
import json
import os
import sys
import time

from PyQt6.QtCore import QEvent, QEventLoop, QObject, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QAction, QFont
from PyQt6.QtWidgets import (QAbstractSpinBox, QScrollArea, QApplication, QCheckBox, QComboBox, QDialog,
                             QDialogButtonBox, QFileDialog, QFormLayout, QHBoxLayout, QHeaderView,
                             QInputDialog, QLabel, QLineEdit, QListWidget, QListWidgetItem,
                             QMainWindow, QMessageBox, QPlainTextEdit, QPushButton, QSpinBox,
                             QSplitter, QTableWidget, QTableWidgetItem, QTabWidget, QTextBrowser,
                             QVBoxLayout, QWidget)

import security as sec
import tdb_core as core
from fintab import FinancialsTab
from store import APPROVED, RETURNED, ROLES, SUBMITTED, AuthError, Store
from tabs import (ChecklistTab, ClientTab, EligibilityTab, FundingTab, ProjectionsTab, ReportTab,
                  ReviewTab, SensitivityTab)

APP_NAME = "TDB Application Assistant"
APP_VERSION = "2.4 client edition"
NOTICE_VERSION = "2026-12"
ROLE_LABEL = {"admin": "Administrator (CA)", "reviewer": "Reviewer (CA staff)", "client": "Client"}
DEFAULT_FIRM = "M/s G.B. Rathi & Co., Chartered Accountants, Pune"
DEFAULT_CONTACT = "[Grievance officer: name, email and phone]"


def data_dir():
    base = os.environ.get("APPDATA") or os.path.expanduser("~")
    path = os.path.join(base, "TDBAssistant")
    os.makedirs(path, exist_ok=True)
    return path


def db_path():
    return os.environ.get("TDB_DB") or os.path.join(data_dir(), "tdb_secure.db")


def info(parent, msg):
    QMessageBox.information(parent, APP_NAME, msg)


def warn(parent, msg):
    QMessageBox.warning(parent, APP_NAME, msg)


def ask_password(parent, title, label):
    text, ok = QInputDialog.getText(parent, title, label, QLineEdit.EchoMode.Password)
    return text if ok else None


def bold(label, size=None):
    f = QFont(); f.setBold(True)
    if size:
        f.setPointSize(size)
    label.setFont(f)
    return label


def set_readonly(root, ro):
    """Make a screen view-only without hiding it (tables still scroll)."""
    for w in root.findChildren(QLineEdit) + root.findChildren(QPlainTextEdit):
        w.setReadOnly(ro)
    for w in root.findChildren(QAbstractSpinBox):
        w.setReadOnly(ro)
    for w in root.findChildren(QComboBox) + root.findChildren(QCheckBox):
        w.setEnabled(not ro)
    for w in root.findChildren(QPushButton):
        if w.property("edits"):
            w.setEnabled(not ro)
    for t in root.findChildren(QTableWidget):
        if not hasattr(t, "_orig_flags"):
            t._orig_flags = {(r, c): t.item(r, c).flags() for r in range(t.rowCount())
                             for c in range(t.columnCount()) if t.item(r, c)}
        for (r, c), fl in t._orig_flags.items():
            it = t.item(r, c)
            if it:
                it.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable if ro else fl)


def notice_html(store):
    firm = store.get_setting("firm_name", DEFAULT_FIRM)
    contact = store.get_setting("grievance_contact", DEFAULT_CONTACT)
    years = store.get_setting("retention_years", "8")
    return f"""<h3>Notice for processing of personal data</h3>
<p><b>Data Fiduciary:</b> {firm}. Notice version {NOTICE_VERSION}.</p>
<p><b>Personal data we collect:</b> names, contact details and background of promoters and directors;
CIBIL reports; financial statements, tax returns and loan details; property and security documents;
and your sign-in details and activity log in this application.</p>
<p><b>Purpose:</b> only to prepare, review and submit your application for financial assistance to the
Technology Development Board (TDB), and to keep the professional records the law requires.</p>
<p><b>Storage and security:</b> data is encrypted on the computer where this application runs. Access needs a
personal sign-in. Every access and change is recorded in an audit trail. We share data with TDB only when you
ask us to submit the application.</p>
<p><b>Retention:</b> up to {years} years after the engagement ends, or as required by law, then erased.</p>
<p><b>Your rights:</b> to obtain a summary of your personal data (Privacy &gt; Export my data), to correct
or complete it, to have it erased, to withdraw consent at any time (Privacy &gt; Withdraw consent; this does
not affect processing already done), to nominate another person, and to have grievances redressed.</p>
<p><b>Grievances:</b> {contact}. If not resolved, you may complain to the Data Protection Board of India.</p>"""


class IdleFilter(QObject):
    def __init__(self, timer):
        super().__init__()
        self.timer = timer

    def eventFilter(self, obj, ev):
        if ev.type() in (QEvent.Type.KeyPress, QEvent.Type.MouseButtonPress, QEvent.Type.Wheel):
            self.timer.start()
        return False


# ------------------------------------------------------------------ dialogs
class FormDialog(QDialog):
    def __init__(self, parent, title):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setMinimumWidth(440)
        self.lay = QVBoxLayout(self)
        self.form = QFormLayout()
        self.lay.addLayout(self.form)
        self.err = QLabel(); self.err.setWordWrap(True); self.err.setStyleSheet("color:#9B2C1F")
        self.lay.addWidget(self.err)
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        bb.accepted.connect(self._ok); bb.rejected.connect(self.reject)
        self.lay.addWidget(bb)

    def line(self, label, password=False):
        w = QLineEdit()
        if password:
            w.setEchoMode(QLineEdit.EchoMode.Password)
        self.form.addRow(label, w)
        return w

    def _ok(self):
        try:
            self.submit()
        except (ValueError, AuthError, PermissionError) as e:
            self.err.setText(str(e))
            return
        self.accept()


class FirstAdminDialog(FormDialog):
    def __init__(self, store):
        super().__init__(None, APP_NAME + " - first-time setup")
        self.store = store
        self.lay.insertWidget(0, QLabel("Create the administrator account (the CA in charge).\n"
                                        "Password: at least 10 characters, letters and digits."))
        self.u = self.line("Username"); self.n = self.line("Full name")
        self.p = self.line("Password", True); self.p2 = self.line("Confirm password", True)

    def submit(self):
        if self.p.text() != self.p2.text():
            raise ValueError("Passwords do not match.")
        self.store.add_user("setup", self.u.text(), self.n.text(), "admin", self.p.text(), must_change=False)


class LoginDialog(FormDialog):
    def __init__(self, store, username=""):
        super().__init__(None, APP_NAME + (" - session locked" if username else " - sign in"))
        self.store, self.user = store, None
        if username:
            self.lay.insertWidget(0, QLabel("Locked after inactivity. Enter your password to continue."))
        self.u = self.line("Username"); self.p = self.line("Password", True)
        if username:
            self.u.setText(username); self.u.setReadOnly(True); self.p.setFocus()

    def submit(self):
        self.user = self.store.authenticate(self.u.text(), self.p.text())


class ChangePasswordDialog(FormDialog):
    def __init__(self, parent, store, username, forced=False):
        super().__init__(parent, "Change password")
        self.store, self.username = store, username
        if forced:
            self.lay.insertWidget(0, QLabel("Set your own password before continuing."))
        self.c = self.line("Current password", True)
        self.p = self.line("New password", True); self.p2 = self.line("Confirm new password", True)

    def submit(self):
        if self.p.text() != self.p2.text():
            raise ValueError("New passwords do not match.")
        self.store.change_own_password(self.username, self.c.text(), self.p.text())


class ConsentDialog(QDialog):
    def __init__(self, store, ask=True):
        super().__init__()
        self.setWindowTitle("Privacy notice")
        self.resize(640, 560)
        lay = QVBoxLayout(self)
        view = QTextBrowser(); view.setHtml(notice_html(store))
        lay.addWidget(view)
        bb = QDialogButtonBox()
        if ask:
            self.tick = QCheckBox("I have read this notice and give my consent for the purpose stated.")
            lay.addWidget(self.tick)
            ok = bb.addButton("I consent", QDialogButtonBox.ButtonRole.AcceptRole)
            ok.setEnabled(False)
            self.tick.toggled.connect(ok.setEnabled)
            bb.addButton("Decline", QDialogButtonBox.ButtonRole.RejectRole)
        else:
            bb.addButton(QDialogButtonBox.StandardButton.Close)
        bb.accepted.connect(self.accept); bb.rejected.connect(self.reject)
        lay.addWidget(bb)


class AddUserDialog(FormDialog):
    def __init__(self, parent, store, admin):
        super().__init__(parent, "Add user")
        self.store, self.admin = store, admin
        self.u = self.line("Username"); self.n = self.line("Full name / firm")
        self.role = QComboBox()
        for r in ROLES:
            self.role.addItem(ROLE_LABEL[r], r)
        self.role.setCurrentIndex(2)
        self.form.addRow("Role", self.role)
        self.p = self.line("Temporary password", True)
        self.lay.insertWidget(0, QLabel("The user must change the temporary password at first sign-in."))

    def submit(self):
        self.store.add_user(self.admin["username"], self.u.text(), self.n.text(), self.role.currentData(),
                            self.p.text(), must_change=True)


class UsersDialog(QDialog):
    COLS = ["Username", "Name", "Role", "Active", "Locked", "Must change password", "Consent"]

    def __init__(self, parent, store, admin):
        super().__init__(parent)
        self.store, self.admin = store, admin
        self.setWindowTitle("Users")
        self.resize(900, 480)
        lay = QVBoxLayout(self)
        self.table = QTableWidget(0, len(self.COLS))
        self.table.setHorizontalHeaderLabels(self.COLS)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.verticalHeader().setVisible(False)
        lay.addWidget(self.table)
        bar = QHBoxLayout()
        for text, fn in [("Add user", self.add), ("Reset password", self.reset), ("Change role", self.role),
                         ("Enable / disable", self.toggle), ("Unlock", self.unlock)]:
            b = QPushButton(text); b.clicked.connect(fn); bar.addWidget(b)
        bar.addStretch()
        close = QPushButton("Close"); close.clicked.connect(self.accept); bar.addWidget(close)
        lay.addLayout(bar)
        self.refresh()

    def refresh(self):
        users = self.store.list_users()
        self.table.setRowCount(len(users))
        now = time.time()
        for i, u in enumerate(users):
            vals = [u["username"], u["full_name"] or "", ROLE_LABEL.get(u["role"], u["role"]),
                    "Yes" if u["active"] else "No", "Yes" if u["locked_until"] > now else "",
                    "Yes" if u["must_change"] else "",
                    time.strftime("%d-%m-%Y", time.localtime(u["consent_ts"])) if u["consent_ts"] else
                    ("-" if u["role"] != "client" else "Not given")]
            for j, v in enumerate(vals):
                self.table.setItem(i, j, QTableWidgetItem(v))

    def selected(self):
        r = self.table.currentRow()
        if r < 0:
            info(self, "Select a user first.")
            return None
        return self.store.get_user(self.table.item(r, 0).text())

    def run(self, fn, *a, **k):
        try:
            fn(*a, **k)
        except ValueError as e:
            warn(self, str(e))
        self.refresh()

    def add(self):
        if AddUserDialog(self, self.store, self.admin).exec():
            self.refresh()

    def reset(self):
        u = self.selected()
        if u:
            p = ask_password(self, "Reset password", "Temporary password for %s:" % u["username"])
            if p:
                self.run(self.store.set_password, self.admin["username"], u["username"], p, True)

    def role(self):
        u = self.selected()
        if u:
            r, ok = QInputDialog.getItem(self, "Change role", "Role for %s:" % u["username"], list(ROLES),
                                         ROLES.index(u["role"]), False)
            if ok:
                self.run(self.store.update_user, self.admin["username"], u["username"], role=r)

    def toggle(self):
        u = self.selected()
        if u:
            self.run(self.store.update_user, self.admin["username"], u["username"], active=not u["active"])

    def unlock(self):
        u = self.selected()
        if u:
            self.run(self.store.update_user, self.admin["username"], u["username"], unlock=True)


class AuditDialog(QDialog):
    COLS = ["#", "Time", "User", "Action", "Case", "Detail"]

    def __init__(self, parent, store, user):
        super().__init__(parent)
        self.store, self.user = store, user
        self.setWindowTitle("Audit trail")
        self.resize(1100, 600)
        lay = QVBoxLayout(self)
        top = QHBoxLayout()
        self.filter = QLineEdit(); self.filter.setPlaceholderText("Filter by user, action, case no. or detail")
        self.filter.textChanged.connect(self.fill)
        top.addWidget(self.filter)
        for text, fn in [("Verify integrity", self.verify), ("Export CSV", self.export)]:
            b = QPushButton(text); b.clicked.connect(fn); top.addWidget(b)
        lay.addLayout(top)
        self.table = QTableWidget(0, len(self.COLS))
        self.table.setHorizontalHeaderLabels(self.COLS)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.verticalHeader().setVisible(False)
        h = self.table.horizontalHeader()
        for i in range(5):
            h.setSectionResizeMode(i, QHeaderView.ResizeMode.ResizeToContents)
        h.setSectionResizeMode(5, QHeaderView.ResizeMode.Stretch)
        lay.addWidget(self.table)
        self.rows = store.audit_rows()
        store.log(user["username"], "audit trail viewed")
        self.fill()

    @staticmethod
    def cells(r):
        return [str(r["id"]), time.strftime("%d-%m-%Y %H:%M:%S", time.localtime(r["ts"])), r["username"] or "",
                r["action"], "" if r["case_id"] is None else str(r["case_id"]), r["detail"] or ""]

    def fill(self, *a):
        q = self.filter.text().lower()
        rows = [self.cells(r) for r in self.rows]
        rows = [c for c in rows if not q or q in " ".join(c).lower()]
        self.table.setRowCount(len(rows))
        for i, c in enumerate(rows):
            for j, v in enumerate(c):
                self.table.setItem(i, j, QTableWidgetItem(v))

    def verify(self):
        ok, msg, _ = self.store.verify_audit()
        (info if ok else warn)(self, ("Audit trail verified. " if ok else "WARNING: audit trail integrity check failed. ") + msg)

    def export(self):
        path, _ = QFileDialog.getSaveFileName(self, "Export audit trail", "TDB audit trail %s.csv" % time.strftime("%Y-%m-%d"),
                                              "CSV (*.csv)")
        if path:
            with open(path, "w", newline="", encoding="utf-8") as f:
                w = csv.writer(f); w.writerow(self.COLS)
                for r in reversed(self.rows):
                    w.writerow(self.cells(r))
            self.store.log(self.user["username"], "audit trail exported")
            info(self, "Audit trail exported.")


class SettingsDialog(FormDialog):
    def __init__(self, parent, store, user):
        super().__init__(parent, "Settings")
        self.store, self.user = store, user
        self.firm = self.line("Firm name (Data Fiduciary)"); self.firm.setText(store.get_setting("firm_name", DEFAULT_FIRM))
        self.contact = self.line("Grievance officer contact"); self.contact.setText(store.get_setting("grievance_contact", DEFAULT_CONTACT))
        self.years = QSpinBox(); self.years.setRange(1, 20); self.years.setValue(int(store.get_setting("retention_years", "8")))
        self.idle = QSpinBox(); self.idle.setRange(2, 120); self.idle.setValue(int(store.get_setting("idle_minutes", "15")))
        self.form.addRow("Retention period (years)", self.years)
        self.form.addRow("Lock after inactivity (minutes)", self.idle)
        self.lay.insertWidget(0, QLabel("Changing the firm, contact or retention period changes the privacy notice.\n"
                                        "Clients see the notice again at their next sign-in."))

    def submit(self):
        old = notice_html(self.store)
        self.store.set_setting("firm_name", self.firm.text().strip() or DEFAULT_FIRM)
        self.store.set_setting("grievance_contact", self.contact.text().strip() or DEFAULT_CONTACT)
        self.store.set_setting("retention_years", self.years.value())
        self.store.set_setting("idle_minutes", self.idle.value())
        if notice_html(self.store) != old:
            self.store.set_setting("notice_version", time.strftime("%Y%m%d%H%M%S"))
        self.store.log(self.user["username"], "settings changed")


def notice_version(store):
    return NOTICE_VERSION + "/" + store.get_setting("notice_version", "0")


# ------------------------------------------------------------------ main window
class MainWindow(QMainWindow):
    closed = pyqtSignal()

    def __init__(self, store, user):
        super().__init__()
        self.store, self.user, self.role = store, user, user["role"]
        self.cid = self.meta = self.snapshot = None
        self.case_data = {}
        self._loading = False
        self.logout_requested = False
        self._closing = False
        self.setWindowTitle("%s - %s (%s)" % (APP_NAME, user["full_name"] or user["username"], ROLE_LABEL[self.role]))
        avail = QApplication.primaryScreen().availableGeometry()
        self.resize(min(1280, avail.width()), min(840, avail.height()))
        self.setMinimumSize(640, 480)

        self.timer = QTimer(self); self.timer.setSingleShot(True); self.timer.setInterval(800)
        self.timer.timeout.connect(self.save_now)
        self.idle = QTimer(self); self.idle.setSingleShot(True)
        self.idle.setInterval(int(store.get_setting("idle_minutes", "15")) * 60000)
        self.idle.timeout.connect(self.lock)
        self.idle_filter = IdleFilter(self.idle)
        QApplication.instance().installEventFilter(self.idle_filter)

        split = QSplitter()
        left = QWidget(); ll = QVBoxLayout(left)
        ll.addWidget(bold(QLabel("Cases")))
        self.search = QLineEdit(); self.search.setPlaceholderText("Search")
        self.search.textChanged.connect(lambda *a: self.fill_list())
        ll.addWidget(self.search)
        self.list = QListWidget(); self.list.currentItemChanged.connect(self.pick)
        ll.addWidget(self.list)
        b = QPushButton("New case"); b.clicked.connect(self.new_case); ll.addWidget(b)
        if self.role == "admin":
            b = QPushButton("Delete case"); b.clicked.connect(self.delete_case); ll.addWidget(b)
        self.left = left
        split.addWidget(left)

        right = QWidget(); rl = QVBoxLayout(right)
        bar = QHBoxLayout()
        self.status_lbl = bold(QLabel(), 11)
        bar.addWidget(self.status_lbl); bar.addStretch()
        self.b_submit = QPushButton("Submit for CA review")
        self.b_return = QPushButton("Return with queries")
        self.b_approve = QPushButton("Approve for submission")
        self.b_reopen = QPushButton("Reopen")
        for btn, st in [(self.b_submit, SUBMITTED), (self.b_return, RETURNED), (self.b_approve, APPROVED),
                        (self.b_reopen, RETURNED)]:
            btn.clicked.connect(lambda _=False, s=st, x=btn: self.change_status(s, x))
            bar.addWidget(btn)
        rl.addLayout(bar)
        self.note_lbl = QLabel(); self.note_lbl.setWordWrap(True); self.note_lbl.setStyleSheet("color:#8A5300")
        rl.addWidget(self.note_lbl)

        self.tabs = QTabWidget()
        self.client = ClientTab(self.touch)
        self.elig = EligibilityTab(self.touch)
        self.fund = FundingTab(self.touch, self.cost_changed)
        self.proj = ProjectionsTab(self.touch, lambda: self.fund.cost.value())
        self.fin = FinancialsTab(self.touch, self.collect, self.proj.fill)
        self.sens = SensitivityTab(self.touch, self.collect)
        self.docs = ChecklistTab(self.touch, core.DOCUMENTS, "docs", ["Ready", "Document for Form-A", "Remarks"])
        self.review = ReviewTab(self.touch)
        self.report = ReportTab(self.report_data, self.report_exported)
        self.prep_tabs = [self.client, self.elig, self.fund, self.fin, self.proj, self.sens, self.docs]
        self.parts = self.prep_tabs + [self.review]
        # Every screen sits in a scroll area, so nothing is cut off on a small screen.
        for t, label, mw, mh in [(self.client, "Client", 700, 460), (self.elig, "Eligibility", 760, 480),
                                 (self.fund, "Funding", 900, 720), (self.fin, "Financials", 1000, 900), (self.proj, "Projections", 980, 620),
                                 (self.sens, "Sensitivity", 980, 860), (self.docs, "Documents", 900, 760),
                                 (self.review, "CA review", 900, 860)]:
            t.setMinimumSize(mw, mh)
            area = QScrollArea()
            area.setWidgetResizable(True)
            area.setFrameShape(QScrollArea.Shape.NoFrame)
            area.setWidget(t)
            self.tabs.addTab(area, label)
        self.tabs.addTab(self.report, "Report")
        self.tabs.currentChanged.connect(self.tab_changed)
        rl.addWidget(self.tabs)
        split.addWidget(right)
        split.setStretchFactor(1, 1)
        left.setMinimumWidth(200)
        split.setSizes([260, 1000])
        self.setCentralWidget(split)
        self.build_menus()
        self.statusBar().showMessage("Signed in as %s  |  Data encrypted, key protection: %s"
                                     % (user["username"], sec.key_protection()))
        self.fill_list()
        self.show_case(None)
        self.idle.start()

    # ---------- menus ----------
    def add_actions(self, menu, items):
        for text, fn, key in items:
            a = QAction(text, self); a.triggered.connect(fn)
            if key:
                a.setShortcut(key)
            menu.addAction(a)

    def build_menus(self):
        mb = self.menuBar()
        self.add_actions(mb.addMenu("File"), [
            ("New case", self.new_case, "Ctrl+N"), ("Save now", self.save_now, "Ctrl+S"),
            ("Export case package for sending...", self.export_package, None),
            ("Import case package...", self.import_package, None),
            ("Change password...", self.change_password, None), ("Lock now", self.lock, "Ctrl+L"),
            ("Log out", self.logout, None), ("Exit", self.close, None)])
        self.add_actions(mb.addMenu("View"), [("Hide / show case list", lambda: self.left.setVisible(not self.left.isVisible()), "F9"),
                                              ("Next tab", lambda: self.tabs.setCurrentIndex((self.tabs.currentIndex() + 1) % self.tabs.count()), "Ctrl+Tab"),
                                              ("Previous tab", lambda: self.tabs.setCurrentIndex((self.tabs.currentIndex() - 1) % self.tabs.count()), "Ctrl+Shift+Tab")])
        if self.role == "admin":
            self.add_actions(mb.addMenu("Administration"), [
                ("Users...", lambda: UsersDialog(self, self.store, self.user).exec(), None),
                ("Audit trail...", lambda: AuditDialog(self, self.store, self.user).exec(), None),
                ("Settings...", self.settings, None),
                ("Backup database...", self.backup, None),
                ("Export recovery key...", self.export_key, None),
                ("Erase case data permanently...", self.erase, None),
                ("Import cases from version 1...", self.import_v1, None)])
        items = [("Privacy notice", lambda: ConsentDialog(self.store, ask=False).exec(), None)]
        if self.role == "client":
            items += [("Export my data...", self.export_my_data, None), ("Withdraw consent...", self.withdraw, None)]
        self.add_actions(mb.addMenu("Privacy"), items)
        self.add_actions(mb.addMenu("Help"), [("About", lambda: info(self, "%s %s\nRules summarised from TDB's published "
                                                                     "guidelines. Not an official TDB tool." % (APP_NAME, APP_VERSION)), None)])

    def goto(self, tab):
        """Show a screen by object (screens sit inside scroll areas)."""
        for i in range(self.tabs.count()):
            w = self.tabs.widget(i)
            if w is tab or (isinstance(w, QScrollArea) and w.widget() is tab):
                self.tabs.setCurrentIndex(i)
                return

    def tab_changed(self, i):
        w = self.tabs.widget(i)
        if isinstance(w, QScrollArea):
            w = w.widget()
        if w is self.report:
            self.report.refresh()
        elif w is self.fin and self.cid is not None:
            self.fin.refresh()
        elif w is self.sens and self.cid is not None:
            self.sens.refresh()

    # ---------- case list ----------
    def fill_list(self, select=None):
        q = self.search.text().lower()
        target = select or self.cid
        self.list.blockSignals(True)
        self.list.clear()
        for c in self.store.list_cases(self.user):
            if q and q not in c["name"].lower():
                continue
            text = "%s\n   %s" % (c["name"], c["status"])
            if self.role != "client":
                text += "  |  " + c["owner"]
            if c["erasure_requested"] and self.role == "admin":
                text += "  |  ERASURE REQUESTED"
            it = QListWidgetItem(text); it.setData(Qt.ItemDataRole.UserRole, c["id"])
            self.list.addItem(it)
            if c["id"] == target:
                self.list.setCurrentItem(it)
        self.list.blockSignals(False)

    def pick(self, item, prev=None):
        self.save_now()
        self.show_case(item.data(Qt.ItemDataRole.UserRole) if item else None)

    def show_case(self, cid):
        self.timer.stop()
        if cid is None:
            self.cid = self.meta = self.snapshot = None
            self.tabs.setEnabled(False)
            self.update_workflow()
            return
        try:
            data, meta = self.store.load_case(self.user, cid)
        except (KeyError, PermissionError) as e:
            warn(self, str(e))
            self.show_case(None)
            return
        self.cid, self.meta, self.case_data = cid, meta, data
        self._loading = True
        for p in self.parts:
            p.load(data)
        self._loading = False
        self.prep_editable = self.store.can_edit(self.user, meta)
        self.review_editable = self.store.can_review(self.user, meta)
        for t in self.prep_tabs:
            set_readonly(t, not self.prep_editable)
        set_readonly(self.review, not self.review_editable)
        self.tabs.setEnabled(True)
        self.snapshot = self.collect()
        self.update_workflow()
        self.tab_changed(self.tabs.currentIndex())

    def update_workflow(self):
        m = self.meta
        for b in (self.b_submit, self.b_return, self.b_approve, self.b_reopen):
            b.setVisible(False)
        if not m:
            self.status_lbl.setText("Select or create a case")
            self.note_lbl.setText("")
            return
        staff = self.role != "client"
        st = m["status"]
        self.status_lbl.setText("Status: " + st + ("" if self.prep_editable or self.review_editable else "  (view only)"))
        self.b_submit.setVisible(st in ("Draft", RETURNED) and (staff or m["owner"] == self.user["username"]))
        self.b_return.setVisible(staff and st == SUBMITTED)
        self.b_approve.setVisible(staff and st == SUBMITTED)
        self.b_reopen.setVisible(staff and st == APPROVED)
        wf = self.case_data.get("workflow", [])
        note = ""
        if wf and wf[-1].get("note") and st == RETURNED:
            note = "Queries from %s: %s" % (wf[-1]["by"], wf[-1]["note"])
        elif st == SUBMITTED and not staff:
            note = "This case is with the CA office for review. You can view it but not change it."
        self.note_lbl.setText(note)

    def change_status(self, new, button):
        self.save_now()
        note = ""
        if new == RETURNED:
            label = "Reason for reopening:" if button is self.b_reopen else "Queries for the client:"
            note, ok = QInputDialog.getMultiLineText(self, button.text(), label)
            if not ok or not note.strip():
                return
        elif QMessageBox.question(self, APP_NAME, button.text() + "?") != QMessageBox.StandardButton.Yes:
            return
        try:
            self.store.set_status(self.user, self.cid, new, note)
        except (ValueError, PermissionError) as e:
            warn(self, str(e))
        self.fill_list()
        self.show_case(self.cid)

    def new_case(self):
        name, ok = QInputDialog.getText(self, "New case", "Company / applicant name:")
        if ok and name.strip():
            self.save_now()
            cid = self.store.create_case(self.user, name.strip())
            self.search.clear()
            self.fill_list(select=cid)
            self.show_case(cid)

    def delete_case(self):
        if self.cid is None:
            return
        if QMessageBox.question(self, APP_NAME, "Delete this case?\nIt moves to deleted cases and can be erased "
                                "permanently later from Administration.") == QMessageBox.StandardButton.Yes:
            self.timer.stop()
            self.store.delete_case(self.user, self.cid)
            self.cid = None
            self.fill_list()
            self.show_case(None)

    # ---------- saving ----------
    def cost_changed(self):
        if hasattr(self, "proj"):
            self.proj.refresh()
        if hasattr(self, "fin") and self.cid is not None:
            self.fin.refresh()

    def touch(self, *a):
        if self.cid is not None and not self._loading:
            self.timer.start()

    def collect(self):
        d = {}
        for p in self.parts:
            p.collect(d)
        return d

    def save_now(self):
        self.timer.stop()
        if self.cid is None or self.snapshot is None:
            return
        d = self.collect()
        if d == self.snapshot:
            return
        try:
            self.store.save_case(self.user, self.cid, d)
        except (PermissionError, KeyError) as e:
            warn(self, str(e))
            self.show_case(self.cid)
            return
        self.snapshot = d
        name = (d["client"]["name"] or "").strip()
        cur = self.list.currentItem()
        if cur is not None and name and not cur.text().startswith(name + "\n"):
            self.fill_list()
        self.statusBar().showMessage("Saved " + time.strftime("%H:%M:%S"), 3000)

    # ---------- report ----------
    def report_data(self):
        d = self.collect()
        d["workflow"] = self.case_data.get("workflow", [])
        d["_meta"] = {"status": self.meta["status"] if self.meta else "-",
                      "owner": self.meta["owner"] if self.meta else "-",
                      "generated_by": "%s (%s)" % (self.user["username"], ROLE_LABEL[self.role]),
                      "generated_at": time.strftime("%d-%m-%Y %H:%M")}
        return d

    def report_exported(self, path):
        self.store.log(self.user["username"], "report exported", self.cid, "PDF")

    # ---------- packages ----------
    def export_package(self):
        if self.cid is None:
            return info(self, "Open a case first.")
        self.save_now()
        p1 = ask_password(self, "Package password", "Password to protect the package (min. 8 characters).\n"
                                                    "Give it to the recipient separately, not in the same email:")
        if not p1:
            return
        if ask_password(self, "Package password", "Confirm password:") != p1:
            return warn(self, "Passwords do not match.")
        name = "".join(ch for ch in self.client.name.text() if ch.isalnum() or ch in " ._-").strip() or "TDB case"
        path, _ = QFileDialog.getSaveFileName(self, "Export case package", name + ".tdbcase", "TDB case package (*.tdbcase)")
        if path:
            try:
                self.store.export_package(self.user, self.cid, p1, path)
                info(self, "Package saved. It is encrypted with the password you set.")
            except ValueError as e:
                warn(self, str(e))

    def import_package(self):
        self.save_now()
        path, _ = QFileDialog.getOpenFileName(self, "Import case package", "", "TDB case package (*.tdbcase)")
        if not path:
            return
        pw = ask_password(self, "Package password", "Password for this package:")
        if pw is None:
            return
        try:
            cid = self.store.import_package(self.user, path, pw)
        except (ValueError, PermissionError) as e:
            return warn(self, str(e))
        self.search.clear()
        self.fill_list(select=cid)
        self.show_case(cid)
        info(self, "Case imported.")

    # ---------- admin ----------
    def settings(self):
        if SettingsDialog(self, self.store, self.user).exec():
            self.idle.setInterval(int(self.store.get_setting("idle_minutes", "15")) * 60000)

    def backup(self):
        self.save_now()
        path, _ = QFileDialog.getSaveFileName(self, "Backup database", "TDB backup %s.db" % time.strftime("%Y-%m-%d"),
                                              "Database (*.db)")
        if path:
            self.store.backup(self.user, path)
            info(self, "Backup saved. It is encrypted: keep the recovery key safe, separately, to restore it.")

    def export_key(self):
        if QMessageBox.question(self, APP_NAME, "The recovery key unlocks all case data. Store it offline (for example "
                                "on a USB drive in a safe), never with the backups.\n\nContinue?") != QMessageBox.StandardButton.Yes:
            return
        path, _ = QFileDialog.getSaveFileName(self, "Export recovery key", "restore.key", "Key (*.key)")
        if path:
            with open(path, "wb") as f:
                f.write(self.store.key)
            self.store.log(self.user["username"], "recovery key exported")
            info(self, "Recovery key saved.")

    def erase(self):
        cands = self.store.erasure_candidates()
        if not cands:
            return info(self, "No deleted cases or erasure requests.")
        labels = ["#%d  %s  (%s; owner %s)" % (c["id"], c["name"], c["reason"], c["owner"]) for c in cands]
        choice, ok = QInputDialog.getItem(self, "Erase case data", "Case to erase permanently:", labels, 0, False)
        if not ok:
            return
        c = cands[labels.index(choice)]
        if QMessageBox.question(self, APP_NAME, "Permanently erase all data of '%s'?\nThis cannot be undone. "
                                "The audit trail keeps only the fact of erasure." % c["name"]) == QMessageBox.StandardButton.Yes:
            self.save_now()
            self.store.purge_case(self.user, c["id"])
            if self.cid == c["id"]:
                self.show_case(None)
            self.fill_list()
            info(self, "Erased.")

    def import_v1_file(self, path):
        import sqlite3
        con = sqlite3.connect(path)
        try:
            rows = con.execute("SELECT name, data FROM cases").fetchall()
        finally:
            con.close()
        for name, data in rows:
            self.store.create_case(self.user, name or "(unnamed)", json.loads(data or "{}"))
        self.store.log(self.user["username"], "version 1 cases imported", detail="%d case(s)" % len(rows))
        return len(rows)

    def import_v1(self):
        old = os.path.join(data_dir(), "cases.db")
        path, _ = QFileDialog.getOpenFileName(self, "Version 1 database", old if os.path.exists(old) else "", "Database (*.db)")
        if path:
            try:
                n = self.import_v1_file(path)
            except Exception as e:
                return warn(self, "Could not read that file: %s" % e)
            self.fill_list()
            info(self, "%d case(s) imported as Draft under your name. The old unencrypted file is unchanged; "
                       "delete it once you have checked the import." % n)

    # ---------- privacy (client) ----------
    def export_my_data(self):
        self.save_now()
        path, _ = QFileDialog.getSaveFileName(self, "Export my data", "My TDB data.json", "JSON (*.json)")
        if path:
            with open(path, "w", encoding="utf-8") as f:
                json.dump(self.store.export_user_data(self.user), f, ensure_ascii=False, indent=2)
            info(self, "Your data has been saved to the file you chose.")

    def withdraw(self):
        if QMessageBox.question(self, APP_NAME, "Withdraw consent?\nYou will be signed out, and your cases will be "
                                "flagged for erasure by the CA office, subject to records the law requires them to keep."
                                ) == QMessageBox.StandardButton.Yes:
            self.save_now()
            self.store.withdraw_consent(self.user["username"])
            self.logout()

    # ---------- session ----------
    def change_password(self):
        if ChangePasswordDialog(self, self.store, self.user["username"]).exec():
            info(self, "Password changed.")

    def lock(self):
        if self._closing:
            return
        self.idle.stop()
        self.save_now()
        self.store.log(self.user["username"], "session locked")
        self.hide()
        dlg = LoginDialog(self.store, self.user["username"])
        if dlg.exec():
            self.show()
            self.idle.start()
        else:
            self.close()

    def logout(self):
        self.logout_requested = True
        self.close()

    def closeEvent(self, e):
        self._closing = True
        self.save_now()
        self.idle.stop()
        QApplication.instance().removeEventFilter(self.idle_filter)
        self.store.log(self.user["username"], "logout")
        e.accept()
        self.closed.emit()


def open_store(folder, path):
    if os.path.exists(path) and not os.path.exists(os.path.join(folder, sec.KEY_FILE)) \
            and not os.path.exists(os.path.join(folder, sec.RESTORE_FILE)):
        raise RuntimeError("The case database exists but its encryption key is missing.\n"
                           "Copy the recovery key into %s as restore.key and start again." % folder)
    return Store(path, sec.load_or_create_key(folder))


def sign_in(store):
    """Login, forced password change, and consent for clients. Returns user or None."""
    while True:
        dlg = LoginDialog(store)
        if not dlg.exec():
            return None
        user = dlg.user
        if user["must_change"] and not ChangePasswordDialog(None, store, user["username"], forced=True).exec():
            store.log(user["username"], "logout", detail="password change not completed")
            continue
        if user["role"] == "client" and user.get("consent_version") != notice_version(store):
            if not ConsentDialog(store).exec():
                store.log(user["username"], "consent declined")
                info(None, "Consent is needed to use this application. You have been signed out.")
                continue
            store.record_consent(user["username"], notice_version(store))
        return store.get_user(user["username"])


def main():
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setQuitOnLastWindowClosed(False)
    folder = os.path.dirname(os.path.abspath(db_path())) if os.environ.get("TDB_DB") else data_dir()
    try:
        store = open_store(folder, db_path())
    except Exception as e:
        QMessageBox.critical(None, APP_NAME, str(e))
        return 1
    if store.user_count() == 0 and not FirstAdminDialog(store).exec():
        return 0
    while True:
        user = sign_in(store)
        if not user:
            return 0
        win = MainWindow(store, user)
        loop = QEventLoop()
        win.closed.connect(loop.quit)
        win.showMaximized()
        loop.exec()
        if not win.logout_requested:
            return 0


if __name__ == "__main__":
    sys.exit(main())
