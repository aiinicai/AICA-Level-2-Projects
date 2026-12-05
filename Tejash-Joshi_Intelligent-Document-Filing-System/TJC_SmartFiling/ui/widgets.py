"""Shared widgets and helpers."""
from __future__ import annotations

import os
import subprocess
import traceback
from pathlib import Path

from PySide6.QtCore import QObject, QThread, Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QFileDialog, QFrame, QHBoxLayout, QHeaderView, QLabel, QLineEdit, QMessageBox,
                               QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget, QAbstractItemView)

from ui.theme import STATUS_COLORS


class Worker(QObject):
    """Runs fn(*args, progress=emit) in a background thread."""
    progress = Signal(int, int, str)
    finished = Signal(object)
    failed = Signal(str)

    def __init__(self, fn, *args, **kwargs):
        super().__init__()
        self.fn, self.args, self.kwargs = fn, args, kwargs

    def run(self):
        try:
            res = self.fn(*self.args, progress=lambda i, n, m: self.progress.emit(i, n, m), **self.kwargs)
            self.finished.emit(res)
        except Exception as e:
            traceback.print_exc()
            self.failed.emit(f"{e.__class__.__name__}: {e}")


def run_in_thread(parent, fn, *args, on_done=None, on_fail=None, on_progress=None, **kwargs):
    th = QThread(parent)
    w = Worker(fn, *args, **kwargs)
    w.moveToThread(th)
    th.started.connect(w.run)
    if on_progress:
        w.progress.connect(on_progress)
    w.finished.connect(lambda r: (on_done(r) if on_done else None))
    w.failed.connect(lambda m: (on_fail(m) if on_fail else QMessageBox.critical(parent, "Error", m)))
    w.finished.connect(th.quit)
    w.failed.connect(th.quit)
    th.finished.connect(w.deleteLater)
    th.finished.connect(th.deleteLater)
    parent._threads = getattr(parent, "_threads", []) + [(th, w)]
    th.start()
    return th


def page_title(text: str, hint: str = "") -> QWidget:
    w = QWidget()
    lay = QVBoxLayout(w)
    lay.setContentsMargins(0, 0, 0, 6)
    t = QLabel(text)
    t.setObjectName("PageTitle")
    lay.addWidget(t)
    if hint:
        h = QLabel(hint)
        h.setObjectName("Hint")
        h.setWordWrap(True)
        lay.addWidget(h)
    return w


def card(label: str, value: str = "0") -> tuple[QFrame, QLabel]:
    f = QFrame()
    f.setObjectName("Card")
    lay = QVBoxLayout(f)
    v = QLabel(value)
    v.setObjectName("CardValue")
    l = QLabel(label)
    l.setObjectName("CardLabel")
    lay.addWidget(v)
    lay.addWidget(l)
    return f, v


def make_table(headers: list[str], stretch_last: bool = True) -> QTableWidget:
    t = QTableWidget(0, len(headers))
    t.setHorizontalHeaderLabels(headers)
    t.setSelectionBehavior(QAbstractItemView.SelectRows)
    t.setEditTriggers(QAbstractItemView.NoEditTriggers)
    t.setAlternatingRowColors(False)
    t.verticalHeader().setVisible(False)
    t.horizontalHeader().setSectionResizeMode(QHeaderView.Interactive)
    t.horizontalHeader().setStretchLastSection(stretch_last)
    t.setSortingEnabled(False)
    return t


def fill_table(t: QTableWidget, rows: list[list], status_col: int | None = None, data: list | None = None):
    t.setSortingEnabled(False)
    t.setRowCount(len(rows))
    for i, row in enumerate(rows):
        for j, v in enumerate(row):
            it = QTableWidgetItem("" if v is None else str(v))
            if status_col is not None and j == status_col and str(v) in STATUS_COLORS:
                it.setForeground(QColor(STATUS_COLORS[str(v)]))
            if j == 0 and data is not None:
                it.setData(Qt.UserRole, data[i])
            t.setItem(i, j, it)
    t.resizeColumnsToContents()
    for j in range(t.columnCount()):
        if t.columnWidth(j) > 360:
            t.setColumnWidth(j, 360)
    t.setSortingEnabled(True)


def selected_data(t: QTableWidget):
    rows = sorted({i.row() for i in t.selectedIndexes()})
    out = []
    for r in rows:
        it = t.item(r, 0)
        if it is not None:
            out.append(it.data(Qt.UserRole))
    return out


class PathPicker(QWidget):
    changed = Signal(str)

    def __init__(self, placeholder: str = "", file_mode: bool = False, filt: str = ""):
        super().__init__()
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.edit = QLineEdit()
        self.edit.setPlaceholderText(placeholder)
        b = QPushButton("Browse…")
        b.clicked.connect(self._pick)
        lay.addWidget(self.edit, 1)
        lay.addWidget(b)
        self.file_mode, self.filt = file_mode, filt
        self.edit.editingFinished.connect(lambda: self.changed.emit(self.edit.text()))

    def _pick(self):
        if self.file_mode:
            p, _ = QFileDialog.getOpenFileName(self, "Select file", self.edit.text(), self.filt)
        else:
            p = QFileDialog.getExistingDirectory(self, "Select folder", self.edit.text())
        if p:
            self.edit.setText(str(Path(p)))
            self.changed.emit(self.edit.text())

    def text(self) -> str:
        return self.edit.text().strip()

    def setText(self, s: str):
        self.edit.setText(s or "")


def open_path(p: str | Path):
    p = str(p)
    if not p or not Path(p).exists():
        return False
    if os.name == "nt":
        os.startfile(p)  # noqa: S606 - opens with the user's default application
    else:
        subprocess.Popen(["xdg-open", p])
    return True


def reveal_in_explorer(p: str | Path):
    p = Path(p)
    if os.name == "nt" and p.exists():
        subprocess.Popen(["explorer", "/select,", str(p)])
    elif p.parent.exists():
        open_path(p.parent)


def info(parent, msg: str, title: str = "TJC SmartFiling"):
    QMessageBox.information(parent, title, msg)


def ask(parent, msg: str, title: str = "Please confirm") -> bool:
    return QMessageBox.question(parent, title, msg, QMessageBox.Yes | QMessageBox.No, QMessageBox.No) == QMessageBox.Yes
