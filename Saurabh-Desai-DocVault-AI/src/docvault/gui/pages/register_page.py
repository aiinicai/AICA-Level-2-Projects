from __future__ import annotations

import html

from PySide6.QtWidgets import (QComboBox, QHBoxLayout, QInputDialog, QLabel, QLineEdit, QMessageBox, QPushButton,
                               QSplitter, QTextBrowser)
from PySide6.QtCore import Qt

from ...core.categories import CATEGORIES, UNCLASSIFIED
from ...core.extract import extract_text
from ...util import human_size, mask_text, now_iso
from ..widgets import DataTable, muted, reveal_in_explorer, show_error
from . import Page

PAGE_SIZE = 200


def review_document(page, doc_id, approve_only=False):
    """Shared correction/approval dialog used by the Register and Exception Centre."""
    ctx = page.ctx
    doc = ctx.db.one("SELECT * FROM documents WHERE id=?", (doc_id,))
    if doc is None:
        return False
    if approve_only:
        if doc["category"] == UNCLASSIFIED:
            QMessageBox.information(page, "Approve", "An unclassified document must be corrected, not approved.")
            return False
        cat = doc["category"]
    else:
        idx = CATEGORIES.index(doc["category"]) if doc["category"] in CATEGORIES else 0
        cat, ok = QInputDialog.getItem(page, "Correct classification",
                                       f"{doc['filename']}\nCurrent: {doc['category']} ({doc['classification_method'] or '-'})"
                                       "\n\nSelect the correct category. The document text is stored locally as a labelled "
                                       "training sample for future retraining.", CATEGORIES, idx, False)
        if not ok:
            return False
    text = ""
    try:
        r = extract_text(doc["current_path"], None, ctx.ocr if ctx.settings.get("ocr_enabled") else None)
        text = r.text if r.status == "ok" else ""
    except Exception:
        pass
    if not text:
        text = doc["filename"]
    try:
        ctx.classifier.record_review(doc_id, cat, text)
        ctx.db.execute("UPDATE audit_findings SET status='resolved', resolution_note='classification reviewed', resolved_at=?"
                       " WHERE document_id=? AND finding_type IN ('low_confidence','unclassified') AND status='open'",
                       (now_iso(), doc_id))
    except Exception as exc:
        show_error(page, "Classification", exc, ctx)
        return False
    return True


class RegisterPage(Page):
    title = "Document Register"
    subtitle = "Searchable register of every document observed"

    def __init__(self, main):
        super().__init__(main)
        self.offset = 0
        bar = QHBoxLayout()
        self.q = QLineEdit()
        self.q.setPlaceholderText("Search file name, path, client or reference (full-text when indexing is enabled)…")
        self.q.returnPressed.connect(self.search)
        self.cat = QComboBox()
        self.cat.addItem("All categories", None)
        for c in CATEGORIES + [UNCLASSIFIED]:
            self.cat.addItem(c, c)
        self.status = QComboBox()
        for lab, v in (("Active documents", "active"), ("Deleted / missing", "gone"), ("All statuses", None)):
            self.status.addItem(lab, v)
        self.review = QComboBox()
        for lab, v in (("Any review status", None), ("Pending review", "pending"), ("Corrected", "corrected"),
                       ("Approved", "approved")):
            self.review.addItem(lab, v)
        for w in (self.cat, self.status, self.review):
            w.currentIndexChanged.connect(self.search)
        go = QPushButton("Search")
        go.setObjectName("Primary")
        go.clicked.connect(self.search)
        bar.addWidget(self.q, 3)
        for w in (self.cat, self.status, self.review, go):
            bar.addWidget(w)
        self.lay.addLayout(bar)
        nav = QHBoxLayout()
        self.prev_btn = QPushButton("◀ Previous")
        self.next_btn = QPushButton("Next ▶")
        self.prev_btn.setToolTip("Previous page of results (disabled on the first page)")
        self.next_btn.setToolTip("Next page of results (disabled on the last page)")
        self.prev_btn.clicked.connect(lambda: self.page_move(-1))
        self.next_btn.clicked.connect(lambda: self.page_move(1))
        self.page_label = muted("")
        nav.addWidget(self.prev_btn)
        nav.addWidget(self.next_btn)
        nav.addWidget(self.page_label, 1)
        self.lay.addLayout(nav)
        split = QSplitter(Qt.Vertical)
        self.table = DataTable("Document register", "No documents match. Run an audit to populate the register.",
                               show_search=False)
        self.table.add_action("Correct classification…", lambda k: self._review(k, False))
        self.table.add_action("Approve classification", lambda k: self._review(k, True))
        self.table.add_action("Open containing folder", lambda k: self._reveal(k))
        self.table.selection_changed.connect(self.show_details)
        self.details = QTextBrowser()
        self.details.setMinimumHeight(200)
        split.addWidget(self.table)
        split.addWidget(self.details)
        split.setSizes([500, 260])
        self.lay.addWidget(split, 1)
        self.lay.addWidget(muted("Identifiers are masked in this view when 'Mask identifiers' is enabled in Settings. The "
                                 "local database and any full-text index may contain confidential information."))

    def refresh(self):
        self.search(keep_offset=True)

    def page_move(self, d):
        self.offset = max(0, self.offset + d * PAGE_SIZE)
        self.search(keep_offset=True)

    def _where(self):
        where, params = ["1=1"], []
        st = self.status.currentData()
        if st == "active":
            where.append("d.status='active'")
        elif st == "gone":
            where.append("d.status IN ('deleted','missing')")
        if self.cat.currentData():
            where.append("d.category=?")
            params.append(self.cat.currentData())
        if self.review.currentData():
            where.append("d.review_status=?")
            params.append(self.review.currentData())
        q = self.q.text().strip()
        if q:
            like = f"%{q}%"
            cond = ("(d.filename LIKE ? OR d.current_path LIKE ? OR d.client_name LIKE ? OR d.id IN (SELECT document_id FROM "
                    "document_metadata WHERE value LIKE ?)")
            params += [like, like, like, like]
            if self.ctx.db.fts_available:
                cond += " OR d.id IN (SELECT document_id FROM doc_fts WHERE doc_fts MATCH ?)"
                params.append('"' + q.replace('"', '""') + '"')
            where.append(cond + ")")
        return " AND ".join(where), params

    def search(self, *_args, keep_offset=False):
        if not keep_offset:
            self.offset = 0
        where, params = self._where()
        try:
            total = self.ctx.db.scalar(f"SELECT COUNT(*) FROM documents d WHERE {where}", params, 0)
            rows = self.ctx.db.query(f"SELECT d.* FROM documents d WHERE {where} ORDER BY d.current_path LIMIT ? OFFSET ?",
                                     params + [PAGE_SIZE, self.offset])
        except Exception as exc:
            show_error(self, "Search", exc)
            return
        mask = self.ctx.settings.get("mask_identifiers")
        self.table.set_rows(["File name", "Category", "Method", "Score", "Review", "Client", "FY", "Doc date", "Size",
                             "Extraction", "Status", "Dup group", "Path"],
                            [[r["filename"], r["category"], r["classification_method"] or "",
                              r["confidence"] if r["confidence"] is not None else "", r["review_status"],
                              r["client_name"] or "", r["financial_year"] or "", r["doc_date"] or "", human_size(r["size"]),
                              r["extraction_status"] or "", r["status"], r["duplicate_group_id"] or "",
                              mask_text(r["current_path"]) if mask else r["current_path"]] for r in rows],
                            keys=[r["id"] for r in rows], status_cols=["Review", "Status", "Extraction"],
                            widths=[230, 160, 70, 55, 90, 190, 70, 85, 70, 90, 70, 70, 400])
        self.page_label.setText(f"Showing {self.offset + 1 if total else 0}–{min(self.offset + PAGE_SIZE, total)} of {total} "
                                f"documents (page size {PAGE_SIZE})")
        self.prev_btn.setEnabled(self.offset > 0)
        self.next_btn.setEnabled(self.offset + PAGE_SIZE < total)

    def show_details(self):
        k = self.table.current_key()
        if not k:
            self.details.clear()
            return
        db = self.ctx.db
        d = db.one("SELECT * FROM documents WHERE id=?", (k,))
        mask = self.ctx.settings.get("mask_identifiers")
        m = (lambda s: html.escape(mask_text(s) if mask else str(s or "")))
        out = [f"<h3>{html.escape(d['filename'])}</h3><p><b>Document ID:</b> {d['id']}<br><b>Path:</b> {m(d['current_path'])}"
               f"<br><b>SHA-256:</b> {d['sha256'] or 'not hashed'}<br><b>Category:</b> {d['category']} "
               f"(method: {d['classification_method'] or '-'}, model score: "
               f"{'%.2f' % d['confidence'] if d['confidence'] is not None else 'n/a'} – uncalibrated)"
               f"<br><b>Review:</b> {d['review_status']} {html.escape(d['review_reason'] or '')}"
               f"<br><b>First observed:</b> {d['first_seen']} · <b>Last observed:</b> {d['last_seen']}"
               f"<br><b>File system modified:</b> {d['fs_modified']} (not proof of authorship)</p>"]
        md = db.query("SELECT field, value, source FROM document_metadata WHERE document_id=?", (k,))
        if md:
            out.append("<b>Extracted metadata</b><ul>" + "".join(
                f"<li>{html.escape(r['field'])}: {m(r['value'])} <i>({html.escape(r['source'] or '')})</i></li>" for r in md) + "</ul>")
        vs = db.query("SELECT * FROM document_versions WHERE document_id=? ORDER BY id", (k,))
        out.append("<b>Version history</b><ul>" + "".join(
            f"<li>{v['detected_at']} – {v['event']} – {(v['sha256'] or '')[:16]}… – {m(v['path'])}</li>" for v in vs) + "</ul>")
        hs = db.query("SELECT * FROM processing_history WHERE document_id=? ORDER BY id DESC LIMIT 12", (k,))
        out.append("<b>Processing history</b><ul>" + "".join(
            f"<li>{h['at']} – {h['step']}: {html.escape(h['result'] or '')} {m(h['details'])}</li>" for h in hs) + "</ul>")
        self.details.setHtml("".join(out))

    def _review(self, keys, approve):
        changed = False
        for k in keys[:50]:
            changed |= review_document(self, k, approve)
            if not approve:
                break
        if changed:
            self.search(keep_offset=True)

    def _reveal(self, keys):
        if keys:
            p = self.ctx.db.scalar("SELECT current_path FROM documents WHERE id=?", (keys[0],))
            reveal_in_explorer(p)
