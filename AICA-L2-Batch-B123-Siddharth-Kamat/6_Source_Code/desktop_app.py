"""
desktop_app.py - the Sales Performance Studio window (PySide6, runs fully offline).

Flow:  Load the Excel file  ->  Analyse  ->  dashboard pages  ->  Management deck.
Everything stays on this computer.
"""
from __future__ import annotations

import html as _html
import os
import sys
import time
import traceback

os.environ.setdefault("QT_API", "pyside6")

from PySide6.QtCore import Qt, QThread, QTimer, QUrl, Signal                          # noqa: E402
from PySide6.QtGui import QColor, QDesktopServices                                    # noqa: E402
from PySide6.QtWidgets import (QApplication, QButtonGroup, QComboBox, QDialog, QFileDialog, QFormLayout,   # noqa: E402
                               QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit,
                               QMainWindow, QMessageBox, QProgressBar, QPushButton, QScrollArea,
                               QStackedWidget, QTableWidget, QTableWidgetItem, QVBoxLayout,
                               QWidget, QHeaderView, QAbstractItemView)

import commentary as C              # noqa: E402
import deck_builder as DB           # noqa: E402
import engine as E                  # noqa: E402
import excel_report as X            # noqa: E402
from native_charts import (BarLineChart, DonutChart, DumbbellChart, HBarChart, HeatChart, ShareChart,   # noqa: E402
                            MON3, STATUS_COLOR)
from pipeline import run_pipeline   # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
NAVY, INDIGO, TEAL, AMBER, GOOD, BAD, SLATE = "#0F2A43", "#4F46E5", "#0EA5A4", "#F59E0B", "#16A34A", "#DC2626", "#64748B"
MONTH_NAMES = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"]
FRIENDLY = {"Posting Date": "Posting date", "Segment": "Segment (product family)", "Category": "Category (product line)",
            "Customer Code": "Customer code", "Customer Name": "Customer name", "Region": "Region",
            "Sales Person": "Sales person", "Order Intake": "Order intake (orders booked)", "TNS": "Billing / TNS (invoiced)",
            "Group": "Customer group (optional)", "Channel": "Sales channel (optional)", "Country": "Country (optional)"}

QSS = f"""
* {{ font-family: 'Segoe UI','Helvetica Neue','DejaVu Sans',Arial; font-size: 13px; color: #1E293B; }}
QMainWindow, QScrollArea, #Page, QDialog, QMessageBox {{ background: #F3F6FC; }}
QToolTip {{ background: #FFFFFF; color: #1E293B; border: 1px solid #CBD5E1; padding: 6px 8px; font-size: 12px; }}
#Sidebar {{ background: qlineargradient(x1:0,y1:0,x2:0.6,y2:1, stop:0 #0F2A43, stop:1 #2E2BA8); }}
#Brand {{ color: white; font-size: 19px; font-weight: 700; }}
#BrandSub {{ color: #A5B4FC; font-size: 11px; }}
#NavSection {{ color: #8EA0E8; font-size: 10px; font-weight: 700; padding: 10px 0 2px 6px; }}
QPushButton#Nav {{ color: #DCE3FF; text-align: left; padding: 10px 14px; border: none; border-radius: 10px; font-size: 13.5px; background: transparent; }}
QPushButton#Nav:hover {{ background: rgba(255,255,255,0.12); }}
QPushButton#Nav:checked {{ background: rgba(255,255,255,0.22); color: white; font-weight: 700; }}
QPushButton#Nav:disabled {{ color: #6F7FBD; }}
#SideNote {{ color: #A5B4FC; font-size: 10.5px; }}
#H1 {{ font-size: 25px; font-weight: 800; color: {NAVY}; }}
#Sub {{ font-size: 13.5px; color: {SLATE}; }}
QFrame#Card {{ background: white; border-radius: 16px; border: 1px solid #E3E8F4; }}
#CardTitle {{ font-size: 14.5px; font-weight: 700; color: {NAVY}; }}
#CardSub {{ font-size: 11.5px; color: {SLATE}; }}
QFrame#Hero {{ border-radius: 20px; background: qlineargradient(x1:0,y1:0,x2:1,y2:1, stop:0 #0F2A43, stop:1 #4338CA); }}
#HeroTitle {{ color: white; font-size: 12px; font-weight: 700; letter-spacing: 2px; }}
#HeroText {{ color: white; font-size: 17px; font-weight: 600; }}
#HeroChip {{ background: rgba(255,255,255,0.18); color: white; border-radius: 11px; padding: 3px 12px; font-size: 11.5px; }}
QFrame#Drop {{ border: 2px dashed #A5B4FC; border-radius: 22px; background: #EEF2FF; }}
QFrame#Drop[hot="true"] {{ border: 2px solid {INDIGO}; background: #E0E7FF; }}
#DropBig {{ font-size: 20px; font-weight: 700; color: {NAVY}; }}
#DropSmall {{ font-size: 12.5px; color: {SLATE}; }}
QPushButton#Primary {{ background: {INDIGO}; color: white; border: none; border-radius: 11px; padding: 11px 24px; font-weight: 700; font-size: 14px; }}
QPushButton#Primary:hover {{ background: #4338CA; }}
QPushButton#Primary:disabled {{ background: #B6BAD9; }}
QPushButton#Ghost {{ background: white; color: {INDIGO}; border: 1.5px solid #C7D2FE; border-radius: 11px; padding: 9px 18px; font-weight: 600; }}
QPushButton#Ghost:hover {{ background: #EEF2FF; }}
QPushButton#Toggle {{ background: #EEF2FF; color: {INDIGO}; border: none; border-radius: 9px; padding: 6px 16px; font-weight: 600; }}
QPushButton#Toggle:checked {{ background: {INDIGO}; color: white; }}
QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox, QTextEdit {{ background: white; border: 1.5px solid #D5DBEA; border-radius: 9px; padding: 7px 10px; selection-background-color: #C7D2FE; }}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus, QTextEdit:focus {{ border: 1.5px solid {INDIGO}; }}
QComboBox::drop-down {{ border: none; width: 24px; }}
QComboBox QAbstractItemView {{ background: white; selection-background-color: #E0E7FF; selection-color: {NAVY}; border: 1px solid #D5DBEA; }}
QTableWidget {{ background: white; border: none; gridline-color: #EEF1F8; alternate-background-color: #F8FAFE; selection-background-color: #E0E7FF; selection-color: {NAVY}; }}
QHeaderView::section {{ background: {NAVY}; color: white; padding: 8px 8px; border: none; font-weight: 600; font-size: 12px; }}
QProgressBar {{ background: #E3E8F4; border: none; border-radius: 4px; max-height: 8px; }}
QProgressBar::chunk {{ background: {INDIGO}; border-radius: 4px; }}
QScrollBar:vertical {{ background: transparent; width: 10px; }}
QScrollBar::handle:vertical {{ background: #C5CDE6; border-radius: 5px; min-height: 30px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; width: 0; }}
#Step {{ background: {INDIGO}; color: white; border-radius: 15px; font-weight: 800; min-width: 30px; max-width: 30px; min-height: 30px; max-height: 30px; qproperty-alignment: AlignCenter; }}
#Note {{ background: #FFF8E1; border-left: 4px solid {AMBER}; border-radius: 6px; padding: 9px 12px; color: #6B4E00; }}
#Good {{ background: #E8F8EE; border-left: 4px solid {GOOD}; border-radius: 6px; padding: 9px 12px; color: #14532D; }}
#Warn {{ background: #FDECEC; border-left: 4px solid {BAD}; border-radius: 6px; padding: 9px 12px; color: #7F1D1D; }}
"""

STATUS_STYLE = {"On track": ("#DCFCE7", "#166534"), "Needs attention": ("#FEF3C7", "#92400E"), "Off track": ("#FEE2E2", "#991B1B"),
                "Ahead of pace": ("#DCFCE7", "#166534"), "Near pace": ("#FEF3C7", "#92400E"), "Behind pace": ("#FEE2E2", "#991B1B"),
                "ok": ("#DCFCE7", "#166534"), "info": ("#DBEAFE", "#1E40AF"), "warn": ("#FEF3C7", "#92400E"), "fail": ("#FEE2E2", "#991B1B")}
TONE_COLOR = {"good": GOOD, "bad": BAD, "warn": AMBER, "info": INDIGO}


# ============================================================================ small building blocks
def shadow(w, blur=24, dy=4, alpha=28):
    """Kept as a no-op. Drop-shadow effects made older laptops slow, so cards use a soft border instead."""
    return None


def label(text, obj=None, wrap=True, align=None):
    lb = QLabel(text)
    if obj:
        lb.setObjectName(obj)
    lb.setWordWrap(wrap)
    if align:
        lb.setAlignment(align)
    return lb


class Card(QFrame):
    def __init__(self, title=None, sub=None, pad=18, fill=False):
        super().__init__()
        self.setObjectName("Card")
        outer = QVBoxLayout(self)
        outer.setContentsMargins(pad, pad - 2, pad, pad)
        self.lay = QVBoxLayout()
        self.lay.setSpacing(6)
        outer.addLayout(self.lay, 1 if fill else 0)
        if not fill:
            outer.addStretch(1)          # extra height goes below the content, not between its parts
        if title:
            self.lay.addWidget(label(title, "CardTitle"))
        if sub:
            self.lay.addWidget(label(sub, "CardSub"))
        shadow(self)


# ============================================================================ chart card and status list
class ChartCard(Card):
    """A card holding one native chart (see native_charts.py)."""

    def __init__(self, title, sub, chart):
        super().__init__(title, sub, fill=True)
        self.chart = chart
        self.lay.addWidget(chart)
        self.lay.addStretch(1)


class StatusDialog(QDialog):
    """Opens when you click '4 on track' and so on: lists the categories behind the number."""

    def __init__(self, parent, status, rows, fmt):
        super().__init__(parent)
        self.setWindowTitle(f"{len(rows)} {status.lower()}")
        self.setMinimumWidth(840)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(22, 20, 22, 20)
        lay.setSpacing(12)
        lay.addWidget(label(f"{len(rows)} product categories are {status.lower()}", "H1"))
        data = [[r.Category, r.Segment, f"{r.oi_ytd:,.1f}", fmt.p(r.oi_growth), f"{r.oi_target:,.0f}", f"{r.oi_gap:+,.1f}", f"{r.tns_gap:+,.1f}"]
                for r in rows.itertuples()]
        if data:
            lay.addWidget(make_table(["Category", "Segment", "Orders", "vs last year", "Order target", "Order gap", "Billing gap"], data,
                                     ["l", "l", "r", "r", "r", "r", "r"], signed_cols=(3, 5, 6)))
        else:
            lay.addWidget(label("None.", "Sub"))
        close = QPushButton("Close")
        close.setObjectName("Primary")
        close.clicked.connect(self.accept)
        lay.addWidget(close, 0, Qt.AlignRight)


def pill_item(text, kind):
    it = QTableWidgetItem(text)
    bg, fg = STATUS_STYLE.get(kind, ("#E2E8F0", "#334155"))
    it.setBackground(QColor(bg))
    it.setForeground(QColor(fg))
    f = it.font()
    f.setBold(True)
    it.setFont(f)
    it.setTextAlignment(Qt.AlignCenter)
    return it


def make_table(headers, rows, aligns=None, status_cols=(), signed_cols=(), row_h=40, widths=None):
    t = QTableWidget(len(rows), len(headers))
    t.setHorizontalHeaderLabels(headers)
    t.verticalHeader().setVisible(False)
    t.setEditTriggers(QAbstractItemView.NoEditTriggers)
    t.setSelectionBehavior(QAbstractItemView.SelectRows)
    t.setAlternatingRowColors(True)
    t.setShowGrid(False)
    t.setFocusPolicy(Qt.NoFocus)
    t.horizontalHeader().setStretchLastSection(False)
    t.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
    t.horizontalHeader().setMinimumHeight(36)
    aligns = aligns or ["l"] * len(headers)
    for i, r in enumerate(rows):
        t.setRowHeight(i, row_h)
        for j, v in enumerate(r):
            if j in status_cols:
                t.setItem(i, j, pill_item(str(v), str(v)))
                continue
            it = QTableWidgetItem(str(v))
            it.setTextAlignment((Qt.AlignRight if aligns[j] == "r" else Qt.AlignCenter if aligns[j] == "c" else Qt.AlignLeft) | Qt.AlignVCenter)
            if j in signed_cols and str(v)[:1] in "+-":
                it.setForeground(QColor(GOOD if str(v)[0] == "+" else BAD))
                f = it.font(); f.setBold(True); it.setFont(f)
            t.setItem(i, j, it)
    t.setFixedHeight(36 + row_h * len(rows) + 4)
    t.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    t.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    if widths:
        for j, w in enumerate(widths):
            t.horizontalHeader().setSectionResizeMode(j, QHeaderView.Fixed)
            t.setColumnWidth(j, w)
        t.horizontalHeader().setSectionResizeMode(min(1, len(headers) - 1), QHeaderView.Stretch)
    return t


class Page(QScrollArea):
    """A scrolling page with a title, a one-line explanation and a vertical body."""

    def __init__(self, title, sub):
        super().__init__()
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.NoFrame)
        inner = QWidget()
        inner.setObjectName("Page")
        self.setWidget(inner)
        self.body = QVBoxLayout(inner)
        self.body.setContentsMargins(32, 26, 32, 30)
        self.body.setSpacing(16)
        self.body.addWidget(label(title, "H1"))
        self.body.addWidget(label(sub, "Sub"))

    def add(self, w, stretch=0):
        self.body.addWidget(w, stretch)
        return w

    def row(self, *widgets, stretch=None):
        h = QHBoxLayout()
        h.setSpacing(16)
        for i, w in enumerate(widgets):
            h.addWidget(w, (stretch or [1] * len(widgets))[i])
        self.body.addLayout(h)
        return h

    def clear_dynamic(self, keep=2):
        while self.body.count() > keep:
            it = self.body.takeAt(self.body.count() - 1)
            if it.widget():
                it.widget().deleteLater()
            elif it.layout():
                _drain(it.layout())


def _drain(lay):
    while lay.count():
        it = lay.takeAt(0)
        if it.widget():
            it.widget().deleteLater()
        elif it.layout():
            _drain(it.layout())


class Worker(QThread):
    done = Signal(object)
    failed = Signal(str)

    def __init__(self, fn):
        super().__init__()
        self.fn = fn

    def run(self):
        try:
            self.done.emit(self.fn())
        except Exception as e:                              # show a plain message; keep the details in the console
            traceback.print_exc()
            self.failed.emit(str(e) or e.__class__.__name__)


class DropZone(QFrame):
    dropped = Signal(str)
    clicked = Signal()

    def __init__(self):
        super().__init__()
        self.setObjectName("Drop")
        self.setAcceptDrops(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setMinimumHeight(170)
        lay = QVBoxLayout(self)
        lay.setAlignment(Qt.AlignCenter)
        self.big = label("Drop your ERP sales file here", "DropBig", wrap=False, align=Qt.AlignCenter)
        self.small = label("or click to choose a file. Excel (.xlsx) and CSV both work.", "DropSmall", wrap=False, align=Qt.AlignCenter)
        lay.addWidget(self.big)
        lay.addWidget(self.small)

    def _hot(self, on):
        self.setProperty("hot", on)
        self.style().unpolish(self)
        self.style().polish(self)

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()
            self._hot(True)

    def dragLeaveEvent(self, e):
        self._hot(False)

    def dropEvent(self, e):
        self._hot(False)
        urls = e.mimeData().urls()
        if urls:
            self.dropped.emit(urls[0].toLocalFile())

    def mousePressEvent(self, e):
        self.clicked.emit()


# ============================================================================ the main window
def _num(v):
    try:
        return None if v is None or v != v else float(v)
    except (TypeError, ValueError):
        return None


class Studio(QMainWindow):
    NAV = [("load", "1  Load data"), ("settings", "2  Settings (optional)"),
           ("overview", "Overview"), ("categories", "Products"), ("regions", "Regions and channels"),
           ("sales", "Sales team"), ("customers", "Customers"), ("checks", "Data checks"),
           ("share", "Management deck")]

    def __init__(self, outdir=None, config_path=None):
        super().__init__()
        self.setWindowTitle("Sales Performance Studio")
        scr = QApplication.primaryScreen().availableGeometry() if QApplication.primaryScreen() else None
        w, h = (min(1400, int(scr.width() * 0.94)), min(880, int(scr.height() * 0.92))) if scr else (1280, 760)
        self.resize(w, h)                      # fits small laptop screens too
        self.setMinimumSize(900, 560)
        self.outdir = os.path.normpath(outdir or os.path.join(HERE, "..", "3_Your_Reports"))
        try:
            os.makedirs(self.outdir, exist_ok=True)
            probe = os.path.join(self.outdir, ".w")
            open(probe, "w").close()
            os.remove(probe)
        except OSError:
            self.outdir = os.path.join(os.path.expanduser("~"), "SalesPerformanceStudio")
            os.makedirs(self.outdir, exist_ok=True)
        self.config_path = config_path or os.path.join(HERE, "config.json")
        self.base_cfg = E.load_config(self.config_path) if os.path.exists(self.config_path) else {}
        self.raw, self.filename, self.bundle, self.mapping = None, "", None, {}
        self.deck_path = None
        self.worker = None
        self.run_btns = []

        root = QWidget()
        self.setCentralWidget(root)
        h = QHBoxLayout(root)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(0)
        h.addWidget(self._sidebar())
        self.stack = QStackedWidget()
        h.addWidget(self.stack, 1)
        self.pages = {}
        for key, builder in (("load", self._page_load), ("settings", self._page_settings), ("overview", self._page_overview),
                             ("categories", self._page_categories), ("regions", self._page_regions), ("sales", self._page_sales),
                             ("customers", self._page_customers), ("checks", self._page_checks), ("share", self._page_share)):
            p = builder()
            self.pages[key] = p
            self.stack.addWidget(p)
        self.go("load")
        self._set_dashboard_enabled(False)

    # ------------------------------------------------------------------ sidebar
    def _sidebar(self):
        sb = QFrame()
        sb.setObjectName("Sidebar")
        sb.setFixedWidth(250)
        v = QVBoxLayout(sb)
        v.setContentsMargins(16, 22, 16, 16)
        v.setSpacing(3)
        v.addWidget(label("Sales Performance\nStudio", "Brand"))
        v.addWidget(label("Works offline on this computer.", "BrandSub"))
        v.addSpacing(14)
        self.nav, grp = {}, QButtonGroup(self)
        grp.setExclusive(True)
        for key, text in self.NAV:
            if key == "load":
                v.addWidget(label("GET STARTED", "NavSection"))
            elif key == "overview":
                v.addWidget(label("THE REPORT", "NavSection"))
            elif key == "share":
                v.addWidget(label("SHARE IT", "NavSection"))
            b = QPushButton(text)
            b.setObjectName("Nav")
            b.setCheckable(True)
            b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(lambda _=False, k=key: self.go(k))
            grp.addButton(b)
            v.addWidget(b)
            self.nav[key] = b
        v.addStretch(1)
        self.side_note = label("No file loaded yet.", "SideNote")
        v.addWidget(self.side_note)
        who = " | ".join(x for x in (self.base_cfg.get("presenter_name", ""),
                                      f"M.No. {self.base_cfg['membership_no']}" if self.base_cfg.get("membership_no") else "") if x)
        if who:
            v.addWidget(label(who, "SideNote"))
        return sb

    def go(self, key):
        self.stack.setCurrentWidget(self.pages[key])
        self.nav[key].setChecked(True)

    def _set_dashboard_enabled(self, on):
        for k in ("overview", "categories", "regions", "sales", "customers", "checks", "share"):
            self.nav[k].setEnabled(on)

    def toast(self, text, kind="info"):
        self.statusBar().setStyleSheet("QStatusBar{background:white;color:#334155;} ")
        self.statusBar().showMessage(text, 9000)

    def _run_button(self, text="Analyse my sales"):
        b = QPushButton(text)
        b.setObjectName("Primary")
        b.setMinimumHeight(48)
        b.setEnabled(False)
        b.clicked.connect(self.analyse)
        self.run_btns.append(b)
        return b

    # ------------------------------------------------------------------ page 1: load
    def _page_load(self):
        p = Page("Load your sales data", "Choose the Excel file exported from your ERP. It stays on this computer.")
        self.drop = DropZone()
        self.drop.dropped.connect(self.load_file)
        self.drop.clicked.connect(self.browse)
        p.add(self.drop)
        self.load_msg = label("", "Good")
        self.load_msg.hide()
        p.add(self.load_msg)
        self.run_bar = QProgressBar()
        self.run_bar.setRange(0, 0)
        self.run_bar.hide()
        p.add(self._run_button())
        p.add(self.run_bar)
        p.add(label("The file needs these columns: Posting Date, Segment, Category, Customer Code, Customer Name, Region, Sales Person, "
                    "Order Intake and TNS (billing). Group, Channel and Country are optional.", "Note"))
        p.body.addStretch(1)
        return p

    def browse(self):
        start = os.path.normpath(os.path.join(HERE, "..", "2_Excel_To_Load"))
        path, _ = QFileDialog.getOpenFileName(self, "Choose the ERP Excel file", start if os.path.isdir(start) else "",
                                              "Excel files (*.xlsx *.xlsm *.xls *.csv)")
        if path:
            self.load_file(path)

    def load_file(self, path):
        try:
            if os.path.getsize(path) > 100 * 1024 * 1024:
                raise ValueError("That file is over 100 MB. Export a smaller date range.")
            with open(path, "rb") as fh:
                raw = E.read_raw(fh.read(), os.path.basename(path))
            mapping = E.suggest_mapping(raw.columns)
            missing = [FRIENDLY[k].split(" (")[0] for k in E.REQUIRED if not mapping.get(k)]
            if missing:
                raise ValueError("These columns were not found in the file: " + ", ".join(missing) +
                                 ".\n\nRename the column headings in Excel to match, then load the file again.")
        except Exception as e:
            QMessageBox.warning(self, "Could not use this file", str(e))
            return
        self.raw, self.filename, self.bundle, self.mapping = raw, path, None, mapping
        self._set_dashboard_enabled(False)
        name = os.path.basename(path)
        self.load_msg.setText(f"{name} is loaded: {len(raw):,} rows. Press Analyse my sales.")
        self.load_msg.show()
        self.drop.big.setText(name)
        self.drop.small.setText("Loaded. Drop another file here to replace it.")
        self.side_note.setText(f"{name}\n{len(raw):,} rows")
        for b in self.run_btns:
            b.setEnabled(True)
        self._fill_key_clients()

    def _fill_key_clients(self):
        # offer the customer groups found in the file as key-client choices
        try:
            col = self.mapping.get("Group") or self.mapping.get("Customer Name")
            if col and col in self.raw.columns:
                top = self.raw[col].fillna("").astype(str).value_counts().head(60).index.tolist()
                self.f_key.clear()
                self.f_key.addItem("(largest group, automatic)", "")
                for n in sorted(set(x for x in top if x)):
                    self.f_key.addItem(n, n)
                want = self.base_cfg.get("key_client_name")
                if want:
                    i = self.f_key.findData(want)
                    if i >= 0:
                        self.f_key.setCurrentIndex(i)
        except Exception:
            pass

    # ------------------------------------------------------------------ page 2: settings
    def _page_settings(self):
        p = Page("Settings", "Optional. Leave a box on Auto and the app works it out.")
        c = Card("The report")
        f = QFormLayout()
        f.setHorizontalSpacing(24)
        f.setVerticalSpacing(12)
        self.f_company = QLineEdit(str(self.base_cfg.get("company_name", "")))
        self.f_month = QComboBox()
        self.f_month.addItem("Auto (latest month with data)", 0)
        for i, m in enumerate(E.month_names(self.base_cfg), 1):
            self.f_month.addItem(m, i)
        self.f_month.setCurrentIndex(max(self.f_month.findData(int(self.base_cfg.get("last_closed_month") or 0)), 0))
        self.f_key = QComboBox()
        self.f_key.addItem("(largest group, automatic)", "")
        f.addRow("Company name", self.f_company)
        f.addRow("Last closed month", self.f_month)
        f.addRow("Key client to watch", self.f_key)
        c.lay.addLayout(f)
        c.lay.addWidget(label("Tip: pick an earlier month to see how the report looks part-way through the year.", "Note"))
        tg = self.base_cfg.get("targets_by_segment_category", {})
        n_cat = sum(len(v) for v in tg.values())
        n_sp = len(self.base_cfg.get("targets_by_sales_person", {}))
        c2 = Card("Targets")
        c2.lay.addWidget(label(f"Targets are read from config.json: {n_cat} product categories and {n_sp} sales people." if n_cat or n_sp
                               else "No targets found, so targets are set from last year plus a growth rate.", "Sub"))
        p.row(c, c2)
        p.add(self._run_button())
        p.body.addStretch(1)
        return p

    def overrides(self):
        o = {}
        if self.f_company.text().strip():
            o["company_name"] = self.f_company.text().strip()
        if self.f_month.currentData():
            o["last_closed_month"] = self.f_month.currentData()
        key = self.f_key.currentData()
        o["key_client_name"] = key or ""
        if key:
            o["key_client_short_name"] = key.split()[0] if len(key.split()) > 1 else key
        return o

    # ------------------------------------------------------------------ analyse
    def analyse(self):
        if self.raw is None:
            QMessageBox.information(self, "No file yet", "Load a sales file first.")
            self.go("load")
            return
        ov, base, raw, name, mapping = self.overrides(), self.base_cfg, self.raw, self.filename, self.mapping
        for b in self.run_btns:
            b.setEnabled(False)
            b.setText("Working on it...")
        self.run_bar.show()
        self.worker = Worker(lambda: run_pipeline(raw, mapping, base, ov, name))
        self.worker.done.connect(self._analysed)
        self.worker.failed.connect(self._analyse_failed)
        self.t0 = time.time()
        self.worker.start()

    def _reset_run_btn(self):
        for b in self.run_btns:
            b.setEnabled(True)
            b.setText("Analyse my sales")
        self.run_bar.hide()

    def _analyse_failed(self, msg):
        self._reset_run_btn()
        QMessageBox.warning(self, "Could not analyse", msg)

    def _analysed(self, bundle):
        self._reset_run_btn()
        self.bundle, self.deck_path = bundle, None
        try:
            self._render_all()
        except Exception as e:
            traceback.print_exc()
            QMessageBox.warning(self, "Something went wrong while drawing the report", str(e))
            return
        self._set_dashboard_enabled(True)
        self.side_note.setText(f"{os.path.basename(self.filename)}\n{len(bundle.df):,} rows\nAnalysed in {time.time() - self.t0:.1f}s")
        self.go("overview")

    # ------------------------------------------------------------------ page 3: overview
    def _page_overview(self):
        p = Page("Overview", "Where we stand, what is going well, and what needs a look.")
        self.ov_hero_holder = QVBoxLayout()
        p.body.addLayout(self.ov_hero_holder)
        self.ov_kpis = QGridLayout()
        self.ov_kpis.setSpacing(14)
        p.body.addLayout(self.ov_kpis)
        self.ov_chips = QHBoxLayout()
        p.body.addLayout(self.ov_chips)
        self.ch_monthly = BarLineChart(320)
        self.card_monthly = ChartCard("Month by month", "This year against last year and the phased target", self.ch_monthly)
        tog = QHBoxLayout()
        self.tg_oi = QPushButton("Orders")
        self.tg_tns = QPushButton("Billing")
        for b in (self.tg_oi, self.tg_tns):
            b.setObjectName("Toggle")
            b.setCheckable(True)
            b.setCursor(Qt.PointingHandCursor)
            tog.addWidget(b)
        tog.addStretch(1)
        self.tg_oi.setChecked(True)
        g = QButtonGroup(self)
        g.setExclusive(True)
        g.addButton(self.tg_oi)
        g.addButton(self.tg_tns)
        self.tg_oi.clicked.connect(lambda: self._draw_monthly("oi"))
        self.tg_tns.clicked.connect(lambda: self._draw_monthly("tns"))
        self.card_monthly.lay.insertLayout(2, tog)
        self.ch_status = DonutChart(320)
        self.ch_status.sliceClicked.connect(self.show_status)
        card_status = ChartCard("How the product lines are doing", "Click a slice or a name to see which ones", self.ch_status)
        p.row(self.card_monthly, card_status, stretch=[2, 1])
        self.ch_segment = HBarChart(240)
        self.ch_segmentg = HBarChart(240)
        self.card_segment = ChartCard("Gap to the order target, by segment", "Green is ahead of target, red is behind", self.ch_segment)
        self.card_segmentg = ChartCard("Orders against last year, by segment", "Growth on the same months last year", self.ch_segmentg)
        p.row(self.card_segment, self.card_segmentg)
        p.body.addStretch(1)
        return p

    def _draw_monthly(self, metric):
        if not self.bundle:
            return
        res = self.bundle.res
        m = res["monthly"]
        lcm = res["config"]["last_closed_month"]
        col = INDIGO if metric == "oi" else TEAL
        cy = [_num(v) for v in m[f"{metric}_cy"]]
        py = [_num(v) for v in m[f"{metric}_py"]]
        need = [_num(v) for v in m[f"{metric}_needed"]]
        tgt = [_num(v) for v in m[f"{metric}_target"]]
        this = [cy[i] if i < lcm else need[i] for i in range(12)]
        fills = [col if i < lcm else "#FDE7B0" for i in range(12)]
        edges = [None if i < lcm else AMBER for i in range(12)]
        tips = ["This year" if i < lcm else "Needed per month to hit target" for i in range(12)]
        bars = [{"name": "Same month last year", "values": py, "fills": ["#D5DAE8"], "legend_color": "#D5DAE8"},
                {"name": "This year", "values": this, "fills": fills, "edges": edges, "tips": tips, "legend_color": col}]
        if lcm < 12:
            bars[1]["extra_legend"] = ("Needed per month to hit target", "#FDE7B0", "box")
        self.ch_monthly.set_data(E.mon3(res["config"]), bars, {"name": "Phased target", "values": tgt, "color": AMBER},
                                 ylabel=res["config"]["display_unit"])

    def show_status(self, status):
        if not self.bundle:
            return
        sc = self.bundle.res["scorecard"]
        rows = sc[sc["status"] == status].sort_values("oi_gap")
        StatusDialog(self, status, rows, C.Fmt(self.bundle.res["config"])).exec()

    def _fill_overview(self):
        res, st, cfg = self.bundle.res, self.bundle.story, self.bundle.res["config"]
        _drain(self.ov_hero_holder)
        hero = QFrame()
        hero.setObjectName("Hero")
        hl = QVBoxLayout(hero)
        hl.setContentsMargins(26, 20, 26, 22)
        hl.setSpacing(8)
        hl.addWidget(label(f"{cfg['company_name'].upper()}  \u00b7  {st['period'].upper()}", "HeroTitle", wrap=False))
        hl.addWidget(label(st["headline"], "HeroText"))
        self.ov_hero_holder.addWidget(hero)

        _drain(self.ov_kpis)
        h = res["headline"]
        oi, tns = h["oi"], h["tns"]
        f = C.Fmt(cfg)
        done = h["months_left"] == 0
        pace_ok = oi["vs_pace"] >= 0
        kp = [("ORDERS FOR THE YEAR" if done else "ORDERS SO FAR", f"{oi['ytd']:,.1f}", f"{f.p(oi['growth'])} on last year", INDIGO, (oi["growth"] or 0) >= 0),
              ("BILLING FOR THE YEAR" if done else "BILLING SO FAR", f"{tns['ytd']:,.1f}", f"{f.p(tns['growth'])} on last year", TEAL, (tns["growth"] or 0) >= 0),
              ("ORDER GAP TO TARGET" if done else "ORDER GAP AT YEAR END", f"{oi['landing_vs_target']:+,.1f}", (f"actual {oi['ytd']:,.1f} against target {oi['target']:,.0f}" if done else f"expected {oi['landing']:,.0f} against target {oi['target']:,.0f}"), AMBER, oi["landing_vs_target"] >= 0),
              ("BILLING GAP TO TARGET" if done else "BILLING GAP AT YEAR END", f"{tns['landing_vs_target']:+,.1f}", (f"actual {tns['ytd']:,.1f} against target {tns['target']:,.0f}" if done else f"expected {tns['landing']:,.0f} against target {tns['target']:,.0f}"), "#A855F7", tns["landing_vs_target"] >= 0),
              (("ACHIEVED", f"{(oi['ytd'] / oi['target'] * 100) if oi['target'] else 0:.0f}%", "of the yearly order target", "#EC4899", pace_ok) if done else
               ("STILL TO BOOK", f"{max(oi['still_to_go'], 0):,.1f}", f"needs {oi['needed_per_month']:,.1f} a month for the last {h['months_left']} {'month' if h['months_left'] == 1 else 'months'}", "#EC4899", pace_ok))]
        for i, (lab, val, sub, col, ok) in enumerate(kp):
            card = QFrame()
            card.setObjectName("Card")
            lay = QVBoxLayout(card)
            lay.setContentsMargins(16, 12, 16, 14)
            lay.setSpacing(2)
            bar = QFrame()
            bar.setFixedHeight(4)
            bar.setStyleSheet(f"background:{col};border-radius:2px;border:none;")
            lay.addWidget(bar)
            lay.addWidget(label(lab, "CardSub", wrap=False))
            v = label(val, wrap=False)
            is_gap = i in (2, 3)
            neutral_sub = is_gap or (i == 4 and not done)
            v.setStyleSheet(f"font-size:27px;font-weight:800;color:{(GOOD if ok else BAD) if is_gap else NAVY};")
            lay.addWidget(v)
            s = label(sub)
            s.setStyleSheet(f"font-size:11.5px;font-weight:600;color:{'#64748B' if neutral_sub else (GOOD if ok else BAD)};")
            lay.addWidget(s)
            self.ov_kpis.addWidget(card, 0, i)

        _drain(self.ov_chips)
        sc = res["scorecard"]
        for status in ("On track", "Needs attention", "Off track"):
            bg, fg = STATUS_STYLE[status]
            n = int((sc["status"] == status).sum())
            chip = QPushButton(f"{n}  {status.lower()}")
            chip.setCursor(Qt.PointingHandCursor)
            chip.setToolTip("Click to see which product categories")
            chip.setStyleSheet(f"QPushButton{{background:{bg};color:{fg};border-radius:14px;padding:7px 18px;font-weight:700;font-size:13px;border:none;}}"
                               f"QPushButton:hover{{background:{fg};color:white;}}")
            chip.clicked.connect(lambda _=False, s=status: self.show_status(s))
            self.ov_chips.addWidget(chip)
        self.ov_chips.addStretch(1)

        self.tg_oi.setChecked(True)
        self._draw_monthly("oi")
        order = ["On track", "Needs attention", "Off track"]
        self.ch_status.set_data([(s, int((sc["status"] == s).sum()), STATUS_COLOR[s]) for s in order], f"{len(sc)}", "product categories")
        sg = res["segments"].sort_values("oi_gap")
        unit = cfg["display_unit"]
        self.ch_segment.set_data([{"label": r.Segment, "value": r.oi_gap, "color": GOOD if r.oi_gap >= 0 else BAD, "text": f"{r.oi_gap:+,.1f}",
                                   "tip": f"{r.Segment}: lands {r.oi_landing:,.1f} against a target of {r.oi_target:,.1f} ({unit})"} for r in sg.itertuples()],
                                 xlabel=f"Order gap to target ({unit})")
        sgg = res["segments"].sort_values("oi_growth")
        self.ch_segmentg.set_data([{"label": r.Segment, "value": (r.oi_growth or 0) * 100, "color": GOOD if (r.oi_growth or 0) >= 0 else BAD,
                                    "text": f"{(r.oi_growth or 0) * 100:+.1f}%", "tip": f"{r.Segment}: {r.oi_ytd:,.1f} {unit} this year, {r.oi_py:,.1f} last year"}
                                   for r in sgg.itertuples()], xlabel="Orders against the same months last year (%)")

    # ------------------------------------------------------------------ page 4: products
    def _page_categories(self):
        p = Page("Products", "Every category against its target.")
        self.ch_catland = HBarChart(400)
        self.ch_catgrow = HBarChart(400)
        self.card_catland = ChartCard("Where each category finishes against its target", "100% is the target. The number in brackets is the gap.", self.ch_catland)
        p.row(self.card_catland, ChartCard("Growth on the same months last year", "Orders only", self.ch_catgrow))
        self.cat_table = Card("Scorecard", "On track = both orders and billing reach target. Needs attention = within 5%. Off track = further away.")
        p.add(self.cat_table)
        self.seg_table = Card("By segment")
        p.add(self.seg_table)
        p.body.addStretch(1)
        return p

    def _fill_categories(self):
        res = self.bundle.res
        f = C.Fmt(res["config"])
        done = res["headline"]["months_left"] == 0
        self.card_catland.findChild(QLabel, "CardTitle").setText("Where each category finishes against its target" if done else "Where each category will finish against its target")
        sc = res["scorecard"].copy()
        sc["ratio"] = sc["oi_landing"] / sc["oi_target"].replace(0, float("nan"))
        s1 = sc.sort_values("ratio", ascending=False)
        self.ch_catland.set_data([{"label": f"{r.Category}  \u00b7  {r.Segment}", "value": r.ratio * 100, "color": STATUS_COLOR.get(r.status, SLATE),
                                   "text": f"{r.ratio * 100:.0f}%  ({r.oi_gap:+,.1f})",
                                   "tip": f"{r.Category}: lands {r.oi_landing:,.1f} against a target of {r.oi_target:,.1f}. {r.status}."}
                                  for r in s1.itertuples() if r.ratio == r.ratio],
                                 base=100, band=(95, 100, AMBER), xlabel="Order landing as % of target",
                                 legend=[("On track", GOOD, "box"), ("Needs attention", AMBER, "box"), ("Off track", BAD, "box")])
        s2 = res["scorecard"].sort_values("oi_growth", ascending=False)
        self.ch_catgrow.set_data([{"label": r.Category, "value": (r.oi_growth or 0) * 100, "color": GOOD if (r.oi_growth or 0) >= 0 else BAD,
                                   "text": f"{(r.oi_growth or 0) * 100:+.1f}%", "tip": f"{r.Category}: {r.oi_ytd:,.1f} this year, {r.oi_py:,.1f} last year"}
                                  for r in s2.itertuples()], xlabel="Orders against the same months last year (%)")
        sc = res["scorecard"]
        order = {s: i for i, s in enumerate(res["segments"]["Segment"])}
        sc = sc.assign(_o=sc["Segment"].map(order)).sort_values(["_o", "oi_gap"])
        rows = [[r.Segment, r.Category, f"{r.oi_ytd:,.1f}", f.p(r.oi_growth), f"{r.oi_target:,.0f}", f"{r.oi_landing:,.0f}",
                 f"{r.oi_gap:+,.1f}", f"{r.tns_gap:+,.1f}", r.status] for r in sc.itertuples()]
        _clear_after(self.cat_table.lay, 2)
        self.cat_table.lay.addWidget(make_table(["Segment", "Category", "Orders", "vs last year", "Order target", "Order landing",
                                                  "Order gap", "Billing gap", "Status"], rows,
                                                 ["l", "l", "r", "r", "r", "r", "r", "r", "c"], status_cols=(8,), signed_cols=(3, 6, 7)))
        sg = res["segments"]
        rows = [[r.Segment, f"{r.oi_ytd:,.1f}", f.p(r.oi_growth), f"{r.oi_target:,.0f}", f"{r.oi_landing:,.0f}", f"{r.oi_gap:+,.1f}",
                 f"{r.tns_gap:+,.1f}", r.status] for r in sg.itertuples()]
        _clear_after(self.seg_table.lay, 1)
        self.seg_table.lay.addWidget(make_table(["Segment", "Orders", "vs last year", "Order target", "Order landing", "Order gap", "Billing gap", "Status"],
                                                rows, ["l", "r", "r", "r", "r", "r", "r", "c"], status_cols=(7,), signed_cols=(2, 5, 6)))

    # ------------------------------------------------------------------ page 5: regions
    def _page_regions(self):
        p = Page("Regions and channels", "Who is growing, who is not, and where the change comes from.")
        self.ch_reg = HBarChart(300)
        self.ch_heat = HeatChart(300)
        p.row(ChartCard("Change in orders by region", "Against the same months last year", self.ch_reg),
              ChartCard("Where the change comes from", "Region by segment. Green grew, red shrank.", self.ch_heat))
        self.ch_chan = HBarChart(260)
        self.mov_card = Card("Biggest movements", "The region and category combinations that changed the most")
        p.row(ChartCard("Sales channels", "Orders against the same months last year", self.ch_chan), self.mov_card)
        p.body.addStretch(1)
        return p

    def _fill_regions(self):
        res = self.bundle.res
        unit = res["config"]["display_unit"]
        r = res["regions"].sort_values("oi_change", ascending=False)
        self.ch_reg.set_data([{"label": x.Region, "value": x.oi_change, "color": GOOD if x.oi_change >= 0 else BAD,
                               "text": f"{x.oi_change:+,.1f}  ({x.oi_growth * 100:+.0f}%)",
                               "tip": f"{x.Region}: {x.oi_ytd:,.1f} this year, {x.oi_py:,.1f} last year ({unit})"} for x in r.itertuples()],
                             xlabel=f"Change in orders ({unit})")
        rs = res["region_segment"]
        self.ch_heat.set_data([str(i) for i in rs.index], [str(c) for c in rs.columns], rs.values.tolist())
        c = res["channels"].sort_values("oi_growth", ascending=False)
        self.ch_chan.set_data([{"label": x.Channel, "value": (x.oi_growth or 0) * 100, "color": GOOD if (x.oi_growth or 0) >= 0 else BAD,
                                "text": f"{(x.oi_growth or 0) * 100:+.1f}%  ({x.oi_change:+,.1f})",
                                "tip": f"{x.Channel}: {x.oi_ytd:,.1f} this year, {x.oi_py:,.1f} last year ({unit})"} for x in c.itertuples()],
                              xlabel="Orders against last year (%)")
        mv = res["movers"].copy()
        mv = mv.reindex(mv["change"].abs().sort_values(ascending=False).index).head(8)
        rows = [[x.Region, x.Category, f"{x.before:,.1f}", f"{x.now:,.1f}", f"{x.change:+,.1f}"] for x in mv.itertuples()]
        _clear_after(self.mov_card.lay, 2)
        self.mov_card.lay.addWidget(make_table(["Region", "Category", "Last year", "This year", "Change"], rows, ["l", "l", "r", "r", "r"], signed_cols=(4,)))

    # ------------------------------------------------------------------ page 6: sales team
    def _page_sales(self):
        p = Page("Sales team", "Each person's orders against their yearly target.")
        self.ch_pace = HBarChart(300)
        self.ch_sland = HBarChart(300)
        self.card_pace = ChartCard("Progress against the yearly target", "The dashed line is where everyone should be by now", self.ch_pace)
        self.card_sland = ChartCard("Where each person's year lands", "As a share of their yearly target", self.ch_sland)
        p.row(self.card_pace, self.card_sland)
        self.sales_card = Card("The detail")
        p.add(self.sales_card)
        p.body.addStretch(1)
        return p

    def _fill_sales(self):
        res = self.bundle.res
        done = res["headline"]["months_left"] == 0
        s = res["sales"]
        t = s[s["pace"] != "No target"]
        legend = [("Ahead of pace", GOOD, "box"), ("Near pace", AMBER, "box"), ("Behind pace", BAD, "box")]
        self.card_pace.setVisible(not done)
        exp = res["expected_pace"] * 100
        tp = t.sort_values("achieved_pct", ascending=False)
        self.ch_pace.set_data([{"label": r["Sales Person"], "value": r["achieved_pct"] * 100, "color": STATUS_COLOR[r["pace"]], "text": f"{r['achieved_pct'] * 100:.0f}%",
                                "tip": f"{r['Sales Person']}: {r['oi_ytd']:,.1f} so far against a yearly target of {r['target_total']:,.0f}"} for _, r in tp.iterrows()],
                              refs=[(exp, NAVY, f"expected by now: {exp:.0f}%")], xlabel="Orders so far as % of the yearly target", legend=legend)
        tl = t.sort_values("landing_pct_target", ascending=False)
        self.card_sland.findChild(QLabel, "CardTitle").setText("How each person did against the yearly target" if done else "Where each person's year lands")
        self.ch_sland.set_data([{"label": r["Sales Person"], "value": r["landing_pct_target"] * 100, "color": STATUS_COLOR[r["pace"]],
                                 "text": f"{r['landing_pct_target'] * 100:.0f}%",
                                 "tip": f"{r['Sales Person']}: {r['landing_pct_target'] * 100:.0f}% of a yearly target of {r['target_total']:,.0f}"} for _, r in tl.iterrows()],
                               refs=[(100, NAVY, "target")], xlabel="% of the yearly target", legend=legend)
        f = C.Fmt(res["config"])
        s = s.sort_values("achieved_pct", ascending=False)
        rows = [[r["Sales Person"], f"{r['oi_ytd']:,.1f}", f.p(r["oi_growth"]), f"{r['target_total']:,.0f}", f"{r['achieved_pct'] * 100:.0f}%",
                 f"{r['landing_pct_target'] * 100:.0f}%", f"{r['needed_per_month']:,.1f}", f"{r['customers']}", r["pace"]] for _, r in s.iterrows()]
        _clear_after(self.sales_card.lay, 1)
        heads = ["Sales person", "Orders", "vs last year", "Yearly target", "Achieved", "Year lands at", "Needs / month", "Customers", "Pace"]
        if done:
            keep = [0, 1, 2, 3, 4, 7, 8]
            heads = [heads[i] for i in keep]
            rows = [[r[i] for i in keep] for r in rows]
            self.sales_card.lay.addWidget(make_table(heads, rows, ["l", "r", "r", "r", "r", "r", "c"], status_cols=(6,), signed_cols=(2,)))
        else:
            self.sales_card.lay.addWidget(make_table(heads, rows, ["l", "r", "r", "r", "r", "r", "r", "r", "c"], status_cols=(8,), signed_cols=(2,)))

    # ------------------------------------------------------------------ page 7: customers
    def _page_customers(self):
        p = Page("Customers", "How concentrated the business is, how the key client is doing, and who has gone quiet.")
        self.cust_stats = QHBoxLayout()
        self.cust_stats.setSpacing(14)
        p.body.addLayout(self.cust_stats)
        self.ch_par = BarLineChart(340)
        self.ch_key = ShareChart(340)
        p.row(ChartCard("Top customer groups", "Bars: orders so far. Line: running share of all orders.", self.ch_par),
              ChartCard("The key client's share of orders", "Does one customer carry too much?", self.ch_key), stretch=[3, 2])
        self.ch_ar = DumbbellChart(320)
        self.ar_card = Card("At-risk accounts", "Ordered well last year and are now down sharply, or have stopped")
        p.row(ChartCard("Customers who have gone quiet", "Same months last year against this year", self.ch_ar), self.ar_card)
        p.body.addStretch(1)
        return p

    def _fill_customers(self):
        res = self.bundle.res
        cfg = res["config"]
        g = res["groups"].head(10)
        key = cfg.get("key_client_name")
        n = len(g)
        self.ch_par.set_data(list(g["Group"]), [{"name": "Orders so far", "values": [float(v) for v in g["oi_ytd"]],
                                                 "fills": [AMBER if x == key else INDIGO for x in g["Group"]], "legend_color": INDIGO}],
                             {"name": "Running share of orders", "values": [float(v) * 100 for v in g["cum_share"]], "color": NAVY},
                             secondary=True, rot=True)
        kc = res["key_client"]
        if kc.get("found"):
            self.ch_key.set_data([("Last year", kc["oi_share_py"] * 100), ("This year", kc["oi_share"] * 100)], kc["name"])
        else:
            self.ch_key.set_data([], "")
        ar = res["at_risk"]
        self.ch_ar.set_data([(r["Group"], float(r["oi_py"]), float(r["oi_ytd"])) for _, r in ar.head(8).iterrows()], "Same months last year", "This year")
        conc = res["concentration"]
        _drain(self.cust_stats)
        items = [("TOP CUSTOMER GROUP", f"{conc['top1'] * 100:.0f}%", "of all orders"), ("TOP 5 GROUPS", f"{conc['top5'] * 100:.0f}%", "of all orders"),
                 ("GROUPS MAKING 80%", f"{conc['groups_for_80pct']}", f"out of {conc['n_groups']} groups")]
        if kc.get("found"):
            items.append((f"WITHOUT {kc['name'].upper()}", C.Fmt.p(kc["oi_rest_growth"]), "orders vs last year"))
        for lab, val, sub in items:
            card = QFrame()
            card.setObjectName("Card")
            lay = QVBoxLayout(card)
            lay.setContentsMargins(16, 12, 16, 14)
            lay.setSpacing(2)
            lay.addWidget(label(lab, "CardSub", wrap=False))
            v = label(val, wrap=False)
            v.setStyleSheet(f"font-size:26px;font-weight:800;color:{NAVY};")
            lay.addWidget(v)
            lay.addWidget(label(sub, "CardSub"))
            self.cust_stats.addWidget(card)
        _clear_after(self.ar_card.lay, 2)
        if len(ar):
            rows = [[r["Group"], r["owner"], f"{r['oi_py']:,.1f}", f"{r['oi_ytd']:,.1f}", r["status"]] for _, r in ar.iterrows()]
            self.ar_card.lay.addWidget(make_table(["Group", "Owner", "Last yr", "This yr", "Status"], rows, ["l", "l", "r", "r", "l"]))
        else:
            self.ar_card.lay.addWidget(label("No customer group has stalled. Nothing to chase.", "Good"))

    # ------------------------------------------------------------------ page 8: checks
    def _page_checks(self):
        p = Page("Data checks", "The app tests the file before you trust a number. It reports problems and never changes your data.")
        self.assume_card = Card("What the app assumed")
        p.add(self.assume_card)
        self.check_card = Card("The checks")
        p.add(self.check_card)
        p.body.addStretch(1)
        return p

    def _fill_checks(self):
        b = self.bundle
        _clear_after(self.assume_card.lay, 1)
        if b.assumptions:
            for a in b.assumptions:
                self.assume_card.lay.addWidget(label("\u2022  " + a))
        else:
            self.assume_card.lay.addWidget(label("Nothing was assumed. Every setting came from you or your settings file.", "Good"))
        _clear_after(self.check_card.lay, 1)
        flagged = sum(1 for c in b.checks if c["level"] in ("warn", "fail"))
        notes = sum(1 for c in b.checks if c["level"] == "info")
        self.check_card.lay.addWidget(label(f"{len(b.checks) - flagged} of {len(b.checks)} checks passed. " + (f"{flagged} need a look." if flagged else ("Nothing to fix." + (f" {notes} note{'s' if notes != 1 else ''} to read." if notes else ""))),
                                            "Warn" if flagged else "Good"))
        names = {"ok": "OK", "info": "NOTE", "warn": "CHECK", "fail": "FIX"}
        for c in b.checks:
            row = QHBoxLayout()
            row.setSpacing(12)
            bg, fg = STATUS_STYLE.get(c["level"], STATUS_STYLE["info"])
            pill = label(names.get(c["level"], c["level"]), wrap=False, align=Qt.AlignCenter)
            pill.setFixedWidth(64)
            pill.setStyleSheet(f"background:{bg};color:{fg};border-radius:10px;padding:3px 0;font-weight:800;font-size:11px;")
            row.addWidget(pill, 0, Qt.AlignTop)
            txt = label(f"<b>{_html.escape(c['check'])}</b><br><span style='color:#64748B'>{_html.escape(c['detail'])}</span>")
            txt.setTextFormat(Qt.RichText)
            row.addWidget(txt, 1)
            self.check_card.lay.addLayout(row)

    # ------------------------------------------------------------------ page 9: management deck
    def _page_share(self):
        p = Page("Management deck", "Make the management deck and the Excel report from the numbers you just analysed.")
        deck = Card("Management deck", "Ten slides with real PowerPoint charts. Titles are written from your numbers.")
        self.deck_btn = QPushButton("Generate the deck")
        self.deck_btn.setObjectName("Primary")
        self.deck_btn.clicked.connect(self.make_deck)
        self.deck_open = QPushButton("Open the deck")
        self.deck_open.setObjectName("Ghost")
        self.deck_open.clicked.connect(lambda: self._open(self.deck_path))
        self.deck_open.hide()
        r = QHBoxLayout()
        r.addWidget(self.deck_btn)
        r.addWidget(self.deck_open)
        r.addStretch(1)
        deck.lay.addLayout(r)
        self.deck_msg = label("")
        self.deck_msg.hide()
        deck.lay.addWidget(self.deck_msg)
        p.add(deck)
        x_card = Card("Excel report", "The same numbers in tables you can sort and filter.")
        self.xl_btn = QPushButton("Save the Excel report")
        self.xl_btn.setObjectName("Primary")
        self.xl_btn.clicked.connect(self.save_excel)
        self.fold_btn = QPushButton("Open the reports folder")
        self.fold_btn.setObjectName("Ghost")
        self.fold_btn.clicked.connect(lambda: self._open(self.outdir))
        rx = QHBoxLayout()
        rx.addWidget(self.xl_btn)
        rx.addWidget(self.fold_btn)
        rx.addStretch(1)
        x_card.lay.addLayout(rx)
        self.xl_msg = label("")
        self.xl_msg.hide()
        x_card.lay.addWidget(self.xl_msg)
        p.add(x_card)
        p.body.addStretch(1)
        return p

    def _show(self, lbl, text, kind="Good"):
        lbl.setText(text)
        lbl.setObjectName(kind)
        lbl.style().unpolish(lbl)
        lbl.style().polish(lbl)
        lbl.show()

    def _open(self, path):
        if path and os.path.exists(path):
            QDesktopServices.openUrl(QUrl.fromLocalFile(path))

    def make_deck(self):
        if not self.bundle:
            return
        self.deck_btn.setEnabled(False)
        self.deck_btn.setText("Building the deck...")
        path = os.path.join(self.outdir, "management_deck.pptx")
        res, story = self.bundle.res, self.bundle.story
        self.worker = Worker(lambda: DB.build_deck(res, story, path))

        def ok(p):
            self.deck_path = p
            self.deck_btn.setEnabled(True)
            self.deck_btn.setText("Generate the deck again")
            self.deck_open.show()
            self._show(self.deck_msg, f"Done. Saved as {os.path.basename(p)} ({os.path.getsize(p) / 1024:.0f} KB) in the reports folder.")

        def bad(msg):
            self.deck_btn.setEnabled(True)
            self.deck_btn.setText("Generate the deck")
            self._show(self.deck_msg, f"Could not build the deck: {msg}", "Warn")
        self.worker.done.connect(ok)
        self.worker.failed.connect(bad)
        self.worker.start()

    def save_excel(self):
        if not self.bundle:
            return
        b = self.bundle
        path = os.path.join(self.outdir, "report.xlsx")
        try:
            X.write_workbook(b.res, b.story, b.checks, b.assumptions, path)
            self._show(self.xl_msg, f"Saved as report.xlsx in the reports folder ({os.path.getsize(path) / 1024:.0f} KB).")
            self._open(path)
        except PermissionError:
            self._show(self.xl_msg, "Could not save: report.xlsx is open in Excel. Close it and try again.", "Warn")
        except Exception as e:
            self._show(self.xl_msg, f"Could not save: {e}", "Warn")

    # ------------------------------------------------------------------ render everything after analysis
    def _render_all(self):
        self._fill_overview()
        self._fill_categories()
        self._fill_regions()
        self._fill_sales()
        self._fill_customers()
        self._fill_checks()
        self.deck_open.hide()
        self.deck_msg.hide()
        self.xl_msg.hide()
        self.deck_btn.setText("Generate the deck")


def _clear_after(layout, keep):
    while layout.count() > keep:
        it = layout.takeAt(layout.count() - 1)
        if it.widget():
            it.widget().deleteLater()
        elif it.layout():
            _drain(it.layout())
            it.layout().deleteLater()


def _plain_spins(win):
    from PySide6.QtWidgets import QAbstractSpinBox
    for sb in win.findChildren(QAbstractSpinBox):
        sb.setButtonSymbols(QAbstractSpinBox.NoButtons)


def _light_palette():
    """Always use light colours, even when Windows is set to dark mode."""
    from PySide6.QtGui import QPalette
    pal = QPalette()
    for role, col in ((QPalette.Window, "#F3F6FC"), (QPalette.WindowText, "#1E293B"), (QPalette.Base, "#FFFFFF"),
                      (QPalette.AlternateBase, "#F8FAFF"), (QPalette.Text, "#1E293B"), (QPalette.Button, "#FFFFFF"),
                      (QPalette.ButtonText, "#1E293B"), (QPalette.ToolTipBase, "#FFFFFF"), (QPalette.ToolTipText, "#1E293B"),
                      (QPalette.PlaceholderText, "#94A3B8"), (QPalette.Highlight, "#4F46E5"), (QPalette.HighlightedText, "#FFFFFF")):
        pal.setColor(role, QColor(col))
    return pal


def launch(outdir=None, config_path=None):
    app = QApplication.instance() or QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setPalette(_light_palette())
    app.setStyleSheet(QSS)
    win = Studio(outdir, config_path)
    _plain_spins(win)
    win.show()
    return app, win


def _watch_for_freeze():
    """If the window stops answering for 25 seconds, write where it is stuck into crash_log.txt."""
    import faulthandler
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "crash_log.txt")
    try:
        fh = open(path, "a")
    except OSError:
        return None
    def beat():
        faulthandler.dump_traceback_later(25, repeat=False, file=fh)    # cancelled and re-armed every second
    t = QTimer()
    t.timeout.connect(beat)
    t.start(1000)
    beat()
    return t


def main(ready_file=None):
    app, win = launch()
    win._beat = _watch_for_freeze()
    if ready_file:                                   # tells the launcher the window is up, so it stops watching
        from PySide6.QtCore import QTimer
        def _flag():
            try:
                open(ready_file, "w").write("ok")
            except OSError:
                pass
        QTimer.singleShot(300, _flag)
    sys.exit(app.exec())
