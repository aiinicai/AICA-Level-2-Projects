"""Screens (tabs) and PDF report for the TDB Application Assistant."""
import html
import time

from PyQt6.QtCore import QMarginsF, Qt
from PyQt6.QtGui import QColor, QFont, QPageLayout, QPageSize, QPdfWriter, QTextDocument
from PyQt6.QtWidgets import (QCheckBox, QComboBox, QDoubleSpinBox, QFileDialog, QFormLayout,
                             QHBoxLayout, QHeaderView, QLabel, QLineEdit, QMessageBox,
                             QPlainTextEdit, QPushButton, QTableWidget, QTableWidgetItem,
                             QTextBrowser, QVBoxLayout, QWidget)

import fincore
import finhtml
import tdb_core as core

APP_NAME = "TDB Application Assistant"
PROJ_YEARS = fincore.PROJ_YEARS   # 8: a 3-year project's TDB loan runs to year 8


def money(spin_max=1e9):
    s = QDoubleSpinBox()
    s.setRange(0, spin_max)
    s.setDecimals(2)
    s.setGroupSeparatorShown(True)
    s.setMinimumHeight(30)
    return s


def fmt(x, nd=2):
    return "-" if x is None else f"{x:,.{nd}f}"


class Tab(QWidget):
    """Base: tabs report edits via self.on_change()."""
    def __init__(self, on_change):
        super().__init__()
        self.on_change = on_change


class ClientTab(Tab):
    def __init__(self, on_change):
        super().__init__(on_change)
        form = QFormLayout(self)
        self.name = QLineEdit()
        self.cin = QLineEdit()
        self.contact = QLineEdit()
        self.title = QLineEdit()
        self.tech = QLineEdit()
        self.notes = QPlainTextEdit()
        for label, w in [("Company / applicant", self.name), ("CIN", self.cin), ("Contact person and phone", self.contact),
                         ("Project title", self.title), ("Technology / product", self.tech), ("Notes", self.notes)]:
            form.addRow(label, w)
            (w.textChanged if isinstance(w, QPlainTextEdit) else w.textChanged).connect(on_change)

    def load(self, d):
        c = d.get("client", {})
        self.name.setText(c.get("name", "")); self.cin.setText(c.get("cin", ""))
        self.contact.setText(c.get("contact", "")); self.title.setText(c.get("title", ""))
        self.tech.setText(c.get("tech", "")); self.notes.setPlainText(c.get("notes", ""))

    def collect(self, d):
        d["client"] = {"name": self.name.text(), "cin": self.cin.text(), "contact": self.contact.text(),
                       "title": self.title.text(), "tech": self.tech.text(), "notes": self.notes.toPlainText()}


class EligibilityTab(Tab):
    def __init__(self, on_change):
        super().__init__(on_change)
        lay = QVBoxLayout(self)
        lay.addWidget(QLabel("Tick every statement that is true for the applicant."))
        self.boxes = {}
        for key, text, _ in core.ELIGIBILITY_QUESTIONS:
            cb = QCheckBox(text)
            cb.setMinimumHeight(28)
            cb.stateChanged.connect(self.refresh)
            cb.stateChanged.connect(on_change)
            self.boxes[key] = cb
            lay.addWidget(cb)
        self.result = QLabel()
        self.result.setWordWrap(True)
        f = QFont(); f.setBold(True); f.setPointSize(12)
        self.result.setFont(f)
        lay.addWidget(self.result)
        lay.addStretch()
        lay.addWidget(QLabel("Screening aid only. TDB decides each application on merit. Verify against the current Project Funding Guidelines."))

    def answers(self):
        return {k: cb.isChecked() for k, cb in self.boxes.items()}

    def refresh(self):
        ok, why = core.eligibility(self.answers())
        if ok:
            self.result.setText("Appears eligible on the basic conditions.\nConfirm each from records before relying on this.")
            self.result.setStyleSheet("color:#1D6B3A")
        else:
            self.result.setText("Not eligible as answered:\n- " + "\n- ".join(why))
            self.result.setStyleSheet("color:#9B2C1F")

    def load(self, d):
        a = d.get("elig", {})
        for k, cb in self.boxes.items():
            cb.blockSignals(True); cb.setChecked(bool(a.get(k, False))); cb.blockSignals(False)
        self.refresh()

    def collect(self, d):
        d["elig"] = self.answers()


class FundingTab(Tab):
    def __init__(self, on_change, on_cost):
        super().__init__(on_change)
        self.on_cost = on_cost
        lay = QVBoxLayout(self)
        form = QFormLayout()
        self.cost = money(); self.cost.setSuffix("  Rs lakh")
        self.mode = QComboBox(); self.mode.addItems(["Loan", "Equity"])
        self.share = QDoubleSpinBox(); self.share.setRange(0, 100); self.share.setSuffix(" %"); self.share.setValue(50)
        self.eq = QDoubleSpinBox(); self.eq.setRange(0, 100); self.eq.setSuffix(" %"); self.eq.setValue(25)
        self.years = QDoubleSpinBox(); self.years.setRange(0.5, 10); self.years.setSingleStep(0.5); self.years.setValue(2); self.years.setSuffix(" years")
        self.special = QCheckBox("DPIIT startup / committee-recommended higher share (up to 70%)")
        form.addRow("Project cost", self.cost)
        form.addRow("Form of assistance (loan or equity, not both)", self.mode)
        form.addRow("Loan share sought", self.share)
        form.addRow("Equity share sought", self.eq)
        form.addRow("Project duration", self.years)
        form.addRow("", self.special)
        lay.addLayout(form)
        self.summary = QLabel(); self.summary.setWordWrap(True)
        lay.addWidget(self.summary)
        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["Instalment", "Principal", "Interest", "Total"])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.verticalHeader().setVisible(False)
        lay.addWidget(self.table)
        lay.addWidget(QLabel("Indicative: 5% simple interest, drawn evenly over the project, first instalment one year after completion,\n"
                             "nine equal half-yearly principal instalments, deferred interest spread over instalments 3 to 8. Royalty is extra and not shown.\n"
                             "The loan agreement's schedule governs."))
        for w in (self.cost, self.share, self.eq, self.years):
            w.valueChanged.connect(self.recalc)
        self.mode.currentIndexChanged.connect(self.recalc)
        self.special.stateChanged.connect(self.recalc)

    def result(self):
        return core.funding(self.cost.value(), self.share.value(), self.years.value(),
                            self.special.isChecked(), self.mode.currentText(), self.eq.value())

    def recalc(self):
        r = self.result()
        self.share.setEnabled(self.mode.currentText() == "Loan")
        self.eq.setEnabled(self.mode.currentText() == "Equity")
        txt = (f"{r['mode']} from TDB: Rs {fmt(r['assist'])} lakh    Own and other funds: Rs {fmt(r['own'])} lakh\n"
               f"Earnest fee (1%, forfeited if the agreement is not signed after the Letter of Intent): Rs {fmt(r['fee'])} lakh")
        if r["schedule"]:
            txt += f"\nTotal interest over the schedule: Rs {fmt(r['total_interest'])} lakh"
        if r["warnings"]:
            txt += "\n" + "\n".join("Note: " + w for w in r["warnings"])
        self.summary.setText(txt)
        self.table.setRowCount(len(r["schedule"]))
        for i, row in enumerate(r["schedule"]):
            for j, v in enumerate([str(row["no"]), fmt(row["principal"]), fmt(row["interest"]), fmt(row["total"])]):
                it = QTableWidgetItem(v)
                it.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                self.table.setItem(i, j, it)
        self.on_cost()
        self.on_change()

    def load(self, d):
        f = d.get("fund", {})
        widgets = [self.cost, self.share, self.eq, self.years, self.mode, self.special]
        for w in widgets:
            w.blockSignals(True)
        self.cost.setValue(f.get("cost", 0)); self.share.setValue(f.get("share", 50)); self.eq.setValue(f.get("eq", 25))
        self.years.setValue(f.get("years", 2)); self.mode.setCurrentText(f.get("mode", "Loan")); self.special.setChecked(f.get("special", False))
        for w in widgets:
            w.blockSignals(False)
        self.recalc_quiet()

    def recalc_quiet(self):
        self.on_change_saved = self.on_change
        self.on_change = lambda *a: None
        try:
            self.recalc()
        finally:
            self.on_change = self.on_change_saved

    def collect(self, d):
        d["fund"] = {"cost": self.cost.value(), "share": self.share.value(), "eq": self.eq.value(),
                     "years": self.years.value(), "mode": self.mode.currentText(), "special": self.special.isChecked()}


class ProjectionsTab(Tab):
    COLS = ["Profit after tax", "Depreciation", "Interest on term debt", "Repayment due", "Net project cash flow",
            "Sales", "Variable costs", "Fixed costs (incl. depreciation, interest)"]
    KEYS = ["pat", "dep", "interest", "repay", "cf", "sales", "var", "fixed"]

    def __init__(self, on_change, get_cost):
        super().__init__(on_change)
        self.get_cost = get_cost
        self._loading = False
        lay = QVBoxLayout(self)
        lay.addWidget(QLabel("Enter projected figures in Rs lakh from the client's projections. Year 0 outlay is the project cost."))
        form = QFormLayout()
        self.debt = money(); self.nw = money()
        form.addRow("Total debt including TDB loan", self.debt)
        form.addRow("Net worth / promoters' equity", self.nw)
        lay.addLayout(form)
        self.table = QTableWidget(PROJ_YEARS, len(self.COLS))
        self.table.setHorizontalHeaderLabels(self.COLS)
        self.table.setVerticalHeaderLabels([f"Year {i + 1}" for i in range(PROJ_YEARS)])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.horizontalHeader().setMinimumSectionSize(90)
        self.table.horizontalHeader().setDefaultAlignment(Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap)
        self.table.horizontalHeader().setFixedHeight(48)
        for r in range(PROJ_YEARS):
            for c in range(len(self.COLS)):
                self.table.setItem(r, c, QTableWidgetItem(""))
        self.table.setMinimumHeight(48 + PROJ_YEARS * 30 + 6)
        lay.addWidget(self.table)
        self.out = QLabel(); self.out.setWordWrap(True)
        lay.addWidget(self.out)
        lay.addWidget(QLabel("Sales, variable and fixed costs drive break-even and the Sensitivity tab. Fixed costs include depreciation and interest."))
        self.table.itemChanged.connect(self.changed)
        self.debt.valueChanged.connect(self.changed)
        self.nw.valueChanged.connect(self.changed)

    def num(self, r, c):
        t = self.table.item(r, c).text().replace(",", "").strip()
        try:
            return float(t) if t else 0.0
        except ValueError:
            self.bad.add("Year %d / %s" % (r + 1, self.COLS[c]))
            return 0.0

    def rows(self):
        return [{k: self.num(r, c) for c, k in enumerate(self.KEYS)} for r in range(PROJ_YEARS)]

    def metrics(self):
        dscr, avg = core.dscr_rows(self.rows())
        flows = [-self.get_cost()] + [self.num(r, 4) for r in range(PROJ_YEARS)]
        return {"dscr": dscr, "avg": avg, "irr": core.irr(flows) if self.get_cost() > 0 else None,
                "payback": core.payback(flows) if self.get_cost() > 0 else None,
                "de": core.debt_equity(self.debt.value(), self.nw.value())}

    def refresh(self):
        self.bad = set()
        m = self.metrics()
        ds = ", ".join(f"Y{i + 1}: {fmt(v)}" for i, v in enumerate(m["dscr"]) if v is not None) or "-"
        irr_t = "-" if m["irr"] is None else "%.1f%%" % (m["irr"] * 100)
        pb_t = "-" if m["payback"] is None else "%.1f years" % m["payback"]
        be = ", ".join("Y%d: %.0f%% / %.0f%%" % (i + 1, b[0], b[1]) for i, b in enumerate(core.break_even(r) for r in self.rows())
                       if b[0] is not None) or "- (enter sales, variable and fixed costs)"
        self.out.setText("DSCR by year: %s\nAverage DSCR: %s    IRR: %s    Payback: %s    Debt-equity: %s\n"
                         "Break-even / cash break-even (%% of sales): %s"
                         % (ds, fmt(m["avg"]), irr_t, pb_t, fmt(m["de"]), be))
        if self.bad:
            self.out.setText(self.out.text() + "\nNot a number, treated as zero: " + "; ".join(sorted(self.bad)))
            self.out.setStyleSheet("color:#9B2C1F")
        else:
            self.out.setStyleSheet("")

    def changed(self, *a):
        self.refresh()
        if not self._loading:
            self.on_change()

    def load(self, d):
        p = d.get("proj", {})
        self._loading = True
        self.debt.setValue(p.get("debt", 0)); self.nw.setValue(p.get("nw", 0))
        grid = p.get("grid", [])
        for r in range(PROJ_YEARS):
            for c in range(len(self.COLS)):
                v = grid[r][c] if r < len(grid) and c < len(grid[r]) else ""
                self.table.item(r, c).setText(str(v))
        self._loading = False
        self.refresh()

    def fill(self, rows, debt, nw):
        """Used by the Financials tab to load its projected figures."""
        self._loading = True
        for r, row in enumerate(rows[:PROJ_YEARS]):
            for c, k in enumerate(self.KEYS):
                self.table.item(r, c).setText("%.2f" % row[k])
        self.debt.setValue(max(0.0, debt))
        self.nw.setValue(max(0.0, nw))
        self._loading = False
        self.refresh()
        self.on_change()

    def collect(self, d):
        d["proj"] = {"debt": self.debt.value(), "nw": self.nw.value(),
                     "grid": [[self.table.item(r, c).text() for c in range(len(self.COLS))] for r in range(PROJ_YEARS)]}


def proj_rows(d):
    grid = d.get("proj", {}).get("grid", [])

    def n(r, c):
        try:
            return float(str(grid[r][c]).replace(",", "") or 0)
        except (IndexError, ValueError):
            return 0.0
    return [{k: n(r, c) for c, k in enumerate(ProjectionsTab.KEYS)} for r in range(PROJ_YEARS)]


def sens_settings(d):
    s = d.get("sens", {})
    return {"tax": s.get("tax", 25.17), "rate": s.get("rate", 10.0), "min_ok": s.get("min_ok", 1.25),
            "avg_ok": s.get("avg_ok", 1.5), "custom": s.get("custom", {})}


def run_sensitivity(d):
    st = sens_settings(d)
    scen = list(core.STANDARD_SCENARIOS)
    custom_row = None
    if any(v for v in st["custom"].values()):
        short = {"price": "price %+g%%", "volume": "volume %+g%%", "var": "variable costs %+g%%",
                 "fixed": "fixed cash costs %+g%%", "rate": "rate %+g points", "overrun": "cost overrun %+g%%",
                 "delay": "delay %g year(s)"}
        custom_row = ("YOUR SCENARIO: " + ", ".join(short[k] % v for k, v in st["custom"].items() if v and k in short),
                      st["custom"])
        scen.insert(1, custom_row)
    cost = d.get("fund", {}).get("cost", 0)
    return core.sensitivity(proj_rows(d), cost, scen, st["tax"], st["rate"], st["min_ok"], st["avg_ok"]), st


def bold_label(text):
    lb = QLabel(text)
    f = QFont(); f.setBold(True)
    lb.setFont(f)
    lb.setWordWrap(True)
    return lb


def pct(x):
    return "-" if x is None else "%.1f%%" % (x * 100)


def pct0(x):
    return "-" if x is None else "%.0f%%" % x


class SensitivityTab(Tab):
    HEADS = ["Scenario", "Minimum DSCR", "Average DSCR", "IRR", "Payback (years)", "Average break-even",
             "Average cash break-even", "Result"]
    COLORS = {"Comfortable": "#1D6B3A", "Below your threshold": "#8A5300", "Cannot service debt in some year": "#9B2C1F"}

    def __init__(self, on_change, get_data):
        super().__init__(on_change)
        self.get_data = get_data
        self._loading = False
        lay = QVBoxLayout(self)
        lay.addWidget(QLabel("Tests the projections under adverse conditions. Uses the Projections tab (enter sales, "
                             "variable and fixed costs) and the project cost on the Funding tab."))
        top = QHBoxLayout()
        f1 = QFormLayout()
        f1.addRow(bold_label("Settings (apply to every row below)"))
        self.tax = QDoubleSpinBox(); self.tax.setRange(0, 60); self.tax.setSuffix(" %"); self.tax.setValue(25.17)
        self.rate = QDoubleSpinBox(); self.rate.setRange(0.1, 30); self.rate.setSuffix(" %"); self.rate.setValue(10)
        self.min_ok = QDoubleSpinBox(); self.min_ok.setRange(0, 5); self.min_ok.setSingleStep(0.05); self.min_ok.setValue(1.25)
        self.avg_ok = QDoubleSpinBox(); self.avg_ok.setRange(0, 5); self.avg_ok.setSingleStep(0.05); self.avg_ok.setValue(1.5)
        f1.addRow("Tax rate", self.tax)
        f1.addRow("Average interest rate on term debt", self.rate)
        f1.addRow("Acceptable minimum DSCR", self.min_ok)
        f1.addRow("Acceptable average DSCR", self.avg_ok)
        top.addLayout(f1)
        f2 = QFormLayout()
        f2.addRow(bold_label("Your own scenario: shows as the highlighted row under Base case (leave all zero to hide)"))
        self.custom = {}
        for k, label in core.SCENARIO_FIELDS:
            sp = QDoubleSpinBox(); sp.setRange(-100, 100 if k != "delay" else 3)
            sp.setDecimals(0 if k == "delay" else 1)
            f2.addRow(label, sp)
            self.custom[k] = sp
        top.addLayout(f2)
        lay.addLayout(top)
        btns = QHBoxLayout()
        self.b_calc = QPushButton("Recalculate"); self.b_calc.clicked.connect(self.refresh)
        self.b_clear = QPushButton("Clear my scenario"); self.b_clear.clicked.connect(self.clear_custom)
        btns.addWidget(self.b_calc); btns.addWidget(self.b_clear)
        btns.addWidget(QLabel("The table also recalculates by itself whenever you change a value."))
        btns.addStretch()
        lay.addLayout(btns)
        self.table = QTableWidget(0, len(self.HEADS))
        self.table.setHorizontalHeaderLabels(self.HEADS)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.verticalHeader().setVisible(False)
        h = self.table.horizontalHeader()
        h.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        for i in range(1, len(self.HEADS)):
            h.setSectionResizeMode(i, QHeaderView.ResizeMode.ResizeToContents)
        self.table.setWordWrap(True)
        self.table.setMinimumHeight(14 * 30 + 30)
        lay.addWidget(self.table)
        self.note = QLabel(); self.note.setWordWrap(True)
        lay.addWidget(self.note)
        lay.addWidget(QLabel("Assumptions: changes in profit are after tax; price moves sales only; volume moves sales and "
                             "variable costs; fixed cash costs exclude depreciation and interest; interest moves with the rate; "
                             "cost overrun is met by promoters (IRR and payback only); in a delay, income moves a year later "
                             "while interest and repayment fall due as scheduled."))
        for w in [self.tax, self.rate, self.min_ok, self.avg_ok] + list(self.custom.values()):
            w.valueChanged.connect(self.changed)

    def clear_custom(self):
        if self.tax.isReadOnly():      # case is view-only
            return
        for sp in self.custom.values():
            sp.setValue(0)

    def changed(self, *a):
        self.refresh()
        if not self._loading:
            self.on_change()

    def refresh(self, *a):
        d = self.get_data()
        self.collect(d)
        res, st = run_sensitivity(d)
        self.table.setRowCount(len(res))
        for i, r in enumerate(res):
            vals = [r["name"], fmt(r["min"]), fmt(r["avg"]), pct(r["irr"]),
                    "-" if r["payback"] is None else "%.1f" % r["payback"], pct0(r["be_avg"]), pct0(r["cbe_avg"]), r["verdict"]]
            for j, v in enumerate(vals):
                it = QTableWidgetItem(v)
                if j:
                    it.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                if j == len(vals) - 1 and r["verdict"] in self.COLORS:
                    it.setForeground(QColor(self.COLORS[r["verdict"]]))
                if r["name"].startswith("YOUR SCENARIO"):
                    it.setBackground(QColor("#FFF3C4"))
                    f = it.font(); f.setBold(True); it.setFont(f)
                if j == 0:
                    it.setToolTip(r["name"])
                self.table.setItem(i, j, it)
        self.table.resizeRowsToContents()
        weak = [r["name"] for r in res[1:] if r["verdict"] != "Comfortable" and r["avg"] is not None]
        if res and res[0]["avg"] is None:
            self.note.setText("Enter interest and repayment on the Projections tab to see DSCR results.")
        elif weak:
            self.note.setText("Below your acceptable DSCR in: " + "; ".join(weak) + ".")
        else:
            self.note.setText("Debt service stays within your thresholds in every scenario.")

    def load(self, d):
        st = sens_settings(d)
        self._loading = True
        self.tax.setValue(st["tax"]); self.rate.setValue(st["rate"])
        self.min_ok.setValue(st["min_ok"]); self.avg_ok.setValue(st["avg_ok"])
        for k, sp in self.custom.items():
            sp.setValue(st["custom"].get(k, 0))
        self._loading = False

    def collect(self, d):
        d["sens"] = {"tax": self.tax.value(), "rate": self.rate.value(), "min_ok": self.min_ok.value(),
                     "avg_ok": self.avg_ok.value(), "custom": {k: sp.value() for k, sp in self.custom.items()}}


class ChecklistTab(Tab):
    """Document checklist: tick, item, remarks."""
    def __init__(self, on_change, items, key, heads):
        super().__init__(on_change)
        self.items, self.key = items, key
        self._loading = False
        lay = QVBoxLayout(self)
        self.progress = QLabel()
        lay.addWidget(self.progress)
        self.table = QTableWidget(len(items), 3)
        self.table.setHorizontalHeaderLabels(heads)
        h = self.table.horizontalHeader()
        h.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        h.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        h.setSectionResizeMode(2, QHeaderView.ResizeMode.Interactive)
        self.table.setColumnWidth(2, 260)
        self.table.verticalHeader().setVisible(False)
        self.table.setWordWrap(True)
        for i, text in enumerate(items):
            chk = QTableWidgetItem(); chk.setFlags(Qt.ItemFlag.ItemIsUserCheckable | Qt.ItemFlag.ItemIsEnabled)
            chk.setCheckState(Qt.CheckState.Unchecked)
            self.table.setItem(i, 0, chk)
            t = QTableWidgetItem(text); t.setFlags(Qt.ItemFlag.ItemIsEnabled)
            self.table.setItem(i, 1, t)
            self.table.setItem(i, 2, QTableWidgetItem(""))
        self.table.resizeRowsToContents()
        self.table.setMinimumHeight(len(items) * 34 + 30)
        lay.addWidget(self.table)
        self.table.itemChanged.connect(self.changed)

    def done(self):
        return sum(1 for i in range(len(self.items)) if self.table.item(i, 0).checkState() == Qt.CheckState.Checked)

    def changed(self, *a):
        self.progress.setText(f"{self.done()} of {len(self.items)} ready")
        if not self._loading:
            self.on_change()

    def load(self, d):
        s = d.get(self.key, {})
        ticks, notes = s.get("ticks", []), s.get("notes", [])
        self._loading = True
        for i in range(len(self.items)):
            self.table.item(i, 0).setCheckState(Qt.CheckState.Checked if i < len(ticks) and ticks[i] else Qt.CheckState.Unchecked)
            self.table.item(i, 2).setText(notes[i] if i < len(notes) else "")
        self._loading = False
        self.changed()

    def collect(self, d):
        d[self.key] = {"ticks": [self.table.item(i, 0).checkState() == Qt.CheckState.Checked for i in range(len(self.items))],
                       "notes": [self.table.item(i, 2).text() for i in range(len(self.items))]}


class ReviewTab(Tab):
    def __init__(self, on_change):
        super().__init__(on_change)
        self._loading = False
        lay = QVBoxLayout(self)
        lay.addWidget(QLabel("CA review before submission. This is a review record, not a certificate. "
                             "Confirm with TDB whether any certificate is needed with Form-A."))
        self.table = QTableWidget(len(core.REVIEW_CHECKS), 3)
        self.table.setHorizontalHeaderLabels(["Check", "Finding", "Remarks"])
        h = self.table.horizontalHeader()
        h.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        h.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        h.setSectionResizeMode(2, QHeaderView.ResizeMode.Interactive)
        self.table.setColumnWidth(2, 260)
        self.table.verticalHeader().setVisible(False)
        self.table.setWordWrap(True)
        self.combos = []
        for i, text in enumerate(core.REVIEW_CHECKS):
            t = QTableWidgetItem(text); t.setFlags(Qt.ItemFlag.ItemIsEnabled)
            self.table.setItem(i, 0, t)
            cb = QComboBox(); cb.addItems(core.FINDINGS)
            cb.currentIndexChanged.connect(self.changed)
            self.table.setCellWidget(i, 1, cb)
            self.combos.append(cb)
            self.table.setItem(i, 2, QTableWidgetItem(""))
        self.table.resizeRowsToContents()
        lay.addWidget(self.table)
        form = QFormLayout()
        self.obs = QPlainTextEdit(); self.obs.setMaximumHeight(90)
        self.reviewer = QLineEdit(); self.memno = QLineEdit(); self.udin = QLineEdit(); self.date = QLineEdit()
        form.addRow("Observations for the client", self.obs)
        form.addRow("Reviewing CA", self.reviewer)
        form.addRow("Membership no.", self.memno)
        form.addRow("UDIN (only if a certificate is issued)", self.udin)
        form.addRow("Review date", self.date)
        lay.addLayout(form)
        self.status = QLabel(); f = QFont(); f.setBold(True); self.status.setFont(f)
        lay.addWidget(self.status)
        self.table.itemChanged.connect(self.changed)
        for w in (self.reviewer, self.memno, self.udin, self.date):
            w.textChanged.connect(self.changed)
        self.obs.textChanged.connect(self.changed)

    def findings(self):
        return [cb.currentText() for cb in self.combos]

    def status_text(self):
        f = self.findings()
        q, o = f.count("Query to client"), f.count("Not checked")
        if q:
            return f"Return to client: {q} query(ies) open"
        if o:
            return f"{o} item(s) still to be checked"
        return "Review complete, ready for management sign-off"

    def changed(self, *a):
        self.status.setText("Status: " + self.status_text())
        if not self._loading:
            self.on_change()

    def load(self, d):
        r = d.get("review", {})
        self._loading = True
        fs, rm = r.get("findings", []), r.get("remarks", [])
        for i, cb in enumerate(self.combos):
            cb.setCurrentText(fs[i] if i < len(fs) else "Not checked")
            self.table.item(i, 2).setText(rm[i] if i < len(rm) else "")
        self.obs.setPlainText(r.get("obs", "")); self.reviewer.setText(r.get("reviewer", ""))
        self.memno.setText(r.get("memno", "")); self.udin.setText(r.get("udin", "")); self.date.setText(r.get("date", ""))
        self._loading = False
        self.changed()

    def collect(self, d):
        d["review"] = {"findings": self.findings(), "remarks": [self.table.item(i, 2).text() for i in range(len(self.combos))],
                       "obs": self.obs.toPlainText(), "reviewer": self.reviewer.text(), "memno": self.memno.text(),
                       "udin": self.udin.text(), "date": self.date.text()}


def build_report(d):
    e = html.escape
    c = d.get("client", {})
    ok, why = core.eligibility(d.get("elig", {}))
    fd = d.get("fund", {})
    fr = core.funding(fd.get("cost", 0), fd.get("share", 50), fd.get("years", 2), fd.get("special", False),
                      fd.get("mode", "Loan"), fd.get("eq", 25))
    p = d.get("proj", {})
    grid = p.get("grid", [])

    def n(r, cidx):
        try:
            return float(str(grid[r][cidx]).replace(",", "") or 0)
        except (IndexError, ValueError):
            return 0.0
    rows = proj_rows(d)
    dscr, avg = core.dscr_rows(rows)
    flows = [-fd.get("cost", 0)] + [n(r, 4) for r in range(PROJ_YEARS)]
    irr_v = core.irr(flows) if fd.get("cost", 0) > 0 else None
    pb = core.payback(flows) if fd.get("cost", 0) > 0 else None
    de = core.debt_equity(p.get("debt", 0), p.get("nw", 0))
    docs = d.get("docs", {})
    ticks, dn = docs.get("ticks", []), docs.get("notes", [])
    rv = d.get("review", {})
    fnd, rem = rv.get("findings", []), rv.get("remarks", [])

    def tr(*cells, th=False):
        tag = "th" if th else "td"
        return "<tr>" + "".join(f"<{tag}>{x}</{tag}>" for x in cells) + "</tr>"

    meta = d.get("_meta", {})
    h = ["<html><body style='font-family:Arial;font-size:10pt'>",
         f"<h2>TDB application file: {e(c.get('name', ''))}</h2>",
         f"<p><b>Status:</b> {e(meta.get('status', '-'))} &nbsp; <b>Case owner:</b> {e(meta.get('owner', '-'))}<br>"
         f"<b>Generated by:</b> {e(meta.get('generated_by', '-'))} on {e(meta.get('generated_at', '-'))}</p>",
         f"<p>CIN: {e(c.get('cin', ''))} &nbsp; Contact: {e(c.get('contact', ''))}<br>Project: {e(c.get('title', ''))}<br>Technology: {e(c.get('tech', ''))}</p>",
         "<h3>1. Eligibility screening</h3>",
         "<p>" + ("Appears eligible on the basic conditions." if ok else "Not eligible as answered:<br>- " + "<br>- ".join(map(e, why))) + "</p>",
         "<h3>2. Funding (Rs lakh)</h3>",
         f"<p>Project cost: {fmt(fd.get('cost', 0))}<br>{e(fr['mode'])} from TDB: {fmt(fr['assist'])} ({fr['share']:.0f}%)<br>"
         f"Own and other funds: {fmt(fr['own'])}<br>Earnest fee (1%): {fmt(fr['fee'])}<br>Project duration: {fd.get('years', 2)} years</p>"]
    if fr["warnings"]:
        h.append("<p><i>" + "<br>".join(map(e, fr["warnings"])) + "</i></p>")
    if fr["schedule"]:
        h.append("<table border='1' cellspacing='0' cellpadding='3' width='100%'>" + tr("Instalment", "Principal", "Interest", "Total", th=True))
        for r in fr["schedule"]:
            h.append(tr(r["no"], fmt(r["principal"]), fmt(r["interest"]), fmt(r["total"])))
        h.append("</table><p><i>Indicative schedule; the loan agreement governs. Royalty not included.</i></p>")
    h.append("<h3>3. Projections and ratios (Rs lakh)</h3>")
    h.append("<table border='1' cellspacing='0' cellpadding='3' width='100%'>" + tr("Year", "PAT", "Depreciation", "Interest", "Repayment", "DSCR", th=True))
    for i, r in enumerate(rows):
        h.append(tr(i + 1, fmt(r["pat"]), fmt(r["dep"]), fmt(r["interest"]), fmt(r["repay"]), fmt(dscr[i])))
    h.append("</table>")
    irr_t = "-" if irr_v is None else "%.1f%%" % (irr_v * 100)
    pb_t = "-" if pb is None else "%.1f years" % pb
    h.append("<p>Average DSCR: %s &nbsp; IRR: %s &nbsp; Payback: %s &nbsp; Debt-equity: %s</p>" % (fmt(avg), irr_t, pb_t, fmt(de)))
    h.append("<p>Break-even / cash break-even (% of sales): " + (", ".join(
        "Y%d: %.0f%% / %.0f%%" % (i + 1, b[0], b[1]) for i, b in enumerate(core.break_even(r) for r in rows) if b[0] is not None) or "-") + "</p>")
    sres, sst = run_sensitivity(d)
    h.append("<h3>3A. Sensitivity analysis</h3><p>Tax %.2f%%; interest rate %.2f%%; acceptable DSCR: minimum %.2f, average %.2f.</p>"
             % (sst["tax"], sst["rate"], sst["min_ok"], sst["avg_ok"]))
    heads = ["Scenario", "Min DSCR", "Avg DSCR", "IRR", "Payback (yrs)", "BEP", "Cash BEP", "Result"]
    widths = [28, 8, 8, 10, 9, 7, 9, 21]
    h.append("<table border='1' cellspacing='0' cellpadding='3' width='100%'><tr>" + "".join(
        "<th width='%d%%'>%s</th>" % (w, x) for w, x in zip(widths, heads)) + "</tr>")
    for r in sres:
        h.append(tr(e(r["name"]), fmt(r["min"]), fmt(r["avg"]), pct(r["irr"]),
                    "-" if r["payback"] is None else "%.1f" % r["payback"], pct0(r["be_avg"]), pct0(r["cbe_avg"]), e(r["verdict"])))
    h.append("</table><p><i>BEP: average break-even, % of sales. Profit changes after tax. Price moves sales only; volume moves sales and variable costs; "
             "overrun met by promoters; in a delay, income shifts a year while debt service stays on schedule.</i></p>")
    h.append(finhtml.report_html(fincore.model(d)))
    h.append("<h3>4. Document checklist</h3><table border='1' cellspacing='0' cellpadding='3' width='100%'>" + tr("Status", "Document", "Remarks", th=True))
    for i, name in enumerate(core.DOCUMENTS):
        ready = i < len(ticks) and ticks[i]
        h.append(tr("Ready" if ready else "Pending", e(name), e(dn[i]) if i < len(dn) else ""))
    h.append("</table><h3>5. CA review</h3><table border='1' cellspacing='0' cellpadding='3' width='100%'>" + tr("Check", "Finding", "Remarks", th=True))
    for i, name in enumerate(core.REVIEW_CHECKS):
        h.append(tr(e(name), e(fnd[i]) if i < len(fnd) else "Not checked", e(rem[i]) if i < len(rem) else ""))
    h.append("</table>")
    wf = d.get("workflow", [])
    if wf:
        h.append("<h3>6. Review history</h3><table border='1' cellspacing='0' cellpadding='3' width='100%'>" + tr("When", "By", "From", "To", "Note", th=True))
        for x in wf:
            h.append(tr(e(time.strftime("%d-%m-%Y %H:%M", time.localtime(x.get("ts", 0)))), e(x.get("by", "")),
                        e(x.get("from", "")), e(x.get("to", "")), e(x.get("note", ""))))
        h.append("</table>")
    h.append(f"<p>Observations: {e(rv.get('obs', ''))}</p>")
    h.append(f"<p>Reviewed by: {e(rv.get('reviewer', ''))} &nbsp; M.No.: {e(rv.get('memno', ''))} &nbsp; UDIN: {e(rv.get('udin', ''))} &nbsp; Date: {e(rv.get('date', ''))}</p>")
    h.append("<p><small>Screening and review record prepared with the TDB Application Assistant. Not issued by TDB. "
             "Rules summarised from TDB's published guidelines; verify against current guidelines before submission.</small></p></body></html>")
    return "\n".join(h)


def write_pdf(html_text, path):
    doc = QTextDocument()
    doc.setHtml(html_text)
    w = QPdfWriter(path)
    w.setPageSize(QPageSize(QPageSize.PageSizeId.A4))
    w.setPageMargins(QMarginsF(15, 15, 15, 15), QPageLayout.Unit.Millimeter)
    doc.print(w)


class ReportTab(Tab):
    def __init__(self, get_data, on_export=None):
        super().__init__(lambda: None)
        self.get_data = get_data
        self.on_export = on_export
        lay = QVBoxLayout(self)
        bar = QHBoxLayout()
        b1 = QPushButton("Refresh preview"); b2 = QPushButton("Export PDF")
        b1.clicked.connect(self.refresh); b2.clicked.connect(self.export)
        bar.addWidget(b1); bar.addWidget(b2); bar.addStretch()
        lay.addLayout(bar)
        self.view = QTextBrowser()
        lay.addWidget(self.view)

    def refresh(self):
        self.view.setHtml(build_report(self.get_data()))

    def export(self):
        d = self.get_data()
        name = (d.get("client", {}).get("name") or "TDB case").strip()
        safe = "".join(ch for ch in name if ch.isalnum() or ch in " ._-") or "TDB case"
        path, _ = QFileDialog.getSaveFileName(self, "Export PDF", safe + " - TDB file.pdf", "PDF (*.pdf)")
        if path:
            write_pdf(build_report(d), path)
            if self.on_export:
                self.on_export(path)
            QMessageBox.information(self, APP_NAME, "PDF saved.")

