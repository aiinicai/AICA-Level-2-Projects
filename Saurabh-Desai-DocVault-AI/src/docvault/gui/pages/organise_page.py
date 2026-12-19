from __future__ import annotations

import json
import os
from pathlib import Path

from PySide6.QtWidgets import (QButtonGroup, QComboBox, QGridLayout, QGroupBox, QHBoxLayout, QInputDialog, QLabel,
                               QLineEdit, QMessageBox, QProgressBar, QPushButton, QRadioButton, QVBoxLayout)

from ...core.organiser import (DEFAULT_TEMPLATE, DUPLICATE_POLICIES, HIERARCHY_LABELS, approve_plan, build_plan,
                               execute_plan, undo_plan, update_operation)
from ..widgets import DataTable, PathPicker, banner, confirm, muted, reveal_in_explorer, show_error
from . import Page


class OrganisePage(Page):
    title = "Intelligent Organisation"
    subtitle = "Preview, approve and execute a verified organisation plan"

    def __init__(self, main):
        super().__init__(main)
        self.plan_id = None
        self.task = None
        self.lay.addWidget(banner("<b>Copy Mode is the default – originals are preserved.</b> Every copy is verified by "
                                  "comparing SHA-256 hashes. Existing files are never overwritten and duplicates are never "
                                  "deleted. Nothing happens until you review the preview and approve the plan."))
        cfg = QGroupBox("Organisation configuration")
        g = QGridLayout(cfg)
        self.source = QComboBox()
        self.source.setEditable(True)
        self.source.setToolTip("Audited source folders. Run an audit first so that metadata is available.")
        g.addWidget(QLabel("1. Source folder (audited)"), 0, 0)
        g.addWidget(self.source, 0, 1, 1, 3)
        self.dest = PathPicker("Destination folder, e.g. D:\\Organised")
        g.addWidget(QLabel("2. Destination folder"), 1, 0)
        g.addWidget(self.dest, 1, 1, 1, 3)
        self.hierarchy = QComboBox()
        for k, lab in HIERARCHY_LABELS.items():
            self.hierarchy.addItem(lab, k)
        self.custom = QLineEdit()
        self.custom.setPlaceholderText("Custom, e.g. client/financial_year/category (fields: client, financial_year, "
                                       "assessment_year, category, year, month, extension)")
        self.hierarchy.currentIndexChanged.connect(lambda: self.custom.setEnabled(self.hierarchy.currentData() == "D"))
        g.addWidget(QLabel("Folder hierarchy"), 2, 0)
        g.addWidget(self.hierarchy, 2, 1)
        g.addWidget(self.custom, 2, 2, 1, 2)
        self.template = QLineEdit(DEFAULT_TEMPLATE)
        g.addWidget(QLabel("File naming rule"), 3, 0)
        g.addWidget(self.template, 3, 1, 1, 3)
        g.addWidget(muted("Tokens: {client} {category} {fy} {ay} {date} {ref} {original} {year} {month}. Missing values are "
                          "never invented: UNKNOWN_CLIENT / REVIEW_REQUIRED placeholders are used; missing date/ref are omitted."),
                    4, 1, 1, 3)
        self.copy_rb, self.move_rb = QRadioButton("Copy Mode (recommended – originals preserved)"), QRadioButton(
            "Move Mode (removes originals only after verified copy)")
        self.copy_rb.setChecked(True)
        grp = QButtonGroup(self)
        grp.addButton(self.copy_rb)
        grp.addButton(self.move_rb)
        g.addWidget(QLabel("Mode"), 5, 0)
        g.addWidget(self.copy_rb, 5, 1)
        g.addWidget(self.move_rb, 5, 2, 1, 2)
        self.dup = QComboBox()
        for k, lab in DUPLICATE_POLICIES.items():
            self.dup.addItem(lab, k)
        g.addWidget(QLabel("Duplicate handling"), 6, 0)
        g.addWidget(self.dup, 6, 1)
        self.lay.addWidget(cfg)
        bar = QHBoxLayout()
        self.preview_btn = QPushButton("Generate Preview")
        self.preview_btn.setObjectName("Primary")
        self.preview_btn.clicked.connect(self.generate)
        self.exec_btn = QPushButton("Approve && Execute…")
        self.exec_btn.setEnabled(False)
        self.exec_btn.setToolTip("Generate a preview first")
        self.exec_btn.clicked.connect(self.approve_execute)
        self.cancel_btn = QPushButton("Cancel")
        self.cancel_btn.setEnabled(False)
        self.cancel_btn.setToolTip("Available while a plan is executing")
        self.cancel_btn.clicked.connect(lambda: self.task and self.task.cancel.set())
        self.undo_btn = QPushButton("Undo Plan…")
        self.undo_btn.setEnabled(False)
        self.undo_btn.setToolTip("Select an executed plan in the plan register below")
        self.undo_btn.clicked.connect(self.undo)
        self.progress = QProgressBar()
        for w in (self.preview_btn, self.exec_btn, self.cancel_btn, self.undo_btn):
            bar.addWidget(w)
        bar.addWidget(self.progress, 1)
        self.lay.addLayout(bar)
        self.status = muted("Steps: select source → destination → Generate Preview → review/correct → Approve & Execute.")
        self.lay.addWidget(self.status)
        pv = QGroupBox("Organisation preview (double-click a row to correct its destination; right-click for more)")
        v = QVBoxLayout(pv)
        self.preview = DataTable("Organisation preview", "Generate a preview to see proposed destinations.",
                                 filter_column="Status")
        self.preview.add_action("Correct destination path…", self.edit_path)
        self.preview.add_action("Exclude from plan", lambda k: self.set_include(k, False))
        self.preview.add_action("Include in plan", lambda k: self.set_include(k, True))
        self.preview.add_action("-", None)
        self.preview.add_action("Open source location", lambda k: self._reveal(k, "source_path"))
        self.preview.add_action("Open destination location", lambda k: self._reveal(k, "final_path"))
        self.preview.activated.connect(lambda k: self.edit_path([k]))
        v.addWidget(self.preview)
        self.lay.addWidget(pv, 2)
        ph = QGroupBox("Organisation operation register (plans)")
        v2 = QVBoxLayout(ph)
        self.plans = DataTable("Organisation plans", "No plans yet.")
        self.plans.selection_changed.connect(self._plan_selected)
        self.plans.activated.connect(self.load_plan)
        self.plans.add_action("Show operations of this plan", lambda k: self.load_plan(k[0]))
        v2.addWidget(self.plans)
        self.lay.addWidget(ph, 1)

    # ------------------------------------------------------------------ data
    def refresh(self):
        cur = self.source.currentText()
        self.source.clear()
        for r in self.ctx.db.query("SELECT DISTINCT source_folder FROM audit_sessions WHERE status='completed' ORDER BY id DESC"):
            self.source.addItem(r[0])
        if cur:
            self.source.setCurrentText(cur)
        s = self.ctx.settings
        if not self.template.text():
            self.template.setText(s.get("naming_template"))
        rows = self.ctx.db.query("SELECT p.*, SUM(o.status='completed') c, COUNT(o.id) n FROM organisation_plans p LEFT JOIN "
                                 "organisation_operations o ON o.plan_id=p.id GROUP BY p.id ORDER BY p.id DESC LIMIT 100")
        self.plans.set_rows(["Plan", "Created", "Origin", "Mode", "Status", "Operations", "Completed", "Approved by", "Destination"],
                            [[r["id"], r["created_at"][:16].replace("T", " "), r["origin"], r["mode"], r["status"], r["n"],
                              r["c"] or 0, r["approved_by"] or "", r["destination"]] for r in rows],
                            keys=[r["id"] for r in rows], status_cols=["Status"])
        if self.plan_id:
            self.load_plan(self.plan_id)

    def load_plan(self, plan_id):
        if plan_id is None:
            return
        self.plan_id = plan_id
        plan = self.ctx.db.one("SELECT * FROM organisation_plans WHERE id=?", (plan_id,))
        dest = Path(plan["destination"])
        rows = self.ctx.db.query("SELECT o.*, d.category, d.client_name, d.financial_year FROM organisation_operations o "
                                 "LEFT JOIN documents d ON d.id=o.document_id WHERE plan_id=? ORDER BY o.id", (plan_id,))
        self._ops = {r["id"]: r for r in rows}

        def rel(p):
            try:
                return os.path.relpath(p, dest) if p else ""
            except ValueError:
                return p
        self.preview.set_rows(["Include", "Source file", "Proposed destination (relative)", "Action", "Status", "Category",
                               "Client", "FY", "Notes / errors"],
                              [["yes" if r["include"] else "excluded", Path(r["source_path"]).name,
                                rel(r["final_path"] or r["proposed_path"]), r["action"], r["status"], r["category"] or "",
                                r["client_name"] or "", r["financial_year"] or "", r["error"] or r["note"] or ""] for r in rows],
                              keys=[r["id"] for r in rows], status_cols=["Status", "Include"],
                              widths=[70, 220, 420, 80, 100, 150, 180, 70, 300])
        n_go = sum(1 for r in rows if r["include"] and r["status"] in ("proposed", "failed", "interrupted")
                   and r["action"] in ("copy", "move", "duplicate_review"))
        draft = plan["status"] in ("draft", "approved", "partially_executed")
        self.exec_btn.setEnabled(draft and n_go > 0 and self.task is None)
        self.exec_btn.setToolTip("" if n_go else "No executable operations in this plan")
        self.status.setText(f"Plan #{plan_id} ({plan['mode']} mode, {plan['status']}): {len(rows)} documents, "
                            f"{n_go} operations ready. Destination: {dest}")

    def _plan_selected(self):
        k = self.plans.current_key()
        row = self.ctx.db.one("SELECT status FROM organisation_plans WHERE id=?", (k,)) if k else None
        ok = bool(row and row["status"] in ("executed", "partially_executed", "undo_conflict"))
        self.undo_btn.setEnabled(ok and self.task is None)

    # ------------------------------------------------------------------ actions
    def generate(self):
        src, dest = self.source.currentText().strip(), self.dest.text()
        code = self.hierarchy.currentData()
        mode = "move" if self.move_rb.isChecked() else "copy"
        if mode == "move" and not confirm(self, "Move Mode", "Move Mode removes each original file after its copy has "
                                          "been verified. Copy Mode is recommended. Continue preparing a Move Mode preview?"):
            return
        try:
            pid = build_plan(self.ctx, dest, source=src, hierarchy=code, custom_hierarchy=self.custom.text(),
                             naming_template=self.template.text().strip(), mode=mode, duplicate_policy=self.dup.currentData())
        except Exception as exc:
            show_error(self, "Preview", exc, self.ctx)
            return
        self.plan_id = pid
        self.refresh()

    def edit_path(self, keys):
        if not keys or self.plan_id is None:
            return
        op = self.ctx.db.one("SELECT * FROM organisation_operations WHERE id=?", (keys[0],))
        plan = self.ctx.db.one("SELECT * FROM organisation_plans WHERE id=?", (op["plan_id"],))
        if plan["status"] != "draft":
            QMessageBox.information(self, "Correction", "Only draft (not yet approved) plans can be corrected.")
            return
        cur = os.path.relpath(op["proposed_path"], plan["destination"]) if op["proposed_path"] else ""
        text, ok = QInputDialog.getText(self, "Correct destination", "Path relative to the destination folder:", text=cur)
        if ok and text.strip():
            try:
                update_operation(self.ctx, op["id"], text.strip())
            except Exception as exc:
                show_error(self, "Correction", exc)
            self.load_plan(self.plan_id)

    def set_include(self, keys, include):
        try:
            for k in keys:
                update_operation(self.ctx, k, include=include)
        except Exception as exc:
            show_error(self, "Plan", exc)
        self.load_plan(self.plan_id)

    def _reveal(self, keys, field):
        if keys:
            r = self.ctx.db.one(f"SELECT {field} FROM organisation_operations WHERE id=?", (keys[0],))
            if r and r[0]:
                reveal_in_explorer(r[0])

    def approve_execute(self):
        plan = self.ctx.db.one("SELECT * FROM organisation_plans WHERE id=?", (self.plan_id,))
        ops = self.ctx.db.query("SELECT action, status FROM organisation_operations WHERE plan_id=? AND include=1", (self.plan_id,))
        n = sum(1 for o in ops if o["action"] in ("copy", "move", "duplicate_review") and o["status"] in ("proposed", "failed", "interrupted"))
        skipped = sum(1 for o in ops if o["status"] in ("skipped", "excluded", "manual_review"))
        msg = (f"Plan #{self.plan_id}: {n} file operation(s) in {plan['mode'].upper()} mode to\n{plan['destination']}\n\n"
               f"{skipped} item(s) will not be processed (skipped/excluded/manual review).\n\n")
        if plan["mode"] == "move":
            msg += "MOVE MODE: each source file is deleted only after its destination copy is verified by SHA-256.\n\n"
        msg += "Existing files will not be overwritten. Do you approve this plan?"
        if plan["status"] == "draft":
            if not confirm(self, "Approve organisation plan", msg, "Approve and execute"):
                return
            try:
                approve_plan(self.ctx, self.plan_id, mode_confirmed=plan["mode"])
            except Exception as exc:
                show_error(self, "Approval", exc)
                return
        pid = self.plan_id
        self.exec_btn.setEnabled(False)
        self.preview_btn.setEnabled(False)
        self.cancel_btn.setEnabled(True)
        self.task = self.tasks.run(f"Organisation plan {pid}", lambda c, p: execute_plan(self.ctx, pid, c, p),
                                   self._done, self._failed, self._progress, critical=True)

    def _progress(self, i, n, msg):
        if n:
            self.progress.setRange(0, n)
            self.progress.setValue(i)
        self.status.setText(msg)

    def _done(self, res):
        self.task = None
        self.cancel_btn.setEnabled(False)
        self.preview_btn.setEnabled(True)
        self.status.setText(f"Plan {res['status']}: {res['completed']} completed and verified, {res['failed']} failed"
                            f"{' (cancelled)' if res['cancelled'] else ''}.")
        self.refresh()
        self.main.notify(f"Organisation: {res['completed']} files copied and verified")

    def _failed(self, exc):
        self.task = None
        self.cancel_btn.setEnabled(False)
        self.preview_btn.setEnabled(True)
        show_error(self, "Organisation", exc, self.ctx)
        self.refresh()

    def undo(self):
        pid = self.plans.current_key()
        if pid is None:
            return
        if not confirm(self, "Undo organisation plan",
                       f"Undo plan #{pid}? Each destination copy is removed only if its SHA-256 still matches the recorded "
                       "value; moved files are returned to their original location. Unrelated files are never touched. "
                       "If any conflict is found, undo stops for human review.", "Undo plan"):
            return
        self.undo_btn.setEnabled(False)

        def done(res):
            if res["conflict"]:
                QMessageBox.warning(self, "Undo stopped – review required", res["conflict"])
            else:
                QMessageBox.information(self, "Undo", f"{res['undone']} operation(s) undone.")
            self.load_plan(pid)
            self.refresh()
        self.task = self.tasks.run(f"Undo plan {pid}", lambda c, p: undo_plan(self.ctx, pid, p),
                                   lambda r: (setattr(self, "task", None), done(r)),
                                   lambda e: (setattr(self, "task", None), show_error(self, "Undo", e, self.ctx)),
                                   self._progress, critical=True)
