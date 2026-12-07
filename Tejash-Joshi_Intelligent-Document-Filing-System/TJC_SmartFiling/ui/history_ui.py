"""Processing History with search, export and undo."""
from __future__ import annotations

from PySide6.QtWidgets import QComboBox, QFileDialog, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton, QVBoxLayout, QWidget

from core import errors as E
from core.recovery_engine import RecoveryEngine
from reporting.audit_trail import HISTORY_COLUMNS, export_history, search_history
from ui.folder_mapping_ui import _category_items
from ui.widgets import ask, fill_table, info, make_table, open_path, page_title, reveal_in_explorer, selected_data

SHOW = ["processed_at", "batch_id", "original_name", "new_name", "client_name", "category", "doc_date", "fy", "status",
        "error_code", "dest_path", "original_path"]


class HistoryPage(QWidget):
    def __init__(self, ctx):
        super().__init__()
        self.ctx = ctx
        lay = QVBoxLayout(self)
        lay.addWidget(page_title("Processing History", "Permanent record of every document processed. Nothing is removed when a new batch runs."))
        g = QGridLayout()
        self.client = QLineEdit()
        self.fname = QLineEdit()
        self.batch = QLineEdit()
        self.cat = QComboBox()
        self.cat.addItem("All types", "")
        for cid, lab, _ in _category_items():
            self.cat.addItem(lab, cid)
        self.status = QComboBox()
        self.status.addItem("All statuses", "")
        for s in E.ALL_STATUSES:
            self.status.addItem(s, s)
        self.pfrom, self.pto, self.dfrom, self.dto = (QLineEdit() for _ in range(4))
        for w in (self.pfrom, self.pto, self.dfrom, self.dto):
            w.setPlaceholderText("YYYY-MM-DD")
        for i, (lab, w) in enumerate((("Client", self.client), ("Filename", self.fname), ("Batch ID", self.batch),
                                      ("Type", self.cat), ("Status", self.status), ("Processed from", self.pfrom),
                                      ("Processed to", self.pto), ("Document date from", self.dfrom), ("Document date to", self.dto))):
            g.addWidget(QLabel(lab), i // 3, (i % 3) * 2)
            g.addWidget(w, i // 3, (i % 3) * 2 + 1)
        lay.addLayout(g)
        row = QHBoxLayout()
        for t, fn in (("Search", self.refresh), ("Export to Excel", self._export), ("Undo selected file(s)", self._undo),
                      ("Undo whole batch of selected", self._undo_batch), ("Show in folder", self._reveal)):
            b = QPushButton(t)
            b.clicked.connect(fn)
            row.addWidget(b)
        row.addStretch(1)
        lay.addLayout(row)
        self.table = make_table(SHOW)
        self.table.doubleClicked.connect(self._reveal)
        lay.addWidget(self.table, 1)
        self.rows = []
        ctx.data_changed.connect(self.refresh)
        self.refresh()

    def _query(self):
        return search_history(self.ctx.db, self.client.text().strip(), self.fname.text().strip(), self.cat.currentData(),
                              self.status.currentData(), self.batch.text().strip(), self.pfrom.text().strip(),
                              self.pto.text().strip(), self.dfrom.text().strip(), self.dto.text().strip())

    def refresh(self):
        self.rows = self._query()
        fill_table(self.table, [[r[c] for c in SHOW] for r in self.rows], status_col=SHOW.index("status"),
                   data=[dict(r) for r in self.rows])

    def _export(self):
        p, _ = QFileDialog.getSaveFileName(self, "Export history", "SmartFiling_History.xlsx", "Excel (*.xlsx)")
        if p:
            export_history(self._query(), p)
            open_path(p)

    def _journal_for(self, rec_id):
        return self.ctx.db.one("SELECT id FROM journal WHERE file_record_id=? AND state='COMPLETED' ORDER BY id DESC LIMIT 1", (rec_id,))

    def _undo(self):
        sel = [r for r in selected_data(self.table) if r and r["status"] == E.ST_MOVED]
        if not sel:
            info(self, "Select one or more rows with status 'Moved'.")
            return
        if not ask(self, f"Move {len(sel)} file(s) back to the download folder with their original names?"):
            return
        rec = RecoveryEngine(self.ctx.db)
        msgs = []
        for r in sel:
            res = rec.undo_record(r["id"])
            if not res:
                msgs.append(f"{r['original_name']}: no completed move found")
                continue
            bad = [u for u in res if not u.ok]
            msgs.append(f"{r['original_name']}: {'restored' if not bad else bad[0].reason}")
        info(self, "\n".join(msgs[:30]))
        self.ctx.data_changed.emit()

    def _undo_batch(self):
        sel = selected_data(self.table)
        if not sel:
            info(self, "Select any row of the batch to undo.")
            return
        b = sel[0]["batch_id"]
        if not ask(self, f"Undo every completed move in batch {b}?"):
            return
        res = RecoveryEngine(self.ctx.db).undo_batch(b)
        info(self, f"Restored {sum(r.ok for r in res)} of {len(res)} file(s).")
        self.ctx.data_changed.emit()

    def _reveal(self, *_):
        for r in selected_data(self.table)[:1]:
            reveal_in_explorer(r["dest_path"] if r["status"] == E.ST_MOVED else r["original_path"])
