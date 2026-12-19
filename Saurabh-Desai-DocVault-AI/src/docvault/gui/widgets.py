"""Reusable widgets: cards, charts, data grid with search/sort/filter/lazy loading/export, path pickers."""
from __future__ import annotations

import os
import subprocess
from pathlib import Path

from PySide6.QtCore import QAbstractTableModel, QModelIndex, QRectF, QSortFilterProxyModel, Qt, Signal
from PySide6.QtGui import QAction, QColor, QFont, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import (QComboBox, QFileDialog, QFrame, QHBoxLayout, QHeaderView, QLabel, QLineEdit, QMenu,
                               QMessageBox, QPushButton, QSizePolicy, QTableView, QVBoxLayout, QWidget)

from . import theme

# --------------------------------------------------------------------------------------------- helpers

GLYPHS = {"dashboard": "", "audit": "", "organise": "", "monitor": "", "register": "",
          "exceptions": "", "learning": "", "reports": "", "backup": "", "settings": "",
          "demo": "", "refresh": ""}


def glyph_icon(name: str, color: str | None = None, size: int = 32) -> QIcon:
    """Consistent icons rendered from the Windows 'Segoe MDL2 Assets' symbol font (falls back to no icon)."""
    ch = GLYPHS.get(name)
    if not ch:
        return QIcon()
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    f = QFont("Segoe MDL2 Assets")
    f.setPixelSize(int(size * 0.7))
    p.setFont(f)
    p.setPen(QColor(color or theme.color("muted")))
    p.drawText(pm.rect(), Qt.AlignCenter, ch)
    p.end()
    return QIcon(pm)


def friendly_error(exc: Exception) -> str:
    from ..core.backup import BackupError
    from ..core.organiser import OrganisationError
    from ..core.pathsafe import PathValidationError
    if isinstance(exc, (PathValidationError, OrganisationError, BackupError, ValueError, RuntimeError)):
        return str(exc)
    if isinstance(exc, PermissionError):
        return "Access denied. The file or folder may be open in another program or you may not have permission."
    if isinstance(exc, FileNotFoundError):
        return f"A file or folder could not be found: {getattr(exc, 'filename', '') or exc}"
    if isinstance(exc, OSError):
        return f"The operating system reported an error: {exc.strerror or exc}"
    return f"An unexpected error occurred ({type(exc).__name__}). Details have been recorded in the Exception Centre."


def show_error(parent, title: str, exc_or_msg, ctx=None):
    if isinstance(exc_or_msg, Exception):
        msg = friendly_error(exc_or_msg)
        if ctx is not None:
            from ..core.audit_log import record_exception
            try:
                record_exception(ctx.db, "gui", f"{title}: {msg}", "", getattr(exc_or_msg, "__dv_traceback__", repr(exc_or_msg)))
            except Exception:
                pass
    else:
        msg = str(exc_or_msg)
    QMessageBox.warning(parent, title, msg)


def confirm(parent, title: str, text: str, ok_text: str = "Proceed") -> bool:
    box = QMessageBox(QMessageBox.Question, title, text, parent=parent)
    ok = box.addButton(ok_text, QMessageBox.AcceptRole)
    box.addButton("Cancel", QMessageBox.RejectRole)
    box.exec()
    return box.clickedButton() is ok


def reveal_in_explorer(path: str) -> None:
    """Open Windows Explorer with the file selected (read-only action)."""
    p = Path(path)
    if os.name == "nt":
        if p.exists() and p.is_file():
            subprocess.Popen(["explorer", "/select,", str(p)])
        elif p.exists():
            os.startfile(str(p))  # noqa: S606 - local folder open
        elif p.parent.exists():
            os.startfile(str(p.parent))


def banner(text: str, warn: bool = False) -> QLabel:
    lab = QLabel(text)
    lab.setObjectName("BannerWarn" if warn else "Banner")
    lab.setWordWrap(True)
    lab.setTextFormat(Qt.RichText)
    return lab


def muted(text: str) -> QLabel:
    lab = QLabel(text)
    lab.setObjectName("Muted")
    lab.setWordWrap(True)
    return lab


class Card(QFrame):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("Card")
        self.lay = QVBoxLayout(self)
        self.lay.setContentsMargins(14, 12, 14, 12)


class StatCard(Card):
    def __init__(self, label: str, accent: str = "accent", parent=None):
        super().__init__(parent)
        self.accent = accent
        self.value = QLabel("–")
        self.value.setObjectName("StatValue")
        self.label = QLabel(label)
        self.label.setObjectName("StatLabel")
        self.label.setWordWrap(True)
        self.lay.addWidget(self.value)
        self.lay.addWidget(self.label)
        self.setMinimumHeight(84)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

    def set(self, value, accent: str | None = None):
        self.value.setText(str(value))
        self.value.setStyleSheet(f"color: {theme.color(accent or self.accent)}; background: transparent;")


class PathPicker(QWidget):
    changed = Signal(str)

    def __init__(self, placeholder="Select a folder…", file_mode=False, file_filter="", parent=None):
        super().__init__(parent)
        self.file_mode, self.file_filter = file_mode, file_filter
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.edit = QLineEdit()
        self.edit.setPlaceholderText(placeholder)
        self.edit.textChanged.connect(self.changed.emit)
        btn = QPushButton("Browse…")
        btn.clicked.connect(self.browse)
        lay.addWidget(self.edit, 1)
        lay.addWidget(btn)

    def browse(self):
        if self.file_mode:
            path, _ = QFileDialog.getOpenFileName(self, "Select file", self.edit.text(), self.file_filter)
        else:
            path = QFileDialog.getExistingDirectory(self, "Select folder", self.edit.text())
        if path:
            self.edit.setText(str(Path(path)))

    def text(self) -> str:
        return self.edit.text().strip().strip('"')

    def setText(self, t: str):
        self.edit.setText(t or "")


# --------------------------------------------------------------------------------------------- charts

class BarChart(QWidget):
    def __init__(self, title: str, fmt=None, parent=None):
        super().__init__(parent)
        self.title, self.fmt, self.data = title, fmt or (lambda v: str(v)), []
        self.setMinimumHeight(220)

    def set_data(self, data: list[tuple[str, float]]):
        self.data = data[:10]
        self.update()

    def paintEvent(self, _ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = self.rect().adjusted(12, 8, -12, -8)
        p.setPen(QColor(theme.color("text")))
        f = p.font()
        f.setBold(True)
        p.setFont(f)
        p.drawText(r.x(), r.y() + 14, self.title)
        f.setBold(False)
        f.setPointSizeF(8.5)
        p.setFont(f)
        if not self.data:
            p.setPen(QColor(theme.color("muted")))
            p.drawText(r, Qt.AlignCenter, "No data yet")
            return
        top = r.y() + 26
        h = max(14, min(22, (r.height() - 30) // len(self.data) - 4))
        label_w = int(r.width() * 0.38)
        maxv = max(v for _, v in self.data) or 1
        for i, (label, v) in enumerate(self.data):
            y = top + i * (h + 4)
            p.setPen(QColor(theme.color("muted")))
            txt = p.fontMetrics().elidedText(label, Qt.ElideLeft, label_w - 8)
            p.drawText(QRectF(r.x(), y, label_w - 6, h), Qt.AlignVCenter | Qt.AlignRight, txt)
            bw = (r.width() - label_w - 70) * v / maxv
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(theme.CHART_COLORS[i % len(theme.CHART_COLORS)]))
            p.drawRoundedRect(QRectF(r.x() + label_w, y + 2, max(2, bw), h - 4), 3, 3)
            p.setPen(QColor(theme.color("text")))
            p.drawText(QRectF(r.x() + label_w + bw + 6, y, 70, h), Qt.AlignVCenter, self.fmt(v))


class DonutChart(QWidget):
    COLORS = {"Open exceptions": "danger", "Open review items": "warning", "Informational": "accent",
              "Resolved / acknowledged": "success", "Unacknowledged alerts": "danger"}

    def __init__(self, title: str, parent=None):
        super().__init__(parent)
        self.title, self.data = title, []
        self.setMinimumHeight(220)

    def set_data(self, data):
        self.data = [(k, v) for k, v in data if v]
        self.update()

    def paintEvent(self, _ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = self.rect().adjusted(12, 8, -12, -8)
        p.setPen(QColor(theme.color("text")))
        f = p.font()
        f.setBold(True)
        p.setFont(f)
        p.drawText(r.x(), r.y() + 14, self.title)
        f.setBold(False)
        f.setPointSizeF(8.5)
        p.setFont(f)
        if not self.data:
            p.setPen(QColor(theme.color("muted")))
            p.drawText(r, Qt.AlignCenter, "No findings yet")
            return
        total = sum(v for _, v in self.data)
        d = min(r.height() - 40, r.width() // 2)
        circle = QRectF(r.x() + 10, r.y() + 30, d, d)
        start = 90 * 16
        for i, (k, v) in enumerate(self.data):
            span = -int(360 * 16 * v / total)
            col = QColor(theme.color(self.COLORS.get(k, "accent")) if k in self.COLORS else theme.CHART_COLORS[i])
            p.setPen(Qt.NoPen)
            p.setBrush(col)
            p.drawPie(circle, start, span)
            start += span
        p.setBrush(QColor(theme.color("panel")))
        hole = circle.adjusted(d * 0.28, d * 0.28, -d * 0.28, -d * 0.28)
        p.drawEllipse(hole)
        p.setPen(QColor(theme.color("text")))
        p.drawText(hole, Qt.AlignCenter, str(total))
        lx = circle.right() + 18
        for i, (k, v) in enumerate(self.data):
            y = circle.top() + i * 22
            col = QColor(theme.color(self.COLORS.get(k, "accent")) if k in self.COLORS else theme.CHART_COLORS[i])
            p.setBrush(col)
            p.setPen(Qt.NoPen)
            p.drawRoundedRect(QRectF(lx, y + 4, 10, 10), 2, 2)
            p.setPen(QColor(theme.color("text")))
            p.drawText(QRectF(lx + 16, y, r.right() - lx - 16, 18), Qt.AlignVCenter, f"{k}: {v}")


# --------------------------------------------------------------------------------------------- data grid

STATUS_COLOURS = {
    "success": {"completed", "verified", "ok", "active", "monitoring", "approved", "corrected", "rule+ml", "resolved",
                "acknowledged", "executed", "created", "not_required", "undone", "info"},
    "warning": {"pending", "review", "proposed", "paused", "manual_review", "candidate", "partially_executed", "draft",
                "skipped", "excluded", "missing", "registered", "low", "interrupted", "open"},
    "danger": {"failed", "exception", "conflict", "undo_conflict", "disconnected", "deleted", "corrupt", "unreadable",
               "rejected", "cancelled", "not verified"},
}


class RowsModel(QAbstractTableModel):
    BATCH = 400

    def __init__(self, columns, rows, status_cols=(), parent=None):
        super().__init__(parent)
        self.columns, self.all_rows, self.status_cols = list(columns), rows, set(status_cols)
        self.loaded = min(len(rows), self.BATCH)

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else self.loaded

    def columnCount(self, parent=QModelIndex()):
        return len(self.columns)

    def canFetchMore(self, parent=QModelIndex()):
        return self.loaded < len(self.all_rows)

    def fetchMore(self, parent=QModelIndex()):
        n = min(self.BATCH, len(self.all_rows) - self.loaded)
        self.beginInsertRows(QModelIndex(), self.loaded, self.loaded + n - 1)
        self.loaded += n
        self.endInsertRows()

    def fetch_all(self):
        while self.canFetchMore():
            self.fetchMore()

    def data(self, idx, role=Qt.DisplayRole):
        if not idx.isValid():
            return None
        v = self.all_rows[idx.row()][idx.column()]
        if role == Qt.DisplayRole:
            if isinstance(v, float):
                return f"{v:.2f}"
            return "" if v is None else str(v)
        if role == Qt.UserRole:
            return v
        if role == Qt.ToolTipRole and isinstance(v, str) and len(v) > 40:
            return v
        if role == Qt.ForegroundRole and idx.column() in self.status_cols and isinstance(v, str):
            key = v.lower()
            for col, words in STATUS_COLOURS.items():
                if key in words:
                    return QColor(theme.color(col))
        return None

    def headerData(self, s, o, role=Qt.DisplayRole):
        if role == Qt.DisplayRole and o == Qt.Horizontal:
            return self.columns[s]
        return None


class SortProxy(QSortFilterProxyModel):
    def lessThan(self, a, b):
        va, vb = self.sourceModel().data(a, Qt.UserRole), self.sourceModel().data(b, Qt.UserRole)
        try:
            if isinstance(va, (int, float)) and isinstance(vb, (int, float)):
                return va < vb
        except TypeError:
            pass
        return str(va or "").lower() < str(vb or "").lower()


class DataTable(QWidget):
    """Grid with search, column filter, sorting, lazy loading, status colours, context actions and export."""
    activated = Signal(object)  # row key
    selection_changed = Signal()

    def __init__(self, title: str = "", empty_text: str = "No records.", show_search: bool = True, filter_column=None,
                 parent=None):
        super().__init__(parent)
        self.keys: list = []
        self.columns: list[str] = []
        self.rows: list[list] = []
        self.filter_column = filter_column
        self.actions: list[tuple[str, object]] = []
        self.title = title
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        bar = QHBoxLayout()
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search…")
        self.search.textChanged.connect(self._apply_search)
        self.filter = QComboBox()
        self.filter.setMinimumWidth(170)
        self.filter.currentIndexChanged.connect(self._apply_filter)
        self.count = muted("")
        self.export_btn = QPushButton("Export…")
        self.export_btn.clicked.connect(self.export)
        if show_search:
            bar.addWidget(self.search, 2)
        bar.addWidget(self.filter)
        self.filter.setVisible(filter_column is not None)
        bar.addWidget(self.count, 1)
        bar.addWidget(self.export_btn)
        lay.addLayout(bar)
        self.view = QTableView()
        self.view.setAlternatingRowColors(True)
        self.view.setMinimumHeight(240)
        self.view.setSelectionBehavior(QTableView.SelectRows)
        self.view.setSortingEnabled(True)
        self.view.verticalHeader().setVisible(False)
        self.view.verticalHeader().setDefaultSectionSize(26)
        self.view.horizontalHeader().setStretchLastSection(True)
        self.view.horizontalHeader().setSectionResizeMode(QHeaderView.Interactive)
        self.view.setContextMenuPolicy(Qt.CustomContextMenu)
        self.view.customContextMenuRequested.connect(self._menu)
        self.view.doubleClicked.connect(lambda _i: self.activated.emit(self.current_key()))
        self.empty = muted(empty_text)
        self.empty.setAlignment(Qt.AlignCenter)
        self.empty.setMinimumHeight(60)
        lay.addWidget(self.view, 1)
        lay.addWidget(self.empty)
        self.proxy = SortProxy(self)
        self.proxy.setFilterCaseSensitivity(Qt.CaseInsensitive)
        self.proxy.setFilterKeyColumn(-1)
        self.model = RowsModel([], [])
        self.proxy.setSourceModel(self.model)
        self.view.setModel(self.proxy)
        self.view.selectionModel().selectionChanged.connect(lambda *_: self.selection_changed.emit())

    def add_action(self, label: str, callback):
        self.actions.append((label, callback))

    def set_rows(self, columns, rows, keys=None, status_cols=(), widths=None):
        sel = set(self.selected_keys())
        self.columns, self.rows = list(columns), [list(r) for r in rows]
        self.keys = list(keys) if keys is not None else list(range(len(rows)))
        rows_with_key = [r + [k] for r, k in zip(self.rows, self.keys)]
        self.model = RowsModel(self.columns, rows_with_key, [self.columns.index(c) for c in status_cols if c in self.columns])
        self.proxy.setSourceModel(self.model)
        self.view.selectionModel().selectionChanged.connect(lambda *_: self.selection_changed.emit())
        if widths:
            for i, w in enumerate(widths):
                if w:
                    self.view.setColumnWidth(i, w)
        elif self.columns and self.view.columnWidth(0) == 100:
            self.view.resizeColumnsToContents()
            for i in range(len(self.columns)):
                self.view.setColumnWidth(i, min(max(self.view.columnWidth(i), 60), 380))
        if self.filter_column is not None and self.filter_column in self.columns:
            ci = self.columns.index(self.filter_column)
            cur = self.filter.currentText()
            self.filter.blockSignals(True)
            self.filter.clear()
            self.filter.addItem(f"All ({self.filter_column})")
            for v in sorted({str(r[ci]) for r in self.rows if r[ci] not in (None, "")}):
                self.filter.addItem(v)
            i = self.filter.findText(cur)
            self.filter.setCurrentIndex(max(0, i))
            self.filter.blockSignals(False)
        self._apply_search(self.search.text())
        if sel:
            self.select_keys(sel)
        self._update_count()

    def _update_count(self):
        n = self.proxy.rowCount()
        total = len(self.rows)
        self.count.setText(f"{total} record(s)" if n >= total or not self.search.text() else f"{n} shown")
        self.empty.setVisible(total == 0)
        self.view.setVisible(total > 0)

    def _apply_search(self, text):
        if text:
            self.model.fetch_all()
        self.proxy.setFilterFixedString(text)
        self._update_count()

    def _apply_filter(self, idx):
        if self.filter_column is None or self.filter_column not in self.columns:
            return
        self.model.fetch_all()
        ci = self.columns.index(self.filter_column)
        if idx <= 0:
            self.proxy.setFilterKeyColumn(-1)
            self.proxy.setFilterFixedString(self.search.text())
        else:
            self.search.blockSignals(True)
            self.search.clear()
            self.search.blockSignals(False)
            self.proxy.setFilterKeyColumn(ci)
            self.proxy.setFilterRegularExpression(f"^{__import__('re').escape(self.filter.currentText())}$")
        self._update_count()

    def _key_at(self, proxy_row):
        src = self.proxy.mapToSource(self.proxy.index(proxy_row, 0))
        return self.model.all_rows[src.row()][-1]

    def selected_keys(self) -> list:
        rows = sorted({i.row() for i in self.view.selectionModel().selectedRows()}) if self.view.selectionModel() else []
        return [self._key_at(r) for r in rows]

    def current_key(self):
        k = self.selected_keys()
        return k[0] if k else None

    def select_keys(self, keys):
        sm = self.view.selectionModel()
        for r in range(self.proxy.rowCount()):
            if self._key_at(r) in keys:
                sm.select(self.proxy.index(r, 0), sm.SelectionFlag.Select | sm.SelectionFlag.Rows)

    def row_for_key(self, key):
        for r, k in zip(self.rows, self.keys):
            if k == key:
                return r
        return None

    def _menu(self, pos):
        if not self.actions or self.current_key() is None:
            return
        m = QMenu(self)
        for label, cb in self.actions:
            if label == "-":
                m.addSeparator()
                continue
            a = QAction(label, m)
            a.triggered.connect(lambda _=False, cb=cb: cb(self.selected_keys()))
            m.addAction(a)
        m.exec(self.view.viewport().mapToGlobal(pos))

    def visible_rows(self) -> list[list]:
        self.model.fetch_all()
        out = []
        for r in range(self.proxy.rowCount()):
            src = self.proxy.mapToSource(self.proxy.index(r, 0)).row()
            out.append(self.model.all_rows[src][:-1])
        return out

    def export(self):
        if not self.rows:
            QMessageBox.information(self, "Export", "There are no records to export.")
            return
        from ..core.reports import ReportData, write_csv, write_xlsx
        path, filt = QFileDialog.getSaveFileName(self, "Export table", f"DocVault_{(self.title or 'table').replace(' ', '_')}.xlsx",
                                                 "Excel workbook (*.xlsx);;CSV file (*.csv)")
        if not path:
            return
        rep = ReportData("table_export", self.title or "Table export", self.columns, self.visible_rows(),
                         summary=[("Rows exported", str(len(self.visible_rows()))), ("Filter", self.search.text() or "none")])
        try:
            out = (write_csv if path.lower().endswith(".csv") else write_xlsx)(rep, Path(path))
            QMessageBox.information(self, "Export", f"Exported {len(rep.rows)} rows to:\n{out}")
        except Exception as exc:
            show_error(self, "Export failed", exc)
