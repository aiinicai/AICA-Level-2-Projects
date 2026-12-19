from __future__ import annotations

from PySide6.QtWidgets import QHBoxLayout, QInputDialog, QPushButton, QTabWidget

from ...core.audit_log import log_event
from ...core.monitor import EVENT_LABELS
from ...core.pipeline import FINDING_LABELS
from ...util import current_user, now_iso
from ..widgets import DataTable, banner, reveal_in_explorer
from .register_page import review_document
from . import Page


class ExceptionsPage(Page):
    title = "Exception Centre"
    subtitle = "Review queue, open findings, system exceptions and alerts"

    def __init__(self, main):
        super().__init__(main)
        self.lay.addWidget(banner("Items here require human judgement. Low-confidence classifications are never accepted "
                                  "automatically. Resolving an item records your note and Windows account in the audit trail."))
        self.tabs = QTabWidget()
        self.queue = DataTable("Classification review queue", "No documents awaiting classification review.",
                               filter_column="Proposed category")
        self.queue.add_action("Approve proposed category", lambda k: self._review(k, True))
        self.queue.add_action("Correct category…", lambda k: self._review(k, False))
        self.queue.add_action("Open containing folder", self._reveal_doc)
        self.queue.activated.connect(lambda k: self._review([k], False))
        self.findings = DataTable("Open audit findings", "No open findings.", filter_column="Finding")
        self.findings.add_action("Acknowledge…", lambda k: self._resolve_findings(k, "acknowledged"))
        self.findings.add_action("Mark resolved…", lambda k: self._resolve_findings(k, "resolved"))
        self.findings.add_action("Open containing folder", self._reveal_finding)
        self.exceptions = DataTable("System exceptions", "No open exceptions.", filter_column="Source")
        self.exceptions.add_action("Mark resolved…", self._resolve_exceptions)
        self.alerts = DataTable("Monitoring alerts", "No unacknowledged monitoring alerts.", filter_column="Event")
        self.alerts.add_action("Acknowledge…", self._ack_alerts)
        for w, t in ((self.queue, "Review queue"), (self.findings, "Open findings"), (self.exceptions, "System exceptions"),
                     (self.alerts, "Monitoring alerts")):
            self.tabs.addTab(w, t)
        self.lay.addWidget(self.tabs, 1)
        bar = QHBoxLayout()
        b = QPushButton("Export unresolved exceptions report…")
        b.clicked.connect(lambda: (main.go("reports"), main.pages["reports"].select("unresolved_exceptions")))
        bar.addStretch(1)
        bar.addWidget(b)
        self.lay.addLayout(bar)

    def refresh(self):
        db = self.ctx.db
        q = db.query("SELECT * FROM documents WHERE status='active' AND (review_status='pending' OR category='Unclassified') "
                     "ORDER BY confidence")
        self.queue.set_rows(["File name", "Proposed category", "Method", "Model score", "Reason", "Path"],
                            [[r["filename"], r["category"], r["classification_method"] or "",
                              r["confidence"] if r["confidence"] is not None else "", r["review_reason"] or
                              r["extraction_status"] or "", r["current_path"]] for r in q],
                            keys=[r["id"] for r in q], widths=[220, 170, 70, 85, 360, 380])
        f = db.query("SELECT * FROM audit_findings WHERE status='open' AND severity IN ('review','exception') "
                     "ORDER BY CASE severity WHEN 'exception' THEN 0 ELSE 1 END, id DESC")
        self._fpaths = {r["id"]: r["path"] for r in f}
        self.findings.set_rows(["Severity", "Finding", "Session", "Path", "Details", "Raised"],
                               [[r["severity"], FINDING_LABELS.get(r["finding_type"], (r["finding_type"],))[0], r["session_id"],
                                 r["path"] or "", r["details"] or "", r["created_at"][:19].replace("T", " ")] for r in f],
                               keys=[r["id"] for r in f], status_cols=["Severity"], widths=[80, 250, 60, 360, 360, 140])
        e = db.query("SELECT * FROM exceptions WHERE status='open' ORDER BY id DESC")
        self.exceptions.set_rows(["Raised", "Source", "Severity", "Message", "Reference"],
                                 [[r["created_at"][:19].replace("T", " "), r["source"], r["severity"], r["message"],
                                   r["reference"] or ""] for r in e], keys=[r["id"] for r in e], status_cols=["Severity"])
        a = db.query("SELECT * FROM monitoring_events WHERE is_alert=1 AND acknowledged=0 ORDER BY id DESC")
        self.alerts.set_rows(["Detected", "Event", "Path", "Details"],
                             [[r["detected_at"][:19].replace("T", " "), EVENT_LABELS.get(r["event_type"], r["event_type"]),
                               r["path"] or "", r["details"] or ""] for r in a], keys=[r["id"] for r in a])
        for i, (n, t) in enumerate(((len(q), "Review queue"), (len(f), "Open findings"), (len(e), "System exceptions"),
                                    (len(a), "Monitoring alerts"))):
            self.tabs.setTabText(i, f"{t} ({n})")

    def _review(self, keys, approve):
        for k in keys[:100]:
            review_document(self, k, approve)
            if not approve:
                break
        self.refresh()

    def _note(self, n, what):
        return QInputDialog.getText(self, "Review note", f"Note for {n} {what}:")

    def _resolve_findings(self, keys, status):
        note, ok = self._note(len(keys), "finding(s)")
        if not ok:
            return
        for k in keys:
            self.ctx.db.execute("UPDATE audit_findings SET status=?, resolution_note=?, resolved_at=? WHERE id=?",
                                (status, note, now_iso(), k))
        log_event(self.ctx.db, "finding_" + status, f"{len(keys)} findings", None, note)
        self.refresh()

    def _resolve_exceptions(self, keys):
        note, ok = self._note(len(keys), "exception(s)")
        if not ok:
            return
        for k in keys:
            self.ctx.db.execute("UPDATE exceptions SET status='resolved', resolution_note=?, resolved_at=? WHERE id=?",
                                (note, now_iso(), k))
        log_event(self.ctx.db, "exception_resolved", f"{len(keys)} exceptions", None, note)
        self.refresh()

    def _ack_alerts(self, keys):
        note, ok = self._note(len(keys), "alert(s)")
        if not ok:
            return
        for k in keys:
            self.ctx.db.execute("UPDATE monitoring_events SET acknowledged=1, acknowledged_at=?, acknowledged_by=?, "
                                "details=COALESCE(details,'') || ? WHERE id=?",
                                (now_iso(), current_user(), f" | Ack note: {note}" if note else "", k))
        log_event(self.ctx.db, "alert_acknowledged", f"{len(keys)} alerts", None, note)
        self.refresh()

    def _reveal_doc(self, keys):
        if keys:
            reveal_in_explorer(self.ctx.db.scalar("SELECT current_path FROM documents WHERE id=?", (keys[0],)) or "")

    def _reveal_finding(self, keys):
        if keys and self._fpaths.get(keys[0]):
            reveal_in_explorer(self._fpaths[keys[0]])
