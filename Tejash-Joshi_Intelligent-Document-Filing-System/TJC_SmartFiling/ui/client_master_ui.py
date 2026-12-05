"""Client Master and Client Index Reconciliation screens."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtWidgets import (QComboBox, QDialog, QDialogButtonBox, QFileDialog, QFormLayout, QHBoxLayout,
                               QInputDialog, QLabel, QLineEdit, QPushButton, QTabWidget, QVBoxLayout, QWidget,
                               QCheckBox, QMessageBox)

from core.client_index import ClientIndex, ST_MISSING, ST_POSSIBLE_RENAME, ST_NEW
from core.client_master import ClientMaster, KINDS
from core.document_reader import DocumentReader
from core.identity_scanner import scan_client_folder
from ui.widgets import ask, fill_table, info, make_table, open_path, page_title, run_in_thread, selected_data


class ClientDialog(QDialog):
    def __init__(self, parent, master: ClientMaster, cid: int | None = None):
        super().__init__(parent)
        self.master, self.cid = master, cid
        self.setWindowTitle("Client details")
        self.resize(720, 560)
        lay = QVBoxLayout(self)
        form = QFormLayout()
        self.folder = QLineEdit()
        self.path = QLineEdit()
        self.legal = QLineEdit()
        self.trade = QLineEdit()
        self.notes = QLineEdit()
        self.verified = QCheckBox("Client details verified")
        for lab, w in (("Folder name", self.folder), ("Folder path", self.path), ("Legal name", self.legal),
                       ("Trade name", self.trade), ("Notes", self.notes), ("", self.verified)):
            form.addRow(lab, w)
        lay.addLayout(form)
        lay.addWidget(QLabel("Identifiers (PAN, GSTINs, TAN, bank accounts, alternative names, addresses). "
                             "Identifiers you add here are treated as verified."))
        self.ids = make_table(["Type", "Value", "Label / bank", "Verified", "Source"])
        lay.addWidget(self.ids, 1)
        row = QHBoxLayout()
        self.kind = QComboBox()
        self.kind.addItems(KINDS)
        self.val = QLineEdit()
        self.val.setPlaceholderText("Value")
        self.lab = QLineEdit()
        self.lab.setPlaceholderText("Bank name (for accounts)")
        b_add = QPushButton("Add")
        b_add.clicked.connect(self._add_id)
        b_del = QPushButton("Remove selected")
        b_del.clicked.connect(self._del_id)
        for w in (self.kind, self.val, self.lab, b_add, b_del):
            row.addWidget(w)
        lay.addLayout(row)
        bb = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        bb.accepted.connect(self._save)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        if cid:
            c = master.get(cid)
            self.folder.setText(c["folder_name"] or "")
            self.path.setText(c["folder_path"] or "")
            self.legal.setText(c["legal_name"] or "")
            self.trade.setText(c["trade_name"] or "")
            self.notes.setText(c["notes"] or "")
            self.verified.setChecked(c["verification_status"] == "Verified")
        self._load_ids()

    def _load_ids(self):
        rows = self.master.identifiers(self.cid) if self.cid else []
        fill_table(self.ids, [[r["kind"], r["value"], r["label"], "Yes" if r["verified"] else "No", r["source"]] for r in rows],
                   data=[r["id"] for r in rows])

    def _ensure_saved(self) -> bool:
        if self.cid:
            return True
        if not self.folder.text().strip():
            info(self, "Enter the folder name first.")
            return False
        self.cid = self.master.add_client(self.folder.text().strip(), self.path.text().strip(),
                                          self.legal.text().strip(), self.trade.text().strip(), self.verified.isChecked())
        return True

    def _add_id(self):
        if not self._ensure_saved():
            return
        try:
            self.master.add_identifier(self.cid, self.kind.currentText(), self.val.text(), self.lab.text().strip())
        except ValueError as e:
            QMessageBox.warning(self, "Invalid value", str(e))
            return
        self.val.clear()
        self._load_ids()

    def _del_id(self):
        for iid in selected_data(self.ids):
            self.master.remove_identifier(iid)
        self._load_ids()

    def _save(self):
        if not self._ensure_saved():
            return
        self.master.update(self.cid, folder_name=self.folder.text().strip(), folder_path=self.path.text().strip(),
                           legal_name=self.legal.text().strip(), trade_name=self.trade.text().strip(),
                           notes=self.notes.text().strip(),
                           verification_status="Verified" if self.verified.isChecked() else "Unverified")
        self.accept()


class ClientMasterPage(QWidget):
    def __init__(self, ctx):
        super().__init__()
        self.ctx = ctx
        self.master = ClientMaster(ctx.db)
        lay = QVBoxLayout(self)
        lay.addWidget(page_title("Client Master", "Built automatically from the client folders. GSTIN / PAN / bank "
                                                  "accounts are read from each client's own identity documents. "
                                                  "Fuzzy name similarity alone is never enough to file a document."))
        tabs = QTabWidget()
        lay.addWidget(tabs, 1)
        # ---- clients tab
        w = QWidget()
        v = QVBoxLayout(w)
        top = QHBoxLayout()
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search name, code, PAN, GSTIN…")
        self.search.textChanged.connect(self.refresh)
        self.status = QComboBox()
        self.status.addItems(["Active", "Inactive", "All"])
        self.status.currentIndexChanged.connect(self.refresh)
        top.addWidget(self.search, 1)
        top.addWidget(self.status)
        v.addLayout(top)
        self.table = make_table(["Client ID", "Folder name", "Legal name", "Trade name", "PAN", "GSTINs", "Status",
                                 "Verification", "Path status", "Last reconciled", "Folder path"])
        self.table.doubleClicked.connect(self._edit)
        v.addWidget(self.table, 1)
        row = QHBoxLayout()
        for t, fn in (("Build client index now", self._build), ("Add", self._add), ("Edit", self._edit), ("Verify", lambda: self._verify(True)),
                      ("Mark unverified", lambda: self._verify(False)), ("Deactivate", self._deactivate),
                      ("Activate", self._activate), ("Scan folder for identifiers", self._scan),
                      ("Import Excel", self._import), ("Export Excel", self._export), ("Open folder", self._open)):
            b = QPushButton(t)
            b.clicked.connect(fn)
            row.addWidget(b)
        v.addLayout(row)
        tabs.addTab(w, "Clients")
        # ---- suggestions tab
        w2 = QWidget()
        v2 = QVBoxLayout(w2)
        v2.addWidget(QLabel("Identifiers found in each client's own identity documents. A GSTIN or PAN in a client's folder "
                            "may belong to a supplier or customer, so nothing is accepted without your confirmation."))
        self.sugg = make_table(["Client", "Type", "Value", "Bank", "Found in document", "Evidence"])
        v2.addWidget(self.sugg, 1)
        r2 = QHBoxLayout()
        for t, fn in (("Accept selected", self._accept), ("Reject selected", self._reject)):
            b = QPushButton(t)
            b.clicked.connect(fn)
            r2.addWidget(b)
        r2.addStretch(1)
        v2.addLayout(r2)
        tabs.addTab(w2, "Suggested identifiers")
        ctx.data_changed.connect(self.refresh)
        self.refresh()

    def refresh(self):
        st = self.status.currentText()
        rows = self.master.list_clients(self.search.text().strip(), None if st == "All" else st)
        data = []
        out = []
        for c in rows:
            ids = self.master.identifiers(c["id"])
            out.append([c["client_code"], c["folder_name"], c["legal_name"], c["trade_name"],
                        ", ".join(i["value"] for i in ids if i["kind"] == "PAN"),
                        ", ".join(i["value"] for i in ids if i["kind"] == "GSTIN"), c["status"],
                        c["verification_status"], c["path_status"], (c["last_reconciled"] or "")[:16], c["folder_path"]])
            data.append(c["id"])
        fill_table(self.table, out, data=data)
        sug = self.master.pending_suggestions()
        names = {c["id"]: c["folder_name"] for c in self.master.list_clients()}
        fill_table(self.sugg, [[names.get(s["client_id"], s["client_id"]), s["kind"], s["value"], s["label"],
                                Path(s["source_file"] or "").name, s["evidence"]] for s in sug], data=[s["id"] for s in sug])

    def _build(self):
        rescan = ask(self, "Re-read the identity documents of ALL clients?\n\n"
                           "Yes = all clients again\nNo = only new clients")
        if not self.ctx.start_index_build(rescan=rescan):
            info(self, "The client index is already being built, or the client master directory is not set.")
        else:
            info(self, "Building the client index in the background. Progress is shown on the Dashboard.")

    def _sel(self):
        s = selected_data(self.table)
        if not s:
            info(self, "Select a client first.")
        return s

    def _add(self):
        if ClientDialog(self, self.master).exec():
            self.ctx.data_changed.emit()

    def _edit(self, *_):
        s = self._sel()
        if s and ClientDialog(self, self.master, s[0]).exec():
            self.ctx.data_changed.emit()

    def _verify(self, v):
        for cid in self._sel():
            self.master.verify(cid, v)
        self.ctx.data_changed.emit()

    def _deactivate(self):
        s = self._sel()
        if s and ask(self, f"Deactivate {len(s)} client(s)? Records are kept and can be re-activated."):
            for cid in s:
                self.master.deactivate(cid)
            self.ctx.data_changed.emit()

    def _activate(self):
        for cid in self._sel():
            self.master.activate(cid)
        self.ctx.data_changed.emit()

    def _open(self):
        for cid in self._sel()[:1]:
            open_path(self.master.get(cid)["folder_path"] or "")

    def _scan(self):
        s = self._sel()
        if not s:
            return
        reader = DocumentReader(self.ctx.ocr, self.ctx.settings.get("ocr_enabled", True))

        def job(progress):
            total = 0
            for cid in s:
                total += scan_client_folder(self.master, cid, reader, progress=progress)
            return total
        run_in_thread(self, job, on_done=lambda n: (info(self, f"Scan complete. {n} suggestion(s) to review on the "
                                                               "'Suggested identifiers' tab."), self.refresh()))

    def _accept(self):
        for sid in selected_data(self.sugg):
            self.master.accept_suggestion(sid)
        self.ctx.data_changed.emit()

    def _reject(self):
        for sid in selected_data(self.sugg):
            self.master.reject_suggestion(sid)
        self.refresh()

    def _import(self):
        p, _ = QFileDialog.getOpenFileName(self, "Import clients", "", "Excel (*.xlsx)")
        if not p:
            return
        res = self.master.import_excel(p)
        info(self, f"Added {res['added']}, updated {res['updated']}." + ("\n\nProblems:\n" + "\n".join(res["errors"][:15]) if res["errors"] else ""))
        self.ctx.data_changed.emit()

    def _export(self):
        p, _ = QFileDialog.getSaveFileName(self, "Export clients", "Client_Master.xlsx", "Excel (*.xlsx)")
        if p:
            self.master.export_excel(p)
            open_path(p)


class ReconciliationPage(QWidget):
    def __init__(self, ctx):
        super().__init__()
        self.ctx = ctx
        lay = QVBoxLayout(self)
        lay.addWidget(page_title("Client Index Reconciliation",
                                 "Compares the client folders on disk with the Client Master. Records are never deleted, "
                                 "and a missing folder is never linked to a new folder without your confirmation."))
        row = QHBoxLayout()
        b1 = QPushButton("Check only (no changes)")
        b1.clicked.connect(lambda: self.run(False))
        b2 = QPushButton("Reconcile now")
        b2.setObjectName("Primary")
        b2.clicked.connect(lambda: self.run(True))
        b3 = QPushButton("Confirm rename for selected…")
        b3.clicked.connect(self._confirm_rename)
        for b in (b1, b2, b3):
            row.addWidget(b)
        row.addStretch(1)
        lay.addLayout(row)
        self.summary = QLabel("")
        lay.addWidget(self.summary)
        self.table = make_table(["Client", "Status", "Discrepancy", "Previous path", "Current path", "Action taken", "Pending action"])
        lay.addWidget(self.table, 1)
        self.items = []

    def run(self, apply: bool):
        root = self.ctx.settings.get("client_root")
        if not root:
            info(self, "Set the client master directory in Settings first.")
            return
        idx = ClientIndex(self.ctx.db)
        res = idx.reconcile(root, int(self.ctx.settings.get("client_discovery_level", 1)),
                            self.ctx.settings.get("excluded_folders"), apply=apply)
        self.items = res.items
        order = {ST_POSSIBLE_RENAME: 0, ST_MISSING: 1, ST_NEW: 2}
        items = sorted(res.items, key=lambda i: (order.get(i.status, 5), i.client_name.lower()))
        fill_table(self.table, [[i.client_name, i.status, i.discrepancy, i.previous_path, i.current_path, i.action_taken,
                                 i.pending_action] for i in items], data=items)
        self.summary.setText(f"{'Applied' if apply else 'Checked (nothing changed)'}: {res.total_clients} active clients, "
                             f"{res.count(ST_NEW)} new folder(s), {res.discrepancies} discrepancy item(s).")
        if apply:
            self.ctx.data_changed.emit()

    def _confirm_rename(self):
        sel = [i for i in selected_data(self.table) if i and i.status in (ST_POSSIBLE_RENAME, ST_MISSING) and i.client_id]
        if not sel:
            info(self, "Select a client with status 'Possible rename' or 'Folder missing'.")
            return
        item = sel[0]
        news = [i.current_path for i in self.items if i.status == ST_NEW]
        if not news:
            p = QFileDialog.getExistingDirectory(self, "Select the client's new folder", self.ctx.settings.get("client_root", ""))
        else:
            p, ok = QInputDialog.getItem(self, "Confirm rename", f"New folder for '{item.client_name}':", news, 0, False)
            if not ok:
                return
        if p and ask(self, f"Link client '{item.client_name}' to\n{p}?\n\nIts verified identifiers are kept. The duplicate "
                           "'new folder' record (if any) is deactivated."):
            ClientIndex(self.ctx.db).confirm_rename(item.client_id, p)
            self.run(False)
            self.ctx.data_changed.emit()
