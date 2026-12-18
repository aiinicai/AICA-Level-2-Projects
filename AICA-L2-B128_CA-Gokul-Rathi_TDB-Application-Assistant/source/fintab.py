"""Financials screen: past statements, analysis, assumptions, projected statements."""
import os

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QGuiApplication, QKeySequence
from PyQt6.QtWidgets import (QDoubleSpinBox, QFileDialog, QFormLayout, QHBoxLayout, QHeaderView, QLabel, QLineEdit,
                             QMessageBox, QPushButton, QTableWidget, QTableWidgetItem, QTabWidget, QTextBrowser,
                             QVBoxLayout, QWidget)

import fincore as fc
import finhtml
from tabs import APP_NAME, Tab


class PasteTable(QTableWidget):
    """Ctrl+V pastes tab-separated text (from Excel or Tally) starting at the selected cell."""
    def keyPressEvent(self, ev):
        if ev.matches(QKeySequence.StandardKey.Paste):
            text = QGuiApplication.clipboard().text()
            r0, c0 = max(0, self.currentRow()), max(0, self.currentColumn())
            for i, line in enumerate(text.splitlines()):
                for j, cell in enumerate(line.split("\t")):
                    r, c = r0 + i, c0 + j
                    it = self.item(r, c) if r < self.rowCount() and c < self.columnCount() else None
                    if it is not None and it.flags() & Qt.ItemFlag.ItemIsEditable:
                        it.setText(cell.strip())
            return
        super().keyPressEvent(ev)


def grid_table(rows, cols, row_labels, col_labels, width=None):
    t = PasteTable(rows, cols)
    t.setVerticalHeaderLabels(row_labels)
    t.setHorizontalHeaderLabels(col_labels)
    t.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
    t.verticalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Fixed)
    t.verticalHeader().setDefaultSectionSize(26)
    t.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    t.setFixedHeight(34 + rows * 26 + 4)
    for r in range(rows):
        for c in range(cols):
            it = QTableWidgetItem("")
            it.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            t.setItem(r, c, it)
    return t


def edit_button(text, fn):
    b = QPushButton(text)
    b.setProperty("edits", True)   # disabled automatically when the case is view-only
    b.clicked.connect(fn)
    return b


class FinancialsTab(Tab):
    def __init__(self, on_change, get_data, apply_to_projections):
        super().__init__(on_change)
        self.get_data = get_data
        self.apply_to_projections = apply_to_projections
        self._loading = False
        lay = QVBoxLayout(self)
        self.sub = QTabWidget()
        lay.addWidget(self.sub)
        self.sub.addTab(self._past_page(), "1  Past statements")
        self.analysis = QTextBrowser()
        self.sub.addTab(self.analysis, "2  Analysis")
        self.sub.addTab(self._asm_page(), "3  Assumptions")
        self.sub.addTab(self._proj_page(), "4  Projected statements")
        self.sub.currentChanged.connect(lambda _i: self.refresh())

    # ----- page 1
    def _past_page(self):
        w = QWidget(); lay = QVBoxLayout(w)
        lay.addWidget(QLabel("Three audited years in Rs lakh, oldest first. Type, paste from Excel (Ctrl+V), or import the template. "
                             "Expenses are positive numbers."))
        bar = QHBoxLayout()
        b1 = QPushButton("Save blank Excel template..."); b1.clicked.connect(self.save_template)
        b2 = edit_button("Import filled template...", self.import_excel)
        bar.addWidget(b1); bar.addWidget(b2); bar.addStretch()
        lay.addLayout(bar)
        yb = QHBoxLayout(); yb.addWidget(QLabel("Year names:"))
        self.year_edits = []
        for i, d in enumerate(fc.DEFAULT_LABELS):
            le = QLineEdit(d); le.textChanged.connect(self.changed)
            self.year_edits.append(le); yb.addWidget(le)
        lay.addLayout(yb)
        self.bs_table = grid_table(len(fc.BS_LINES), fc.N_PAST, [l for _, l in fc.BS_LINES], ["Year 1", "Year 2", "Year 3"])
        self.pl_table = grid_table(len(fc.PL_LINES), fc.N_PAST, [l for _, l in fc.PL_LINES], ["Year 1", "Year 2", "Year 3"])
        for t in (self.bs_table, self.pl_table):
            t.itemChanged.connect(self.changed)
            t.verticalHeader().setMinimumWidth(380)
        lay.addWidget(QLabel("Balance sheet"))
        lay.addWidget(self.bs_table)
        lay.addWidget(QLabel("Profit and loss"))
        lay.addWidget(self.pl_table)
        self.past_note = QLabel(); self.past_note.setWordWrap(True)
        lay.addWidget(self.past_note)
        return w

    def save_template(self):
        path, _ = QFileDialog.getSaveFileName(self, "Save template", "TDB past financials template.xlsx", "Excel (*.xlsx)")
        if path:
            fc.make_template(path)
            QMessageBox.information(self, APP_NAME, "Template saved. Fill it in Excel, then use Import filled template.")

    def import_excel(self):
        path, _ = QFileDialog.getOpenFileName(self, "Import filled template", "", "Excel (*.xlsx)")
        if not path:
            return
        try:
            data, msgs = fc.import_template(path)
        except Exception as ex:   # unreadable or wrong file
            QMessageBox.warning(self, APP_NAME, "Could not read the file: %s" % ex)
            return
        self.apply_imported(data)
        txt = "Imported. Check every line against the audited accounts."
        if msgs:
            txt += "\n\nNotes:\n" + "\n".join(msgs[:15])
        QMessageBox.information(self, APP_NAME, txt)

    def apply_imported(self, data):
        self._loading = True
        for le, y in zip(self.year_edits, data["years"]):
            le.setText(y)
        for table, lines, block in ((self.bs_table, fc.BS_LINES, "bs"), (self.pl_table, fc.PL_LINES, "pl")):
            for r, (key, _) in enumerate(lines):
                vals = data[block].get(key, [0.0] * fc.N_PAST)
                for c in range(fc.N_PAST):
                    v = vals[c]
                    table.item(r, c).setText("" if v == 0 else ("%.2f" % v).rstrip("0").rstrip("."))
        self._loading = False
        self.changed()

    # ----- page 3
    def _asm_page(self):
        w = QWidget(); lay = QVBoxLayout(w)
        lay.addWidget(QLabel("Drivers for the projection. The suggestions come from the last audited year. They are a starting point only: "
                             "set each figure to what the client can support."))
        bar = QHBoxLayout()
        bar.addWidget(edit_button("Fill suggested values", self.fill_suggested)); bar.addStretch()
        lay.addLayout(bar)
        form = QFormLayout()
        self.sc = {}
        for k, label, d in fc.ASM_SCALARS:
            sp = QDoubleSpinBox(); sp.setRange(-1e9, 1e9); sp.setDecimals(2); sp.setValue(d); sp.setMinimumHeight(28)
            sp.valueChanged.connect(self.asm_changed)
            self.sc[k] = sp
            form.addRow(label, sp)
        lay.addLayout(form)
        self.asm_table = grid_table(fc.PROJ_YEARS, len(fc.ASM_COLS), ["Year %d" % (i + 1) for i in range(fc.PROJ_YEARS)],
                                    [l for _, l in fc.ASM_COLS])
        self.asm_table.horizontalHeader().setDefaultAlignment(Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap)
        self.asm_table.horizontalHeader().setFixedHeight(56)
        self.asm_table.setFixedHeight(56 + fc.PROJ_YEARS * 26 + 4)
        self.asm_table.itemChanged.connect(self.asm_changed)
        lay.addWidget(self.asm_table)
        self.asm_note = QLabel(); self.asm_note.setWordWrap(True)
        lay.addWidget(self.asm_note)
        lay.addWidget(QLabel("Project cost, the TDB loan and its repayment schedule come from the Funding tab. The project cost is spread "
                             "evenly over the project years and treated as capital expenditure."))
        return w

    def fill_suggested(self):
        m = self.model()
        scalars, grid = fc.suggest(m["pl"], m["bs"])
        self._loading = True
        for k, v in scalars.items():
            self.sc[k].setValue(v)
        for t in range(fc.PROJ_YEARS):
            for c in range(len(fc.ASM_COLS)):
                self.asm_table.item(t, c).setText(("%.2f" % grid[t][c]).rstrip("0").rstrip("."))
        self._filled = True
        self._loading = False
        self.asm_changed()

    def asm_changed(self, *a):
        self._filled = True
        self.changed()

    # ----- page 4
    def _proj_page(self):
        w = QWidget(); lay = QVBoxLayout(w)
        bar = QHBoxLayout()
        bar.addWidget(edit_button("Use these figures in Projections and Sensitivity", self.use_in_projections)); bar.addStretch()
        lay.addLayout(bar)
        self.proj_view = QTextBrowser()
        lay.addWidget(self.proj_view)
        return w

    def use_in_projections(self):
        m = self.model()
        p = m["proj"]
        if m["asm"] is None or p is None or p.get("error"):
            QMessageBox.warning(self, APP_NAME, (p or {}).get("error") or "Set the assumptions first.")
            return
        if QMessageBox.question(self, APP_NAME, "This replaces the figures on the Projections tab with the %d projected years "
                                "(PAT, depreciation, term-loan interest and repayment, cash flow, sales, variable and fixed costs, "
                                "debt and net worth).\nContinue?" % fc.PROJ_YEARS) != QMessageBox.StandardButton.Yes:
            return
        self.apply_to_projections(p["rows"], p["debt"], p["nw"])
        QMessageBox.information(self, APP_NAME, "Done. The Projections, Sensitivity and Report tabs now use these figures.")

    # ----- data
    _filled = False

    def model(self):
        d = {}
        self.collect(d)
        d["fund"] = self.get_data().get("fund", {})
        return fc.model(d)

    def refresh(self):
        m = self.model()
        t = [fc.bs_totals(m["bs"], i) for i in range(fc.N_PAST)]
        if m["has_past"]:
            self.past_note.setText("Balance sheet difference (assets less liabilities): " + ",  ".join(
                "%s %s" % (m["labels"][i], finhtml.num(t[i]["diff"])) for i in range(fc.N_PAST)) + ".  Each should be nil.")
            bad = any(abs(x["diff"]) > 0.5 for x in t)
            self.past_note.setStyleSheet("color:#9B2C1F" if bad else "color:#1D6B3A")
        else:
            self.past_note.setText("")
        i = self.sub.currentIndex()
        if i == 1:
            self.analysis.setHtml(finhtml.past_html(m))
        elif i == 3:
            self.proj_view.setHtml(finhtml.proj_html(m))
        self.asm_note.setText("Nothing set yet. Press 'Fill suggested values' to begin." if not self._filled else "")

    def changed(self, *a):
        if self._loading:
            return
        self.refresh()
        self.on_change()

    def load(self, d):
        f = d.get("fin", {})
        self._loading = True
        for le, y in zip(self.year_edits, (f.get("years") or fc.DEFAULT_LABELS)):
            le.setText(y)
        for table, lines, block in ((self.bs_table, fc.BS_LINES, "bs"), (self.pl_table, fc.PL_LINES, "pl")):
            for r, (key, _) in enumerate(lines):
                cells = (f.get(block) or {}).get(key, [])
                for c in range(fc.N_PAST):
                    table.item(r, c).setText(str(cells[c]) if c < len(cells) else "")
        a = f.get("asm") or {}
        self._filled = bool(a.get("filled"))
        for k, label, dflt in fc.ASM_SCALARS:
            self.sc[k].setValue(fc.parse_num((a.get("scalars") or {}).get(k, dflt))[0])
        raw = a.get("grid") or []
        for t in range(fc.PROJ_YEARS):
            for c in range(len(fc.ASM_COLS)):
                self.asm_table.item(t, c).setText(str(raw[t][c]) if t < len(raw) and c < len(raw[t]) else "")
        self._loading = False
        self.refresh()

    def collect(self, d):
        d["fin"] = {"years": [le.text() for le in self.year_edits],
                    "bs": {k: [self.bs_table.item(r, c).text() for c in range(fc.N_PAST)] for r, (k, _) in enumerate(fc.BS_LINES)},
                    "pl": {k: [self.pl_table.item(r, c).text() for c in range(fc.N_PAST)] for r, (k, _) in enumerate(fc.PL_LINES)},
                    "asm": {"filled": self._filled, "scalars": {k: self.sc[k].value() for k in self.sc},
                            "grid": [[self.asm_table.item(t, c).text() for c in range(len(fc.ASM_COLS))] for t in range(fc.PROJ_YEARS)]}}
