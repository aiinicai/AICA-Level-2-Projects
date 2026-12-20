"""import_ui.py - 'Import earlier filings' tab.
v2 (spec 1, 3, 14, 16): ONE drop zone plus Browse. The file type is detected: a filed Form 146 PDF, a Form 146
JSON or a filed Form 145 PDF seeds the client and remittee masters (the filed 145 carries every 146 field).
Anything else (ARN, UDIN page, 145 JSON) is refused with a plain message. After a good file the app says
what it did and where to go next. v4: no form record is stored (masters only); the next form can start from the
filing's values."""
from PySide6.QtWidgets import QLabel, QMessageBox, QPlainTextEdit, QVBoxLayout, QWidget

from . import importers
from .dropzone import DropZone


class ImportTab(QWidget):
    def __init__(self, win):
        super().__init__()
        self.win, self.db = win, win.db
        lay = QVBoxLayout(self)
        t = QLabel("Seed the client and remittee masters from an earlier filing. Drop a filed Form 146 (PDF), a "
                   "Form 146 JSON or a filed Form 145 (PDF). The app tells which kind it is. Only the client and the "
                   "remittee are saved; the earlier filing itself is not stored and never shows in Forms or Tracker.")
        t.setWordWrap(True)
        lay.addWidget(t)
        self.drop = DropZone("Drop filed Form 146 / 145 PDFs or Form 146 JSON files here",
                             "One or many files. Acknowledgements and UDIN pages belong on the Filing tab.")
        self.drop.setMinimumHeight(150)
        lay.addWidget(self.drop)
        self.result = QLabel()
        self.result.setObjectName("okBanner")
        self.result.setWordWrap(True)
        self.result.setVisible(False)
        lay.addWidget(self.result)
        lay.addWidget(QLabel("<b>Log</b>"))
        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        lay.addWidget(self.log, 1)
        self.drop.files.connect(self.take)

    def take(self, paths):
        good, bad = [], []
        for p in paths:
            try:
                kind, res = importers.seed_from_file(self.db, p)
            except ValueError as e:
                bad.append(p)
                self.log.appendPlainText(f"REFUSED  {p}\n         {e}")
                continue
            except Exception as e:  # noqa: BLE001 - unreadable file
                bad.append(p)
                self.log.appendPlainText(f"REFUSED  {p}\n         Could not read it ({e}).")
                continue
            for r in res:
                good.append((kind, r))
                what = ("client and remittee already in the app" if r.get("existing") else
                        ", ".join(x for x, on in (("new client", r["new_client"]), ("new remittee", r["new_remittee"])) if on))
                self.log.appendPlainText(f"OK       {p}\n         {importers.KIND_LABELS.get(kind, kind)}: "
                                         f"{r['client']} -> {r['remittee']} ({what})")
        if not good:
            self.result.setVisible(False)
            if bad:
                QMessageBox.warning(self, "Import", "Nothing was imported. See the log for why.")
            return
        lines = [f"{r['client']} -> {r['remittee']}" + (" (already in the app)" if r.get("existing") else "")
                 for _, r in good]
        self.result.setText(f"<b>Masters from {len(good)} filing(s)</b>"
                            + (f", {len(bad)} refused (see the log)" if bad else "") + ":<br>" + "<br>".join(lines) +
                            "<br><br><b>Next:</b> check the client and remittee under <i>Clients and remittees</i> "
                            "(add the TRC and Form 41), then start the next remittance with <i>New Form 146</i> "
                            "on the Forms tab.")
        self.result.setVisible(True)
        for tab in ("clients", "forms"):
            if hasattr(getattr(self.win, tab, None), "reload"):
                getattr(self.win, tab).reload()
        kind, r = good[-1]
        if QMessageBox.question(self, "Imported", f"Client and remittee saved. Start a new Form 146 for "
                                f"{r['client']} -> {r['remittee']} now, starting from this filing's values?") \
                == QMessageBox.Yes:
            from .ui import open_editor
            open_editor(self.db, self, None, template={"id": "earlier filing", "client_id": r["client_id"],
                                                       "remittee_id": r["remittee_id"], "data": r["data"]})
            if hasattr(self.win, "forms"):
                self.win.forms.reload()

    # kept for callers of v1
    def import_json(self):
        self.drop.browse()

    import_pdf = import_json
