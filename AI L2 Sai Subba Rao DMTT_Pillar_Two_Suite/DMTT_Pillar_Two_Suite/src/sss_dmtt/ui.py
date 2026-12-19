"""Main window and screens (PySide6)."""
from __future__ import annotations

import os
import sys
import tempfile
from dataclasses import replace
from pathlib import Path

from PySide6.QtCore import QObject, Qt, QThread, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtCore import QUrl
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QDoubleSpinBox, QFileDialog, QFormLayout, QGroupBox, QHBoxLayout,
                               QInputDialog, QLabel, QLineEdit, QMainWindow, QMessageBox, QPlainTextEdit, QPushButton, QStackedWidget,
                               QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

from . import content as C
from . import engine as E
from . import loader
from . import rules as R
from .exporter import export, export_pack
from .masterfile import build_masterfile
from .oecd_library import Library
from .ui_kit import QSS, SectionView, make_table, render_blocks, title_block

APP_ROOT = Path(__file__).resolve().parents[2]


def _icon(name, color="#D6DCE8"):
    try:
        import qtawesome as qta
        return qta.icon(name, color=color)
    except Exception:  # noqa: BLE001
        return None


# ----------------------------------------------------------------------------- state
class AppState(QObject):
    changed = Signal()

    def __init__(self):
        super().__init__()
        self.entities = []
        self.group = None
        self.settings = E.Settings()
        self.custom = None
        self.company = {"group_name": "", "firm": R.FIRM_NAME, "prepared_by": "", "engagement": ""}
        self.results = None
        self.out_dir = str(APP_ROOT / "reports")

    def recompute(self, emit=True):
        self.results = E.compute_all(self.entities, self.settings) if self.entities else None
        if emit:
            self.changed.emit()

    def ctx(self):
        return C.Context(self.results, self.group, self.company, self.custom)


# ----------------------------------------------------------------------------- generic pages
class Page(QWidget):
    needs_data = True

    def __init__(self, win):
        super().__init__()
        self.setObjectName("page")
        self.win = win
        self.state = win.state

    def refresh(self):
        pass

    def empty_state(self, lay):
        lay.addWidget(title_block("No data loaded yet", "Start with Upload trial balances on the Engagement & Upload screen."))
        b = QPushButton("Go to Engagement & Upload")
        b.setObjectName("gold")
        b.clicked.connect(lambda: self.win.goto("upload"))
        lay.addWidget(b, alignment=Qt.AlignLeft)
        lay.addStretch(1)


class SectionPage(Page):
    def __init__(self, win, title, subtitle, builder, needs_data=True):
        super().__init__(win)
        self.title, self.subtitle, self.builder = title, subtitle, builder
        self.needs_data = needs_data
        self.lay = QVBoxLayout(self)
        self.lay.setContentsMargins(24, 18, 0, 0)
        self.view = None

    def _clear(self):
        while self.lay.count():
            it = self.lay.takeAt(0)
            w = it.widget()
            if w:
                w.deleteLater()

    def refresh(self):
        self._clear()
        if self.needs_data and self.state.results is None:
            self.empty_state(self.lay)
            return
        self.lay.addWidget(title_block(self.title, self.subtitle))
        self.view = SectionView()
        secs = self.builder(self.state.ctx())
        for s in secs:
            pass
        self.view.show_sections(secs if len(secs) > 1 else secs)
        self.lay.addWidget(self.view, 1)


def _one(sid):
    return lambda ctx: [C.build_section(sid, ctx)]


# ----------------------------------------------------------------------------- engagement & upload
class UploadPage(Page):
    needs_data = False

    def __init__(self, win):
        super().__init__(win)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 18, 24, 18)
        lay.addWidget(title_block("Engagement & Upload", "Upload one trial balance workbook per Kuwaiti entity and, optionally, the group profile workbook. Company details fill in from the files and stay editable."))
        row = QHBoxLayout()
        self.btn_up = QPushButton("Upload trial balances")
        self.btn_up.setObjectName("gold")
        self.btn_up.clicked.connect(self.pick_tbs)
        self.btn_grp = QPushButton("Upload group profile (optional)")
        self.btn_grp.clicked.connect(self.pick_group)
        self.btn_tpl = QPushButton("Save blank TB template")
        self.btn_tpl.setObjectName("ghost")
        self.btn_tpl.clicked.connect(self.save_template)
        self.btn_clear = QPushButton("Clear all")
        self.btn_clear.setObjectName("ghost")
        self.btn_clear.clicked.connect(self.clear_all)
        for b in (self.btn_up, self.btn_grp, self.btn_tpl, self.btn_clear):
            row.addWidget(b)
        row.addStretch(1)
        lay.addLayout(row)
        self.status = QLabel("")
        self.status.setObjectName("note")
        self.status.setWordWrap(True)
        lay.addWidget(self.status)
        box = QGroupBox("Company details")
        form = QFormLayout(box)
        self.f_group, self.f_firm, self.f_prep, self.f_eng = QLineEdit(), QLineEdit(), QLineEdit(), QLineEdit()
        for lab, w, key in (("Group name", self.f_group, "group_name"), ("Firm", self.f_firm, "firm"),
                            ("Prepared by", self.f_prep, "prepared_by"), ("Engagement reference", self.f_eng, "engagement")):
            form.addRow(lab, w)
            w.editingFinished.connect(lambda k=key, w=w: self._set_company(k, w.text()))
        self.fx = QDoubleSpinBox()
        self.fx.setDecimals(4)
        self.fx.setRange(0.01, 100)
        self.fx.setValue(self.state.settings.fx)
        self.fx.setMaximumWidth(240)
        self.fx.valueChanged.connect(self._fx)
        form.addRow("FX rate (EUR per KWD)", self.fx)
        lay.addWidget(box)
        lay.addWidget(QLabel("Loaded entities"))
        self.tbl_holder = QVBoxLayout()
        lay.addLayout(self.tbl_holder)
        self.btn_rm = QPushButton("Remove selected entity")
        self.btn_rm.setObjectName("ghost")
        self.btn_rm.clicked.connect(self.remove_selected)
        lay.addWidget(self.btn_rm, alignment=Qt.AlignLeft)
        lay.addStretch(1)
        self.table = None

    # -- actions
    def _set_company(self, k, v):
        self.state.company[k] = v.strip()
        self.state.changed.emit()

    def _fx(self, v):
        self.state.settings.fx = float(v)
        self.state.recompute()

    def pick_tbs(self):
        paths, _ = QFileDialog.getOpenFileNames(self, "Select trial balance workbooks", "", "Excel workbooks (*.xlsx *.xlsm)")
        if paths:
            self.load_paths(paths)

    def pick_group(self):
        p, _ = QFileDialog.getOpenFileName(self, "Select group profile workbook", "", "Excel workbooks (*.xlsx *.xlsm)")
        if p:
            self.load_paths([p])

    def load_paths(self, paths):
        errs, n = [], 0
        for p in paths:
            try:
                if loader.is_group_profile(p):
                    self.state.group = loader.load_group_profile(p)
                    gp = self.state.group["profile"]
                    if not self.state.company.get("group_name"):
                        self.state.company["group_name"] = str(gp.get("Group Name", ""))
                    try:
                        self.state.settings.fx = float(gp.get("FX Rate (EUR per KWD)") or self.state.settings.fx)
                        self.fx.blockSignals(True)
                        self.fx.setValue(self.state.settings.fx)
                        self.fx.blockSignals(False)
                    except (TypeError, ValueError):
                        pass
                else:
                    e = loader.load_entity(p)
                    self.state.entities = [x for x in self.state.entities if x.name != e.name] + [e]
                    n += 1
            except Exception as ex:  # noqa: BLE001
                errs.append(f"{os.path.basename(p)}: {ex}")
        order = {"Ultimate Parent Entity": 0, "Constituent Entity": 1, "Joint Venture": 2, "Minority-Owned Constituent Entity": 3}
        self.state.entities.sort(key=lambda e: order.get(e.classification, 9))
        self.state.recompute()
        if errs:
            self.win.notify("Upload problems", "\n".join(errs), error=True)
        return n, errs

    def save_template(self):
        p, _ = QFileDialog.getSaveFileName(self, "Save blank template", str(APP_ROOT / "templates" / "Entity_TB_Template.xlsx"), "Excel (*.xlsx)")
        if p:
            loader.write_blank_template(p)
            self.win.notify("Template saved", p)

    def clear_all(self):
        self.state.entities, self.state.group = [], None
        self.state.recompute()

    def remove_selected(self):
        if self.table is None:
            return
        r = self.table.currentRow()
        if 0 <= r < len(self.state.entities):
            del self.state.entities[r]
            self.state.recompute()

    def refresh(self):
        st = self.state
        self.f_group.setText(st.company.get("group_name", ""))
        self.f_firm.setText(st.company.get("firm", ""))
        self.f_prep.setText(st.company.get("prepared_by", ""))
        self.f_eng.setText(st.company.get("engagement", ""))
        rows = [[e.name, e.classification, f"{e.ownership:g}%", len(e.tb), os.path.basename(e.source)] for e in st.entities]
        if self.table is not None:
            self.table.deleteLater()
        self.table = make_table(["Entity", "Classification", "Ownership", "TB lines", "File"], rows)
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.tbl_holder.addWidget(self.table)
        msgs = []
        if not st.entities:
            msgs.append("The app opens blank. Click Upload trial balances to begin.")
        elif not any(e.classification == "Ultimate Parent Entity" for e in st.entities):
            msgs.append("No Ultimate Parent Entity trial balance is loaded: the main Kuwait blend excludes the UPE and is incomplete.")
        if st.entities and st.group is None:
            msgs.append("Group profile not loaded: scope test, group screening and the Master File will be limited.")
        self.status.setText(" ".join(msgs))
        self.status.setVisible(bool(msgs))


# ----------------------------------------------------------------------------- entity details
class EntityPage(Page):
    def __init__(self, win):
        super().__init__(win)
        self.lay = QVBoxLayout(self)
        self.lay.setContentsMargins(24, 18, 24, 18)
        self.lay.addWidget(title_block("Entity Details", "Details fill in from the uploaded files and stay editable. Click Apply to recompute."))
        self.combo = QComboBox()
        self.combo.currentIndexChanged.connect(self._fill)
        self.lay.addWidget(self.combo)
        self.form_host = QVBoxLayout()
        self.lay.addLayout(self.form_host)
        self.lay.addStretch(1)
        self.edits, self.idx = {}, -1
        self.form_w = None

    def refresh(self):
        self.combo.blockSignals(True)
        cur = self.combo.currentIndex()
        self.combo.clear()
        self.combo.addItems([e.name for e in self.state.entities])
        self.combo.setCurrentIndex(max(0, min(cur, len(self.state.entities) - 1)) if self.state.entities else -1)
        self.combo.blockSignals(False)
        self._fill()

    def _fill(self):
        if self.form_w is not None:
            self.form_w.deleteLater()
            self.form_w = None
        i = self.combo.currentIndex()
        if i < 0 or i >= len(self.state.entities):
            return
        e = self.state.entities[i]
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(0, 0, 0, 0)
        form = QFormLayout()
        self.edits = {}
        keys = list(R.PROFILE_FIELDS) + [k for k in e.profile if k not in R.PROFILE_FIELDS]
        for k in keys:
            if k == "Entity Classification":
                cb = QComboBox()
                cb.addItems(R.CLASSIFICATIONS)
                cb.setCurrentText(e.classification)
                self.edits[k] = cb
                form.addRow(k, cb)
            else:
                le = QLineEdit(str(e.profile.get(k, "") if e.profile.get(k) is not None else ""))
                self.edits[k] = le
                form.addRow(k, le)
        for lab, key in (("Eligible payroll costs (KWD)", "payroll"), ("Eligible tangible assets - opening", "assets_open"), ("Eligible tangible assets - closing", "assets_close")):
            sp = QDoubleSpinBox()
            sp.setRange(0, 1e12)
            sp.setDecimals(0)
            sp.setGroupSeparatorShown(True)
            sp.setValue(E.num(e.substance.get(key)))
            self.edits["sub:" + key] = sp
            form.addRow(lab, sp)
        v.addLayout(form)
        b = QPushButton("Apply changes")
        b.setObjectName("gold")
        b.clicked.connect(self._apply)
        v.addWidget(b, alignment=Qt.AlignLeft)
        if e.intercompany:
            v.addWidget(make_table(["Counterparty", "Jurisdiction", "Transaction", "Amount (KWD)", "TP method"],
                                   [[t["counterparty"], t["jurisdiction"], t["type"], C.k(t["amount"]), t["method"]] for t in e.intercompany], max_height=180))
        self.form_host.addWidget(w)
        self.form_w = w

    def _apply(self):
        i = self.combo.currentIndex()
        if i < 0:
            return
        e = self.state.entities[i]
        for k, w in self.edits.items():
            if k.startswith("sub:"):
                e.substance[k[4:]] = w.value()
            elif isinstance(w, QComboBox):
                e.profile[k] = w.currentText()
            else:
                t = w.text().strip()
                if k in ("UPE Ownership %", "Number of Employees"):
                    try:
                        t = float(t) if t else ""
                    except ValueError:
                        pass
                e.profile[k] = t
        self.state.recompute()


# ----------------------------------------------------------------------------- GloBE income (editable tags)
class GlobePage(Page):
    COLS = ["Account", "Name", "Category", "Debit", "Credit", "Adj code", "Adj %", "Covered tax", "Adjustment"]

    def __init__(self, win):
        super().__init__(win)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 18, 24, 18)
        lay.addWidget(title_block("GloBE Income", "Audit trail: TB account to adjustment code and OECD article to GloBE income. Edit the code, Adj % and covered tax tags; results recompute at once."))
        top = QHBoxLayout()
        self.combo = QComboBox()
        self.combo.currentIndexChanged.connect(self._build)
        top.addWidget(self.combo, 1)
        self.sum = QLabel("")
        top.addWidget(self.sum, 2)
        lay.addLayout(top)
        self.table = QTableWidget()
        self.table.setAlternatingRowColors(True)
        lay.addWidget(self.table, 2)
        lay.addWidget(QLabel("Audit trail (tagged accounts)"))
        self.trail_host = QVBoxLayout()
        lay.addLayout(self.trail_host, 1)
        self._busy = False
        self.trail_w = None

    def refresh(self):
        self.combo.blockSignals(True)
        cur = self.combo.currentIndex()
        self.combo.clear()
        self.combo.addItems([e.name for e in self.state.entities])
        if self.state.entities:
            self.combo.setCurrentIndex(max(0, min(cur, len(self.state.entities) - 1)))
        self.combo.blockSignals(False)
        self._build()

    def _entity(self):
        i = self.combo.currentIndex()
        return self.state.entities[i] if 0 <= i < len(self.state.entities) else None

    def _build(self):
        e = self._entity()
        if e is None:
            return
        self._busy = True
        t = self.table
        t.clear()
        t.setColumnCount(len(self.COLS))
        t.setHorizontalHeaderLabels(self.COLS)
        t.setRowCount(len(e.tb))
        for r, row in enumerate(e.tb):
            vals = [row["code"], row["name"], row["cat"], f"{row['debit']:,.0f}", f"{row['credit']:,.0f}"]
            for c, v in enumerate(vals):
                it = QTableWidgetItem(v)
                it.setFlags(it.flags() & ~Qt.ItemIsEditable)
                if c in (3, 4):
                    it.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                t.setItem(r, c, it)
            cb = QComboBox()
            cb.addItems([""] + list(R.ADJ_CODES))
            cb.setCurrentText(row.get("adj_code") or "")
            cb.currentTextChanged.connect(lambda v, r=r: self._tag(r, "adj_code", v))
            t.setCellWidget(r, 5, cb)
            p = row.get("adj_pct")
            t.setItem(r, 6, QTableWidgetItem("" if p is None else f"{p:g}"))
            tx = QComboBox()
            tx.addItems([""] + list(R.COVERED_TAX_CODES))
            tx.setCurrentText(row.get("covered_tax") or "")
            tx.currentTextChanged.connect(lambda v, r=r: self._tag(r, "covered_tax", v))
            t.setCellWidget(r, 7, tx)
            ai = QTableWidgetItem("")
            ai.setFlags(ai.flags() & ~Qt.ItemIsEditable)
            ai.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            t.setItem(r, 8, ai)
        t.resizeColumnsToContents()
        if not getattr(self, "_connected", False):
            t.itemChanged.connect(self._item_changed)
            self._connected = True
        self._busy = False
        self._update()

    def _tag(self, r, key, v):
        e = self._entity()
        if e is None or self._busy:
            return
        e.tb[r][key] = v.strip().upper()
        self.state.recompute(emit=False)
        self._update()
        self.win.update_header()

    def _item_changed(self, it):
        if self._busy or it.column() != 6:
            return
        e = self._entity()
        txt = it.text().strip()
        try:
            e.tb[it.row()]["adj_pct"] = None if txt == "" else float(txt)
        except ValueError:
            return
        self.state.recompute(emit=False)
        self._update()
        self.win.update_header()

    def _update(self):
        e = self._entity()
        res = self.state.results
        if e is None or res is None:
            return
        er = next(x for x in res.entity_results if x.entity is e)
        self._busy = True
        by_code = {}
        for l in er.trail:
            by_code[l.code] = l
        for r, row in enumerate(e.tb):
            l = by_code.get(row["code"])
            self.table.item(r, 8).setText(f"{l.adjustment:,.0f}" if l else "")
            self.table.item(r, 8).setToolTip(l.note if l else "")
        self._busy = False
        self.sum.setText(f"Net income {er.net_income:,.0f}  |  Adjustments {er.adjustments_total:,.0f}  |  GloBE income {er.globe_income_base:,.0f} KWD")
        if self.trail_w is not None:
            self.trail_w.deleteLater()
        self.trail_w = make_table(["Account", "Name", "Code", "OECD article", "Adj %", "Adjustment (KWD)", "Note"],
                                  [[l.code, l.name, l.adj_code, l.article, f"{l.pct:g}%", f"{l.adjustment:,.0f}", l.note] for l in er.trail], max_height=220)
        self.trail_host.addWidget(self.trail_w)


# ----------------------------------------------------------------------------- scenarios
class ScenarioPage(Page):
    def __init__(self, win):
        super().__init__(win)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 18, 24, 0)
        lay.addWidget(title_block("Scenarios", "Move the levers to test the DMTT. Presets are listed in the table below the levers."))
        box = QGroupBox("Levers")
        form = QFormLayout(box)
        self.preset = QComboBox()
        self.preset.addItems(list(R.PRESET_SCENARIOS))
        self.preset.currentTextChanged.connect(self._preset)
        form.addRow("Preset", self.preset)
        self.sp = {}
        for key, lab, rng, dec in (("income_pct", "GloBE income %", (0, 500), 1), ("payroll_pct", "Payroll %", (0, 500), 1),
                                   ("assets_pct", "Tangible assets %", (0, 500), 1), ("extra_tax", "Additional covered tax (KWD)", (0, 1e12), 0)):
            s = QDoubleSpinBox()
            s.setRange(*rng)
            s.setDecimals(dec)
            s.setGroupSeparatorShown(True)
            s.valueChanged.connect(self._lever)
            s.setMaximumWidth(240)
            self.sp[key] = s
            form.addRow(lab, s)
        self.zk = QCheckBox("Treat Zakat and NLST as covered taxes")
        self.sb = QCheckBox("Apply SBIE")
        self.zk.toggled.connect(self._lever)
        self.sb.toggled.connect(self._lever)
        form.addRow(self.zk)
        form.addRow(self.sb)
        lay.addWidget(box)
        self.result = QLabel("")
        self.result.setObjectName("note")
        lay.addWidget(self.result)
        self.view = SectionView()
        lay.addWidget(self.view, 1)
        self._loading = False
        self._load(R.PRESET_SCENARIOS["Base case"])

    def _load(self, p):
        self._loading = True
        for k, s in self.sp.items():
            s.setValue(float(p[k]))
        self.zk.setChecked(bool(p["zakat_nlst_covered"]))
        self.sb.setChecked(bool(p["apply_sbie"]))
        self._loading = False

    def _preset(self, name):
        self._load(R.PRESET_SCENARIOS[name])
        self._lever()

    def _lever(self, *_):
        if self._loading:
            return
        base = self.state.settings
        self.state.custom = replace(base, income_pct=self.sp["income_pct"].value(), payroll_pct=self.sp["payroll_pct"].value(),
                                    assets_pct=self.sp["assets_pct"].value(), extra_tax=self.sp["extra_tax"].value(),
                                    zakat_nlst_covered=self.zk.isChecked(), apply_sbie=self.sb.isChecked())
        self.refresh()

    def refresh(self):
        if self.state.results is None:
            self.result.setText("Load trial balances first.")
            self.view.show_sections([])
            return
        if self.state.custom is None:
            self.state.custom = replace(self.state.settings)
        res = E.compute_all(self.state.entities, self.state.custom)
        base = self.state.results.total_topup
        self.result.setText(f"Custom scenario DMTT: KWD {res.total_topup:,.0f}  |  change vs current case: KWD {res.total_topup - base:,.0f}  |  GloBE income KWD {res.total_globe_income:,.0f}")
        self.view.show_sections([C.build_section("scen", self.state.ctx())])


# ----------------------------------------------------------------------------- zakat
class ZakatPage(SectionPage):
    def __init__(self, win):
        super().__init__(win, "Zakat & NLST", "Base case (not covered) against the sensitivity (covered). The sensitivity is off by default.", _one("zakat"))
        self.cb = None

    def _toggle(self, on):
        self.state.settings.zakat_nlst_covered = on
        self.state.recompute()

    def refresh(self):
        super().refresh()
        if self.state.results is not None:
            self.cb = QCheckBox("Apply the covered sensitivity to every screen (off by default)")
            self.cb.setChecked(self.state.settings.zakat_nlst_covered)
            self.cb.toggled.connect(self._toggle)
            self.lay.insertWidget(1, self.cb)


# ----------------------------------------------------------------------------- OECD library
class _Worker(QThread):
    done = Signal(object)

    def __init__(self, lib):
        super().__init__()
        self.lib = lib

    def run(self):
        try:
            self.done.emit(self.lib.check_for_updates())
        except Exception as ex:  # noqa: BLE001
            self.done.emit([("", "Failed", str(ex))])


class OecdPage(Page):
    needs_data = False

    def __init__(self, win, root=None):
        super().__init__(win)
        self.lib = Library(root)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 18, 24, 18)
        lay.addWidget(title_block("OECD Library", "Curated Pillar Two publications. New guidance never changes the computation rules automatically - review it, then update rules.py."))
        bar = QHBoxLayout()
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search")
        self.cat = QComboBox()
        self.cat.addItems(["All"] + self.lib.categories())
        self.stat = QComboBox()
        self.stat.addItems(["All", "Not downloaded", "New", "Updated", "Unchanged", "Failed"])
        for w in (self.search,):
            w.textChanged.connect(self.refresh)
        self.cat.currentTextChanged.connect(self.refresh)
        self.stat.currentTextChanged.connect(self.refresh)
        bar.addWidget(self.search, 2)
        bar.addWidget(self.cat)
        bar.addWidget(self.stat)
        self.btn_chk = QPushButton("Check for updates")
        self.btn_chk.setObjectName("gold")
        self.btn_chk.clicked.connect(self.check)
        bar.addWidget(self.btn_chk)
        lay.addLayout(bar)
        bar2 = QHBoxLayout()
        for text, fn in (("Open", self.open_sel), ("Mark as reviewed", self.review), ("Import file manually", self.import_sel), ("Edit URL", self.edit_url)):
            b = QPushButton(text)
            b.setObjectName("ghost")
            b.clicked.connect(fn)
            bar2.addWidget(b)
        bar2.addStretch(1)
        lay.addLayout(bar2)
        self.msg = QLabel("")
        self.msg.setWordWrap(True)
        lay.addWidget(self.msg)
        self.host = QVBoxLayout()
        lay.addLayout(self.host, 1)
        self.table = None
        self.keys = []
        self.worker = None

    def refresh(self):
        items = self.lib.items(self.search.text(), self.cat.currentText(), self.stat.currentText())
        self.keys = [i["key"] for i in items]
        rows = [[i["title"], i["category"], i["published"], i["status"], "Yes" if i["reviewed"] else "No", i["last_checked"] or "", i["message"] or ""] for i in items]
        if self.table is not None:
            self.table.deleteLater()
        self.table = make_table(["Title", "Category", "Published", "Status", "Reviewed", "Last checked", "Message"], rows, max_height=600, status_col=3)
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.host.addWidget(self.table)

    def _key(self):
        r = self.table.currentRow() if self.table else -1
        return self.keys[r] if 0 <= r < len(self.keys) else None

    def check(self):
        self.btn_chk.setEnabled(False)
        self.msg.setText("Checking the OECD site ...")
        self.worker = _Worker(self.lib)
        self.worker.done.connect(self._checked)
        self.worker.start()

    def _checked(self, out):
        self.btn_chk.setEnabled(True)
        ok = sum(1 for _, s, _ in out if s in ("New", "Updated", "Unchanged"))
        bad = [m for _, s, m in out if s == "Failed"]
        self.msg.setText(f"{ok} item(s) checked successfully; {len(bad)} failed. " + (bad[0] if bad else "") +
                         (" If the OECD site blocks automated downloads, use Import file manually." if bad else ""))
        self.refresh()

    def open_sel(self):
        k = self._key()
        p = self.lib.open_path(k) if k else None
        if p:
            QDesktopServices.openUrl(QUrl.fromLocalFile(p))
        elif k:
            url = next(i["url"] for i in self.lib.items() if i["key"] == k)
            QDesktopServices.openUrl(QUrl(url))

    def review(self):
        k = self._key()
        if k:
            self.lib.mark_reviewed(k)
            self.refresh()

    def import_sel(self):
        k = self._key()
        if not k:
            return
        p, _ = QFileDialog.getOpenFileName(self, "Import a downloaded file", "", "Documents (*.pdf *.html *.htm *.docx *.xlsx *.xml *.zip)")
        if p:
            self.lib.manual_import(k, p)
            self.refresh()

    def edit_url(self):
        k = self._key()
        if not k:
            return
        cur = next(i["url"] for i in self.lib.items() if i["key"] == k)
        url, ok = QInputDialog.getText(self, "Edit URL", "Download URL:", text=cur)
        if ok and url.strip():
            self.lib.set_url(k, url.strip())
            self.refresh()


# ----------------------------------------------------------------------------- reports
class ReportsPage(Page):
    def __init__(self, win):
        super().__init__(win)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 18, 24, 18)
        lay.addWidget(title_block("Reports & Export", "Every analysis exports to PDF, Word and Excel. The Master File exports to PDF and Word. Each format is exported on its own."))
        row = QHBoxLayout()
        self.lbl = QLabel("")
        b = QPushButton("Choose folder")
        b.setObjectName("ghost")
        b.clicked.connect(self.choose)
        o = QPushButton("Open folder")
        o.setObjectName("ghost")
        o.clicked.connect(lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(self.state.out_dir)))
        row.addWidget(QLabel("Save to:"))
        row.addWidget(self.lbl, 1)
        row.addWidget(b)
        row.addWidget(o)
        lay.addLayout(row)
        self.btn_all = QPushButton("Export report: PDF + Word + Excel")
        self.btn_all.setObjectName("gold")
        self.btn_all.clicked.connect(lambda: self.run(("pdf", "word", "excel")))
        lay.addWidget(self.btn_all, alignment=Qt.AlignLeft)
        r2 = QHBoxLayout()
        self.btn_pdf, self.btn_word, self.btn_xlsx = QPushButton("PDF only"), QPushButton("Word only"), QPushButton("Excel only")
        self.btn_pdf.clicked.connect(lambda: self.run(("pdf",)))
        self.btn_word.clicked.connect(lambda: self.run(("word",)))
        self.btn_xlsx.clicked.connect(lambda: self.run(("excel",)))
        for b in (self.btn_pdf, self.btn_word, self.btn_xlsx):
            r2.addWidget(b)
        r2.addStretch(1)
        lay.addLayout(r2)
        r3 = QHBoxLayout()
        self.which = QComboBox()
        for sid, t in C.SECTION_ORDER:
            self.which.addItem(t, sid)
        self.btn_one = QPushButton("Export this analysis (PDF + Word + Excel)")
        self.btn_one.clicked.connect(lambda: self.run(("pdf", "word", "excel"), what=self.which.currentData()))
        r3.addWidget(self.which, 1)
        r3.addWidget(self.btn_one)
        lay.addLayout(r3)
        r4 = QHBoxLayout()
        self.btn_mf = QPushButton("Export Master File (PDF + Word)")
        self.btn_mf.clicked.connect(lambda: self.run(("pdf", "word"), what="masterfile"))
        self.btn_pack = QPushButton("Export full deliverable pack")
        self.btn_pack.setObjectName("gold")
        self.btn_pack.clicked.connect(self.pack)
        r4.addWidget(self.btn_mf)
        r4.addWidget(self.btn_pack)
        r4.addStretch(1)
        lay.addLayout(r4)
        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        lay.addWidget(self.log, 1)

    def refresh(self):
        self.lbl.setText(self.state.out_dir)

    def choose(self):
        d = QFileDialog.getExistingDirectory(self, "Choose export folder", self.state.out_dir)
        if d:
            self.state.out_dir = d
            self.refresh()

    def _finish(self, saved, errors):
        lines = []
        if saved:
            lines.append("Saved files:\n" + "\n".join(saved))
        for fmt, msg in errors:
            lines.append(f"FAILED {fmt}: {msg}")
        self.log.setPlainText("\n\n".join(lines))
        self.win.notify("Export finished" if not errors else "Export finished with errors", "\n".join(saved) + ("\n\nErrors:\n" + "\n".join(f"{f}: {m.splitlines()[0]}" for f, m in errors) if errors else ""), error=bool(errors))
        self.last = (saved, errors)

    def run(self, formats, what="full"):
        if self.state.results is None:
            self.win.notify("Nothing to export", "Upload trial balances first.", error=True)
            self.last = ([], [("all", "no data")])
            return
        saved, errors = export(self.state.ctx(), self.state.out_dir, formats, what)
        self._finish(saved, errors)

    def pack(self):
        if self.state.results is None:
            self.win.notify("Nothing to export", "Upload trial balances first.", error=True)
            return
        saved, errors = export_pack(self.state.ctx(), self.state.out_dir)
        self._finish(saved, errors)


# ----------------------------------------------------------------------------- main window
NAV = [
    ("Engagement", [("dash", "Dashboard", "fa5s.th-large"), ("upload", "Engagement & Upload", "fa5s.upload"), ("entity", "Entity Details", "fa5s.building")]),
    ("Compliance", [("ready", "Readiness Check", "fa5s.check-circle"), ("globe", "GloBE Income", "fa5s.list-alt"), ("etr", "ETR & Blending", "fa5s.percentage"),
                    ("sbie", "SBIE", "fa5s.industry"), ("sh", "Safe Harbour", "fa5s.shield-alt"), ("topup", "Top-up Tax", "fa5s.calculator")]),
    ("Advisory", [("screen", "Group Screening", "fa5s.globe"), ("scen", "Scenarios", "fa5s.sliders-h"), ("qual", "Qualitative & Impact", "fa5s.balance-scale"),
                  ("zakat", "Zakat & NLST", "fa5s.mosque"), ("cal", "Compliance Calendar", "fa5s.calendar-alt"), ("mf", "TP Master File", "fa5s.file-contract")]),
    ("Resources", [("oecd", "OECD Library", "fa5s.book"), ("reports", "Reports & Export", "fa5s.file-export")]),
]


class MainWindow(QMainWindow):
    def __init__(self, silent=False, oecd_root=None):
        super().__init__()
        self.silent = silent
        self.messages = []
        self.state = AppState()
        self.setWindowTitle(f"{R.APP_NAME} - {R.FIRM_NAME}")
        self.resize(1360, 860)
        self.setStyleSheet(QSS)
        central = QWidget()
        self.setCentralWidget(central)
        root = QHBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        side = QWidget()
        side.setObjectName("sidebar")
        side.setFixedWidth(230)
        sl = QVBoxLayout(side)
        sl.setContentsMargins(0, 14, 0, 10)
        sl.setSpacing(0)
        br = QLabel(R.APP_NAME)
        br.setObjectName("brand")
        br.setContentsMargins(14, 0, 0, 0)
        sb = QLabel(R.FIRM_NAME.upper())
        sb.setObjectName("brandsub")
        sb.setContentsMargins(14, 0, 0, 8)
        sl.addWidget(br)
        sl.addWidget(sb)
        self.stack = QStackedWidget()
        self.pages, self.buttons, self.order = {}, {}, []
        mk = {
            "dash": lambda: SectionPage(self, "Dashboard", "Headline DMTT position", _one("exec")),
            "upload": lambda: UploadPage(self), "entity": lambda: EntityPage(self),
            "ready": lambda: SectionPage(self, "Readiness Check", "Pass, warn or fail for each data and structure test", _one("ready")),
            "globe": lambda: GlobePage(self),
            "etr": lambda: SectionPage(self, "ETR & Blending", "Jurisdictional blending, ETR and the blending benefit", _one("etr")),
            "sbie": lambda: SectionPage(self, "SBIE", "Substance-based income exclusion", _one("sbie")),
            "sh": lambda: SectionPage(self, "Safe Harbour", "Transitional CbCR safe harbour and de minimis tests", _one("sh")),
            "topup": lambda: SectionPage(self, "Top-up Tax", "DMTT by group and entity", _one("topup")),
            "screen": lambda: SectionPage(self, "Group Screening", "Indicative screening of all jurisdictions", _one("screen")),
            "scen": lambda: ScenarioPage(self),
            "qual": lambda: SectionPage(self, "Qualitative & Impact", "Qualitative assessment and impact assessment", lambda c: [C.build_section("qual", c), C.build_section("impact", c)]),
            "zakat": lambda: ZakatPage(self),
            "cal": lambda: SectionPage(self, "Compliance Calendar", "Key dates", _one("cal"), needs_data=False),
            "mf": lambda: SectionPage(self, "Transfer Pricing Master File", "OECD Annex I, auto-populated from the group profile and trial balances",
                                      lambda c: build_masterfile(c.res, c.group, c.company)),
            "oecd": lambda: OecdPage(self, oecd_root), "reports": lambda: ReportsPage(self),
        }
        for grp, items in NAV:
            g = QLabel(grp.upper())
            g.setObjectName("navgroup")
            sl.addWidget(g)
            for key, text, ic in items:
                b = QPushButton(text.replace("&", "&&"))
                b.setObjectName("nav")
                b.setCheckable(True)
                icn = _icon(ic)
                if icn is not None:
                    b.setIcon(icn)
                b.clicked.connect(lambda _=False, k=key: self.goto(k))
                sl.addWidget(b)
                self.buttons[key] = b
                p = mk[key]()
                self.pages[key] = p
                self.order.append(key)
                self.stack.addWidget(p)
        sl.addStretch(1)
        dl = QLabel(R.DISCLAIMER)
        dl.setWordWrap(True)
        dl.setObjectName("brandsub")
        dl.setContentsMargins(14, 0, 10, 0)
        dl.setStyleSheet("color:#9FB0CC;font-size:7pt;")
        sl.addWidget(dl)
        root.addWidget(side)
        right = QVBoxLayout()
        right.setContentsMargins(0, 0, 0, 0)
        top = QWidget()
        tl = QHBoxLayout(top)
        tl.setContentsMargins(24, 10, 24, 10)
        self.hdr = QLabel("")
        self.hdr.setObjectName("subtitle")
        tl.addWidget(self.hdr, 1)
        self.top_export = QPushButton("Export report: PDF + Word + Excel")
        self.top_export.setObjectName("gold")
        self.top_export.clicked.connect(lambda: self.pages["reports"].run(("pdf", "word", "excel")))
        tl.addWidget(self.top_export)
        top.setStyleSheet("border-bottom: 3px solid #C9A227;")
        right.addWidget(top)
        right.addWidget(self.stack, 1)
        foot = QLabel(R.DISCLAIMER)
        foot.setObjectName("disclaimer")
        foot.setWordWrap(True)
        foot.setContentsMargins(24, 4, 24, 6)
        right.addWidget(foot)
        root.addLayout(right, 1)
        self.state.changed.connect(self._changed)
        self.goto("upload")
        self.update_header()

    # -- helpers
    def notify(self, title, text, error=False):
        if self.silent:
            self.messages.append((title, text, error))
            return
        (QMessageBox.warning if error else QMessageBox.information)(self, title, text)

    def update_header(self):
        r = self.state.results
        if r is None:
            self.hdr.setText("No data loaded. Click Upload trial balances to begin.")
        else:
            self.hdr.setText(f"{self.state.company.get('group_name') or 'Group'}  |  FY{r.year}  |  DMTT KWD {r.total_topup:,.0f}  |  Readiness {r.readiness_pct:.1f}%")

    def _changed(self):
        self.update_header()
        cur = self.stack.currentWidget()
        if not isinstance(cur, GlobePage):
            cur.refresh()
        else:
            cur.refresh()

    def goto(self, key):
        for k, b in self.buttons.items():
            b.setChecked(k == key)
        p = self.pages[key]
        self.stack.setCurrentWidget(p)
        p.refresh()
        self.current_key = key


# ----------------------------------------------------------------------------- run / selftest
def run_gui():
    app = QApplication.instance() or QApplication(sys.argv)
    w = MainWindow()
    w.show()
    return app.exec()


def selftest(demo_dir=None, out_dir=None, verbose=True):
    """Loads the sample data, opens every screen, clicks the real export buttons, checks the files."""
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    app = QApplication.instance() or QApplication(sys.argv)
    demo_dir = demo_dir or str(APP_ROOT / "demo_data")
    out_dir = out_dir or tempfile.mkdtemp(prefix="dmtt_selftest_")
    oecd_root = tempfile.mkdtemp(prefix="dmtt_oecd_")
    log = (lambda *a: print(*a, flush=True)) if verbose else (lambda *a: None)
    fails = []

    def check(cond, msg):
        log(("PASS " if cond else "FAIL ") + msg)
        if not cond:
            fails.append(msg)

    w = MainWindow(silent=True, oecd_root=oecd_root)
    w.show()
    check(w.state.results is None, "app opens blank (no data, no demo button)")
    paths = [os.path.join(demo_dir, f) for f in sorted(os.listdir(demo_dir)) if f.lower().endswith(".xlsx")]
    n, errs = w.pages["upload"].load_paths(paths)
    check(n >= 1 and not errs, f"uploaded {n} trial balance workbook(s) via the Upload screen")
    res = w.state.results
    check(res is not None and w.state.group is not None, "group profile and entities loaded")
    for g in res.groups:
        log(f"   {g.label}: top-up before SH {g.topup_pre_sh:,.0f}; safe harbour {g.safe_harbour_met}; DMTT {g.topup:,.0f}")
    moce = next((g for g in res.groups if g.kind == "MOCE"), None)
    jv = next((g for g in res.groups if g.kind == "JV"), None)
    if moce:
        check(round(moce.topup) == 177675, f"minority-owned CE DMTT = 177,675 (got {moce.topup:,.0f})")
    if jv:
        check(jv.topup == 0 and "routine" in jv.safe_harbour_name.lower(), "joint venture nil via routine profits safe harbour")
    w.pages["upload"].f_group.setText(w.state.company.get("group_name", ""))
    for key in w.order:
        w.goto(key)
        app.processEvents()
        pm = w.pages[key].grab()
        check(not pm.isNull() and pm.width() > 100, f"screen opens: {key}")
    # exercise editable tags on the GloBE Income screen
    gp = w.pages["globe"]
    gp.combo.setCurrentIndex(0)
    before = w.state.results.total_globe_income
    ent = gp._entity()
    row = next((i for i, r in enumerate(ent.tb) if r["adj_code"] == "PDE"), None)
    if row is not None:
        gp._tag(row, "adj_code", "")
        check(w.state.results.total_globe_income != before, "editing a GloBE tag recomputes GloBE income")
        gp._tag(row, "adj_code", "PDE")
        check(abs(w.state.results.total_globe_income - before) < 1, "restoring the tag restores GloBE income")
    # scenarios lever
    sp = w.pages["scen"]
    sp.preset.setCurrentText("No SBIE")
    check(w.state.custom is not None and not w.state.custom.apply_sbie, "scenario preset applies levers")
    w.goto("reports")
    rp = w.pages["reports"]
    w.state.out_dir = out_dir

    def clicked(btn, label, exts):
        w.messages.clear()
        before = set(os.listdir(out_dir)) if os.path.isdir(out_dir) else set()
        btn.click()
        app.processEvents()
        saved, errors = rp.last
        found = {os.path.splitext(p)[1] for p in saved if os.path.exists(p) and os.path.getsize(p) > 0}
        check(not errors and set(exts) <= found, f"{label}: created {sorted(found)}")
        check(bool(w.messages), f"{label}: message listing saved files shown")

    clicked(rp.btn_all, "Export PDF + Word + Excel", [".pdf", ".docx", ".xlsx"])
    clicked(rp.btn_pdf, "Export PDF only", [".pdf"])
    clicked(rp.btn_word, "Export Word only", [".docx"])
    clicked(rp.btn_xlsx, "Export Excel only", [".xlsx"])
    rp.which.setCurrentIndex(13)
    clicked(rp.btn_one, "Export single analysis", [".pdf", ".docx", ".xlsx"])
    clicked(rp.btn_mf, "Export Master File", [".pdf", ".docx"])
    clicked(rp.btn_pack, "Export full deliverable pack", [".pdf", ".docx", ".xlsx"])
    # independence of formats: break one format and confirm the others still save
    from . import exporter
    orig = exporter.FORMATS["word"]
    exporter.FORMATS["word"] = ("Word", ".docx", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("forced failure")))
    saved, errors = exporter.export(w.state.ctx(), out_dir)
    exporter.FORMATS["word"] = orig
    check(len(errors) == 1 and len(saved) == 2, "one failing format does not stop the others; error reported")
    # OECD library offline behaviours
    lib = w.pages["oecd"].lib
    check(len(lib.items()) >= 10, "OECD library catalogue loaded into SQLite")
    tmp = os.path.join(out_dir, "dummy.pdf")
    open(tmp, "wb").write(b"%PDF-1.4 test")
    check(lib.manual_import("model-rules", tmp) == "New", "OECD manual import indexes a file (SHA-256)")
    check(lib.manual_import("model-rules", tmp) == "Unchanged", "OECD re-import detects an unchanged file")
    log(f"Output folder: {out_dir}")
    log("SELFTEST PASSED" if not fails else f"SELFTEST FAILED ({len(fails)} failure(s))")
    w.close()
    return 0 if not fails else 1
