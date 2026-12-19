from __future__ import annotations

import json

from PySide6.QtWidgets import QGridLayout, QGroupBox, QHBoxLayout, QPushButton, QTabWidget, QTextBrowser, QVBoxLayout

from ...core.categories import CATEGORIES
from ..widgets import DataTable, StatCard, banner, confirm, show_error
from . import Page


class LearningPage(Page):
    title = "Learning Centre"
    subtitle = "Local machine learning with human-approved retraining"

    def __init__(self, main):
        super().__init__(main)
        self.lay.addWidget(banner(
            "Classification uses a deterministic rule layer plus a local TF-IDF / logistic-regression model trained with "
            "scikit-learn on this computer. Model scores are <b>uncalibrated</b> and are not verified probabilities. "
            "The baseline model was trained on a reproducible <b>synthetic</b> sample corpus, so its evaluation figures "
            "overstate real-world accuracy. Corrections you make become labelled samples; retraining happens only when you "
            "start it, and a candidate model is activated only after your approval."))
        grid = QGridLayout()
        self.cards = {k: StatCard(l) for k, l in (("model", "Active model"), ("acc", "Active model held-out accuracy"),
                                                 ("samples", "Training samples (synthetic / user)"),
                                                 ("corr", "Corrections & approvals recorded"))}
        for i, c in enumerate(self.cards.values()):
            grid.addWidget(c, 0, i)
        self.lay.addLayout(grid)
        bar = QHBoxLayout()
        self.train_btn = QPushButton("Train Candidate Model")
        self.train_btn.setObjectName("Primary")
        self.train_btn.clicked.connect(self.train)
        self.act_btn = QPushButton("Activate Selected Candidate…")
        self.rej_btn = QPushButton("Reject Selected Candidate")
        self.rb_btn = QPushButton("Roll Back to Previous Version…")
        self.act_btn.clicked.connect(self.activate)
        self.rej_btn.clicked.connect(self.reject)
        self.rb_btn.clicked.connect(self.rollback)
        for b in (self.train_btn, self.act_btn, self.rej_btn, self.rb_btn):
            bar.addWidget(b)
        bar.addStretch(1)
        self.lay.addLayout(bar)
        mv = QGroupBox("Model versions and activation history (select a row to see its evaluation)")
        v = QVBoxLayout(mv)
        self.models = DataTable("Model versions", "No models.", show_search=False)
        self.models.selection_changed.connect(self.show_model)
        v.addWidget(self.models)
        self.detail = QTextBrowser()
        self.detail.setMinimumHeight(170)
        v.addWidget(self.detail)
        self.lay.addWidget(mv)
        tabs = QTabWidget()
        self.corrections = DataTable("Classification correction history", "No corrections recorded yet.")
        self.samples = DataTable("Training sample register", "No samples.", filter_column="Source")
        tabs.addTab(self.corrections, "Correction history")
        tabs.addTab(self.samples, "Training sample register")
        self.lay.addWidget(tabs, 1)

    def refresh(self):
        db = self.ctx.db
        cls = self.ctx.classifier
        self.cards["model"].set(cls.active_version or "none", "success" if cls.available else "danger")
        act = db.one("SELECT * FROM model_versions WHERE status='active' ORDER BY id DESC LIMIT 1")
        m = json.loads(act["metrics"]) if act else {}
        self.cards["acc"].set(f"{m['accuracy']:.1%}" if m.get("evaluated") else "not evaluated")
        syn = db.scalar("SELECT COUNT(*) FROM training_samples WHERE source='synthetic'", default=0)
        usr = db.scalar("SELECT COUNT(*) FROM training_samples WHERE source<>'synthetic'", default=0)
        self.cards["samples"].set(f"{syn} / {usr}")
        self.cards["corr"].set(db.scalar("SELECT COUNT(*) FROM classification_corrections", default=0))
        rows = db.query("SELECT * FROM model_versions ORDER BY id DESC")
        self._models = {r["id"]: r for r in rows}
        tbl = []
        for r in rows:
            mm = json.loads(r["metrics"] or "{}")
            comp = json.loads(r["comparison"]) if r["comparison"] else {}
            tbl.append([r["version_label"], r["status"], r["created_at"][:16].replace("T", " "),
                        (r["activated_at"] or "")[:16].replace("T", " "), r["n_samples"], r["n_train"], r["n_test"],
                        f"{mm['accuracy']:.3f}" if mm.get("evaluated") else "not evaluated",
                        f"{mm['macro_f1']:.3f}" if mm.get("evaluated") else "",
                        f"{comp['active_accuracy_on_same_test']:.3f} ({comp['active_version']})" if comp else "",
                        r["notes"] or ""])
        self.models.set_rows(["Version", "Status", "Trained", "Activated", "Samples", "Train", "Test", "Accuracy",
                              "Macro F1", "Active model on same test", "Notes"], tbl, keys=[r["id"] for r in rows],
                             status_cols=["Status"])
        c = db.query("SELECT c.*, d.filename FROM classification_corrections c LEFT JOIN documents d ON d.id=c.document_id "
                     "ORDER BY c.id DESC")
        self.corrections.set_rows(["When", "Document", "Previous", "New", "Action", "Previous method", "Previous score", "User"],
                                  [[r["corrected_at"][:19].replace("T", " "), r["filename"] or r["document_id"],
                                    r["previous_category"], r["new_category"], r["action"], r["previous_method"] or "",
                                    r["previous_score"] if r["previous_score"] is not None else "", r["user"]] for r in c],
                                  keys=[r["id"] for r in c], status_cols=["Action"])
        s = db.query("SELECT t.*, m.version_label FROM training_samples t LEFT JOIN model_versions m ON "
                     "m.id=t.first_model_version ORDER BY t.id DESC LIMIT 2000")
        self.samples.set_rows(["#", "Label", "Source", "Created", "First used in", "Text (excerpt)"],
                              [[r["id"], r["label"], r["source"], r["created_at"][:16].replace("T", " "),
                                r["version_label"] or "not yet used", r["text"][:160]] for r in s], keys=[r["id"] for r in s])
        self.rb_btn.setEnabled(bool(db.scalar("SELECT COUNT(*) FROM model_versions WHERE status='retired'", default=0)))
        self.rb_btn.setToolTip("" if self.rb_btn.isEnabled() else "No previous model version available")
        self._sel_state()

    def _sel_state(self):
        k = self.models.current_key()
        cand = k is not None and self._models.get(k) is not None and self._models[k]["status"] == "candidate"
        self.act_btn.setEnabled(cand)
        self.rej_btn.setEnabled(cand)
        self.act_btn.setToolTip("Select a candidate model version (train one first)")
        self.rej_btn.setToolTip("Select a candidate model version (train one first)")

    def show_model(self):
        self._sel_state()
        k = self.models.current_key()
        r = self._models.get(k) if k else None
        if not r:
            self.detail.clear()
            return
        m = json.loads(r["metrics"] or "{}")
        html = [f"<b>{r['version_label']}</b> – {r['algorithm']} – status <b>{r['status']}</b><br>{m.get('note', '')}<br>"]
        if r["comparison"]:
            c = json.loads(r["comparison"])
            html.append(f"<b>Comparison on the same held-out test set ({c['n_test']} samples):</b> candidate "
                        f"{c['candidate_accuracy']} vs active {c['active_version']} {c['active_accuracy_on_same_test']}<br>")
        lc = m.get("label_counts", {})
        html.append("<b>Samples per category:</b> " + ", ".join(f"{k} {v}" for k, v in lc.items()) + "<br>")
        missing = [c for c in CATEGORIES if c not in lc]
        if missing:
            html.append(f"<b>Categories without samples:</b> {', '.join(missing)}<br>")
        if m.get("per_class"):
            html.append("<table border=1 cellspacing=0 cellpadding=3><tr><th>Category</th><th>Precision</th><th>Recall</th>"
                        "<th>F1</th><th>Support</th></tr>" + "".join(
                f"<tr><td>{k}</td><td>{v['precision']}</td><td>{v['recall']}</td><td>{v['f1']}</td><td>{v['support']}</td></tr>"
                for k, v in m["per_class"].items()) + "</table>")
        self.detail.setHtml("".join(html))

    def train(self):
        self.train_btn.setEnabled(False)
        self.train_btn.setText("Training…")

        def done(mid):
            self.train_btn.setEnabled(True)
            self.train_btn.setText("Train Candidate Model")
            self.refresh()
            self.models.select_keys({mid})
            self.main.notify("Candidate model trained – review its evaluation before activating")

        def fail(e):
            self.train_btn.setEnabled(True)
            self.train_btn.setText("Train Candidate Model")
            show_error(self, "Training", e, self.ctx)
        self.tasks.run("Model training", lambda c, p: self.ctx.classifier.train_candidate(
            notes="Retrained on user request (synthetic + user-labelled samples)"), done, fail)

    def activate(self):
        k = self.models.current_key()
        r = self._models.get(k)
        if not r:
            return
        if confirm(self, "Activate model", f"Activate candidate {r['version_label']}? The current model is retained and can "
                   "be restored with 'Roll Back'.", "Activate"):
            try:
                self.ctx.classifier.activate(k)
            except Exception as exc:
                show_error(self, "Activate", exc, self.ctx)
            self.refresh()
            self.main.update_status_pills()

    def reject(self):
        k = self.models.current_key()
        if k:
            self.ctx.classifier.reject(k)
            self.refresh()

    def rollback(self):
        if confirm(self, "Roll back", "Re-activate the most recently retired model version?", "Roll back"):
            mid = self.ctx.classifier.rollback()
            self.refresh()
            self.main.update_status_pills()
            if mid is None:
                show_error(self, "Roll back", "No previous version is available.")
