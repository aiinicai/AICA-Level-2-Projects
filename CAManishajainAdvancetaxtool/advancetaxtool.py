# -*- coding: utf-8 -*-
"""
Advancetax pro
==============
Advance tax calculator for Individuals and Partnership Firms.

* Single file, ready to run in IDLE (Run > Run Module) or from the command line.
* On the first run (as a .py script) the required library (PyQt5) is installed
  automatically. This step is skipped when running as a PyInstaller .exe.

Inputs  : assessee type, assessment year, estimated total income (with optional
          special-rate capital gains), TDS, TCS and advance tax already paid.
Outputs : tax as per slab rates, surcharge, cess, net advance tax liability and
          the instalment-wise amount payable (15% / 45% / 75% / 100%).

DISCLAIMER: This tool gives an estimate for professional use. Rates are held in
the constants near the top of this file; verify them against the current
Finance Act and the Income Tax Department's published text before relying on
any figure.
"""

# --------------------------------------------------------------------------
# 1. First-run library installer (skipped inside a PyInstaller .exe)
# --------------------------------------------------------------------------
import sys
import os
import subprocess
import importlib

REQUIRED_LIBRARIES = [("PyQt5", "PyQt5")]  # (import name, pip name)


def _ensure_libraries():
    """Install missing libraries once, when running as a plain .py script."""
    if getattr(sys, "frozen", False):          # PyInstaller .exe -> skip
        return
    missing = []
    for module_name, pip_name in REQUIRED_LIBRARIES:
        try:
            importlib.import_module(module_name)
        except ImportError:
            missing.append(pip_name)
    if not missing:
        return
    print("Advancetax pro: first run - installing required libraries:", ", ".join(missing))
    try:
        subprocess.check_call([sys.executable, "-m", "pip", "install", "--upgrade"] + missing)
        marker = os.path.join(os.path.expanduser("~"), ".advancetax_pro_ready")
        with open(marker, "w") as fh:
            fh.write("libraries installed")
        importlib.invalidate_caches()
        print("Installation complete.")
    except Exception as exc:                    # noqa: BLE001
        print("Automatic installation failed:", exc)
        print("Please run:  pip install " + " ".join(missing))
        sys.exit(1)


_ensure_libraries()

# --------------------------------------------------------------------------
# 2. Imports
# --------------------------------------------------------------------------
import csv
import math
from datetime import date

from PyQt5.QtCore import Qt, QRegExp
from PyQt5.QtGui import QFont, QRegExpValidator, QTextDocument, QColor
from PyQt5.QtPrintSupport import QPrinter
from PyQt5.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QFormLayout,
    QGroupBox, QLabel, QLineEdit, QComboBox, QCheckBox, QPushButton, QTabWidget,
    QTableWidget, QTableWidgetItem, QHeaderView, QMessageBox, QFileDialog,
    QFrame, QTextBrowser, QAbstractItemView, QSizePolicy, QScrollArea,
)

APP_NAME = "Advancetax pro"
APP_VERSION = "1.0"

# --------------------------------------------------------------------------
# 3. Rates and rules (edit here when the Finance Act changes)
# --------------------------------------------------------------------------
INF = float("inf")

# Individual - new regime (default): (upper limit of slab, rate)
NEW_SLABS = [
    (400000, 0.00), (800000, 0.05), (1200000, 0.10), (1600000, 0.15),
    (2000000, 0.20), (2400000, 0.25), (INF, 0.30),
]

# Individual - old regime, by age category
OLD_SLABS = {
    "below60": [(250000, 0.00), (500000, 0.05), (1000000, 0.20), (INF, 0.30)],
    "60to79":  [(300000, 0.00), (500000, 0.05), (1000000, 0.20), (INF, 0.30)],
    "80plus":  [(500000, 0.00), (1000000, 0.20), (INF, 0.30)],
}

FIRM_RATE = 0.30                 # partnership firm: flat rate on total income

# Surcharge bands: (income above which the rate applies, rate)
SURCHARGE_IND_NEW = [(5000000, 0.10), (10000000, 0.15), (20000000, 0.25)]
SURCHARGE_IND_OLD = SURCHARGE_IND_NEW + [(50000000, 0.37)]
SURCHARGE_FIRM = [(10000000, 0.12)]
SURCHARGE_CAP_SPECIAL = 0.15     # cap on surcharge for special-rate capital gains

CESS_RATE = 0.04                 # health and education cess
STCG_RATE = 0.20                 # short-term gain, listed equity (STT paid)
LTCG_RATE = 0.125                # long-term gain, listed equity (after Rs 1.25 lakh exemption)

REBATE_NEW_LIMIT = 1200000       # rebate for resident individual, new regime
REBATE_NEW_MAX = 60000
REBATE_OLD_LIMIT = 500000        # rebate for resident individual, old regime
REBATE_OLD_MAX = 12500

ADVANCE_TAX_THRESHOLD = 10000    # advance tax applies if net liability >= this

# Assessment years supported (due dates and governing Act)
YEAR_CONFIG = {
    "AY 2027-28  (FY 2026-27)": {
        "fy": "FY 2026-27",
        "act": "Income-tax Act, 2025",
        "adv_sections": "sections 403-408",
        "interest": "sections 424 and 425 of the Income-tax Act, 2025",
        "due": [date(2026, 6, 15), date(2026, 9, 15), date(2026, 12, 15), date(2027, 3, 15)],
    },
    "AY 2026-27  (FY 2025-26)": {
        "fy": "FY 2025-26",
        "act": "Income-tax Act, 1961",
        "adv_sections": "sections 207-211",
        "interest": "sections 234B and 234C of the Income-tax Act, 1961",
        "due": [date(2025, 6, 15), date(2025, 9, 15), date(2025, 12, 15), date(2026, 3, 15)],
    },
}

STANDARD_PCT = [0.15, 0.45, 0.75, 1.00]
PRESUMPTIVE_PCT = [0.00, 0.00, 0.00, 1.00]
INSTALMENT_NAMES = ["First", "Second", "Third", "Fourth"]

# --------------------------------------------------------------------------
# 4. Helper functions
# --------------------------------------------------------------------------


def round_ten(value):
    """Round to the nearest multiple of 10 (5 or more rounds up)."""
    return int(math.floor(value / 10.0 + 0.5)) * 10


def indian_group(number):
    """Group an integer string in the Indian system (12,34,567)."""
    negative = number < 0
    digits = str(abs(int(round(number))))
    if len(digits) > 3:
        head, tail = digits[:-3], digits[-3:]
        parts = []
        while len(head) > 2:
            parts.insert(0, head[-2:])
            head = head[:-2]
        if head:
            parts.insert(0, head)
        digits = ",".join(parts + [tail])
    return ("-" if negative else "") + digits


def money(value):
    return "\u20b9 " + indian_group(value)


def plain_amount(value):
    if abs(value - round(value)) < 0.005:
        return indian_group(value)
    whole = int(value)
    paise = int(round((value - whole) * 100))
    return indian_group(whole) + ".%02d" % paise


def parse_amount(text):
    cleaned = text.replace("\u20b9", "").replace(",", "").strip()
    if cleaned == "":
        return 0.0
    value = float(cleaned)
    if value < 0:
        raise ValueError("negative")
    return value


def pct_text(rate):
    text = ("%.2f" % (rate * 100)).rstrip("0").rstrip(".")
    return text + "%"


# --------------------------------------------------------------------------
# 5. Tax engine
# --------------------------------------------------------------------------


def slab_tax(income, slabs):
    """Return (tax, rows) where rows = (lower, upper, rate, amount, tax)."""
    tax = 0.0
    previous = 0.0
    rows = []
    for limit, rate in slabs:
        if income <= previous:
            break
        portion = min(income, limit) - previous
        slab_amount = portion * rate
        rows.append((previous, limit, rate, portion, slab_amount))
        tax += slab_amount
        previous = limit
    return tax, rows


def surcharge_bands(params):
    if params["status"] == "firm":
        return SURCHARGE_FIRM
    return SURCHARGE_IND_NEW if params["regime"] == "new" else SURCHARGE_IND_OLD


def get_slabs(params):
    if params["status"] == "firm":
        return [(INF, FIRM_RATE)]
    if params["regime"] == "new":
        return NEW_SLABS
    return OLD_SLABS[params["age"]]


def _core(params, normal, stcg, ltcg):
    """Tax before marginal relief and cess."""
    is_individual = params["status"] == "individual"
    resident = params["resident"]
    total = normal + stcg + ltcg
    slabs = get_slabs(params)

    # Basic exemption shortfall of a resident individual is adjusted against
    # special-rate capital gains (higher-rate STCG first).
    stcg_taxable, ltcg_taxable = stcg, ltcg
    adjusted = 0.0
    if is_individual and resident and slabs[0][1] == 0:
        shortfall = max(0.0, slabs[0][0] - normal)
        use = min(shortfall, stcg_taxable)
        stcg_taxable -= use
        shortfall -= use
        use2 = min(shortfall, ltcg_taxable)
        ltcg_taxable -= use2
        adjusted = use + use2

    tax_normal, slab_rows = slab_tax(normal, slabs)
    tax_stcg = stcg_taxable * STCG_RATE
    tax_ltcg = ltcg_taxable * LTCG_RATE

    # Rebate for resident individuals (on tax on normal income only)
    rebate = 0.0
    if is_individual and resident:
        if params["regime"] == "new":
            if total <= REBATE_NEW_LIMIT:
                rebate = min(tax_normal, REBATE_NEW_MAX)
            else:
                excess = total - REBATE_NEW_LIMIT
                rebate = max(0.0, min(tax_normal, tax_normal - excess))
        else:
            if total <= REBATE_OLD_LIMIT:
                rebate = min(tax_normal, REBATE_OLD_MAX)

    net_normal = tax_normal - rebate
    base = net_normal + tax_stcg + tax_ltcg

    rate = 0.0
    for threshold, band_rate in surcharge_bands(params):
        if total > threshold:
            rate = band_rate
    surcharge = rate * net_normal + min(rate, SURCHARGE_CAP_SPECIAL) * (tax_stcg + tax_ltcg)

    return {
        "total": total, "normal": normal, "stcg": stcg, "ltcg": ltcg,
        "adjusted": adjusted, "slab_rows": slab_rows,
        "tax_normal": tax_normal, "rebate": rebate,
        "tax_stcg": tax_stcg, "tax_ltcg": tax_ltcg,
        "base": base, "sur_rate": rate, "surcharge": surcharge,
    }


def compute_tax(params, total_income, stcg, ltcg):
    """Full tax computation including marginal relief, cess and rounding."""
    normal = total_income - stcg - ltcg
    core = _core(params, normal, stcg, ltcg)

    # Marginal relief on surcharge
    relief = 0.0
    threshold = None
    for t, _rate in surcharge_bands(params):
        if core["total"] > t:
            threshold = t
    if threshold is not None:
        excess = core["total"] - threshold
        n2 = max(0.0, normal - excess)
        remaining = excess - (normal - n2)
        s2 = max(0.0, stcg - remaining)
        remaining -= (stcg - s2)
        l2 = max(0.0, ltcg - remaining)
        at_threshold = _core(params, n2, s2, l2)
        limit = at_threshold["base"] + at_threshold["surcharge"] + excess
        relief = max(0.0, core["base"] + core["surcharge"] - limit)

    before_cess = core["base"] + core["surcharge"] - relief
    cess = before_cess * CESS_RATE
    raw_total = before_cess + cess
    total_tax = round_ten(raw_total)

    core.update({
        "relief": relief, "before_cess": before_cess, "cess": cess,
        "raw_total": raw_total, "rounding": total_tax - raw_total,
        "total_tax": total_tax,
    })
    return core


def build_schedule(total_tax, tds, tcs, paid, due_dates, presumptive, exempt_senior, today):
    """Instalment-wise advance tax table."""
    net = max(0.0, total_tax - tds - tcs)
    liable = (net >= ADVANCE_TAX_THRESHOLD) and not exempt_senior
    percentages = PRESUMPTIVE_PCT if presumptive else STANDARD_PCT
    rows = []
    for index in range(4):
        pct = percentages[index] if liable else 0.0
        cumulative = round(net * pct) if liable else 0
        amount = max(0, cumulative - paid) if liable else 0
        due = due_dates[index]
        if not liable:
            status = "Not applicable"
        elif pct == 0.0:
            status = "No instalment (single payment by 15 March)"
        elif amount <= 0:
            status = "Covered by payments made"
        elif due < today:
            status = "Overdue - pay immediately; interest may apply"
        else:
            days = (due - today).days
            status = "Due today" if days == 0 else "Upcoming - %d day(s) left" % days
        rows.append({
            "name": INSTALMENT_NAMES[index], "due": due, "pct": pct,
            "cumulative": cumulative, "paid": paid if liable else 0,
            "amount": amount, "status": status,
        })
    return {
        "net": net, "liable": liable, "rows": rows,
        "balance": max(0.0, net - paid), "excess": max(0.0, paid - net),
    }


# --------------------------------------------------------------------------
# 6. Styling
# --------------------------------------------------------------------------
BLUE_DARK = "#0D47A1"
BLUE = "#1565C0"
BLUE_LIGHT = "#E3F2FD"
BLUE_PALE = "#F4F9FF"
RED = "#D32F2F"
RED_LIGHT = "#FDECEA"
TEXT = "#1F2937"

STYLE_SHEET = """
QMainWindow, QWidget#central { background: #FFFFFF; }
QWidget { font-family: 'Segoe UI', 'Calibri', Arial; font-size: 10pt; color: #1F2937; }
QFrame#header { background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                 stop:0 #0D47A1, stop:1 #1E88E5); border: none; }
QLabel#title { color: #FFFFFF; font-size: 24pt; font-weight: 700; }
QLabel#subtitle { color: #DCEBFF; font-size: 10.5pt; }
QFrame#accent { background: #D32F2F; border: none; }
QGroupBox { background: #F4F9FF; border: 1px solid #BBDEFB; border-radius: 8px;
            margin-top: 14px; padding: 12px 10px 8px 10px; font-weight: 600; }
QGroupBox::title { subcontrol-origin: margin; left: 12px; padding: 0 6px;
                   color: #0D47A1; background: #FFFFFF; border-radius: 4px; }
QLineEdit, QComboBox { background: #FFFFFF; border: 1px solid #90CAF9; border-radius: 5px;
                       padding: 5px 8px; min-height: 22px; }
QLineEdit:focus, QComboBox:focus { border: 2px solid #1565C0; }
QLineEdit:disabled, QComboBox:disabled { background: #EEF2F6; color: #8A94A0; }
QComboBox QAbstractItemView { background: #FFFFFF; selection-background-color: #1565C0;
                              selection-color: #FFFFFF; }
QCheckBox { spacing: 8px; }
QCheckBox::indicator { width: 16px; height: 16px; border: 1px solid #1565C0;
                       border-radius: 3px; background: #FFFFFF; }
QCheckBox::indicator:checked { background: #1565C0; }
QPushButton { border-radius: 6px; padding: 8px 16px; font-weight: 600; }
QPushButton#primary { background: #1565C0; color: #FFFFFF; border: none; }
QPushButton#primary:hover { background: #0D47A1; }
QPushButton#danger { background: #FFFFFF; color: #D32F2F; border: 2px solid #D32F2F; }
QPushButton#danger:hover { background: #D32F2F; color: #FFFFFF; }
QPushButton#secondary { background: #FFFFFF; color: #1565C0; border: 2px solid #1565C0; }
QPushButton#secondary:hover { background: #E3F2FD; }
QPushButton:disabled { background: #E5E7EB; color: #9CA3AF; border: none; }
QTabWidget::pane { border: 1px solid #BBDEFB; border-radius: 6px; background: #FFFFFF; top: -1px; }
QTabBar::tab { background: #E3F2FD; color: #0D47A1; padding: 8px 12px; margin-right: 3px;
               border-top-left-radius: 6px; border-top-right-radius: 6px; font-weight: 600; }
QTabBar::tab:selected { background: #1565C0; color: #FFFFFF; }
QTabBar::tab:hover:!selected { background: #BBDEFB; }
QTableWidget { background: #FFFFFF; alternate-background-color: #F4F9FF;
               gridline-color: #D6E8FA; border: 1px solid #BBDEFB; }
QHeaderView::section { background: #1565C0; color: #FFFFFF; padding: 6px; border: none;
                       border-right: 1px solid #0D47A1; font-weight: 600; }
QTextBrowser { background: #FFFFFF; border: none; }
QLabel#cardTitle { color: #4B5563; font-size: 9pt; font-weight: 600; }
QLabel#cardValue { font-size: 17pt; font-weight: 700; }
QFrame#cardBlue { background: #FFFFFF; border: 1px solid #BBDEFB; border-left: 6px solid #1565C0;
                  border-radius: 8px; }
QFrame#cardRed { background: #FFFFFF; border: 1px solid #F5C2C0; border-left: 6px solid #D32F2F;
                 border-radius: 8px; }
QLabel#statusInfo { background: #E3F2FD; color: #0D47A1; border: 1px solid #90CAF9;
                    border-radius: 6px; padding: 8px 10px; font-weight: 600; }
QLabel#statusWarn { background: #FDECEA; color: #B71C1C; border: 1px solid #F5C2C0;
                    border-radius: 6px; padding: 8px 10px; font-weight: 600; }
QLabel#footer { color: #6B7280; font-size: 8.5pt; }
QScrollArea { border: none; background: transparent; }
QStatusBar { background: #F4F9FF; color: #0D47A1; }
"""


# --------------------------------------------------------------------------
# 7. Widgets
# --------------------------------------------------------------------------
class AmountEdit(QLineEdit):
    """Rupee amount field with Indian digit grouping."""

    def __init__(self, placeholder="0"):
        super().__init__()
        self.setPlaceholderText(placeholder)
        self.setAlignment(Qt.AlignRight)
        self.setValidator(QRegExpValidator(QRegExp(r"^[0-9,]*\.?[0-9]{0,2}$")))
        self.editingFinished.connect(self._format)

    def _format(self):
        if self.text().strip() == "":
            return
        try:
            self.setText(plain_amount(parse_amount(self.text())))
        except ValueError:
            pass

    def value(self):
        return parse_amount(self.text())


class SummaryCard(QFrame):
    def __init__(self, title, red=False):
        super().__init__()
        self.setObjectName("cardRed" if red else "cardBlue")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 10, 14, 10)
        layout.setSpacing(2)
        self.title_label = QLabel(title)
        self.title_label.setObjectName("cardTitle")
        self.value_label = QLabel("\u20b9 0")
        self.value_label.setObjectName("cardValue")
        self.value_label.setStyleSheet("color: %s;" % (RED if red else BLUE_DARK))
        layout.addWidget(self.title_label)
        layout.addWidget(self.value_label)

    def set_value(self, text):
        self.value_label.setText(text)


def make_table(headers, stretch_first=True):
    table = QTableWidget(0, len(headers))
    table.setHorizontalHeaderLabels(headers)
    table.setAlternatingRowColors(True)
    table.setEditTriggers(QAbstractItemView.NoEditTriggers)
    table.setSelectionBehavior(QAbstractItemView.SelectRows)
    table.verticalHeader().setVisible(False)
    table.horizontalHeader().setStretchLastSection(True)
    table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
    if stretch_first:
        table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
    return table


def table_item(text, align_right=False, bold=False, color=None, background=None):
    item = QTableWidgetItem(text)
    flags = Qt.AlignVCenter | (Qt.AlignRight if align_right else Qt.AlignLeft)
    item.setTextAlignment(flags)
    if bold:
        font = QFont()
        font.setBold(True)
        item.setFont(font)
    if color:
        item.setForeground(QColor(color))
    if background:
        item.setBackground(QColor(background))
    return item


# --------------------------------------------------------------------------
# 8. Main window
# --------------------------------------------------------------------------
class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("%s  -  Advance Tax Calculator" % APP_NAME)
        self.resize(1380, 840)
        self.setMinimumSize(1100, 700)
        self.last = None   # last computed result for export

        central = QWidget()
        central.setObjectName("central")
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        root.addWidget(self._build_header())
        accent = QFrame()
        accent.setObjectName("accent")
        accent.setFixedHeight(4)
        root.addWidget(accent)

        body = QWidget()
        body_layout = QHBoxLayout(body)
        body_layout.setContentsMargins(14, 12, 14, 8)
        body_layout.setSpacing(14)
        body_layout.addWidget(self._build_inputs_panel(), 0)
        body_layout.addWidget(self._build_results_panel(), 1)
        root.addWidget(body, 1)

        footer = QLabel("Estimates for professional use. Verify rates against the current Finance Act "
                        "and the Income Tax Department's published text before relying on any figure.")
        footer.setObjectName("footer")
        footer.setAlignment(Qt.AlignCenter)
        footer.setContentsMargins(0, 0, 0, 6)
        root.addWidget(footer)

        self.statusBar().showMessage("Ready. Enter the details and press Calculate.")
        self._on_status_changed()
        self._populate_rates_tab()

    # ---- header ---------------------------------------------------------
    def _build_header(self):
        header = QFrame()
        header.setObjectName("header")
        header.setFixedHeight(84)
        layout = QVBoxLayout(header)
        layout.setContentsMargins(22, 8, 22, 8)
        layout.setSpacing(0)
        title = QLabel(APP_NAME)
        title.setObjectName("title")
        subtitle = QLabel("Advance tax calculator for Individuals and Partnership Firms  |  "
                          "Slab rates, TDS/TCS credit and instalment schedule")
        subtitle.setObjectName("subtitle")
        layout.addWidget(title)
        layout.addWidget(subtitle)
        return header

    # ---- inputs ---------------------------------------------------------
    def _build_inputs_panel(self):
        panel = QWidget()
        panel.setFixedWidth(452)
        outer = QVBoxLayout(panel)
        outer.setContentsMargins(0, 0, 0, 0)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        inner = QWidget()
        inner.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        inner_layout = QVBoxLayout(inner)
        inner_layout.setContentsMargins(0, 0, 6, 0)
        inner_layout.setSpacing(6)

        # -- Assessee details
        box1 = QGroupBox("1.  Assessee details")
        form1 = QFormLayout(box1)
        form1.setLabelAlignment(Qt.AlignLeft)
        form1.setVerticalSpacing(8)

        self.client_edit = QLineEdit()
        self.client_edit.setPlaceholderText("Optional - appears on the report")
        form1.addRow("Client name", self.client_edit)

        self.status_combo = QComboBox()
        self.status_combo.addItem("Individual", "individual")
        self.status_combo.addItem("Partnership Firm", "firm")
        form1.addRow("Assessee type", self.status_combo)

        self.year_combo = QComboBox()
        for label in YEAR_CONFIG:
            self.year_combo.addItem(label)
        form1.addRow("Assessment year", self.year_combo)

        self.regime_combo = QComboBox()
        self.regime_combo.addItem("New tax regime (default)", "new")
        self.regime_combo.addItem("Old tax regime", "old")
        form1.addRow("Tax regime", self.regime_combo)

        self.resident_combo = QComboBox()
        self.resident_combo.addItem("Resident", True)
        self.resident_combo.addItem("Non-resident", False)
        form1.addRow("Residential status", self.resident_combo)

        self.age_combo = QComboBox()
        self.age_combo.addItem("Below 60 years", "below60")
        self.age_combo.addItem("60 to 79 years (senior citizen)", "60to79")
        self.age_combo.addItem("80 years and above (super senior)", "80plus")
        form1.addRow("Age category", self.age_combo)

        self.business_check = QCheckBox("Has business / professional income")
        form1.addRow("", self.business_check)
        self.presumptive_check = QCheckBox("Presumptive scheme (one instalment)")
        form1.addRow("", self.presumptive_check)
        inner_layout.addWidget(box1)

        # -- Income
        box2 = QGroupBox("2.  Estimated income for the full year")
        form2 = QFormLayout(box2)
        form2.setVerticalSpacing(8)
        self.income_edit = AmountEdit()
        form2.addRow("Total income (\u20b9)", self.income_edit)
        self.stcg_edit = AmountEdit()
        form2.addRow("of which STCG @ 20%", self.stcg_edit)
        self.ltcg_edit = AmountEdit()
        form2.addRow("of which LTCG @ 12.5%", self.ltcg_edit)
        hint = QLabel("Total income should already include the capital gains. LTCG to be entered "
                      "after the \u20b91,25,000 exemption. Both fields are optional "
                      "(listed equity / equity fund gains).")
        hint.setWordWrap(True)
        hint.setStyleSheet("color:#6B7280; font-size:8.5pt;")
        form2.addRow(hint)
        inner_layout.addWidget(box2)

        # -- Credits
        box3 = QGroupBox("3.  Taxes already paid / deducted")
        form3 = QFormLayout(box3)
        form3.setVerticalSpacing(8)
        self.tds_edit = AmountEdit()
        form3.addRow("TDS (\u20b9)", self.tds_edit)
        self.tcs_edit = AmountEdit()
        form3.addRow("TCS (\u20b9)", self.tcs_edit)
        self.paid_edit = AmountEdit()
        form3.addRow("Advance tax paid (\u20b9)", self.paid_edit)
        inner_layout.addWidget(box3)
        inner_layout.addStretch(1)

        for combo in (self.status_combo, self.year_combo, self.regime_combo,
                      self.resident_combo, self.age_combo):
            combo.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
            combo.setMinimumContentsLength(14)
        for edit in (self.client_edit, self.income_edit, self.stcg_edit, self.ltcg_edit,
                     self.tds_edit, self.tcs_edit, self.paid_edit):
            edit.setMinimumWidth(120)
        for form in (form1, form2, form3):
            form.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)

        scroll.setWidget(inner)
        outer.addWidget(scroll, 1)

        # -- Buttons
        row1 = QHBoxLayout()
        self.calc_btn = QPushButton("Calculate")
        self.calc_btn.setObjectName("primary")
        self.calc_btn.setCursor(Qt.PointingHandCursor)
        self.reset_btn = QPushButton("Reset")
        self.reset_btn.setObjectName("danger")
        self.reset_btn.setCursor(Qt.PointingHandCursor)
        row1.addWidget(self.calc_btn, 2)
        row1.addWidget(self.reset_btn, 1)
        outer.addLayout(row1)

        row2 = QHBoxLayout()
        self.pdf_btn = QPushButton("Save PDF")
        self.csv_btn = QPushButton("Save CSV")
        self.copy_btn = QPushButton("Copy summary")
        for btn in (self.pdf_btn, self.csv_btn, self.copy_btn):
            btn.setObjectName("secondary")
            btn.setCursor(Qt.PointingHandCursor)
            btn.setEnabled(False)
            row2.addWidget(btn)
        outer.addLayout(row2)

        # signals
        self.calc_btn.clicked.connect(self.calculate)
        self.reset_btn.clicked.connect(self.reset)
        self.pdf_btn.clicked.connect(self.export_pdf)
        self.csv_btn.clicked.connect(self.export_csv)
        self.copy_btn.clicked.connect(self.copy_summary)
        self.status_combo.currentIndexChanged.connect(self._on_status_changed)
        self.regime_combo.currentIndexChanged.connect(self._on_status_changed)
        self.resident_combo.currentIndexChanged.connect(self._on_status_changed)
        for edit in (self.income_edit, self.stcg_edit, self.ltcg_edit,
                     self.tds_edit, self.tcs_edit, self.paid_edit):
            edit.returnPressed.connect(self.calculate)
        return panel

    def _on_status_changed(self):
        is_individual = self.status_combo.currentData() == "individual"
        old_regime = self.regime_combo.currentData() == "old"
        resident = bool(self.resident_combo.currentData())
        self.regime_combo.setEnabled(is_individual)
        self.resident_combo.setEnabled(is_individual)
        self.age_combo.setEnabled(is_individual and resident)
        self.business_check.setEnabled(is_individual and resident)
        if not is_individual:
            self.business_check.setChecked(False)

    # ---- results --------------------------------------------------------
    def _build_results_panel(self):
        panel = QWidget()
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)

        cards = QHBoxLayout()
        cards.setSpacing(10)
        self.card_total = SummaryCard("Total tax liability")
        self.card_net = SummaryCard("Net advance tax (after TDS / TCS)")
        self.card_balance = SummaryCard("Balance payable (after advance tax paid)", red=True)
        cards.addWidget(self.card_total)
        cards.addWidget(self.card_net)
        cards.addWidget(self.card_balance)
        layout.addLayout(cards)

        self.info_label = QLabel("Enter the details on the left and press Calculate.")
        self.info_label.setObjectName("statusInfo")
        self.info_label.setWordWrap(True)
        self.info_label.setMinimumHeight(48)
        self.info_label.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Minimum)
        layout.addWidget(self.info_label)

        self.tabs = QTabWidget()
        # Instalments
        self.inst_table = make_table(
            ["Instalment", "Due date", "Cum. %", "Cumulative tax",
             "Tax paid", "Amount to pay", "Status"],
            stretch_first=False)
        self.tabs.addTab(self.inst_table, "Instalment schedule")
        # Computation
        self.comp_table = make_table(["Particulars", "Amount (\u20b9)"])
        self.tabs.addTab(self.comp_table, "Tax computation")
        # Slab working
        self.slab_table = make_table(["Income slab", "Rate", "Income in slab (\u20b9)", "Tax (\u20b9)"])
        self.tabs.addTab(self.slab_table, "Slab working")
        # Rates
        self.rates_view = QTextBrowser()
        self.tabs.addTab(self.rates_view, "Rates reference")
        # Notes
        self.notes_view = QTextBrowser()
        self.notes_view.setHtml(self._notes_html())
        self.tabs.addTab(self.notes_view, "Notes")
        layout.addWidget(self.tabs, 1)
        return panel

    # ---- calculation ----------------------------------------------------
    def _read_inputs(self):
        try:
            income = self.income_edit.value()
            stcg = self.stcg_edit.value()
            ltcg = self.ltcg_edit.value()
            tds = self.tds_edit.value()
            tcs = self.tcs_edit.value()
            paid = self.paid_edit.value()
        except ValueError:
            QMessageBox.warning(self, APP_NAME, "Please enter valid, non-negative amounts in all fields.")
            return None
        if income <= 0:
            QMessageBox.warning(self, APP_NAME, "Please enter the estimated total income.")
            self.income_edit.setFocus()
            return None
        if stcg + ltcg > income + 0.005:
            QMessageBox.warning(self, APP_NAME,
                                "STCG plus LTCG cannot exceed the estimated total income, because "
                                "total income already includes the capital gains.")
            return None
        return income, stcg, ltcg, tds, tcs, paid

    def calculate(self):
        values = self._read_inputs()
        if values is None:
            return
        income, stcg, ltcg, tds, tcs, paid = values

        status = self.status_combo.currentData()
        is_individual = status == "individual"
        resident = bool(self.resident_combo.currentData()) if is_individual else True
        regime = self.regime_combo.currentData() if is_individual else "new"
        age = self.age_combo.currentData() if (is_individual and resident) else "below60"
        params = {"status": status, "regime": regime, "age": age, "resident": resident}

        year_key = self.year_combo.currentText()
        year = YEAR_CONFIG[year_key]

        result = compute_tax(params, income, stcg, ltcg)

        # Resident senior citizens (60+) without business/professional income are exempt.
        exempt_senior = (is_individual and resident and age in ("60to79", "80plus")
                         and not self.business_check.isChecked())
        schedule = build_schedule(
            result["total_tax"], tds, tcs, paid, year["due"],
            self.presumptive_check.isChecked(), exempt_senior, date.today())

        self.last = {
            "client": self.client_edit.text().strip(), "params": params, "year_key": year_key,
            "year": year, "income": income, "stcg": stcg, "ltcg": ltcg, "tds": tds, "tcs": tcs,
            "paid": paid, "result": result, "schedule": schedule,
            "presumptive": self.presumptive_check.isChecked(), "exempt_senior": exempt_senior,
        }
        self._show_result()
        for btn in (self.pdf_btn, self.csv_btn, self.copy_btn):
            btn.setEnabled(True)
        self.statusBar().showMessage("Calculation completed for %s." % year_key.split("(")[0].strip())

    def _computation_rows(self):
        data = self.last
        r = data["result"]
        s = data["schedule"]
        rows = [
            ("Estimated total income", money(data["income"]), "head"),
            ("   Income taxable at normal / slab rates", money(r["normal"]), ""),
            ("   Short-term capital gain @ 20%", money(r["stcg"]), ""),
            ("   Long-term capital gain @ 12.5% (after exemption)", money(r["ltcg"]), ""),
            ("Tax on normal income", money(r["tax_normal"]), ""),
        ]
        if r["adjusted"] > 0:
            rows.append(("   Basic exemption shortfall adjusted against capital gains", money(r["adjusted"]), ""))
        if r["rebate"] > 0:
            rows.append(("Less: Rebate for resident individual (old s. 87A)", "- " + money(r["rebate"]), ""))
        rows += [
            ("Tax on short-term capital gain", money(r["tax_stcg"]), ""),
            ("Tax on long-term capital gain", money(r["tax_ltcg"]), ""),
            ("Tax before surcharge", money(r["base"]), "head"),
            ("Add: Surcharge @ %s" % pct_text(r["sur_rate"]), money(r["surcharge"]), ""),
        ]
        if r["relief"] > 0:
            rows.append(("Less: Marginal relief on surcharge", "- " + money(r["relief"]), ""))
        rows += [
            ("Add: Health and education cess @ 4%", money(r["cess"]), ""),
            ("Rounding off (nearest \u20b910)", ("%+.2f" % r["rounding"]), ""),
            ("Total tax liability", money(r["total_tax"]), "head"),
            ("Less: TDS", "- " + money(data["tds"]), ""),
            ("Less: TCS", "- " + money(data["tcs"]), ""),
            ("Net advance tax liability", money(s["net"]), "head"),
            ("Less: Advance tax already paid", "- " + money(data["paid"]), ""),
            ("Balance advance tax payable" if s["excess"] == 0 else "Excess advance tax paid",
             money(s["balance"] if s["excess"] == 0 else s["excess"]), "total"),
        ]
        return rows

    def _show_result(self):
        data = self.last
        r = data["result"]
        s = data["schedule"]
        year = data["year"]

        self.card_total.set_value(money(r["total_tax"]))
        self.card_net.set_value(money(s["net"]))
        self.card_balance.set_value(money(s["balance"]) if s["excess"] == 0 else "Excess " + money(s["excess"]))

        # info line
        warn = False
        if data["exempt_senior"]:
            message = ("Advance tax is not payable: a resident senior citizen without business or "
                       "professional income is exempt from paying advance tax.")
            warn = False
        elif not s["liable"]:
            message = ("Advance tax is not applicable: net tax after TDS/TCS is below %s." %
                       money(ADVANCE_TAX_THRESHOLD))
        elif s["excess"] > 0:
            message = "Advance tax paid exceeds the estimated liability by %s. Review the estimate." % money(s["excess"])
        else:
            message = ("Advance tax applies (%s, %s). Net liability %s; balance to be paid %s." %
                       (year["act"], year["adv_sections"], money(s["net"]), money(s["balance"])))
            if any(row["status"].startswith("Overdue") for row in s["rows"]):
                message += "  One or more instalments are overdue, so interest under %s may apply." % year["interest"]
                warn = True
        self.info_label.setText(message)
        self.info_label.setObjectName("statusWarn" if warn else "statusInfo")
        self.info_label.style().unpolish(self.info_label)
        self.info_label.style().polish(self.info_label)

        # instalment table
        self.inst_table.setRowCount(0)
        for row in s["rows"]:
            idx = self.inst_table.rowCount()
            self.inst_table.insertRow(idx)
            overdue = row["status"].startswith("Overdue")
            status_color = RED if overdue else (BLUE_DARK if row["amount"] > 0 else "#2E7D32")
            self.inst_table.setItem(idx, 0, table_item(row["name"], bold=True))
            self.inst_table.setItem(idx, 1, table_item(row["due"].strftime("%d %B %Y")))
            self.inst_table.setItem(idx, 2, table_item(pct_text(row["pct"]) if s["liable"] else "-", True))
            self.inst_table.setItem(idx, 3, table_item(money(row["cumulative"]), True))
            self.inst_table.setItem(idx, 4, table_item(money(row["paid"]), True))
            self.inst_table.setItem(idx, 5, table_item(money(row["amount"]), True, bold=True,
                                                       color=RED if row["amount"] > 0 else None))
            self.inst_table.setItem(idx, 6, table_item(row["status"], bold=True, color=status_color))
            self.inst_table.setRowHeight(idx, 34)

        # computation table
        self.comp_table.setRowCount(0)
        for label, amount, kind in self._computation_rows():
            idx = self.comp_table.rowCount()
            self.comp_table.insertRow(idx)
            bold = kind in ("head", "total")
            background = BLUE_LIGHT if kind == "head" else (RED_LIGHT if kind == "total" else None)
            color = RED if kind == "total" else None
            self.comp_table.setItem(idx, 0, table_item(label, bold=bold, color=color, background=background))
            self.comp_table.setItem(idx, 1, table_item(amount, True, bold=bold, color=color, background=background))
            self.comp_table.setRowHeight(idx, 28)

        # slab working
        self.slab_table.setRowCount(0)
        for lower, upper, rate, portion, tax in r["slab_rows"]:
            idx = self.slab_table.rowCount()
            self.slab_table.insertRow(idx)
            if upper == INF:
                label = "Above %s" % money(lower) if lower > 0 else "Entire income (flat rate)"
            else:
                label = "%s  to  %s" % (money(lower), money(upper))
            self.slab_table.setItem(idx, 0, table_item(label))
            self.slab_table.setItem(idx, 1, table_item(pct_text(rate), True))
            self.slab_table.setItem(idx, 2, table_item(money(portion), True))
            self.slab_table.setItem(idx, 3, table_item(money(tax), True))
        for label, rate, amount, tax in (
                ("Short-term capital gain (listed equity)", STCG_RATE, r["stcg"], r["tax_stcg"]),
                ("Long-term capital gain (listed equity)", LTCG_RATE, r["ltcg"], r["tax_ltcg"])):
            if amount > 0:
                idx = self.slab_table.rowCount()
                self.slab_table.insertRow(idx)
                self.slab_table.setItem(idx, 0, table_item(label, bold=True, background=BLUE_LIGHT))
                self.slab_table.setItem(idx, 1, table_item(pct_text(rate), True, background=BLUE_LIGHT))
                self.slab_table.setItem(idx, 2, table_item(money(amount), True, background=BLUE_LIGHT))
                self.slab_table.setItem(idx, 3, table_item(money(tax), True, bold=True, background=BLUE_LIGHT))
        self.tabs.setCurrentIndex(0)

    # ---- reset ----------------------------------------------------------
    def reset(self):
        for edit in (self.client_edit, self.income_edit, self.stcg_edit, self.ltcg_edit,
                     self.tds_edit, self.tcs_edit, self.paid_edit):
            edit.clear()
        self.status_combo.setCurrentIndex(0)
        self.year_combo.setCurrentIndex(0)
        self.regime_combo.setCurrentIndex(0)
        self.resident_combo.setCurrentIndex(0)
        self.age_combo.setCurrentIndex(0)
        self.business_check.setChecked(False)
        self.presumptive_check.setChecked(False)
        for card in (self.card_total, self.card_net, self.card_balance):
            card.set_value("\u20b9 0")
        for table in (self.inst_table, self.comp_table, self.slab_table):
            table.setRowCount(0)
        self.info_label.setText("Enter the details on the left and press Calculate.")
        self.info_label.setObjectName("statusInfo")
        self.info_label.style().unpolish(self.info_label)
        self.info_label.style().polish(self.info_label)
        for btn in (self.pdf_btn, self.csv_btn, self.copy_btn):
            btn.setEnabled(False)
        self.last = None
        self._on_status_changed()
        self.statusBar().showMessage("All fields cleared.")

    # ---- exports --------------------------------------------------------
    def _assessee_text(self):
        data = self.last
        p = data["params"]
        if p["status"] == "firm":
            return "Partnership Firm"
        text = "Individual - %s regime - %s" % (
            "New" if p["regime"] == "new" else "Old", "Resident" if p["resident"] else "Non-resident")
        if p["resident"]:
            text += " - " + {"below60": "below 60 years", "60to79": "60 to 79 years",
                             "80plus": "80 years and above"}[p["age"]]
        return text

    def _summary_text(self):
        data = self.last
        r = data["result"]
        s = data["schedule"]
        lines = [APP_NAME + " - Advance tax computation", ""]
        if data["client"]:
            lines.append("Client: " + data["client"])
        lines += [
            "Assessee: " + self._assessee_text(),
            "Year: %s (%s)" % (data["year_key"].split("  ")[0], data["year"]["act"]),
            "",
        ]
        for label, amount, _kind in self._computation_rows():
            lines.append("%-62s %s" % (label.strip(), amount))
        lines += ["", "Instalment schedule:"]
        for row in s["rows"]:
            lines.append("  %-7s %-16s %5s  cumulative %-16s pay %-16s %s" % (
                row["name"], row["due"].strftime("%d %b %Y"),
                pct_text(row["pct"]) if s["liable"] else "-",
                money(row["cumulative"]), money(row["amount"]), row["status"]))
        return "\n".join(lines)

    def copy_summary(self):
        if not self.last:
            return
        QApplication.clipboard().setText(self._summary_text())
        self.statusBar().showMessage("Summary copied to the clipboard.")

    def export_csv(self):
        if not self.last:
            return
        path, _ = QFileDialog.getSaveFileName(self, "Save CSV", "advance_tax_computation.csv",
                                              "CSV files (*.csv)")
        if not path:
            return
        data = self.last
        s = data["schedule"]
        try:
            with open(path, "w", newline="", encoding="utf-8-sig") as fh:
                writer = csv.writer(fh)
                writer.writerow([APP_NAME + " - Advance tax computation"])
                writer.writerow(["Client", data["client"]])
                writer.writerow(["Assessee", self._assessee_text()])
                writer.writerow(["Year", data["year_key"]])
                writer.writerow([])
                writer.writerow(["Particulars", "Amount"])
                for label, amount, _kind in self._computation_rows():
                    writer.writerow([label.strip(), amount.replace("\u20b9 ", "")])
                writer.writerow([])
                writer.writerow(["Instalment", "Due date", "Cumulative %", "Cumulative advance tax",
                                 "Advance tax paid", "Amount to pay", "Status"])
                for row in s["rows"]:
                    writer.writerow([row["name"], row["due"].strftime("%d-%m-%Y"),
                                     pct_text(row["pct"]) if s["liable"] else "-",
                                     row["cumulative"], row["paid"], row["amount"], row["status"]])
            self.statusBar().showMessage("CSV saved: " + path)
        except OSError as exc:
            QMessageBox.critical(self, APP_NAME, "Could not save the file:\n%s" % exc)

    def _report_html(self):
        data = self.last
        s = data["schedule"]
        year = data["year"]
        parts = [
            "<html><body style='font-family:Segoe UI, Arial; color:#1F2937;'>",
            "<h1 style='color:#0D47A1; margin-bottom:0;'>%s</h1>" % APP_NAME,
            "<p style='color:#D32F2F; margin-top:2px;'><b>Advance tax computation</b></p>",
            "<table cellspacing='0' cellpadding='3'>",
        ]
        if data["client"]:
            parts.append("<tr><td><b>Client</b></td><td>%s</td></tr>" % data["client"])
        parts += [
            "<tr><td><b>Assessee</b></td><td>%s</td></tr>" % self._assessee_text(),
            "<tr><td><b>Year</b></td><td>%s &nbsp;(%s)</td></tr>" % (data["year_key"], year["act"]),
            "<tr><td><b>Date</b></td><td>%s</td></tr></table><br>" % date.today().strftime("%d %B %Y"),
            "<table border='1' cellspacing='0' cellpadding='5' width='100%' "
            "style='border-color:#BBDEFB; border-collapse:collapse;'>",
            "<tr style='background:#1565C0; color:#FFFFFF;'><th align='left'>Particulars</th>"
            "<th align='right'>Amount</th></tr>",
        ]
        for label, amount, kind in self._computation_rows():
            style = ""
            if kind == "head":
                style = " style='background:#E3F2FD; font-weight:bold;'"
            elif kind == "total":
                style = " style='background:#FDECEA; color:#B71C1C; font-weight:bold;'"
            parts.append("<tr%s><td>%s</td><td align='right'>%s</td></tr>" % (
                style, label.replace("   ", "&nbsp;&nbsp;&nbsp;"), amount))
        parts.append("</table><br><h3 style='color:#0D47A1;'>Instalment schedule</h3>")
        parts.append("<table border='1' cellspacing='0' cellpadding='5' width='100%' "
                     "style='border-color:#BBDEFB; border-collapse:collapse;'>")
        parts.append("<tr style='background:#1565C0; color:#FFFFFF;'><th>Instalment</th><th>Due date</th>"
                     "<th>Cumulative %</th><th align='right'>Cumulative tax</th>"
                     "<th align='right'>Paid</th><th align='right'>Amount to pay</th><th>Status</th></tr>")
        for row in s["rows"]:
            parts.append(
                "<tr><td>%s</td><td>%s</td><td align='center'>%s</td><td align='right'>%s</td>"
                "<td align='right'>%s</td><td align='right'><b>%s</b></td><td>%s</td></tr>" % (
                    row["name"], row["due"].strftime("%d %b %Y"),
                    pct_text(row["pct"]) if s["liable"] else "-", money(row["cumulative"]),
                    money(row["paid"]), money(row["amount"]), row["status"]))
        parts.append("</table>")
        parts.append("<p style='color:#6B7280; font-size:9pt;'>Estimate prepared with %s. Rates and rules must be "
                     "verified against the current Finance Act. Interest under %s is not included.</p>" % (
                         APP_NAME, year["interest"]))
        parts.append("</body></html>")
        return "".join(parts)

    def export_pdf(self):
        if not self.last:
            return
        path, _ = QFileDialog.getSaveFileName(self, "Save PDF", "advance_tax_computation.pdf",
                                              "PDF files (*.pdf)")
        if not path:
            return
        try:
            doc = QTextDocument()
            doc.setHtml(self._report_html())
            printer = QPrinter(QPrinter.HighResolution)
            printer.setOutputFormat(QPrinter.PdfFormat)
            printer.setOutputFileName(path)
            doc.print_(printer)
            self.statusBar().showMessage("PDF saved: " + path)
        except Exception as exc:                # noqa: BLE001
            QMessageBox.critical(self, APP_NAME, "Could not save the PDF:\n%s" % exc)

    # ---- static tabs ----------------------------------------------------
    def _populate_rates_tab(self):
        def slab_table_html(title, slabs):
            html = ["<h4 style='color:#0D47A1;'>%s</h4>" % title,
                    "<table border='1' cellspacing='0' cellpadding='5' style='border-color:#BBDEFB; "
                    "border-collapse:collapse;'>",
                    "<tr style='background:#1565C0; color:#FFFFFF;'><th>Income slab</th><th>Rate</th></tr>"]
            previous = 0
            for limit, rate in slabs:
                label = ("Above %s" % money(previous)) if limit == INF else \
                        ("%s to %s" % (money(previous), money(limit)))
                html.append("<tr><td>%s</td><td align='right'>%s</td></tr>" % (label, pct_text(rate)))
                previous = limit
            html.append("</table>")
            return "".join(html)

        def surcharge_html(title, bands):
            html = ["<h4 style='color:#0D47A1;'>%s</h4>" % title,
                    "<table border='1' cellspacing='0' cellpadding='5' style='border-color:#BBDEFB; "
                    "border-collapse:collapse;'>",
                    "<tr style='background:#1565C0; color:#FFFFFF;'><th>Total income</th><th>Surcharge</th></tr>"]
            for threshold, rate in bands:
                html.append("<tr><td>Exceeding %s</td><td align='right'>%s</td></tr>" % (
                    money(threshold), pct_text(rate)))
            html.append("</table>")
            return "".join(html)

        html = ["<html><body style='font-family:Segoe UI, Arial;'>",
                "<h3 style='color:#D32F2F;'>Rates built into this version</h3>",
                slab_table_html("Individual - new tax regime (all ages)", NEW_SLABS),
                slab_table_html("Individual - old regime, below 60 years / non-resident", OLD_SLABS["below60"]),
                slab_table_html("Individual - old regime, 60 to 79 years (resident)", OLD_SLABS["60to79"]),
                slab_table_html("Individual - old regime, 80 years and above (resident)", OLD_SLABS["80plus"]),
                "<h4 style='color:#0D47A1;'>Partnership firm</h4><p>Flat %s on total income.</p>" % pct_text(FIRM_RATE),
                surcharge_html("Surcharge - individual, new regime", SURCHARGE_IND_NEW),
                surcharge_html("Surcharge - individual, old regime", SURCHARGE_IND_OLD),
                surcharge_html("Surcharge - partnership firm", SURCHARGE_FIRM),
                "<p>Surcharge on tax on special-rate capital gains is capped at %s. Marginal relief is applied.</p>"
                % pct_text(SURCHARGE_CAP_SPECIAL),
                "<h4 style='color:#0D47A1;'>Other parameters</h4><ul>"
                "<li>Health and education cess: %s</li>"
                "<li>STCG on listed equity (STT paid): %s</li>"
                "<li>LTCG on listed equity: %s on gains above the \u20b91,25,000 exemption</li>"
                "<li>Rebate (resident individual): new regime up to total income %s (maximum %s); "
                "old regime up to total income %s (maximum %s)</li>"
                "<li>Advance tax applies where net tax after TDS/TCS is %s or more</li></ul>" % (
                    pct_text(CESS_RATE), pct_text(STCG_RATE), pct_text(LTCG_RATE),
                    money(REBATE_NEW_LIMIT), money(REBATE_NEW_MAX),
                    money(REBATE_OLD_LIMIT), money(REBATE_OLD_MAX), money(ADVANCE_TAX_THRESHOLD)),
                "<p style='color:#6B7280;'>To change a rate, edit the constants in section 3 of this file.</p>",
                "</body></html>"]
        self.rates_view.setHtml("".join(html))

    @staticmethod
    def _notes_html():
        return """
        <html><body style='font-family:Segoe UI, Arial; line-height:140%;'>
        <h3 style='color:#D32F2F;'>How the calculation works</h3>
        <ol>
          <li>Total estimated income is split into normal-rate income and special-rate capital gains.</li>
          <li>Tax is computed on the slabs of the selected assessee type and regime, with rebate,
              surcharge (with marginal relief) and 4% cess, rounded to the nearest &#8377;10.</li>
          <li>TDS and TCS are deducted to arrive at the net advance tax liability.</li>
          <li>Each instalment = cumulative percentage x net liability, less advance tax already paid.
              Cumulative percentages: 15% by 15 June, 45% by 15 September, 75% by 15 December and
              100% by 15 March.</li>
        </ol>
        <h3 style='color:#0D47A1;'>Points to note</h3>
        <ul>
          <li>Advance tax applies where the net tax after TDS/TCS is &#8377;10,000 or more.</li>
          <li>A resident senior citizen (60 years or above) with no business or professional income
              is exempt from advance tax, under either regime. Age affects the slabs only in the old regime.</li>
          <li>Presumptive taxpayers may pay the whole amount in one instalment by 15 March.</li>
          <li>A resident individual's unused basic exemption is adjusted against special-rate capital gains.</li>
          <li>The tool uses the single &#8220;advance tax already paid&#8221; figure as a cumulative amount
              paid so far; it does not track the date of each payment.</li>
          <li>Interest for default or deferment of advance tax (sections 424 and 425 of the Income-tax
              Act, 2025; sections 234B and 234C of the 1961 Act) is not calculated. The status column
              only flags overdue instalments.</li>
          <li>Surcharge on dividend income, tax on other special-rate incomes, AMT/MAT, and company
              assessees are outside the scope of this version.</li>
          <li>Where capital gains arise after an instalment date, the gain generally needs to be covered
              only in the remaining instalments. Review the position manually.</li>
        </ul>
        <p style='color:#6B7280;'>Rates and section references should be verified against the current
        Finance Act and the Income Tax Department's published text before use.</p>
        </body></html>
        """


# --------------------------------------------------------------------------
# 9. Entry point
# --------------------------------------------------------------------------
def main():
    app = QApplication.instance() or QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setStyleSheet(STYLE_SHEET)
    window = MainWindow()
    window.show()
    app.exec_()


if __name__ == "__main__":
    main()
