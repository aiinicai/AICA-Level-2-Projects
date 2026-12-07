"""Folder Structure Master and Naming Convention Master."""
from __future__ import annotations

import copy
from datetime import date

from PySide6.QtCore import QDate, Qt
from PySide6.QtWidgets import (QComboBox, QDateEdit, QFileDialog, QFormLayout, QGroupBox, QHBoxLayout, QLabel,
                               QLineEdit, QPushButton, QTableWidgetItem, QVBoxLayout, QWidget, QCheckBox, QAbstractItemView)

from core.client_master import ClientMaster
from core.document_classifier import DocumentClassifier
from core.filename_generator import FilenameGenerator, NameContext, TOKENS
from core.folder_mapper import FolderMapper, MapContext, VARIABLES, learn_structure
from database.database_manager import load_rules, reset_user_rules, save_user_rules
from ui.widgets import ask, info, make_table, page_title


def _category_items():
    clf = DocumentClassifier()
    items = []
    for c in clf.categories:
        if c["id"] == "invoice":
            items += [("purchase_invoice", "Purchase Invoice", "Accounting"), ("sales_invoice", "Sales Invoice", "Accounting")]
        else:
            items.append((c["id"], c["label"], c["group"]))
    return items


class FolderMappingPage(QWidget):
    def __init__(self, ctx):
        super().__init__()
        self.ctx = ctx
        self.rules = load_rules("folder_rules.json")
        self.cats = _category_items()
        lay = QVBoxLayout(self)
        lay.addWidget(page_title("Folder Structure Master",
                                 "Destination templates per document type. Variables: " + ", ".join("{" + v + "}" for v in VARIABLES)))
        fmt = QHBoxLayout()
        self.fy = QComboBox()
        self.fy.addItems(["YYYY-YY", "FY YYYY-YY", "YYYY-YYYY"])
        self.ay = QComboBox()
        self.ay.addItems(["AY YYYY-YY", "YYYY-YY", "YYYY-YYYY"])
        self.month = QComboBox()
        for k, lab in (("full", "December"), ("short", "Dec"), ("num_full", "12 - December"), ("fy_num_full", "09 - December (FY order)")):
            self.month.addItem(lab, k)
        for lab, w in (("Financial year format", self.fy), ("Assessment year format", self.ay), ("Month format", self.month)):
            fmt.addWidget(QLabel(lab))
            fmt.addWidget(w)
        fmt.addStretch(1)
        lay.addLayout(fmt)
        self.source = QLabel("")
        self.source.setObjectName("Banner")
        self.source.setWordWrap(True)
        lay.addWidget(self.source)
        self.table = make_table(["Document type", "Group", "Destination template (double-click to edit)"])
        self.table.setEditTriggers(QAbstractItemView.DoubleClicked | QAbstractItemView.EditKeyPressed)
        lay.addWidget(self.table, 1)
        row = QHBoxLayout()
        for t, fn in (("Learn from sample folder…", self._learn), ("Save changes", self._save), ("Restore defaults", self._reset)):
            b = QPushButton(t)
            b.clicked.connect(fn)
            row.addWidget(b)
        row.addStretch(1)
        lay.addLayout(row)
        # preview / test
        g = QGroupBox("Preview and test")
        gl = QFormLayout(g)
        self.t_cat = QComboBox()
        for cid, lab, grp in self.cats:
            self.t_cat.addItem(lab, (cid, grp))
        self.t_client = QComboBox()
        self.t_date = QDateEdit(QDate.currentDate())
        self.t_date.setCalendarPopup(True)
        self.t_override = QCheckBox("Use this template as an override for the selected client only")
        self.t_result = QLabel("")
        self.t_result.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.t_result.setWordWrap(True)
        b = QPushButton("Show destination")
        b.clicked.connect(self._test)
        b2 = QPushButton("Save client override from selected row")
        b2.clicked.connect(self._save_override)
        gl.addRow("Document type", self.t_cat)
        gl.addRow("Client", self.t_client)
        gl.addRow("Document date", self.t_date)
        h = QHBoxLayout()
        h.addWidget(b)
        h.addWidget(b2)
        h.addStretch(1)
        gl.addRow("", h)
        gl.addRow("Result", self.t_result)
        lay.addWidget(g)
        ctx.data_changed.connect(self._load_clients)
        self._load()
        self._load_clients()
        self._update_source()
        ctx.settings_changed.connect(self._reload_rules)

    def _reload_rules(self):
        self.rules = load_rules("folder_rules.json")
        self._load()
        self._update_source()

    def _load(self):
        s = self.ctx.settings
        self.fy.setCurrentText(s.get("fy_format", "YYYY-YY"))
        self.ay.setCurrentText(s.get("ay_format", "AY YYYY-YY"))
        i = self.month.findData(s.get("month_format", "full"))
        self.month.setCurrentIndex(max(0, i))
        self.table.setRowCount(len(self.cats))
        tm = FolderMapper(self.ctx.db, self.rules, s)
        for r, (cid, lab, grp) in enumerate(self.cats):
            it = QTableWidgetItem(lab)
            it.setData(Qt.UserRole, cid)
            it.setFlags(it.flags() & ~Qt.ItemIsEditable)
            self.table.setItem(r, 0, it)
            g = QTableWidgetItem(grp)
            g.setFlags(g.flags() & ~Qt.ItemIsEditable)
            self.table.setItem(r, 1, g)
            self.table.setItem(r, 2, QTableWidgetItem(tm.template_for(cid, grp)))
        self.table.resizeColumnsToContents()

    def _load_clients(self):
        self.t_client.clear()
        for c in ClientMaster(self.ctx.db).list_clients(status="Active"):
            self.t_client.addItem(c["folder_name"], c["id"])

    def _collect(self) -> dict:
        rules = copy.deepcopy(self.rules)
        for r in range(self.table.rowCount()):
            cid = self.table.item(r, 0).data(Qt.UserRole)
            rules.setdefault("templates", {})[cid] = self.table.item(r, 2).text().strip()
        return rules

    def _save(self):
        rules = self._collect()
        bad = [k for k, v in rules["templates"].items() if v and not v.startswith("{ClientPath}")]
        if bad:
            info(self, "Every template must start with {ClientPath}. Check: " + ", ".join(bad))
            return
        save_user_rules("folder_rules.json", rules)
        self.rules = rules
        self.ctx.save_many({"fy_format": self.fy.currentText(), "ay_format": self.ay.currentText(),
                            "month_format": self.month.currentData()})
        self.ctx.db.audit("folder_rules_saved")
        info(self, "Folder templates saved.")

    def _reset(self):
        if ask(self, "Restore the default folder templates? Your edited templates will be removed."):
            reset_user_rules("folder_rules.json")
            self.rules = load_rules("folder_rules.json")
            self._load()

    def _test(self):
        cid, grp = self.t_cat.currentData()
        client_id = self.t_client.currentData()
        if client_id is None:
            info(self, "There are no clients yet.")
            return
        c = ClientMaster(self.ctx.db).get(client_id)
        settings = dict(self.ctx.settings, fy_format=self.fy.currentText(), ay_format=self.ay.currentText(),
                        month_format=self.month.currentData())
        fm = FolderMapper(self.ctx.db, self._collect(), settings)
        qd = self.t_date.date()
        d = date(qd.year(), qd.month(), qd.day())
        ctx = MapContext(c["folder_path"] or "", c["folder_name"], cid, self.t_cat.currentText(), grp, d, None, "HDFC", "4589")
        res = fm.resolve(ctx, client_id)
        if res.error_code:
            self.t_result.setText(f"<span style='color:#C62828'>{res.error_code}: {res.reason}</span>")
        else:
            self.t_result.setText(f"{res.path}<br><i>{'exists' if res.exists else 'will be created only if automatic folder creation is on'}</i>")

    def _save_override(self):
        rows = sorted({i.row() for i in self.table.selectedIndexes()})
        client_id = self.t_client.currentData()
        if not rows or client_id is None:
            info(self, "Select a template row and a client.")
            return
        r = rows[0]
        cid = self.table.item(r, 0).data(Qt.UserRole)
        tpl = self.table.item(r, 2).text().strip()
        if ask(self, f"Use '{tpl}' for {self.table.item(r, 0).text()} documents of {self.t_client.currentText()} only?"):
            FolderMapper(self.ctx.db).set_override(client_id, cid, tpl)
            info(self, "Client-specific override saved.")

    def _learn(self):
        p = QFileDialog.getExistingDirectory(self, "Select the sample folder structure (a correctly organised client folder)",
                                             self.ctx.settings.get("structure_template") or self.ctx.settings.get("client_root", ""))
        if p:
            self.apply_template(p)

    def apply_template(self, p: str):
        res = self.ctx.learn_structure(p)
        sug = res["suggested_templates"]
        if not sug:
            info(self, "No recognisable folders (FY / month / Purchase / Sales / Bank / GST / Income Tax …) were found "
                       "in that folder. The current folder structure was kept.")
            return
        self.rules = load_rules("folder_rules.json")
        self._load()
        self._update_source()
        names = dict((c, l) for c, l, _ in self.cats)
        lines = "\n".join(f"  {names.get(k, k)} → {v.replace('{ClientPath}', '<client>')}" for k, v in list(sug.items())[:14])
        info(self, f"Folder structure learned from\n{p}\nand now in use ({len(sug)} document types).\n\n{lines}"
                   + ("\n  …" if len(sug) > 14 else ""))

    def _update_source(self):
        src = self.rules.get("learned_from") or self.ctx.settings.get("structure_template")
        self.source.setText(f"Learned automatically from: {src}" if src else
                            "Using built-in default structure. Choose a sample folder to learn your office structure.")


class NamingPage(QWidget):
    def __init__(self, ctx):
        super().__init__()
        self.ctx = ctx
        self.rules = load_rules("naming_rules.json")
        self.cats = _category_items()
        lay = QVBoxLayout(self)
        lay.addWidget(page_title("Naming Convention Master",
                                 "Tokens: " + ", ".join("{" + t + "}" for t in TOKENS) +
                                 ". Required tokens must be found in the document; otherwise the file goes to the Exception "
                                 "Centre. Full Aadhaar and bank account numbers are never used in filenames."))
        self.table = make_table(["Document type", "Filename template (double-click to edit)", "Required tokens (comma separated)", "Preview"])
        self.table.setEditTriggers(QAbstractItemView.DoubleClicked | QAbstractItemView.EditKeyPressed)
        lay.addWidget(self.table, 1)
        row = QHBoxLayout()
        for t, fn in (("Refresh previews", self._preview), ("Save", self._save), ("Restore defaults", self._reset)):
            b = QPushButton(t)
            b.clicked.connect(fn)
            row.addWidget(b)
        row.addStretch(1)
        lay.addLayout(row)
        self._load()

    def _load(self):
        gen = FilenameGenerator(self.rules)
        self.table.setRowCount(len(self.cats))
        for r, (cid, lab, grp) in enumerate(self.cats):
            t = gen.template_for(cid)
            it = QTableWidgetItem(lab)
            it.setData(Qt.UserRole, cid)
            it.setFlags(it.flags() & ~Qt.ItemIsEditable)
            self.table.setItem(r, 0, it)
            self.table.setItem(r, 1, QTableWidgetItem(t["template"]))
            self.table.setItem(r, 2, QTableWidgetItem(", ".join(t.get("required", []))))
            self.table.setItem(r, 3, QTableWidgetItem(""))
        self._preview()

    def _collect(self) -> dict:
        rules = copy.deepcopy(self.rules)
        for r in range(self.table.rowCount()):
            cid = self.table.item(r, 0).data(Qt.UserRole)
            req = [x.strip() for x in self.table.item(r, 2).text().split(",") if x.strip()]
            rules.setdefault("templates", {})[cid] = {"template": self.table.item(r, 1).text().strip(), "required": req}
        return rules

    def _preview(self):
        rules = self._collect()
        gen = FilenameGenerator(rules)
        for r in range(self.table.rowCount()):
            cid = self.table.item(r, 0).data(Qt.UserRole)
            ctx = NameContext(cid, self.table.item(r, 0).text(), "ABC Limited", date(2026, 12, 5), date(2026, 12, 1), None,
                              "XYZ Traders Pvt Ltd", "105", "HDFC", "4589", "REF123")
            res = gen.generate(ctx, ".pdf")
            it = QTableWidgetItem(res.filename or ("Missing: " + ", ".join(res.missing)))
            it.setFlags(it.flags() & ~Qt.ItemIsEditable)
            self.table.setItem(r, 3, it)
        self.table.resizeColumnsToContents()

    def _save(self):
        rules = self._collect()
        unknown = set()
        import re
        for v in rules["templates"].values():
            unknown |= {t for t in re.findall(r"\{(\w+)\}", v["template"]) if t not in TOKENS}
            unknown |= {t for t in v["required"] if t not in TOKENS}
        if unknown:
            info(self, "Unknown tokens: " + ", ".join(sorted(unknown)))
            return
        save_user_rules("naming_rules.json", rules)
        self.rules = rules
        self.ctx.db.audit("naming_rules_saved")
        self._preview()
        info(self, "Naming conventions saved.")

    def _reset(self):
        if ask(self, "Restore the default naming conventions?"):
            reset_user_rules("naming_rules.json")
            self.rules = load_rules("naming_rules.json")
            self._load()
