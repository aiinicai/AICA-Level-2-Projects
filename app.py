"""Launch Banking NIM Simulator from IDLE with Run Module (F5)."""

import os
import sys
from pathlib import Path

from PyQt6.QtCore import QTimer, Qt
from PyQt6.QtGui import QColor, QBrush, QFontDatabase
from PyQt6.QtWidgets import (
    QAbstractItemView, QApplication, QComboBox, QFileDialog, QFormLayout,
    QFrame, QGridLayout, QGroupBox, QHBoxLayout, QHeaderView, QLabel,
    QLineEdit, QMainWindow, QMessageBox, QPushButton, QScrollArea,
    QTabWidget, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

from nim_charts import COLORS, SERIES, Chart
from nim_model import ASSUMPTIONS, SAMPLE_BASELINE, SAMPLE_SCENARIOS, Asset, Baseline, Scenario, analyze
from nim_reports import (
    AMOUNT, BP, MONTH_FORMATS, MONTH_HEADERS, PERCENT, actual_rows, comparison,
    display, reconciliation, schedule, write_excel, write_pdf,
)


STYLE = """
QWidget { font-family: "Segoe UI"; font-size: 13px; color: #17344d; }
QMainWindow, QWidget#shell { background: #eef3f7; }
QWidget#masthead { background: #102c44; border-radius: 12px; }
QLabel#title { color: #fff; font-size: 27px; font-weight: 700; }
QLabel#subtitle { color: #bfd5df; font-size: 13px; }
QLabel#caption { color: #475569; }
QLabel#metric { color: #102c44; font-size: 23px; font-weight: 700; }
QLabel#invalid { color: #84241e; background: #ffede5; padding: 9px; border-radius: 5px; }
QLabel#valid { color: #075b52; background: #dff1ed; padding: 9px; border-radius: 5px; }
QFrame#card { background: white; border: 1px solid #d7e4eb; border-radius: 8px; }
QGroupBox { background: white; border: 1px solid #d7e4eb; border-radius: 8px;
            margin-top: 12px; padding: 14px 10px 8px; font-weight: 600; }
QGroupBox::title { subcontrol-origin: margin; left: 12px; padding: 0 5px; }
QLineEdit, QComboBox { background: white; border: 1px solid #c9d7e1;
                     border-radius: 5px; padding: 5px 7px; min-height: 20px; }
QLineEdit:focus, QComboBox:focus { border: 1px solid #087f74; }
QLineEdit:disabled, QComboBox:disabled { background: #edf2f5; color: #607789; }
QPushButton { padding: 7px 14px; border: 1px solid #b8cad6; border-radius: 6px; background: white; }
QPushButton:hover { background: #e8f4f2; }
QPushButton:focus { border: 2px solid #087f74; }
QPushButton#primary { color: white; background: #08756b; border-color: #08756b; font-weight: 600; }
QPushButton#primary:hover { background: #065e55; }
QPushButton:disabled { color: #637784; background: #e4ebef; border-color: #d5e0e7; }
QTabWidget::pane { background: #f7fafc; border: 1px solid #d7e4eb; border-radius: 7px; }
QTabBar::tab { background: #e1eaf0; padding: 10px 17px; margin-right: 3px; }
QTabBar::tab:selected { background: #d0ece7; color: #064f48; font-weight: 600; }
QScrollArea { border: 0; background: transparent; }
QScrollArea > QWidget > QWidget { background: #f7fafc; }
QTableWidget { background: white; alternate-background-color: #f0f6f8; border: 1px solid #d7e4eb;
               gridline-color: #e2e8f0; selection-background-color: #d0ece7; selection-color: #102c44; }
QHeaderView::section { padding: 7px; border: 0; border-right: 1px solid #e2e8f0;
                       background: #e6eef3; color: #17344d; font-weight: 600; }
"""


def label(text, name="caption"):
    widget = QLabel(text)
    widget.setTextFormat(Qt.TextFormat.PlainText)
    widget.setObjectName(name)
    widget.setWordWrap(True)
    return widget


def table(headers, editable=False):
    grid = QTableWidget(0, len(headers))
    grid.setHorizontalHeaderLabels(headers)
    grid.setAlternatingRowColors(True)
    grid.verticalHeader().hide()
    grid.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
    if not editable:
        grid.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    grid.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
    return grid


def fill(grid, rows, formats):
    grid.setRowCount(len(rows))
    for row_index, (row, row_formats) in enumerate(zip(rows, formats)):
        for column, (value, fmt) in enumerate(zip(row, row_formats)):
            item = QTableWidgetItem(display(value, fmt))
            if fmt or isinstance(value, int):
                item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            grid.setItem(row_index, column, item)


def number(raw, field, optional=False):
    raw = raw.strip()
    if not raw and optional:
        return None
    try:
        return float(raw.replace(",", ""))
    except ValueError:
        raise ValueError(f"Enter a number for {field}.") from None


class Simulator(QMainWindow):
    def __init__(self):
        super().__init__()
        # Some headless Windows sessions do not enumerate installed fonts.
        if sys.platform == "win32" and not QFontDatabase.families():
            font_dir = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "Fonts"
            for filename in ("segoeui.ttf", "segoeuib.ttf", "seguisb.ttf"):
                QFontDatabase.addApplicationFont(str(font_dir / filename))
        self.analysis = None
        self.setWindowTitle("Banking NIM Simulator")
        self.resize(1220, 850)
        self.setMinimumSize(800, 580)
        self.timer = QTimer(self, interval=220, singleShot=True)
        self.timer.timeout.connect(self.refresh)
        self.inputs = {}
        self.scenarios = []
        self.cards = []
        self.export_buttons = []
        self.setStyleSheet(STYLE)

        shell = QWidget(objectName="shell")
        layout = QVBoxLayout(shell)
        layout.setContentsMargins(16, 14, 16, 12)
        layout.setSpacing(10)
        self.setCentralWidget(shell)
        masthead = QWidget(objectName="masthead")
        mast = QHBoxLayout(masthead)
        mast.setContentsMargins(18, 12, 16, 12)
        headings = QVBoxLayout()
        headings.addWidget(label("Banking NIM Simulator", "title"))
        headings.addWidget(label("ICAI AI Level 2 capstone  ·  Interest rates, CASA and profitability", "subtitle"))
        mast.addLayout(headings, 1)
        load = QPushButton("Load sample data")
        load.clicked.connect(self.load_sample)
        mast.addWidget(load)
        layout.addWidget(masthead)

        self.tabs = QTabWidget()
        dashboard = self.add_page("Dashboard")
        baseline = self.add_page("Baseline inputs")
        scenarios = self.add_page("Scenarios and asset mix")
        monthly = self.add_page("Monthly repricing")
        self.build_dashboard(dashboard)
        self.build_baseline(baseline)
        self.build_scenarios(scenarios)
        self.build_monthly(monthly)
        layout.addWidget(self.tabs, 1)

        footer = QHBoxLayout()
        self.status = label("")
        footer.addWidget(self.status, 1)
        for title, extension, writer in (("Export Excel", "xlsx", write_excel),
                                         ("Export PDF", "pdf", write_pdf)):
            button = QPushButton(title, objectName="primary")
            button.clicked.connect(lambda checked, ext=extension, export=writer: self.export(ext, export))
            footer.addWidget(button)
            self.export_buttons.append(button)
        layout.addLayout(footer)
        self.load_sample()

    def add_page(self, title):
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.setSpacing(10)
        scroll = QScrollArea(widgetResizable=True)
        scroll.setWidget(widget)
        self.tabs.addTab(scroll, title)
        return layout

    def build_dashboard(self, page):
        top = QHBoxLayout()
        self.dashboard_label = label("")
        top.addWidget(self.dashboard_label, 1)
        self.focus = QComboBox()
        self.focus.currentIndexChanged.connect(self.update_focus)
        self.focus.setAccessibleName("KPI and monthly schedule scenario")
        top.addWidget(self.focus)
        page.addLayout(top)
        cards = QGridLayout()
        for index, title in enumerate(("Net interest income", "Full-year NIM", "Earning asset yield",
                                       "Interest-bearing funding cost", "Blended funding cost", "CASA share")):
            card = QFrame(objectName="card")
            inside = QVBoxLayout(card)
            inside.addWidget(label(title))
            value = label("—", "metric")
            inside.addWidget(value)
            self.cards.append(value)
            cards.addWidget(card, index // 3, index % 3)
        page.addLayout(cards)
        self.compare = table(("Full-year metric", "Base", "Optimistic", "Adverse"))
        self.compare.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self.compare.setMinimumHeight(295)
        page.addWidget(self.compare)
        self.legend = QHBoxLayout()
        self.legend.addStretch()
        self.legend_labels = []
        for color in COLORS:
            widget = label("")
            widget.setStyleSheet(f"color:{color};font-weight:700;")
            self.legend_labels.append(widget)
            self.legend.addWidget(widget)
        self.legend.addStretch()
        page.addLayout(self.legend)
        plots = QGridLayout()
        self.charts = [Chart(metric, title) for metric, title in SERIES]
        for index, chart in enumerate(self.charts):
            plots.addWidget(chart, index // 2, index % 2)
        page.addLayout(plots)

    def entry(self, form, title, placeholder=""):
        edit = QLineEdit(placeholderText=placeholder)
        edit.setAccessibleName(title)
        edit.textEdited.connect(self.queue_refresh)
        form.addRow(title, edit)
        return edit

    def build_baseline(self, page):
        row = QHBoxLayout()
        baseline_box = QGroupBox("Balances and observed interest")
        form = QFormLayout(baseline_box)
        self.unit = QComboBox()
        self.unit.addItems(("₹ crore", "₹ lakh", "₹ million", "₹"))
        self.unit.currentTextChanged.connect(self.queue_refresh)
        form.addRow("Amount unit", self.unit)
        for key, title in (
            ("months", "Reporting period (months)"), ("income", "Total interest income"),
            ("expense", "Total interest expense"), ("assets", "Average earning assets"),
            ("liabilities", "Average interest-bearing liabilities"), ("casa", "CASA share (%)"),
            ("policy", "Current policy rate (%)"), ("funding", "Total funding at 100% CASA"),
        ):
            self.inputs[key] = self.entry(form, title)
        row.addWidget(baseline_box, 3)
        reported = QGroupBox("Reported ratios")
        form = QFormLayout(reported)
        for key, title in (("yield", "Asset yield (%)"), ("cof", "Cost of funds (%)"), ("nim", "NIM (%)")):
            self.inputs[key] = self.entry(form, title, "Optional")
        self.cof_basis = QComboBox()
        self.cof_basis.addItems(("Interest-bearing liabilities", "Total funding"))
        self.cof_basis.currentIndexChanged.connect(self.queue_refresh)
        form.addRow("Cost of funds denominator", self.cof_basis)
        row.addWidget(reported, 2)
        page.addLayout(row)
        page.addWidget(label("Use the same amount unit for every balance and interest amount. Changing the unit updates the labels."))
        self.actual = table(("Baseline results", "Value"))
        self.actual.setMinimumHeight(270)
        page.addWidget(self.actual)
        page.addWidget(label("Reconciliation gap in basis points = reference − calculated."))
        self.recon = table(("Ratio", "Reference", "Calculated", "Gap (bp)"))
        self.recon.setMinimumHeight(155)
        page.addWidget(self.recon)

    def build_scenarios(self, page):
        row = QHBoxLayout()
        for index, spec in enumerate(SAMPLE_SCENARIOS):
            box = QGroupBox(spec.name)
            form = QFormLayout(box)
            fields = {
                "name": self.entry(form, "Scenario name"),
                "shock": self.entry(form, "Policy change (bp)"),
                "policy": self.entry(form, "Revised policy rate (%)"),
                "casa": self.entry(form, "CASA share (%)", "Use baseline CASA"),
                "funding": self.entry(form, "New funding rate (%)", "Only after 100% baseline CASA"),
            }
            fields["policy"].textEdited.connect(lambda text, i=index: self.edit_revised_rate(i, text))
            fields["policy"].editingFinished.connect(self.queue_refresh)
            self.scenarios.append(fields)
            row.addWidget(box)
        page.addLayout(row)
        page.addWidget(label("Changes on the dashboard are measured against the first scenario. Scenario asset balances left blank use the baseline balance."))
        controls = QHBoxLayout()
        controls.addWidget(label("Earning asset mix"))
        controls.addStretch()
        add = QPushButton("Add category")
        add.clicked.connect(lambda: self.add_asset())
        remove = QPushButton("Remove selected")
        remove.clicked.connect(self.remove_assets)
        controls.addWidget(add)
        controls.addWidget(remove)
        page.addLayout(controls)
        self.mix = table(("Category", "Yield (%)", "Baseline balance", "Base", "Optimistic", "Adverse"),
                         editable=True)
        self.mix.itemChanged.connect(self.queue_refresh)
        self.mix.setMinimumHeight(210)
        page.addWidget(self.mix)
        page.addStretch()

    def build_monthly(self, page):
        self.monthly_focus = QComboBox()
        self.monthly_focus.setAccessibleName("Monthly schedule scenario")
        self.monthly_focus.currentIndexChanged.connect(self.select_monthly)
        page.addWidget(self.monthly_focus)
        self.monthly_note = label("")
        page.addWidget(self.monthly_note)
        self.monthly = table(MONTH_HEADERS)
        self.monthly.setMinimumHeight(390)
        page.addWidget(self.monthly)
        assumptions = QGroupBox("Model assumptions")
        stack = QVBoxLayout(assumptions)
        for note in ASSUMPTIONS:
            stack.addWidget(label(note))
        page.addWidget(assumptions)
        page.addStretch()

    def queue_refresh(self, *_):
        self.timer.start()

    def edit_revised_rate(self, index, raw):
        fields = self.scenarios[index]
        try:
            revised = number(raw, "revised policy rate")
            original = number(self.inputs["policy"].text(), "current policy rate")
            fields["shock"].setText(format((revised - original) * 100, ".12g"))
        except ValueError:
            fields["shock"].clear()

    def add_asset(self, values=()):
        row = self.mix.rowCount()
        self.mix.insertRow(row)
        for column, value in enumerate(values):
            self.mix.setItem(row, column, QTableWidgetItem(value))
        self.queue_refresh()

    def remove_assets(self):
        selected = {index.row() for index in self.mix.selectedIndexes()}
        for row in sorted(selected, reverse=True):
            self.mix.removeRow(row)
        self.queue_refresh()

    def load_sample(self):
        b = SAMPLE_BASELINE
        entries = {
            "months": b.months, "income": b.income, "expense": b.expense, "assets": b.assets,
            "liabilities": b.liabilities, "casa": b.casa * 100, "policy": b.policy * 100,
            "yield": b.reported_yield * 100, "cof": b.reported_cof * 100, "nim": b.reported_nim * 100,
        }
        for key, widget in self.inputs.items():
            widget.setText(f"{entries[key]:g}" if key in entries else "")
        self.cof_basis.setCurrentIndex(0)
        self.unit.setCurrentIndex(0)
        for fields, scenario in zip(self.scenarios, SAMPLE_SCENARIOS):
            fields["name"].setText(scenario.name)
            fields["shock"].setText(f"{scenario.shock_bp:g}")
            fields["casa"].clear()
            fields["funding"].clear()
        self.mix.setRowCount(0)
        for asset in b.mix:
            self.add_asset((asset.name, f"{asset.yield_rate * 100:g}", f"{asset.balance:g}"))
        self.refresh()
        self.focus.setCurrentIndex(0)
        self.tabs.setCurrentIndex(0)

    def read_inputs(self):
        def baseline_value(key, optional=False, divisor=1):
            edit = self.inputs[key]
            value = number(edit.text(), edit.accessibleName(), optional)
            return value / divisor if value is not None else None

        def cell(row, column):
            item = self.mix.item(row, column)
            return item.text().strip() if item else ""

        def scenario_value(fields, key, optional=False, divisor=1):
            edit = fields[key]
            value = number(edit.text(), edit.accessibleName(), optional)
            return value / divisor if value is not None else None

        months = baseline_value("months")
        if not months.is_integer():
            raise ValueError("Enter a positive whole number of reporting months.")
        casa = baseline_value("casa", divisor=100)
        self.inputs["funding"].setEnabled(casa == 1)
        mix = []
        overrides = [[], [], []]
        for row in range(self.mix.rowCount()):
            if not any(cell(row, column) for column in range(self.mix.columnCount())):
                continue
            name = cell(row, 0)
            rate = number(cell(row, 1), f"yield in asset row {row + 1}") / 100
            balance = number(cell(row, 2), f"balance in asset row {row + 1}")
            mix.append(Asset(name, balance, rate))
            for index, balances in enumerate(overrides):
                override = number(cell(row, index + 3), f"scenario balance in asset row {row + 1}", True)
                balances.append(balance if override is None else override)

        b = Baseline(
            int(months), baseline_value("income"), baseline_value("expense"), baseline_value("assets"),
            baseline_value("liabilities"), casa, baseline_value("policy", divisor=100),
            baseline_value("funding", True) if casa == 1 else None, tuple(mix),
            baseline_value("yield", True, 100), baseline_value("cof", True, 100),
            baseline_value("nim", True, 100), self.cof_basis.currentIndex() == 1,
        )
        scenarios = []
        for fields, balances in zip(self.scenarios, overrides):
            name = fields["name"].text().strip()
            share = scenario_value(fields, "casa", True, 100)
            share = b.casa if share is None else share
            shock = scenario_value(fields, "shock")
            if not fields["policy"].hasFocus():
                fields["policy"].setText(f"{(b.policy + shock / 10_000) * 100:.12g}")
            require_new_rate = b.casa == 1 and share < 1
            fields["funding"].setEnabled(require_new_rate)
            rate = scenario_value(fields, "funding", True, 100) if require_new_rate else None
            scenarios.append(Scenario(name, shock, share, tuple(balances), rate))
        return analyze(b, tuple(scenarios))

    def refresh(self):
        self.timer.stop()
        try:
            self.analysis = self.read_inputs()
        except (ValueError, OverflowError) as error:
            self.analysis = None
            self.set_status(f"{error} Displayed results are from the last valid inputs.", False)
            return False
        self.render_analysis()
        self.set_status("Results updated · Funding reprices at the start of month 7.", True)
        return True

    def set_status(self, message, valid):
        self.status.setText(message)
        self.status.setObjectName("valid" if valid else "invalid")
        self.status.style().unpolish(self.status)
        self.status.style().polish(self.status)
        for button in self.export_buttons:
            button.setEnabled(valid)

    def render_analysis(self):
        analysis = self.analysis
        names = [f.scenario.name for f in analysis.forecasts]
        previous = max(0, self.focus.currentIndex())
        for combo in (self.focus, self.monthly_focus):
            combo.blockSignals(True)
            combo.clear()
            combo.addItems(names)
            combo.setCurrentIndex(previous)
            combo.blockSignals(False)
        for index, name in enumerate(names):
            self.legend_labels[index].setText(f"● {name}")
            self.mix.horizontalHeaderItem(index + 3).setText(name)
        unit = self.unit.currentText()
        self.compare.setHorizontalHeaderLabels((f"Full-year metric · {unit}", *names))
        comp = comparison(analysis)
        fill(self.compare, [(title, *values) for title, _, *values in comp],
             [(None, fmt, fmt, fmt) for _, fmt, *_ in comp])
        rows = actual_rows(analysis)
        self.actual.setHorizontalHeaderLabels(("Baseline results", f"Value · {unit} / rates"))
        fill(self.actual, [(title, value) for title, value, _ in rows],
             [(None, fmt) for _, _, fmt in rows])
        recon = reconciliation(analysis)
        fill(self.recon, recon, [(None, PERCENT, PERCENT, BP)] * len(recon))
        for chart in self.charts:
            chart.forecasts = analysis.forecasts
            chart.unit = unit
            chart.update()
        self.update_focus(previous)

    def select_monthly(self, index):
        self.focus.setCurrentIndex(index)

    def update_focus(self, index):
        if index < 0 or self.analysis is None:
            return
        self.monthly_focus.blockSignals(True)
        self.monthly_focus.setCurrentIndex(index)
        self.monthly_focus.blockSignals(False)
        f = self.analysis.forecasts[index]
        y = f.year
        unit = self.unit.currentText()
        self.dashboard_label.setText(f"12-month forecast · Amounts in {unit} · Selected scenario")
        self.monthly_note.setText(f"Amounts in {unit} · Annualized rates · Month 7 highlighted")
        values = (
            f"{display(y.nii, AMOUNT)} {unit}", display(y.nim, PERCENT), display(y.asset_yield, PERCENT),
            display(y.funding_cost, PERCENT), display(y.blended_cost, PERCENT), display(f.scenario.casa, PERCENT),
        )
        for card, value in zip(self.cards, values):
            card.setText(value)
        rows = schedule(f)
        fill(self.monthly, rows, [MONTH_FORMATS] * len(rows))
        for column in range(self.monthly.columnCount()):
            self.monthly.item(6, column).setBackground(QBrush(QColor("#cce9e4")))

    def export(self, extension, writer):
        if not self.refresh():
            return
        path, _ = QFileDialog.getSaveFileName(
            self, "Export scenario analysis", f"banking_nim_analysis.{extension}",
            f"{extension.upper()} (*.{extension})",
        )
        if not path:
            return
        if Path(path).suffix.lower() != f".{extension}":
            path = f"{path}.{extension}"
            if Path(path).exists():
                reply = QMessageBox.question(self, "Replace file?", f"Replace {Path(path).name}?")
                if reply != QMessageBox.StandardButton.Yes:
                    return
        try:
            writer(path, self.analysis, self.unit.currentText())
        except (OSError, ValueError, RuntimeError) as error:
            QMessageBox.critical(self, "Export failed", str(error))
            return
        self.set_status(f"Saved {Path(path).name}", True)


def main():
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    window = Simulator()
    window.show()
    app.exec()


if __name__ == "__main__":
    main()
