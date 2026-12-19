from __future__ import annotations
import os, threading, logging, subprocess
from PySide6.QtCore import Qt, QThread, Signal, QObject, QUrl
from PySide6.QtGui import QDesktopServices, QColor, QBrush
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, QFrame, QTableWidget, QTableWidgetItem,
                               QAbstractItemView, QHeaderView, QMessageBox, QPushButton, QFileDialog, QMenu, QApplication)
from ..db import connect, open_db, integrity_report
from ..fileops import recover_pending
from ..reports import fmt_bytes

log = logging.getLogger("cafm.gui")


class Task(QThread):
    prog = Signal(str, int, int, str)
    ok = Signal(object)
    fail = Signal(str)

    def __init__(self, fn):
        super().__init__()
        self.fn = fn
        self.cancel = threading.Event()

    def run(self):
        try:
            self.ok.emit(self.fn(lambda *a: self.prog.emit(*a), self.cancel))
        except Exception as e:  # noqa: BLE001
            log.exception("task failed")
            self.fail.emit(f"{type(e).__name__}: {e}")


class AppCtx(QObject):
    changed = Signal()
    busy = Signal(bool, str)
    progress = Signal(str, int, int, str)
    toast = Signal(str)

    def __init__(self, cfg):
        super().__init__()
        self.cfg = cfg
        self.conn = open_db(cfg)
        n = recover_pending(self.conn)
        if n:
            log.warning("reconciled %d interrupted operations", n)
        self.task: Task | None = None
        self.watcher = None
        self.theme = cfg["theme"]

    def reopen(self):
        self.conn.close()
        self.conn = open_db(self.cfg)

    @property
    def is_busy(self):
        return self.task is not None and self.task.isRunning()

    def run_task(self, title, fn, on_done=None, parent=None):
        if self.is_busy:
            QMessageBox.information(parent, "Busy", "Another background job is still running. Please wait or cancel it first.")
            return None
        t = Task(fn)
        self.task = t
        t.prog.connect(self.progress)

        def done(res):
            self.busy.emit(False, title)
            if on_done:
                try:
                    on_done(res)
                except Exception as e:  # noqa: BLE001
                    log.exception("on_done failed")
                    QMessageBox.warning(parent, title, f"Finished, but updating the screen failed:\n{e}")
            self.changed.emit()

        def failed(msg):
            self.busy.emit(False, title)
            QMessageBox.critical(parent, f"{title} failed", msg)
        t.ok.connect(done)
        t.fail.connect(failed)
        self.busy.emit(True, title)
        t.start()
        return t

    def cancel_task(self):
        if self.task and self.task.isRunning():
            self.task.cancel.set()


class Page(QWidget):
    title = ""
    subtitle = ""

    def __init__(self, ctx: AppCtx):
        super().__init__()
        self.setObjectName("page")
        self.ctx = ctx
        self.root = QVBoxLayout(self)
        self.root.setContentsMargins(24, 20, 24, 16)
        self.root.setSpacing(12)
        h = QVBoxLayout()
        h.setSpacing(2)
        t = QLabel(self.title); t.setObjectName("title")
        s = QLabel(self.subtitle); s.setObjectName("subtitle"); s.setWordWrap(True)
        h.addWidget(t); h.addWidget(s)
        self.root.addLayout(h)

    def refresh(self):
        pass


class NumItem(QTableWidgetItem):
    def __init__(self, text, key):
        super().__init__(text)
        self._k = key

    def __lt__(self, other):
        a, b = self._k, getattr(other, "_k", None)
        try:
            return a < b
        except TypeError:
            return str(a) < str(b)


def make_table(headers, stretch=None, multi=True):
    t = QTableWidget(0, len(headers))
    t.setHorizontalHeaderLabels(headers)
    t.setSelectionBehavior(QAbstractItemView.SelectRows)
    t.setSelectionMode(QAbstractItemView.ExtendedSelection if multi else QAbstractItemView.SingleSelection)
    t.setEditTriggers(QAbstractItemView.NoEditTriggers)
    t.setAlternatingRowColors(True)
    t.verticalHeader().setVisible(False)
    t.verticalHeader().setDefaultSectionSize(30)
    t.setShowGrid(False)
    t.setWordWrap(False)
    hh = t.horizontalHeader()
    hh.setStretchLastSection(True)
    hh.setSectionResizeMode(QHeaderView.Interactive)
    t.setSortingEnabled(True)
    return t


def fill(t: QTableWidget, rows, widths=None, colors=None):
    """rows: list of (cells, userdata). A cell may be (text, sortkey)."""
    t.setSortingEnabled(False)
    t.setRowCount(len(rows))
    for i, (cells, data) in enumerate(rows):
        for j, v in enumerate(cells):
            it = NumItem(str(v[0]), v[1]) if isinstance(v, tuple) else QTableWidgetItem("" if v is None else str(v))
            if j == 0:
                it.setData(Qt.UserRole, data)
            if colors and colors.get((i, j)):
                it.setForeground(QBrush(QColor(colors[(i, j)])))
            it.setToolTip(it.text())
            t.setItem(i, j, it)
    if widths:
        for j, w in enumerate(widths):
            if w:
                t.setColumnWidth(j, w)
    t.setSortingEnabled(True)


def selected_data(t: QTableWidget):
    rows = sorted({i.row() for i in t.selectedIndexes()})
    return [t.item(r, 0).data(Qt.UserRole) for r in rows if t.item(r, 0)]


def card(title: str, value: str = "-", hint: str = ""):
    f = QFrame(); f.setObjectName("card")
    l = QVBoxLayout(f); l.setContentsMargins(16, 12, 16, 12); l.setSpacing(2)
    a = QLabel(title); a.setObjectName("cardTitle")
    v = QLabel(value); v.setObjectName("cardValue")
    h = QLabel(hint); h.setObjectName("muted"); h.setWordWrap(True)
    l.addWidget(a); l.addWidget(v); l.addWidget(h)
    f.value, f.hint = v, h
    return f


def btn(text, slot=None, kind="", tip=""):
    b = QPushButton(text)
    if kind:
        b.setObjectName(kind)
    if slot:
        b.clicked.connect(slot)
    if tip:
        b.setToolTip(tip)
    return b


def hbox(*widgets, stretch_after=True, margins=0, spacing=8):
    w = QWidget()
    l = QHBoxLayout(w); l.setContentsMargins(margins, margins, margins, margins); l.setSpacing(spacing)
    for x in widgets:
        if x == "stretch":
            l.addStretch(1)
        else:
            l.addWidget(x)
    if stretch_after and "stretch" not in widgets:
        l.addStretch(1)
    return w


def confirm(parent, title, text, danger=False) -> bool:
    m = QMessageBox(parent)
    m.setWindowTitle(title); m.setText(text)
    m.setIcon(QMessageBox.Warning if danger else QMessageBox.Question)
    m.setStandardButtons(QMessageBox.Yes | QMessageBox.No)
    m.setDefaultButton(QMessageBox.No)
    return m.exec() == QMessageBox.Yes


def open_path(p: str):
    if os.path.exists(p):
        QDesktopServices.openUrl(QUrl.fromLocalFile(p))
    else:
        QMessageBox.warning(None, "Not found", f"Path does not exist:\n{p}")


def reveal(p: str):
    if os.path.exists(p):
        if os.name == "nt":
            subprocess.Popen(["explorer", "/select,", os.path.normpath(p)])
        else:
            QDesktopServices.openUrl(QUrl.fromLocalFile(os.path.dirname(p)))
    else:
        QMessageBox.warning(None, "Not found", f"File no longer exists:\n{p}")


def pick_folder(parent, title="Select folder", start="") -> str:
    return QFileDialog.getExistingDirectory(parent, title, start)


STATUS_COLORS = {"ready": "#1E8E5A", "organised": "#1E8E5A", "review": "#C77700", "unclassified": "#C62F3E",
                 "manual": "#1F6FEB", "new": "#6B7788", "missing": "#C62F3E", "present": "#1E8E5A", "waived": "#6B7788"}
