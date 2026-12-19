from __future__ import annotations

import json
import os

from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox, QFormLayout, QGridLayout,
                               QGroupBox, QHBoxLayout, QLabel, QLineEdit, QMessageBox, QPushButton, QSpinBox, QVBoxLayout)

from ...core.audit_log import log_event, verify_chain
from ...core.categories import CATEGORIES
from ...core.metadata import valid_gstin, valid_pan, valid_tan
from ...core.organiser import DUPLICATE_POLICIES, HIERARCHY_LABELS, parse_hierarchy, validate_template
from ...util import mask_identifier, now_iso
from ..widgets import DataTable, PathPicker, banner, confirm, muted, show_error
from . import Page


class ClientDialog(QDialog):
    def __init__(self, parent, row=None):
        super().__init__(parent)
        self.setWindowTitle("Client master")
        self.setMinimumWidth(520)
        f = QFormLayout(self)
        self.name, self.aliases, self.pan, self.gstin, self.tan, self.notes = (QLineEdit() for _ in range(6))
        self.aliases.setPlaceholderText("Comma-separated alternative names")
        for lab, w in (("Client name", self.name), ("Aliases", self.aliases), ("PAN", self.pan), ("GSTIN", self.gstin),
                       ("TAN", self.tan), ("Notes", self.notes)):
            f.addRow(lab, w)
        f.addRow(muted("Identifiers are format-validated only (not verified with any government portal)."))
        if row:
            self.name.setText(row["name"])
            self.aliases.setText(", ".join(json.loads(row["aliases"] or "[]")))
            self.pan.setText(row["pan"] or "")
            self.gstin.setText(row["gstin"] or "")
            self.tan.setText(row["tan"] or "")
            self.notes.setText(row["notes"] or "")
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self._ok)
        bb.rejected.connect(self.reject)
        f.addRow(bb)

    def _ok(self):
        pan, g, t = self.pan.text().strip().upper(), self.gstin.text().strip().upper(), self.tan.text().strip().upper()
        errs = []
        if not self.name.text().strip():
            errs.append("Client name is required.")
        if pan and not valid_pan(pan):
            errs.append("PAN format is invalid (AAAAA9999A with a valid 4th character).")
        if g and not valid_gstin(g):
            errs.append("GSTIN format/check character is invalid.")
        if t and not valid_tan(t):
            errs.append("TAN format is invalid (AAAA99999A).")
        if errs:
            QMessageBox.warning(self, "Client master", "\n".join(errs))
            return
        self.accept()

    def values(self):
        return (self.name.text().strip(), json.dumps([a.strip() for a in self.aliases.text().split(",") if a.strip()]),
                self.pan.text().strip().upper() or None, self.gstin.text().strip().upper() or None,
                self.tan.text().strip().upper() or None, self.notes.text().strip())


class SettingsPage(Page):
    title = "Settings"
    subtitle = "Scanning, privacy, monitoring, organisation, client master and checklists"

    def __init__(self, main):
        super().__init__(main)
        s = main.ctx.settings
        self.w = {}
        grid = QGridLayout()
        # Appearance & privacy
        g1 = QGroupBox("Appearance, privacy and classification")
        f1 = QFormLayout(g1)
        theme = QComboBox()
        theme.addItem("Dark (default)", "dark")
        theme.addItem("Light", "light")
        self.w["theme"] = theme
        f1.addRow("Theme", theme)
        self.w["mask_identifiers"] = QCheckBox("Mask PAN/GSTIN/TAN in logs, views and reports")
        self.w["store_extracted_text"] = QCheckBox("Store extracted text for full-text search during monitoring")
        f1.addRow(self.w["mask_identifiers"])
        f1.addRow(self.w["store_extracted_text"])
        thr = QDoubleSpinBox()
        thr.setRange(0.1, 0.99)
        thr.setSingleStep(0.05)
        self.w["classification_threshold"] = thr
        f1.addRow("Review threshold (model score)", thr)
        f1.addRow(muted("Below this uncalibrated model score a classification is routed to manual review."))
        grid.addWidget(g1, 0, 0)
        # Scanning
        g2 = QGroupBox("Scanning and input filters")
        f2 = QFormLayout(g2)
        ms = QSpinBox()
        ms.setRange(0, 10240)
        ms.setSuffix(" MB (0 = no limit)")
        self.w["max_file_size_mb"] = ms
        f2.addRow("Maximum file size", ms)
        for k, lab, ph in (("include_extensions", "Only these extensions", "blank = all, e.g. .pdf,.docx"),
                           ("excluded_extensions", "Excluded extensions", ".exe,.dll"),
                           ("excluded_folder_names", "Excluded folder names", "node_modules,.git")):
            e = QLineEdit()
            e.setPlaceholderText(ph)
            self.w[k] = e
            f2.addRow(lab, e)
        ep = QLineEdit()
        ep.setPlaceholderText("Excluded full paths separated by ;")
        self.w["excluded_paths"] = ep
        f2.addRow("Excluded paths", ep)
        self.w["include_hidden"] = QCheckBox("Include hidden/system files")
        self.w["skip_temp_files"] = QCheckBox("Skip temporary and incomplete-download files")
        f2.addRow(self.w["include_hidden"])
        f2.addRow(self.w["skip_temp_files"])
        f2.addRow(muted("Symbolic links, junctions and shortcuts are never followed. Network and external drives are "
                        "supported when accessible."))
        grid.addWidget(g2, 0, 1)
        # OCR
        g3 = QGroupBox("Offline OCR")
        f3 = QFormLayout(g3)
        self.w["ocr_enabled"] = QCheckBox("Use OCR for images and scanned PDFs when available")
        f3.addRow(self.w["ocr_enabled"])
        tp = PathPicker("tesseract.exe (optional – auto-detected)", file_mode=True, file_filter="tesseract.exe (tesseract.exe)")
        self.w["tesseract_path"] = tp
        f3.addRow("Tesseract path", tp)
        self.ocr_status = muted("")
        det = QPushButton("Re-detect OCR")
        det.clicked.connect(self.redetect)
        f3.addRow(self.ocr_status)
        f3.addRow(det)
        grid.addWidget(g3, 1, 0)
        # Monitoring
        g4 = QGroupBox("Monitoring and closing behaviour")
        f4 = QFormLayout(g4)
        for k, lab, lo, hi, step in (("debounce_seconds", "Event debounce", 0.2, 60, 0.5),
                                     ("stability_seconds", "File stability wait", 0.2, 60, 0.5)):
            sp = QDoubleSpinBox()
            sp.setRange(lo, hi)
            sp.setSingleStep(step)
            sp.setSuffix(" s")
            self.w[k] = sp
            f4.addRow(lab, sp)
        for k, lab, lo, hi, suf in (("reconcile_minutes", "Default reconciliation interval", 1, 1440, " min"),
                                    ("health_check_seconds", "Folder availability check", 2, 600, " s")):
            sp = QSpinBox()
            sp.setRange(lo, hi)
            sp.setSuffix(suf)
            self.w[k] = sp
            f4.addRow(lab, sp)
        self.w["close_to_tray"] = QCheckBox("When monitoring is active, closing the window minimises to the system tray")
        f4.addRow(self.w["close_to_tray"])
        grid.addWidget(g4, 1, 1)
        # Organisation defaults
        g5 = QGroupBox("Organisation defaults (also used by approved automatic organisation)")
        f5 = QFormLayout(g5)
        hc = QComboBox()
        for k, lab in HIERARCHY_LABELS.items():
            hc.addItem(lab, k)
        self.w["hierarchy"] = hc
        self.w["custom_hierarchy"] = QLineEdit()
        self.w["naming_template"] = QLineEdit()
        dp = QComboBox()
        for k, lab in DUPLICATE_POLICIES.items():
            dp.addItem(lab, k)
        self.w["duplicate_policy"] = dp
        f5.addRow("Hierarchy", hc)
        f5.addRow("Custom hierarchy", self.w["custom_hierarchy"])
        f5.addRow("Naming template", self.w["naming_template"])
        f5.addRow("Duplicate handling", dp)
        grid.addWidget(g5, 2, 0, 1, 2)
        self.lay.addLayout(grid)
        bar = QHBoxLayout()
        save = QPushButton("Save Settings")
        save.setObjectName("Primary")
        save.clicked.connect(self.save)
        bar.addWidget(save)
        bar.addStretch(1)
        self.lay.addLayout(bar)
        # Client master
        cm = QGroupBox("Client master (local)")
        v = QVBoxLayout(cm)
        self.clients = DataTable("Client master", "No clients. Add clients so documents can be matched reliably.")
        self.clients.add_action("Edit…", self.edit_client)
        self.clients.add_action("Delete…", self.delete_client)
        self.clients.activated.connect(lambda k: self.edit_client([k]))
        v.addWidget(self.clients)
        add = QPushButton("Add Client…")
        add.clicked.connect(lambda: self.edit_client(None))
        v.addWidget(add)
        self.lay.addWidget(cm)
        # Checklist
        ck = QGroupBox("Expected-document checklist (used by audits; a missing item is not a compliance conclusion)")
        v2 = QVBoxLayout(ck)
        self.checklist = DataTable("Expected document checklist", "No checklist items.")
        self.checklist.add_action("Delete", self.delete_item)
        v2.addWidget(self.checklist)
        row = QHBoxLayout()
        self.ck_client, self.ck_fy, self.ck_cat, self.ck_desc = QComboBox(), QLineEdit(), QComboBox(), QLineEdit()
        self.ck_fy.setPlaceholderText("FY e.g. 2023-24 (blank = every FY)")
        self.ck_cat.addItems(CATEGORIES)
        self.ck_desc.setPlaceholderText("Description")
        addi = QPushButton("Add Item")
        addi.clicked.connect(self.add_item)
        for w in (self.ck_client, self.ck_fy, self.ck_cat, self.ck_desc, addi):
            row.addWidget(w)
        v2.addLayout(row)
        self.lay.addWidget(ck)
        # Data locations
        dl = QGroupBox("Data locations, privacy and audit trail")
        v3 = QVBoxLayout(dl)
        p = main.ctx.paths
        v3.addWidget(QLabel(f"Application data: {p.root}<br>Database: {p.database}<br>Models: {p.models}<br>Reports: "
                            f"{p.reports}<br>Backups: {p.backups}<br>Sample data: {p.samples}"))
        v3.addWidget(banner("The local SQLite database is <b>not encrypted at rest</b>. It holds document metadata, the audit "
                            "trail and – only when full-text indexing is enabled or when you correct a classification – "
                            "extracted document text. Protect this computer and its user account, and use encrypted "
                            "backups.", warn=True))
        b = QHBoxLayout()
        op = QPushButton("Open Data Folder")
        op.clicked.connect(lambda: os.startfile(str(p.root)))
        vc = QPushButton("Verify Activity-Log Chain")
        vc.clicked.connect(lambda: QMessageBox.information(self, "Activity log", verify_chain(self.ctx.db)["message"] +
                                                           "\n\nTamper-evident subject to limitations; not tamper-proof."))
        b.addWidget(op)
        b.addWidget(vc)
        b.addStretch(1)
        v3.addLayout(b)
        self.lay.addWidget(dl)

    # ------------------------------------------------------------------ load/save
    def refresh(self):
        s = self.ctx.settings
        for k, w in self.w.items():
            v = s.get(k)
            if isinstance(w, QCheckBox):
                w.setChecked(bool(v))
            elif isinstance(w, QComboBox):
                w.setCurrentIndex(max(0, w.findData(v)))
            elif isinstance(w, (QSpinBox,)):
                w.setValue(int(v or 0))
            elif isinstance(w, QDoubleSpinBox):
                w.setValue(float(v or 0))
            elif isinstance(w, PathPicker):
                w.setText(v or "")
            elif k == "excluded_paths":
                w.setText("; ".join(v or []))
            else:
                w.setText(str(v or ""))
        self.ocr_status.setText("Status: " + self.ctx.ocr.status_text())
        rows = self.ctx.db.query("SELECT * FROM clients ORDER BY name")
        self.clients.set_rows(["Name", "Aliases", "PAN", "GSTIN", "TAN", "Sample", "Notes"],
                              [[r["name"], ", ".join(json.loads(r["aliases"] or "[]")), mask_identifier(r["pan"]),
                                mask_identifier(r["gstin"]), mask_identifier(r["tan"]), "sample" if r["is_sample"] else "",
                                r["notes"] or ""] for r in rows], keys=[r["id"] for r in rows])
        self.ck_client.clear()
        self.ck_client.addItem("Every identified client", None)
        for r in rows:
            self.ck_client.addItem(r["name"], r["id"])
        items = self.ctx.db.query("SELECT c.*, cl.name cname FROM checklist_items c LEFT JOIN clients cl ON cl.id=c.client_id "
                                  "ORDER BY cname, financial_year")
        self.checklist.set_rows(["Client", "FY", "Expected category", "Description", "Active"],
                                [[r["cname"] or "every client", r["financial_year"] or "every FY", r["category"],
                                  r["description"] or "", "yes" if r["active"] else "no"] for r in items],
                                keys=[r["id"] for r in items])

    def save(self):
        s = self.ctx.settings
        try:
            validate_template(self.w["naming_template"].text())
            parse_hierarchy(self.w["hierarchy"].currentData(), self.w["custom_hierarchy"].text())
        except Exception as exc:
            show_error(self, "Settings", exc)
            return
        for k, w in self.w.items():
            if isinstance(w, QCheckBox):
                v = w.isChecked()
            elif isinstance(w, QComboBox):
                v = w.currentData()
            elif isinstance(w, (QSpinBox, QDoubleSpinBox)):
                v = w.value()
            elif isinstance(w, PathPicker):
                v = w.text()
            elif k == "excluded_paths":
                v = [x.strip() for x in w.text().split(";") if x.strip()]
            else:
                v = w.text().strip()
            s.set(k, v)
        self.ctx.classifier.threshold = float(s.get("classification_threshold"))
        self.main.apply_theme()
        self.redetect()
        self.main.notify("Settings saved")

    def redetect(self):
        self.ctx.ocr.detect(self.ctx.settings.get("tesseract_path") or "")
        self.ocr_status.setText("Status: " + self.ctx.ocr.status_text())
        self.main.update_status_pills()

    # ------------------------------------------------------------------ client master & checklist
    def edit_client(self, keys):
        row = self.ctx.db.one("SELECT * FROM clients WHERE id=?", (keys[0],)) if keys else None
        d = ClientDialog(self, row)
        if d.exec() != QDialog.Accepted:
            return
        vals = d.values()
        try:
            if row:
                self.ctx.db.execute("UPDATE clients SET name=?, aliases=?, pan=?, gstin=?, tan=?, notes=? WHERE id=?",
                                    (*vals, row["id"]))
                log_event(self.ctx.db, "client_updated", vals[0])
            else:
                self.ctx.db.execute("INSERT INTO clients(name, aliases, pan, gstin, tan, notes, created_at) VALUES (?,?,?,?,?,?,?)",
                                    (*vals, now_iso()))
                log_event(self.ctx.db, "client_added", vals[0])
        except Exception as exc:
            show_error(self, "Client master", exc)
        self.refresh()

    def delete_client(self, keys):
        if keys and confirm(self, "Delete client", "Delete the selected client(s) from the client master? Documents keep "
                            "their recorded client name.", "Delete"):
            for k in keys:
                self.ctx.db.execute("DELETE FROM clients WHERE id=?", (k,))
            log_event(self.ctx.db, "client_deleted", f"{len(keys)} clients")
            self.refresh()

    def add_item(self):
        fy = self.ck_fy.text().strip() or None
        if fy and not (len(fy) == 7 and fy[4] == "-" and fy[:4].isdigit() and fy[5:].isdigit()):
            show_error(self, "Checklist", "Enter the financial year as YYYY-YY, for example 2023-24.")
            return
        self.ctx.db.execute("INSERT INTO checklist_items(client_id, financial_year, category, description, created_at) "
                            "VALUES (?,?,?,?,?)", (self.ck_client.currentData(), fy, self.ck_cat.currentText(),
                                                   self.ck_desc.text().strip(), now_iso()))
        log_event(self.ctx.db, "checklist_item_added", self.ck_cat.currentText())
        self.ck_desc.clear()
        self.refresh()

    def delete_item(self, keys):
        for k in keys:
            self.ctx.db.execute("DELETE FROM checklist_items WHERE id=?", (k,))
        self.refresh()
