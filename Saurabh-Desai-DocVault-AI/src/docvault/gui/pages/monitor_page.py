from __future__ import annotations

import json

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFormLayout, QGroupBox, QHBoxLayout,
                               QInputDialog, QLabel, QLineEdit, QPushButton, QSpinBox, QTabWidget, QVBoxLayout)

from ...core.audit_log import log_event
from ...core.monitor import EVENT_LABELS, MonitorService, register_folder
from ...core.pathsafe import validate_destination
from ...util import current_user, now_iso
from ..widgets import DataTable, PathPicker, banner, confirm, muted, reveal_in_explorer, show_error
from . import Page


class FolderDialog(QDialog):
    def __init__(self, parent, row=None):
        super().__init__(parent)
        self.setWindowTitle("Register folder" if row is None else "Edit monitored folder")
        self.setMinimumWidth(620)
        f = QFormLayout(self)
        self.path = PathPicker("Folder to monitor")
        self.name = QLineEdit()
        self.recursive = QCheckBox("Monitor subfolders (recursive)")
        self.recursive.setChecked(True)
        self.enabled = QCheckBox("Monitoring enabled")
        self.enabled.setChecked(True)
        self.mode = QComboBox()
        self.mode.addItem("Audit-only monitoring (read-only, recommended)", "audit_only")
        self.mode.addItem("Approved automatic organisation (copy mode, pre-approved rules)", "auto_organise")
        self.dest = PathPicker("Destination for automatically organised copies")
        self.excluded = QLineEdit()
        self.excluded.setPlaceholderText("Excluded sub-paths separated by ; (optional)")
        self.notify = QCheckBox("Show desktop notifications for alerts")
        self.notify.setChecked(True)
        self.minutes = QSpinBox()
        self.minutes.setRange(1, 1440)
        self.minutes.setValue(30)
        self.minutes.setSuffix(" minutes")
        f.addRow("Folder path", self.path)
        f.addRow("Display name", self.name)
        f.addRow("", self.recursive)
        f.addRow("", self.enabled)
        f.addRow("Mode", self.mode)
        f.addRow("Destination", self.dest)
        f.addRow("Excluded paths", self.excluded)
        f.addRow("Notifications", self.notify)
        f.addRow("Periodic reconciliation", self.minutes)
        f.addRow(muted("Automatic organisation only copies documents with confident classification and an identified "
                       "client; everything else is sent to the review queue. Originals are never moved or deleted."))
        if row is not None:
            self.path.setText(row["path"])
            self.path.setEnabled(False)
            self.name.setText(row["name"])
            self.recursive.setChecked(bool(row["recursive"]))
            self.enabled.setChecked(bool(row["monitoring_enabled"]))
            self.mode.setCurrentIndex(self.mode.findData(row["mode"]))
            self.dest.setText(row["destination"] or "")
            self.excluded.setText("; ".join(json.loads(row["excluded_paths"] or "[]")))
            self.notify.setChecked(bool(row["notify"]))
            self.minutes.setValue(row["reconcile_minutes"] or 30)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        f.addRow(bb)

    def values(self):
        return dict(path=self.path.text(), name=self.name.text().strip(), recursive=self.recursive.isChecked(),
                    enabled=self.enabled.isChecked(), mode=self.mode.currentData(), destination=self.dest.text() or None,
                    excluded=[x.strip() for x in self.excluded.text().split(";") if x.strip()], notify=self.notify.isChecked(),
                    minutes=self.minutes.value())


class MonitorPage(Page):
    title = "Continuous Monitor"
    subtitle = "Ongoing visibility over registered folders"

    def __init__(self, main):
        super().__init__(main)
        self.lay.addWidget(banner(
            "<b>Monitoring runs only while DocVault AI is running</b> (including when minimised to the system tray). "
            "Changes made while it is closed are detected by reconciliation at the next start, without real-time "
            "timestamps. Monitoring is read-only by default. Detected changes are observations – they are not "
            "conclusions that a change was unauthorised, and the recorded user is the account running DocVault AI, "
            "not necessarily the person who changed the file.", warn=True))
        bar = QHBoxLayout()
        self.state = QLabel()
        self.btns = {}
        for key, label in (("start", "Start Monitoring"), ("pause", "Pause"), ("resume", "Resume"), ("stop", "Stop"),
                           ("reconcile", "Run Reconciliation"), ("add", "Register Folder…"), ("report", "Export Report…")):
            b = QPushButton(label)
            b.clicked.connect(getattr(self, "do_" + key))
            self.btns[key] = b
            bar.addWidget(b)
        self.btns["start"].setObjectName("Primary")
        for k, tip in (("pause", "Available while monitoring is running"), ("resume", "Available while monitoring is paused"),
                       ("stop", "Available while monitoring is running or paused"),
                       ("reconcile", "Register at least one folder first")):
            self.btns[k].setToolTip(tip)
        bar.addStretch(1)
        bar.addWidget(self.state)
        self.lay.addLayout(bar)
        fg = QGroupBox("Registered folders (right-click for actions)")
        v = QVBoxLayout(fg)
        self.folders = DataTable("Registered folders", "No folders registered. Click 'Register Folder…'.", show_search=False)
        self.folders.add_action("Edit settings…", self.edit_folder)
        self.folders.add_action("Enable monitoring", lambda k: self.set_enabled(k, 1))
        self.folders.add_action("Disable monitoring", lambda k: self.set_enabled(k, 0))
        self.folders.add_action("Reconcile now", lambda k: [self.ctx.monitor.request_reconcile(x) for x in k]
                                if self.ctx.monitor and self.ctx.monitor.state != "stopped" else self._reconcile_offline(k))
        self.folders.add_action("Open folder", lambda k: self._open_folder(k))
        self.folders.add_action("-", None)
        self.folders.add_action("Remove registration (files untouched)…", self.remove_folder)
        self.folders.activated.connect(lambda k: self.edit_folder([k]))
        v.addWidget(self.folders)
        self.lay.addWidget(fg)
        tabs = QTabWidget()
        self.activity = DataTable("Monitoring activity", "No activity yet.", filter_column="Event")
        self.activity.add_action("Open containing folder", lambda k: self._reveal_event(k))
        self.alerts = DataTable("Modification alerts", "No unacknowledged alerts.", filter_column="Event")
        self.alerts.add_action("Acknowledge selected…", self.acknowledge)
        self.alerts.add_action("Open containing folder", lambda k: self._reveal_event(k))
        ack_all = QPushButton("Acknowledge all alerts…")
        ack_all.clicked.connect(lambda: self.acknowledge(None))
        alert_box = QVBoxLayout()
        w = QGroupBox()
        w.setLayout(alert_box)
        alert_box.addWidget(self.alerts)
        alert_box.addWidget(ack_all)
        tabs.addTab(self.activity, "Live activity register")
        tabs.addTab(w, "Modification alerts")
        self.tabs = tabs
        self.lay.addWidget(tabs, 1)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.refresh_live)
        self.timer.start(2000)

    # ------------------------------------------------------------------ helpers
    @property
    def mon(self) -> MonitorService:
        if self.ctx.monitor is None:
            self.ctx.monitor = MonitorService(self.ctx, on_event=self.main.monitor_event)
        return self.ctx.monitor

    def refresh(self):
        rows = self.ctx.db.query("SELECT * FROM registered_folders ORDER BY id")
        self.folders.set_rows(["Name", "Path", "Status", "Enabled", "Recursive", "Mode", "Destination", "Reconcile (min)",
                               "Last reconciled"],
                              [[r["name"], r["path"], r["status"], "yes" if r["monitoring_enabled"] else "no",
                                "yes" if r["recursive"] else "no", r["mode"], r["destination"] or "", r["reconcile_minutes"],
                                (r["last_reconciled_at"] or "")[:19].replace("T", " ")] for r in rows],
                              keys=[r["id"] for r in rows], status_cols=["Status"])
        self.refresh_live()

    def refresh_live(self):
        if not self.isVisible():
            self._update_state()
            return
        st = self._update_state()
        if self.ctx.monitor and st["state"] != "stopped":
            rows = self.ctx.db.query("SELECT id, status FROM registered_folders")
            cur = {k: r[2] for k, r in zip(self.folders.keys, self.folders.rows)}
            if any(cur.get(r["id"]) != r["status"] for r in rows):
                self.refresh()
                return
        ev = self.ctx.db.query("SELECT e.*, f.name fname FROM monitoring_events e LEFT JOIN registered_folders f ON "
                               "f.id=e.folder_id ORDER BY e.id DESC LIMIT 1000")
        self._events = {e["id"]: e for e in ev}
        if not self.activity.keys or not ev or self.activity.keys[0] != ev[0]["id"]:
            self.activity.set_rows(["Detected", "Folder", "Event", "Path", "Previous path", "Alert", "Details"],
                                   [[e["detected_at"][:19].replace("T", " "), e["fname"] or "",
                                     EVENT_LABELS.get(e["event_type"], e["event_type"]), e["path"] or "", e["old_path"] or "",
                                     "review" if e["is_alert"] else "", e["details"] or ""] for e in ev],
                                   keys=[e["id"] for e in ev], status_cols=["Alert"], widths=[140, 110, 150, 360, 200, 60, 300])
        al = [e for e in ev if e["is_alert"] and not e["acknowledged"]]
        if [e["id"] for e in al] != self.alerts.keys:
            self.alerts.set_rows(["Detected", "Folder", "Event", "Path", "Previous SHA-256", "Current SHA-256", "Details"],
                                 [[e["detected_at"][:19].replace("T", " "), e["fname"] or "",
                                   EVENT_LABELS.get(e["event_type"], e["event_type"]), e["path"] or "",
                                   (e["previous_sha256"] or "")[:16], (e["sha256"] or "")[:16], e["details"] or ""] for e in al],
                                 keys=[e["id"] for e in al], widths=[140, 110, 150, 360, 130, 130, 300])
            self.tabs.setTabText(1, f"Modification alerts ({len(al)})")

    def _update_state(self):
        st = self.ctx.monitor.status() if self.ctx.monitor else {"state": "stopped", "folders": 0, "pending": 0,
                                                                   "processed": 0, "errors": 0}
        s = st["state"]
        colour = {"running": "#22C55E", "paused": "#F59E0B"}.get(s, "#9AA3B2")
        self.state.setText(f"<span style='color:{colour}'>●</span> <b>{s.title()}</b> · {st['folders']} watched · "
                           f"{st['pending']} pending · {st['processed']} processed")
        nreg = len(self.folders.rows)
        self.btns["start"].setEnabled(s == "stopped" and nreg > 0)
        self.btns["start"].setToolTip("" if nreg else "Register at least one folder first")
        self.btns["pause"].setEnabled(s == "running")
        self.btns["resume"].setEnabled(s == "paused")
        self.btns["stop"].setEnabled(s != "stopped")
        self.btns["reconcile"].setEnabled(nreg > 0)
        self.main.update_status_pills()
        return st

    # ------------------------------------------------------------------ actions
    def do_start(self):
        try:
            self.mon.start()
            self.ctx.settings.set("monitoring_was_active", True, log=False)
        except Exception as exc:
            show_error(self, "Monitoring", exc, self.ctx)
        self.refresh()

    def do_stop(self):
        self.mon.stop()
        self.ctx.settings.set("monitoring_was_active", False, log=False)
        self.refresh()

    def do_pause(self):
        self.mon.pause()
        self.refresh()

    def do_resume(self):
        self.mon.resume()
        self.refresh()

    def do_reconcile(self):
        if self.mon.state != "stopped":
            self.mon.request_reconcile()
            self.main.notify("Reconciliation queued for all monitored folders")
        else:
            self._reconcile_offline(self.folders.keys)

    def _reconcile_offline(self, keys):
        mon = self.mon

        def work(cancel, progress):
            out = {}
            for k in keys:
                progress(0, 0, f"Reconciling folder {k}…")
                out[k] = mon.reconcile(k, "manual reconciliation (monitoring stopped)")
            return out
        self.tasks.run("Reconciliation", work, lambda r: (self.refresh(), self.main.notify("Reconciliation completed")),
                       lambda e: show_error(self, "Reconciliation", e, self.ctx))

    def do_add(self):
        d = FolderDialog(self)
        if d.exec() != QDialog.Accepted:
            return
        v = d.values()
        try:
            fid = register_folder(self.ctx, v["path"], v["name"], v["recursive"], v["mode"], v["destination"], v["excluded"],
                                  v["minutes"], v["notify"])
            self.ctx.db.execute("UPDATE registered_folders SET monitoring_enabled=? WHERE id=?", (int(v["enabled"]), fid))
            if self.ctx.monitor and self.ctx.monitor.state != "stopped" and v["enabled"]:
                f = self.ctx.db.one("SELECT * FROM registered_folders WHERE id=?", (fid,))
                self.ctx.monitor._schedule(f)
                self.ctx.monitor.request_reconcile(fid)
        except Exception as exc:
            show_error(self, "Register folder", exc)
        self.refresh()

    def edit_folder(self, keys):
        if not keys:
            return
        row = self.ctx.db.one("SELECT * FROM registered_folders WHERE id=?", (keys[0],))
        d = FolderDialog(self, row)
        if d.exec() != QDialog.Accepted:
            return
        v = d.values()
        try:
            dest = v["destination"]
            if v["mode"] == "auto_organise":
                if not dest:
                    raise ValueError("Automatic organisation requires a destination folder.")
                dest = str(validate_destination(dest, [row["path"]], self.ctx.paths.root, sandbox=self.ctx.paths.samples))
            self.ctx.db.execute("UPDATE registered_folders SET name=?, recursive=?, monitoring_enabled=?, mode=?, destination=?,"
                                " excluded_paths=?, notify=?, reconcile_minutes=? WHERE id=?",
                                (v["name"] or row["name"], int(v["recursive"]), int(v["enabled"]), v["mode"], dest,
                                 json.dumps(v["excluded"]), int(v["notify"]), v["minutes"], row["id"]))
            log_event(self.ctx.db, "folder_settings_changed", row["path"], {"mode": row["mode"]}, {"mode": v["mode"],
                                                                                                    "enabled": v["enabled"]})
        except Exception as exc:
            show_error(self, "Edit folder", exc)
        self.refresh()

    def set_enabled(self, keys, val):
        for k in keys:
            self.ctx.db.execute("UPDATE registered_folders SET monitoring_enabled=? WHERE id=?", (val, k))
            if not val and self.ctx.monitor:
                self.ctx.monitor._unschedule(k)
                self.ctx.db.execute("UPDATE registered_folders SET status='registered' WHERE id=?", (k,))
            log_event(self.ctx.db, "folder_monitoring_" + ("enabled" if val else "disabled"), str(k))
        self.refresh()

    def remove_folder(self, keys):
        if not keys or not confirm(self, "Remove registration", "Remove the selected folder registration? Files in the "
                                   "folder are not touched and historical events are retained.", "Remove"):
            return
        for k in keys:
            if self.ctx.monitor:
                self.ctx.monitor._unschedule(k)
            p = self.ctx.db.scalar("SELECT path FROM registered_folders WHERE id=?", (k,))
            self.ctx.db.execute("DELETE FROM registered_folders WHERE id=?", (k,))
            log_event(self.ctx.db, "folder_unregistered", p)
        self.refresh()

    def _open_folder(self, keys):
        p = self.ctx.db.scalar("SELECT path FROM registered_folders WHERE id=?", (keys[0],)) if keys else None
        if p:
            reveal_in_explorer(p)

    def _reveal_event(self, keys):
        e = getattr(self, "_events", {}).get(keys[0]) if keys else None
        if e and e["path"]:
            reveal_in_explorer(e["path"])

    def acknowledge(self, keys):
        ids = keys if keys else list(self.alerts.keys)
        if not ids:
            return
        note, ok = QInputDialog.getText(self, "Acknowledge alerts", f"Acknowledge {len(ids)} alert(s). Review note:")
        if not ok:
            return
        for i in ids:
            self.ctx.db.execute("UPDATE monitoring_events SET acknowledged=1, acknowledged_at=?, acknowledged_by=?, "
                                "details=COALESCE(details,'') || ? WHERE id=?",
                                (now_iso(), current_user(), f" | Ack note: {note}" if note else "", i))
        log_event(self.ctx.db, "alert_acknowledged", f"{len(ids)} alerts", None, note)
        self.refresh_live()

    def do_report(self):
        self.main.go("reports")
        self.main.pages["reports"].select("monitoring_activity")
