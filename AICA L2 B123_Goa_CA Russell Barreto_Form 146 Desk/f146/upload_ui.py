"""upload_ui.py - the CA's run screen. One run takes the ticked forms as far as they can go:
generate JSON > upload > DSC (user) > download filed 146 + ARN > (client login) download filed 145 + ARN
> (UDIN portal) save the UDIN page > sort everything into each form's folder.
Passwords, OTPs and the DSC PIN are always typed by the user; the app waits for them."""
import os
import threading

from PySide6.QtCore import QObject, Qt, QThread, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QDialog, QFileDialog, QHBoxLayout, QInputDialog,
                               QLabel, QMessageBox, QPlainTextEdit, QPushButton, QTableWidget, QTableWidgetItem,
                               QVBoxLayout)

import datetime

from . import jsongen, model, pipeline, sorter, theme
from .db import now


def filing_root(db):
    """Where the remittance folders live (Settings > Filing folders location)."""
    return db.ca_profile().get("download_root") or os.path.join(os.path.expanduser("~"), "Documents", "Form 146 filings")


def sorter_rows(db, forms=None):
    """db.forms() rows in the shape sorter.match expects."""
    out = []
    for f in (forms if forms is not None else db.forms()):
        if not f.get("folder"):
            continue
        tds = f["data"].get("tds", {})
        out.append({"id": f["id"], "ack_no": f["ack_no"], "form145_ack": f.get("form145_ack"),
                    "udin": f["udin"] or f["data"].get("udin"), "client_pan": f["client_pan"],
                    "remittee_name": f["remittee_name"], "amount_foreign": f["data"]["remittance"].get("amount_foreign"),
                    "tds_amount": tds.get("amount"), "net_foreign": tds.get("net_foreign"), "folder": f["folder"]})
    return out


class Bridge(QObject):
    """Lets the portal thread talk to the dialog. wait_user blocks the worker until Continue/Cancel."""
    said = Signal(str)
    asked = Signal(str)

    def __init__(self):
        super().__init__()
        self.ev = threading.Event()
        self.answer = False
        self.cancelled = False
        self.skip_wait = False

    def say(self, text):
        self.said.emit(text)

    def wait_user(self, text):
        self.ev.clear()
        self.asked.emit(text)
        self.ev.wait()
        return self.answer and not self.cancelled


class Worker(QThread):
    progress = Signal(int, str)        # form id, what is happening
    uploaded = Signal(int, str)        # form id, 146 ack
    finished_all = Signal(str)

    def __init__(self, plan, download_dir, bridge):
        super().__init__()
        self.plan, self.download_dir, self.bridge = plan, download_dir, bridge

    def run(self):
        from .portal import Portal
        P = self.plan
        try:
            p = Portal(self.bridge, self.download_dir)
        except Exception as e:  # noqa: BLE001
            self.finished_all.emit(f"Could not start the browser: {e}")
            return
        stop = lambda: self.bridge.cancelled  # noqa: E731
        try:
            # 1. CA e-filing login: upload + sign, then download filed 146 + ARN
            dl146 = list(P["dl146"])
            if P["uploads"] or dl146:
                self.bridge.say("Step 1: e-filing portal, CA login")
                if not p.login(P["ca_login"]):
                    self.finished_all.emit("CA login not completed. Stopped.")
                    return
                for fid, path in P["uploads"]:
                    if stop():
                        break
                    self.progress.emit(fid, "Uploading, then waiting for your DSC...")
                    ack = p.upload_form146(path)
                    if ack:
                        self.uploaded.emit(fid, ack)
                        self.progress.emit(fid, f"Uploaded and signed, ack {ack}")
                        if P["do_dl146"]:
                            dl146.append((fid, ack))
                    else:
                        self.progress.emit(fid, "Not uploaded")
                for fid, ack in dl146:
                    if stop():
                        break
                    self.progress.emit(fid, "Downloading filed 146 and ARN...")
                    got = p.download_filed(ack, "Form 146")
                    self.progress.emit(fid, f"146: {len(got)} file(s) downloaded")
                p.logout()
            # 2. each client's login: filed 145 + ARN
            for c in P["clients"]:
                if stop():
                    break
                self.bridge.say(f"Step 2: client login {c['name']} ({c['pan']}). Type the CLIENT's password.")
                for fid in c["fids"]:
                    self.progress.emit(fid, "Downloading Form 145 from client login...")
                if not p.login(c["pan"]):
                    for fid in c["fids"]:
                        self.progress.emit(fid, "145: client login skipped")
                    continue
                got = p.download_145s(c["known"], c["since"])
                for fid in c["fids"]:
                    self.progress.emit(fid, f"145: {len(got)} file(s) downloaded for this client")
                p.logout()
            # 3. UDIN portal
            if P["udin"] and not stop():
                self.bridge.say("Step 3: ICAI UDIN portal")
                if p.udin_login(P["mrn"]):
                    for fid, udin in P["udin"]:
                        if stop():
                            break
                        got = p.udin_save(udin)
                        self.progress.emit(fid, "UDIN page saved" if got else "UDIN page not saved")
            self.finished_all.emit("Run finished.")
        finally:
            p.close()


class UploadDialog(QDialog):
    """Run screen. `forms` are db.forms() rows the CA picked (any stage from Approved on)."""

    def __init__(self, db, forms, parent=None, steps=None, title=None):
        super().__init__(parent)
        self.db, self.forms = db, forms
        self.setWindowTitle(title or "Run filing: upload, sign, download, sort")
        from .ui import fit_screen
        fit_screen(self, 1100, 680)
        lay = QVBoxLayout(self)
        ca = self.ca = db.ca_profile()
        self.root = filing_root(db)
        self.dl_dir = os.path.join(self.root, "_downloads")
        lay.addWidget(QLabel(f"<b>CA login:</b> {ca.get('portal_login') or '(set it in Settings)'} &nbsp;&nbsp; "
                             f"<b>Filing folders:</b> {self.root}<br>"
                             "You type every password, OTP and DSC PIN yourself. The app never sees or stores them."))
        opts = QHBoxLayout()
        self.o_up = QCheckBox("Upload and sign 146")
        self.o_146 = QCheckBox("Download filed 146 + ARN")
        self.o_145 = QCheckBox("Download filed 145 + ARN (client logins)")
        self.o_udin = QCheckBox("Save UDIN pages (UDIN portal)")
        for key, o in (("upload", self.o_up), ("dl146", self.o_146), ("dl145", self.o_145), ("udin", self.o_udin)):
            o.setChecked(steps is None or key in steps)
            opts.addWidget(o)
        opts.addStretch()
        lay.addLayout(opts)
        self.table = QTableWidget(len(forms), 6)
        self.table.setHorizontalHeaderLabels(["Run", "Client", "Remittee", "Stage", "Next step", "This run"])
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.checks = []
        for i, f in enumerate(forms):
            rec = model.assemble(db.client(f["client_id"]), db.remittee(f["remittee_id"]), f["data"], ca)
            cb = QCheckBox()
            cb.setChecked(True)
            self.checks.append((cb, f, rec))
            self.table.setCellWidget(i, 0, cb)
            st, nxt, _ = pipeline.stage(self.root, f)
            for j, v in enumerate([f["client_name"], f["remittee_name"], st, nxt, ""], 1):
                self.table.setItem(i, j, QTableWidgetItem(v))
        self.table.resizeColumnsToContents()
        self.table.horizontalHeader().setStretchLastSection(True)
        lay.addWidget(self.table, 2)
        self.msg = QPlainTextEdit()
        self.msg.setReadOnly(True)
        self.msg.setStyleSheet(f"background:{theme.bg('#fff7ed')}; font-size:11pt;")
        lay.addWidget(self.msg, 1)
        bl = QHBoxLayout()
        self.b_start = QPushButton("Start run")
        self.b_start.setObjectName("primary")
        self.b_cont = QPushButton("Continue")
        self.b_cont.setEnabled(False)
        self.b_cancel = QPushButton("Stop")
        self.b_sort = QPushButton("Sort downloads now")
        for b in (self.b_start, self.b_cont, self.b_cancel):
            bl.addWidget(b)
        bl.addStretch()
        bl.addWidget(self.b_sort)
        lay.addLayout(bl)
        self.bridge = Bridge()
        self.bridge.said.connect(self.say)
        self.bridge.asked.connect(self.ask)
        self.b_start.clicked.connect(self.start)
        self.b_cont.clicked.connect(lambda: self._answer(True))
        self.b_cancel.clicked.connect(self.cancel)
        self.b_sort.clicked.connect(lambda: self.sort(self.dl_dir))
        self.row_of = {f["id"]: i for i, (_, f, _) in enumerate(self.checks)}
        theme.polish(self, 20, 12)

    def say(self, text):
        self.msg.appendPlainText(text)

    def ask(self, text):
        self.msg.appendPlainText(">> " + text)
        self.b_cont.setEnabled(True)
        self.raise_()

    def _answer(self, ok):
        self.bridge.answer = ok
        self.b_cont.setEnabled(False)
        self.bridge.ev.set()

    def cancel(self):
        self.bridge.cancelled = True
        self._answer(False)

    def _set(self, fid, col, text):
        i = self.row_of.get(fid)
        if i is not None:
            self.table.setItem(i, col, QTableWidgetItem(text))

    def plan(self):
        P = {"ca_login": self.ca.get("portal_login"), "mrn": self.ca.get("mrn"), "uploads": [], "dl146": [],
             "clients": [], "udin": [], "do_dl146": self.o_146.isChecked()}
        clients = {}
        for cb, f, rec in self.checks:
            if not cb.isChecked():
                continue
            need = pipeline.needs(self.root, f)
            if "upload" in need and self.o_up.isChecked():
                if not f.get("udin_checked"):            # v2 spec 8: UDIN before filing
                    self.say(f"#{f['id']} not uploaded: drop and check its UDIN PDF in the form first.")
                    continue
                errs = [i for i in model.all_issues(rec) if i["level"] == "error"]
                if errs:
                    self.say(f"#{f['id']} not uploaded: {len(errs)} error(s) in the form.")
                    continue
                folder = os.path.join(self.root, model.folder_name(rec))
                path, probs = jsongen.write(rec, os.path.join(folder, jsongen.file_name(P["ca_login"])))
                self.db.record_filing(f["id"], folder=model.folder_name(rec))
                f["folder"] = model.folder_name(rec)
                if probs:
                    self.say(f"#{f['id']} NOT queued, fix first: " + "; ".join(probs))
                    continue
                P["uploads"].append((f["id"], path))
                self.say(f"#{f['id']} JSON written: {path}")
            if "dl146" in need and self.o_146.isChecked():
                P["dl146"].append((f["id"], f["ack_no"]))
            if self.o_145.isChecked() and "dl145" in need:
                c = clients.setdefault(f["client_pan"], {"pan": f["client_pan"], "name": f["client_name"],
                                                         "fids": [], "known": [], "since": None})
                c["fids"].append(f["id"])
                since = f.get("filed_on") or datetime.date.today().isoformat()
                c["since"] = min(c["since"] or since, since[:10])
            udin = f.get("udin") or f["data"].get("udin")
            if udin and "udin" in need and self.o_udin.isChecked():
                P["udin"].append((f["id"], udin))
        for c in clients.values():
            # 145s already in a folder are not downloaded again
            c["known"] = [x["form145_ack"] for x in self.db.forms()
                          if x["client_pan"] == c["pan"] and x.get("form145_ack")
                          and pipeline.checks(self.root, x)["f145"]]
        P["clients"] = list(clients.values())
        return P

    def start(self):
        P = self.plan()
        if not (P["uploads"] or P["dl146"] or P["clients"] or P["udin"]):
            self.say("Nothing to do for the ticked forms.")
            return
        if P["clients"]:
            self.say("Note: the 145 step needs each client's login. The client (or you) types their password; "
                     "if the client has not filed the 145 yet, press Continue to skip.")
        self.bridge.cancelled = False
        self.b_start.setEnabled(False)
        os.makedirs(self.dl_dir, exist_ok=True)
        self.worker = Worker(P, self.dl_dir, self.bridge)
        self.worker.progress.connect(lambda fid, t: self._set(fid, 5, t))
        self.worker.uploaded.connect(self.on_uploaded)
        self.worker.finished_all.connect(self.on_finished)
        self.worker.start()

    def on_uploaded(self, fid, ack):
        self.db.set_status(fid, "Uploaded", f"ack {ack}")
        self.db.record_filing(fid, ack_no=ack, filed_on=datetime.date.today().isoformat())

    def on_finished(self, text):
        self.say(text)
        self.sort(self.dl_dir)
        self.b_start.setEnabled(True)

    def refresh(self):
        fresh = {f["id"]: f for f in self.db.forms()}
        for _, f, _ in self.checks:
            g = fresh.get(f["id"])
            if g:
                st, nxt, _ = pipeline.stage(self.root, g)
                self._set(f["id"], 3, st)
                self._set(f["id"], 4, nxt)

    def sort(self, src=None):
        src = src or QFileDialog.getExistingDirectory(self, "Folder with the downloaded PDFs", self.dl_dir)
        if not src or not os.path.isdir(src):
            return
        forms = []
        for f in self.db.forms():
            if not f.get("folder"):
                continue
            tds = f["data"].get("tds", {})
            forms.append({"id": f["id"], "ack_no": f["ack_no"], "form145_ack": f.get("form145_ack"),
                          "udin": f["udin"] or f["data"].get("udin"),
                          "client_pan": f["client_pan"], "remittee_name": f["remittee_name"],
                          "amount_foreign": f["data"]["remittance"].get("amount_foreign"),
                          "tds_amount": tds.get("amount"), "net_foreign": tds.get("net_foreign"), "folder": f["folder"]})
        res = sorter.sort_folder(src, self.root, forms)
        for r in res:
            if r["form_id"] and r["learned"]:
                self.db.record_filing(r["form_id"], **r["learned"])
            self.say(f"{r['file']}: " + (f"{r['kind']} -> {r['moved_to']} (by {r['how']})" if r["moved_to"]
                                         else f"not matched ({r['kind'] or 'unknown type'}: {r['how']}), left in place"))
        self.refresh()


# ============================================================ v2: Filing tab (spec 2, 8, 9)
from PySide6.QtWidgets import QGroupBox, QHeaderView, QScrollArea, QWidget  # noqa: E402

from .dropzone import DropZone  # noqa: E402

UPLOAD_KINDS = {"146", "146 ARN", "UDIN"}
CLIENT_KINDS = {"145", "145 ARN"}


def _amount(f):
    r = f["data"]["remittance"]
    try:
        return f"{r.get('currency', '')} {float(r.get('amount_foreign') or 0):,.2f}"
    except ValueError:
        return str(r.get("amount_foreign", ""))


class FilingTab(QWidget):
    """Upload and download are separate runs: the portal can take up to a day to process an upload.
    1. Upload: the CA ticks completed forms with a checked UDIN. One = single upload; two or more can go up as one
       batch ZIP (v5.1). The portal still files and lists each Form 146 and its ARN separately.
    2. Filed Form 146 and its ARN, one row per uploaded form: drop both here (closes the 146 side).
    3. The client's Form 145 and its ARN: checked against the 146; the ARN closes the filing.
    The app never files Form 145 (the client does) and never types a password."""

    def __init__(self, win):
        super().__init__()
        self.win, self.db = win, win.db
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        sa = QScrollArea()
        sa.setWidgetResizable(True)
        inner = QWidget()
        lay = QVBoxLayout(inner)
        sa.setWidget(inner)
        outer.addWidget(sa)

        # ---- 1. upload
        g1 = QGroupBox("1.  Upload completed forms")
        l1 = QVBoxLayout(g1)
        self.up_hint = QLabel()
        self.up_hint.setWordWrap(True)
        l1.addWidget(self.up_hint)
        self.up = QTableWidget(0, 8)
        self.up.setHorizontalHeaderLabels(["Upload", "#", "Client", "Remittee", "Amount", "UDIN", "Checks", "Batch"])
        self.up.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.up.verticalHeader().setVisible(False)
        self.up.setMinimumHeight(200)
        h = self.up.horizontalHeader()
        h.setSectionResizeMode(QHeaderView.ResizeToContents)
        h.setSectionResizeMode(2, QHeaderView.Stretch)
        h.setSectionResizeMode(3, QHeaderView.Stretch)
        l1.addWidget(self.up)
        b1 = QHBoxLayout()
        self.b_json = QPushButton("Write JSON only (I upload on the portal myself)")
        self.b_zip = QPushButton("Write batch ZIP (2 or more)...")
        self.b_zip.setToolTip("One ZIP of the ticked forms' JSON files, for the portal's Bulk Upload. Each JSON is "
                              "the same as the form's own JSON. Above 40 forms the ZIP is split.")
        self.b_up = QPushButton("Upload ticked forms...")
        self.b_up.setObjectName("primary")
        b1.addStretch()
        b1.addWidget(self.b_json)
        b1.addWidget(self.b_zip)
        b1.addWidget(self.b_up)
        self.b_up.setVisible(False)     # v5.3 (Russ): the app never uploads; you upload the JSON or ZIP yourself
        self.b_zip.setObjectName("primary")
        l1.addLayout(b1)
        lay.addWidget(g1)

        # ---- 2. filed 146 + ARN, per form
        g2 = QGroupBox("2.  Filed Form 146 and its ARN (closes the 146 side)")
        l2 = QVBoxLayout(g2)
        t2 = QLabel("One row for each uploaded form, even when it went up in a batch ZIP: the portal lists every filed "
                    "Form 146 and its ARN separately. Download both for each form from the portal, then drop the "
                    "PDFs below. Each file is matched to its form by the 146 acknowledgement number; a "
                    "filed 146 whose number is not known yet is matched by the client's PAN, the remittee and the "
                    "amount, and its number is read from the PDF. A file that fits no form, fits more than one, is of "
                    "another kind, or is already filed is refused.")
        t2.setWordWrap(True)
        l2.addWidget(t2)
        self.bt = QTableWidget(0, 9)
        self.bt.setHorizontalHeaderLabels(["Tick", "#", "Client", "Remittee", "Amount", "146 ack", "146 form ✓",
                                           "146 ARN ✓", "Uploaded"])
        self.bt.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.bt.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.bt.verticalHeader().setVisible(False)
        self.bt.setMinimumHeight(170)
        hb = self.bt.horizontalHeader()
        hb.setSectionResizeMode(QHeaderView.ResizeToContents)
        hb.setSectionResizeMode(2, QHeaderView.Stretch)
        hb.setSectionResizeMode(3, QHeaderView.Stretch)
        l2.addWidget(self.bt)
        b2 = QHBoxLayout()
        self.b_reject = QPushButton("Rejected on portal...")
        self.b_reject.setToolTip("The portal rejected the ticked form(s). They are closed as 'Closed – rejected' "
                                 "(their UDINs are spent) and each can be duplicated as a new form.")
        self.b_dl = QPushButton("Download ticked (portal)...")
        self.b_dl.setObjectName("primary")
        b2.addWidget(self.b_reject)
        b2.addStretch()
        b2.addWidget(self.b_dl)
        self.b_dl.setVisible(False)     # v5.3 (Russ): no portal run from the app; download from the portal yourself
        l2.addLayout(b2)
        self.drop_batch = DropZone("Drop the filed Form 146 and its ARN here (PDFs, one form or many)",
                                   "Each file is checked, matched to its form and filed in that form's folder.",
                                   filters="PDF (*.pdf)")
        l2.addWidget(self.drop_batch)
        lay.addWidget(g2)

        # ---- 3. client 145s
        g3 = QGroupBox("3.  Client's Form 145 and its ARN (closes the filing)")
        l3 = QVBoxLayout(g3)
        t3 = QLabel("The client files Form 145 quoting the 146 acknowledgement; the app deliberately does not file "
                    "145. Drop the client's filed 145 and its ARN here, one form or many. The 145 is checked against "
                    "its 146 (remitter PAN, remittee name and country, both amounts, TDS and the 146 ack quoted); a "
                    "mismatch is refused unless you override it with a reason. Recording the 145 ARN closes the "
                    "filing, and the form moves to Done.")
        t3.setWordWrap(True)
        l3.addWidget(t3)
        self.drop_145 = DropZone("Drop the client's Form 145 and its ARN here (PDFs)",
                                 "Only Form 145s and 145 ARNs are taken.", filters="PDF (*.pdf)")
        l3.addWidget(self.drop_145)
        lay.addWidget(g3)

        self.out = QPlainTextEdit()
        self.out.setReadOnly(True)
        self.out.setMinimumHeight(120)
        lay.addWidget(QLabel("<b>What happened</b>"))
        lay.addWidget(self.out)

        self.b_up.clicked.connect(lambda: self.upload(portal=True))
        self.b_json.clicked.connect(lambda: self.upload(portal=False))
        self.b_zip.clicked.connect(self.write_zip)
        self.b_dl.clicked.connect(self.download)
        self.b_reject.clicked.connect(self.reject)
        self.drop_batch.files.connect(self.batch_files)
        self.drop_145.files.connect(self.client_files)
        self.reload()

    # ---------------------------------------------------------------- data
    def root(self):
        return filing_root(self.db)

    def _batch_text(self, f):
        bid = f.get("batch_id")
        if not bid:
            return ""
        b = next((x for x in self.db.batches() if x["id"] == bid), None)
        when = (b or {}).get("at") or ""
        return f"batch {bid} on {when[8:10]}/{when[5:7]}/{when[:4]}" if when else f"batch {bid}"

    def uploaded_forms(self):
        """v5.1: forms that went up (in a batch, or with a 146 ack) and are not closed."""
        return [f for f in self.db.forms() if not f.get("closed_at")
                and (f.get("batch_id") or f.get("ack_no") or f["status"] in ("Uploaded", "Filed"))]

    def reload(self):
        root, ca = self.root(), self.db.ca_profile()
        rows = [f for f in self.db.forms("Approved") if not f.get("ack_no") and not f.get("closed_at")]
        self.rows, self.ticks = rows, []
        self.up.setRowCount(len(rows))
        for i, f in enumerate(rows):
            rec = model.assemble(self.db.client(f["client_id"]), self.db.remittee(f["remittee_id"]), f["data"], ca)
            errs = [x for x in model.all_issues(rec) if x["level"] == "error"]
            ok = bool(f.get("udin_checked")) and not errs
            cb = QCheckBox()
            cb.setEnabled(ok)
            cb.setChecked(False)
            cb.stateChanged.connect(self._hint)
            cb.setToolTip("" if ok else "Check the UDIN PDF and clear the errors in the form first.")
            self.ticks.append((cb, f))
            self.up.setCellWidget(i, 0, _centred(cb))
            vals = [f["id"], f["client_name"], f["remittee_name"], _amount(f),
                    (f.get("udin") or "") + ("  checked" if f.get("udin_checked") else "  NOT CHECKED"),
                    f"{len(errs)} error(s)" if errs else "OK", self._batch_text(f) or "-"]
            for j, v in enumerate(vals, 1):
                it = QTableWidgetItem(str(v))
                if (j == 5 and not f.get("udin_checked")) or (j == 6 and errs):
                    it.setForeground(QColor(theme.fg("#b45309")))
                self.up.setItem(i, j, it)
        self._hint()
        # v5.1 box 2: one row per uploaded form still waiting for its filed 146 or its ARN
        self.waiting = []
        for f in self.uploaded_forms():
            c = pipeline.checks(root, f)
            if not (c["f146"] and c["a146"]):
                self.waiting.append((f, c))
        self.waiting.sort(key=lambda x: x[0]["id"])
        self.bt.setRowCount(len(self.waiting))
        self.bt_ticks = []
        for i, (f, c) in enumerate(self.waiting):
            cb = QCheckBox()
            self.bt_ticks.append((cb, f))
            self.bt.setCellWidget(i, 0, _centred(cb))
            vals = [f["id"], f["client_name"], f["remittee_name"], _amount(f), f.get("ack_no") or "not known yet",
                    "✓" if c["f146"] else "", "✓" if c["a146"] else "",
                    self._batch_text(f) or ("single upload" if f.get("ack_no") else "")]
            for j, v in enumerate(vals, 1):
                it = QTableWidgetItem(str(v))
                if j in (6, 7):
                    it.setTextAlignment(Qt.AlignCenter)
                    it.setBackground(QColor(theme.bg("#dcfce7" if v else "#f3f4f6")))
                self.bt.setItem(i, j, it)

    def _hint(self, *_):
        n = sum(1 for cb, _ in getattr(self, "ticks", []) if cb.isChecked())
        blocked = sum(1 for cb, _ in getattr(self, "ticks", []) if not cb.isEnabled())
        self.up_hint.setText(
            "Completed forms not yet uploaded. Tick one and press Write JSON only, or two or more and press Write batch "
            "ZIP; then upload the file on the portal yourself and sign with your DSC. "
            + (f"<b>{n} ticked: {'single upload' if n == 1 else f'batch of {n}'}.</b> " if n else "")
            + (f"{blocked} form(s) cannot be ticked until their UDIN PDF is checked and errors are cleared "
               "(open the form)." if blocked else ""))

    def _say(self, text):
        self.out.appendPlainText(text)

    # ---------------------------------------------------------------- 1. upload
    def upload(self, portal):
        picked = [f for cb, f in self.ticks if cb.isChecked()]
        if not picked:
            return QMessageBox.information(self, "Upload", "Tick the forms to upload first.")
        kind = "single upload" if len(picked) == 1 else f"batch of {len(picked)}"
        if not portal:
            ca, root, written = self.db.ca_profile(), self.root(), []
            for f in picked:
                rec = model.assemble(self.db.client(f["client_id"]), self.db.remittee(f["remittee_id"]), f["data"], ca)
                name = f.get("folder") or model.folder_name(rec)
                path, probs = jsongen.write(rec, os.path.join(root, name, jsongen.file_name(ca.get("portal_login"))))
                self.db.record_filing(f["id"], folder=name)
                written.append(path)
                self._say(f"#{f['id']} JSON written: {path}" + (" | fix: " + "; ".join(probs) if probs else ""))
            bid = self.db.create_batch([f["id"] for f in picked], f"{kind}, JSON only")
            self._say(f"Batch {bid} remembered ({kind}). Upload the JSON file(s) on the portal (Form 146 > Upload "
                      "Downloaded JSON File) and sign with your DSC. Then drop the filed 146s and ARNs in box 2.")
            QMessageBox.information(self, "JSON written", f"{len(written)} JSON file(s) written, each in its form's "
                                    f"folder. Batch {bid} is remembered.\n\nNext: upload them on the portal and sign. "
                                    "When the portal has processed them, download each filed 146 and its ARN and "
                                    "drop them in box 2.")
            self.reload()
            return
        bid = self.db.create_batch([f["id"] for f in picked], kind)
        self._say(f"Batch {bid} ({kind}) started.")
        UploadDialog(self.db, picked, self, steps={"upload"}, title=f"Upload: batch {bid} ({kind})").exec()
        self.reload()

    def write_zip(self):
        """v5.1: the ticked forms' JSON in one ZIP (split above 40) for the portal's Bulk Upload."""
        picked = [f for cb, f in self.ticks if cb.isChecked()]
        if len(picked) < 2:
            return QMessageBox.information(self, "Batch ZIP", "Tick two or more forms for a batch ZIP. For one form, "
                                           "use Write JSON only.")
        res = write_batch_zips(self.db, picked, self.root())
        for z in res:
            self._say(f"Batch {z['batch']}: {z['path']} ({len(z['members'])} JSON files: "
                      + ", ".join(f"#{fid}" for fid, _ in z["members"]) + ")")
            for fid, probs in z["problems"]:
                self._say(f"   #{fid} fix before uploading: " + "; ".join(probs))
        QMessageBox.information(
            self, "Batch ZIP written",
            "\n".join(f"Batch {z['batch']}: {os.path.basename(z['path'])}  ({len(z['members'])} forms)" for z in res)
            + f"\n\nSaved in:\n{os.path.dirname(res[0]['path'])}\n\nEach form's JSON is also in its own folder. "
            "Next: upload the ZIP on the portal's Bulk Upload page and sign with your DSC. The portal then lists each "
            "filed Form 146 and its ARN separately: download them and drop them in box 2.")
        self.reload()

    # ---------------------------------------------------------------- 2. filed 146 + ARN, per form
    def _ticked_waiting(self):
        return [f for cb, f in getattr(self, "bt_ticks", []) if cb.isChecked()]

    def download(self):
        picked = self._ticked_waiting()
        if not picked:
            return QMessageBox.information(self, "Download", "Tick the forms to download first.")
        need = [f for f in picked if "dl146" in pipeline.needs(self.root(), f)]
        if not need:
            return QMessageBox.information(self, "Download", "Nothing to download for the ticked forms: their 146 "
                                           "acknowledgement is not known yet. Download the filed 146 yourself and "
                                           "drop it here; its number is read from the PDF.")
        UploadDialog(self.db, need, self, steps={"dl146"}, title="Download filed 146 + ARN").exec()
        self.reload()

    def reject(self):
        picked = self._ticked_waiting()
        if not picked:
            return QMessageBox.information(self, "Rejected on portal", "Tick the form(s) the portal rejected first.")
        from .ui import close_forms, open_editor
        new = close_forms(self.db, self, [f["id"] for f in picked], "rejected")
        if new:
            open_editor(self.db, self, new)
        self.reload()

    def batch_files(self, paths):
        """v5.1: no batch to pick. Filed 146s first (they give the 146 ack), then the ARNs (matched by that ack)."""
        root, refused, filed = self.root(), 0, 0
        rows = sorter_rows(self.db, self.uploaded_forms())
        items = []
        for p in paths:
            text = sorter.pdf_text(p) if p.lower().endswith(".pdf") else ""
            kind = sorter.kind_of(text) if text else None
            if kind not in ("146", "146 ARN"):
                from .importers import KIND_LABELS
                hint = {"145": "Client Form 145s go in box 3.", "145 ARN": "145 ARNs go in box 3.",
                        "UDIN": "Drop the UDIN page in its form (open the form)."}.get(kind, "")
                self._say(f"REFUSED {os.path.basename(p)}: this is a {KIND_LABELS.get(kind, 'file of an unknown kind')}, "
                          f"not a filed Form 146 or its ARN. {hint}".rstrip())
                refused += 1
                continue
            items.append((p, text, kind))
        items.sort(key=lambda x: (0 if x[2] == "146" else 1, os.path.basename(x[0])))
        for p, text, kind in items:
            name = os.path.basename(p)
            row, how = sorter.match_uploaded(kind, text, rows)
            if not row:
                self._say(f"REFUSED {name} ({kind}): {how}")
                refused += 1
                continue
            f = self.db.form(row["id"])
            c = pipeline.checks(root, f)
            if c["f146" if kind == "146" else "a146"]:
                self._say(f"REFUSED {name}: a {'filed Form 146' if kind == '146' else '146 ARN'} is already filed for "
                          f"#{f['id']} ({pipeline.folder_path(root, f)}).")
                refused += 1
                continue
            r = sorter.sort_files([p], root, [row], move=False)[0]
            if not r["moved_to"]:
                self._say(f"REFUSED {name}: {r['how']}")
                refused += 1
                continue
            if r["learned"]:
                self.db.record_filing(f["id"], **r["learned"])
                row.update(r["learned"])          # an ARN dropped with it now matches by this ack
                if r["learned"].get("ack_no") and f["status"] == "Approved":
                    self.db.set_status(f["id"], "Uploaded", f"ack {r['learned']['ack_no']} read from a download")
            filed += 1
            self._say(f"{name}: {kind} filed for #{f['id']} -> {r['moved_to']} (matched by {how})")
        QMessageBox.information(self, "Files", f"{filed} of {filed + refused} file(s) filed"
                                + (f", {refused} refused" if refused else "") + ". See 'What happened' for details."
                                + ("\n\nNext: send the 146 acknowledgement to the client to file Form 145." if filed else ""))
        self.reload()
        if hasattr(self.win, "forms"):
            self.win.forms.reload()

    # ---------------------------------------------------------------- 3. client 145s
    def override_145(self, form, diffs):
        """Ask the CA whether to take a 145 that does not match its 146. Returns the reason, or None to refuse."""
        text = "\n".join(f"- {d}" for d in diffs)
        if QMessageBox.warning(self, "Form 145 does not match its 146",
                               f"The client's Form 145 does not match form #{form['id']}:\n\n{text}\n\nTake it anyway? "
                               "Only if you are sure; your reason is kept in the log.",
                               QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
            return None
        reason, ok = QInputDialog.getText(self, "Override", "Reason for taking a 145 that does not match (kept in "
                                          "the log):")
        return reason.strip() if ok and reason.strip() else None

    def client_files(self, paths):
        root, refused, filed = self.root(), 0, 0
        forms = [f for f in self.db.forms() if not f.get("closed_at")]
        rows = sorter_rows(self.db, forms)
        items = []
        for p in paths:
            text = sorter.pdf_text(p) if p.lower().endswith(".pdf") else ""
            kind = sorter.kind_of(text) if text else None
            if kind not in CLIENT_KINDS:
                from .importers import KIND_LABELS
                self._say(f"REFUSED {os.path.basename(p)}: this is a {KIND_LABELS.get(kind, 'file of an unknown kind')}. "
                          "Only the client's Form 145 and its ARN are taken here; Form 146 files go in box 2.")
                refused += 1
                continue
            items.append((p, text, kind))
        items.sort(key=lambda x: (0 if x[2] == "145" else 1, os.path.basename(x[0])))
        closed_now = []
        for p, text, kind in items:
            name = os.path.basename(p)
            row, how = sorter.match(kind, text, rows)
            if not row:
                self._say(f"REFUSED {name} ({kind}): {how}")
                refused += 1
                continue
            f = self.db.form(row["id"])
            c = pipeline.checks(root, f)
            if c["f145pdf" if kind == "145" else "a145"]:
                self._say(f"REFUSED {name}: a {'Form 145' if kind == '145' else '145 ARN'} is already filed for "
                          f"#{f['id']}.")
                refused += 1
                continue
            if kind == "145":
                diffs = compare_145(self.db, f, text)
                if diffs:
                    self._say(f"{name} does not match #{f['id']}: " + "; ".join(diffs))
                    reason = self.override_145(f, diffs)
                    if not reason:
                        self._say(f"REFUSED {name}: the 145 does not match its 146 (not overridden).")
                        refused += 1
                        continue
                    self.db.log("145 mismatch overridden", f["id"], f"{reason} | " + "; ".join(diffs))
                    self._say(f"   taken for #{f['id']} on your override: {reason}")
            r = sorter.sort_files([p], root, [row], move=False)[0]
            if not r["moved_to"]:
                self._say(f"REFUSED {name}: {r['how']}")
                refused += 1
                continue
            if r["learned"]:
                self.db.record_filing(f["id"], **r["learned"])
                row.update(r["learned"])
            filed += 1
            self._say(f"{name}: {kind} filed for #{f['id']} -> {r['moved_to']} (matched by {how})")
            if kind == "145 ARN":
                g = self.db.form(f["id"])
                parts = model.done_parts(g, pipeline.checks(root, g))
                if all(parts.values()):
                    self.db.record_filing(f["id"], done_at=now())
                    self.db.set_status(f["id"], "Filed", "filing closed: 145 ARN recorded")   # v5.3
                    self.db.log("filing closed", f["id"], "145 ARN recorded: done")
                    closed_now.append(f["id"])
                    self._say(f"   #{f['id']}: filing closed, moved to Done.")
                else:
                    self._say(f"   #{f['id']}: 145 ARN recorded. Still missing before it is done: "
                              + ", ".join(k for k, v in parts.items() if not v) + ".")
        QMessageBox.information(self, "Files", f"{filed} of {filed + refused} file(s) filed"
                                + (f", {refused} refused" if refused else "") + ". See 'What happened' for details."
                                + (f"\n\nFiling closed (Done): " + ", ".join(f"#{i}" for i in closed_now)
                                   if closed_now else ""))
        self.reload()
        if hasattr(self.win, "forms"):
            self.win.forms.reload()


def _centred(w):
    cell = QWidget()
    cl = QHBoxLayout(cell)
    cl.setContentsMargins(0, 0, 0, 0)
    cl.addWidget(w, 0, Qt.AlignCenter)
    return cell


ZIP_MAX = 40          # forms in one bulk-upload ZIP (the portal's bulk limits; split above this)


def _safe(s):
    import re
    return re.sub(r"[^A-Za-z0-9_-]", "", str(s or ""))


def write_batch_zips(db, forms, root, tax_year="2026-27", when=None):
    """v5.1: write each form's JSON in its own folder (exactly as Write JSON only does) and put the same bytes in one
    ZIP per 40 forms, at the ZIP's top level. Names: <login>_146_<tax year>_<time>_<form no>.json inside,
    <login>_146_<tax year>_batch<N>.zip outside (no spaces or special characters). Each ZIP is recorded as a batch
    now. Returns [{"path", "batch", "members": [(form id, json name)], "problems": [(form id, [..])]}]."""
    import zipfile
    ca = db.ca_profile()
    login = _safe(ca.get("portal_login")) or "user"
    when = when or datetime.datetime.utcnow()
    parts = [forms[i:i + ZIP_MAX] for i in range(0, len(forms), ZIP_MAX)]
    out = []
    for k, part in enumerate(parts, 1):
        bid = db.create_batch([f["id"] for f in part], f"batch ZIP of {len(part)}"
                              + (f", part {k} of {len(parts)}" if len(parts) > 1 else ""))
        zname = f"{login}_{jsongen.FORM_CODE}_{_safe(tax_year)}_batch{bid}" + (
            f"_part{k}of{len(parts)}" if len(parts) > 1 else "") + ".zip"
        zpath = os.path.join(root, zname)
        os.makedirs(root, exist_ok=True)
        members, problems = [], []
        with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as z:
            for f in part:
                rec = model.assemble(db.client(f["client_id"]), db.remittee(f["remittee_id"]), f["data"], ca)
                folder = f.get("folder") or model.folder_name(rec)
                stem = jsongen.file_name(login, tax_year, when)[:-len(".json")]
                jname = f"{stem}_{f['id']}.json"
                path, probs = jsongen.write(rec, os.path.join(root, folder, jname), tax_year)
                db.record_filing(f["id"], folder=folder)
                with open(path, "rb") as fh:
                    z.writestr(jname, fh.read())
                members.append((f["id"], jname))
                if probs:
                    problems.append((f["id"], probs))
        db.log("batch ZIP written", detail=f"batch {bid}: {zname}, forms " + ", ".join(str(m[0]) for m in members))
        out.append({"path": zpath, "batch": bid, "members": members, "problems": problems})
    return out


def compare_145(db, form, text):
    """v5.1: the client's filed Form 145 against its Form 146. Returns a list of differences (empty = matches)."""
    from .importers import from_145_pdf_text
    try:
        client, remittee, data, extra = from_145_pdf_text(text)
    except Exception as e:  # noqa: BLE001 - a 145 that cannot be read is a mismatch to look at
        return [f"the Form 145 could not be read ({e})"]
    fd = model.merge_defaults(form["data"])
    c, r = db.client(form["client_id"]) or {}, db.remittee(form["remittee_id"]) or {}

    def num(v):
        try:
            return float(str(v).replace(",", ""))
        except (TypeError, ValueError):
            return None

    out = []
    for label, mine, theirs, kind in (
            ("Remitter PAN", c.get("pan"), client.get("pan"), "text"),
            ("Remittee name", r.get("name"), remittee.get("name"), "text"),
            ("Country of remittance", fd["remittance"].get("country"), data["remittance"].get("country"), "text"),
            ("Amount in foreign currency", fd["remittance"].get("amount_foreign"),
             data["remittance"].get("amount_foreign"), "num"),
            ("Amount in Rs", fd["remittance"].get("amount_inr"), data["remittance"].get("amount_inr"), "num"),
            ("TDS (Rs)", fd["tds"].get("amount"), data["tds"].get("amount"), "num"),
            ("146 acknowledgement quoted", form.get("ack_no"), extra.get("ack146"), "text")):
        if kind == "num":
            a, b = num(mine), num(theirs)
            same = a is not None and b is not None and abs(a - b) < 0.01
        else:
            same = bool(sorter._norm(mine)) and sorter._norm(mine) == sorter._norm(theirs)
        if not same:
            out.append(f"{label}: 146 has {mine or '(blank)'}, 145 has {theirs or '(not read)'}")
    return out
