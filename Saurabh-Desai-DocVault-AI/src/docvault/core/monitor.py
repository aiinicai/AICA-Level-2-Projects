"""Module C – Continuous Folder Monitoring.

* Monitoring is read-only by default; automatic organisation only runs for folders where it
  has been explicitly enabled, and then only via the same verified copy engine.
* Watchdog events are debounced, coalesced and subjected to a file-stability check before
  hashing. Periodic and start-up reconciliation scans detect changes that occurred while the
  application was not running. Monitoring only operates while DocVault AI is running.
* Detected changes are recorded as observations; they are not classified as unauthorised.
"""
from __future__ import annotations

import json
import os
import queue
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path

from ..util import now_iso, ts_to_iso
from .audit_log import log_event, record_exception
from .hashing import FileChangedDuringProcessing, sha256_checked, signature
from .pathsafe import is_temp_name, is_within, norm
from .pipeline import ProcessOptions, process_file, refresh_duplicate_groups
from .scanner import SUPPORTED_EXTENSIONS, ScannedFile, options_from_settings, scan_folder

EVENT_LABELS = {
    "new_file": "New file", "modified": "Modified file", "renamed": "Renamed file", "moved": "Moved file",
    "deleted": "Deleted file", "reappeared": "Reappearing file", "duplicate_added": "Duplicate file added",
    "folder_unavailable": "Folder unavailable", "folder_available": "Folder available again",
    "baseline_established": "Integrity baseline established", "reconciliation": "Reconciliation completed",
    "auto_organised": "Automatically organised", "sent_to_review": "Sent to review queue",
    "monitoring_started": "Monitoring started", "monitoring_stopped": "Monitoring stopped",
    "monitoring_paused": "Monitoring paused", "monitoring_resumed": "Monitoring resumed",
}
ALERT_EVENTS = {"modified", "deleted", "duplicate_added", "folder_unavailable"}


def scanned_from_path(path: Path, root: Path) -> ScannedFile:
    st = os.stat(path)
    created = getattr(st, "st_birthtime", None) or st.st_ctime
    return ScannedFile(path=path, root=root, relative_path=os.path.relpath(path, root), name=path.name,
                       extension=path.suffix.lower(), size=st.st_size, created=ts_to_iso(created),
                       modified=ts_to_iso(st.st_mtime), mtime_ns=st.st_mtime_ns, readonly=not os.access(path, os.W_OK),
                       supported=path.suffix.lower() in SUPPORTED_EXTENSIONS)


@dataclass
class Pending:
    kind: str
    path: str
    folder_id: int
    old_path: str | None = None
    last_event: float = field(default_factory=time.monotonic)
    sig: tuple | None = None
    sig_time: float = 0.0
    attempts: int = 0


class _Handler:
    """Adapter from watchdog callbacks to the service queue (kept import-light)."""

    def __init__(self, service: "MonitorService", folder_id: int):
        self.service, self.folder_id = service, folder_id

    def dispatch(self, event):
        kind = event.event_type
        if kind not in ("created", "modified", "deleted", "moved"):
            return
        self.service.enqueue(self.folder_id, kind, event.src_path, getattr(event, "dest_path", None) or None,
                             event.is_directory)


class MonitorService:
    def __init__(self, ctx, on_event=None):
        self.ctx = ctx
        self.on_event = on_event
        self.state = "stopped"
        self.observer = None
        self.watches: dict[int, object] = {}
        self.available: dict[int, bool] = {}
        self.last_reconcile: dict[int, float] = {}
        self.pending: dict[str, Pending] = {}
        self.lock = threading.RLock()
        self.tasks: queue.Queue = queue.Queue()
        self._stop = threading.Event()
        self._threads: list[threading.Thread] = []
        self.started_at: str | None = None
        self.processed = 0
        self.errors = 0

    # ------------------------------------------------------------------ settings helpers
    @property
    def debounce(self) -> float:
        return float(self.ctx.settings.get("debounce_seconds") or 2.0)

    @property
    def stability(self) -> float:
        return float(self.ctx.settings.get("stability_seconds") or 1.5)

    def folders(self, only_enabled: bool = True) -> list:
        sql = "SELECT * FROM registered_folders" + (" WHERE monitoring_enabled=1" if only_enabled else "")
        return self.ctx.db.query(sql)

    def _excluded_roots(self, folder) -> list[str]:
        roots = [self.ctx.paths.root, self.ctx.paths.temp]
        for f in self.ctx.db.query("SELECT destination FROM registered_folders WHERE destination IS NOT NULL AND destination<>''"):
            roots.append(f[0])
        for p in self.ctx.db.query("SELECT DISTINCT destination FROM organisation_plans"):
            roots.append(p[0])
        try:
            roots += json.loads(folder["excluded_paths"] or "[]")
        except ValueError:
            pass
        roots += self.ctx.settings.get("excluded_paths") or []
        out = []
        for r in roots:
            if r and not is_within(folder["path"], r):  # never exclude the monitored root itself
                out.append(norm(r))
        return out

    def is_excluded(self, path: str, folder) -> bool:
        name = os.path.basename(path)
        if is_temp_name(name) or name.startswith("."):
            return True
        ext = os.path.splitext(name)[1].lower()
        if ext in self.ctx.settings.parse_ext_list(self.ctx.settings.get("excluded_extensions") or "") or ext == ".lnk":
            return True
        if not folder["recursive"] and norm(os.path.dirname(path)) != norm(folder["path"]):
            return True
        p = norm(path)
        for r in self._excluded_roots(folder):
            if p == r or p.startswith(r + os.sep):
                return True
        parts = {x.lower() for x in Path(path).parts}
        if parts & self.ctx.settings.parse_name_list(self.ctx.settings.get("excluded_folder_names") or ""):
            return True
        return False

    # ------------------------------------------------------------------ event recording
    def record(self, event_type: str, folder_id=None, path=None, old_path=None, document_id=None, sha=None,
               prev_sha=None, details: str = "") -> int:
        alert = int(event_type in ALERT_EVENTS)
        cur = self.ctx.db.execute(
            "INSERT INTO monitoring_events(folder_id, event_type, path, old_path, document_id, sha256, previous_sha256,"
            " details, is_alert, detected_at) VALUES (?,?,?,?,?,?,?,?,?,?)",
            (folder_id, event_type, path, old_path, document_id, sha, prev_sha, details, alert, now_iso()))
        if event_type in ("modified", "deleted", "moved", "renamed", "reappeared", "duplicate_added", "new_file"):
            log_event(self.ctx.db, "file_" + event_type + "_detected", document_id or path, old_path or prev_sha,
                      path if event_type != "modified" else sha, details=details)
        if self.on_event:
            try:
                self.on_event({"type": event_type, "path": path, "alert": bool(alert), "details": details})
            except Exception:
                pass
        return cur.lastrowid

    # ------------------------------------------------------------------ lifecycle
    def start(self, folder_ids: list[int] | None = None) -> None:
        if self.state in ("running", "paused"):
            return
        from watchdog.observers import Observer
        self._stop.clear()
        self.observer = Observer(timeout=1)
        self.observer.start()
        self.state = "running"
        self.started_at = now_iso()
        rows = [f for f in self.folders() if folder_ids is None or f["id"] in folder_ids]
        for f in rows:
            self._schedule(f)
            self.tasks.put(("reconcile", f["id"], "start-up reconciliation"))
        for target in (self._process_loop, self._health_loop):
            t = threading.Thread(target=target, daemon=True, name=f"docvault-{target.__name__}")
            t.start()
            self._threads.append(t)
        self.record("monitoring_started", details=f"{len(rows)} folder(s); runs only while DocVault AI is running")
        log_event(self.ctx.db, "monitoring_started", f"{len(rows)} folders")

    def _schedule(self, f) -> bool:
        if not os.path.isdir(f["path"]):
            self.available[f["id"]] = False
            self.ctx.db.execute("UPDATE registered_folders SET status='disconnected' WHERE id=?", (f["id"],))
            self.record("folder_unavailable", f["id"], f["path"], details="Folder not accessible when monitoring started")
            record_exception(self.ctx.db, "monitor", f"Monitored folder unavailable: {f['name']}", f["path"], severity="review")
            return False
        try:
            w = self.observer.schedule(_Handler(self, f["id"]), f["path"], recursive=bool(f["recursive"]))
        except Exception as exc:
            self.available[f["id"]] = False
            record_exception(self.ctx.db, "monitor", f"Could not watch folder {f['name']}: {exc}", f["path"])
            return False
        self.watches[f["id"]] = w
        self.available[f["id"]] = True
        self.ctx.db.execute("UPDATE registered_folders SET status='monitoring', last_available_at=? WHERE id=?",
                            (now_iso(), f["id"]))
        return True

    def _unschedule(self, folder_id: int) -> None:
        w = self.watches.pop(folder_id, None)
        if w is not None and self.observer is not None:
            try:
                self.observer.unschedule(w)
            except Exception:
                pass

    def stop(self) -> None:
        if self.state == "stopped":
            return
        self._stop.set()
        if self.observer is not None:
            try:
                self.observer.stop()
                self.observer.join(timeout=5)
            except Exception:
                pass
        for t in self._threads:
            t.join(timeout=5)
        self._threads.clear()
        self.watches.clear()
        self.observer = None
        self.state = "stopped"
        with self.lock:
            self.pending.clear()
        self.ctx.db.execute("UPDATE registered_folders SET status='registered' WHERE status IN ('monitoring','paused')")
        self.record("monitoring_stopped")
        log_event(self.ctx.db, "monitoring_stopped", "")

    def pause(self) -> None:
        if self.state == "running":
            self.state = "paused"
            self.ctx.db.execute("UPDATE registered_folders SET status='paused' WHERE status='monitoring'")
            self.record("monitoring_paused", details="Events are ignored while paused; reconciliation runs on resume")
            log_event(self.ctx.db, "monitoring_paused", "")

    def resume(self) -> None:
        if self.state == "paused":
            self.state = "running"
            self.ctx.db.execute("UPDATE registered_folders SET status='monitoring' WHERE status='paused'")
            for fid in list(self.watches):
                self.tasks.put(("reconcile", fid, "reconciliation after resume"))
            self.record("monitoring_resumed")
            log_event(self.ctx.db, "monitoring_resumed", "")

    def request_reconcile(self, folder_id: int | None = None) -> None:
        ids = [folder_id] if folder_id else [f["id"] for f in self.folders()]
        for fid in ids:
            self.tasks.put(("reconcile", fid, "manual reconciliation"))

    def status(self) -> dict:
        with self.lock:
            pend = len(self.pending)
        return {"state": self.state, "folders": len(self.watches), "pending": pend, "processed": self.processed,
                "errors": self.errors, "started_at": self.started_at,
                "unavailable": [fid for fid, ok in self.available.items() if not ok]}

    # ------------------------------------------------------------------ event intake
    def enqueue(self, folder_id: int, kind: str, src: str, dest: str | None, is_dir: bool) -> None:
        if self.state != "running":
            return
        f = self.ctx.db.one("SELECT * FROM registered_folders WHERE id=?", (folder_id,))
        if f is None:
            return
        if is_dir:
            if kind in ("created", "moved"):
                target = dest or src
                if not self.is_excluded(target, f):
                    self.tasks.put(("scan_dir", folder_id, target))
                if kind == "moved":
                    self.tasks.put(("dir_gone", folder_id, src))
            elif kind == "deleted":
                self.tasks.put(("dir_gone", folder_id, src))
            return
        now = time.monotonic()
        with self.lock:
            if kind == "moved":
                self.pending.pop(norm(src), None)
                if dest and self.is_excluded(dest, f):
                    if not self.is_excluded(src, f):
                        self.pending[norm(src)] = Pending("deleted", src, folder_id)
                    return
                if self.is_excluded(src, f):  # e.g. temp download renamed to final name
                    kind, src, dest = "created", dest, None
                key = norm(dest or src)
                self.pending[key] = Pending("moved" if kind == "moved" else kind, dest or src, folder_id,
                                            old_path=src if kind == "moved" else None)
                return
            if self.is_excluded(src, f):
                return
            key = norm(src)
            p = self.pending.get(key)
            if p is None:
                self.pending[key] = Pending(kind, src, folder_id)
            else:
                p.last_event = now
                if kind == "deleted":
                    p.kind = "deleted"
                elif p.kind == "deleted":
                    p.kind = "created"
                # created+modified stays 'created'; moved+modified stays 'moved'

    # ------------------------------------------------------------------ worker loops
    def _process_loop(self) -> None:
        while not self._stop.is_set():
            try:
                while True:
                    task = self.tasks.get_nowait()
                    self._run_task(task)
            except queue.Empty:
                pass
            if self.state == "running":
                self._process_due()
            self._stop.wait(0.3)

    def _run_task(self, task) -> None:
        kind, fid, arg = task
        try:
            f = self.ctx.db.one("SELECT * FROM registered_folders WHERE id=?", (fid,))
            if f is None:
                return
            if kind == "reconcile":
                self.reconcile(fid, reason=arg)
            elif kind == "scan_dir" and os.path.isdir(arg):
                for root, dirs, files in os.walk(arg):
                    dirs[:] = [d for d in dirs if not os.path.islink(os.path.join(root, d))]
                    for name in files:
                        self.enqueue(fid, "created", os.path.join(root, name), None, False)
            elif kind == "dir_gone":
                for d in self.ctx.db.query("SELECT id, current_path FROM documents WHERE status='active'"):
                    if is_within(d["current_path"], arg) and not os.path.exists(d["current_path"]):
                        with self.lock:
                            self.pending[norm(d["current_path"])] = Pending("deleted", d["current_path"], fid)
        except Exception as exc:
            self.errors += 1
            record_exception(self.ctx.db, "monitor", f"Monitoring task failed: {kind}: {exc}", str(arg), repr(exc))

    def _process_due(self) -> None:
        now = time.monotonic()
        with self.lock:
            due = [(k, p) for k, p in self.pending.items() if now - p.last_event >= self.debounce]
        for key, p in due:
            try:
                done = self._handle(p)
            except Exception as exc:
                self.errors += 1
                done = True
                record_exception(self.ctx.db, "monitor", f"Event processing failed for {os.path.basename(p.path)}: {exc}",
                                 p.path, repr(exc))
            with self.lock:
                if done and self.pending.get(key) is p:
                    del self.pending[key]

    def _stable(self, p: Pending) -> bool:
        """File-stability check across debounce cycles: unchanged size/mtime for `stability` seconds and readable."""
        try:
            sig = signature(p.path)
        except OSError:
            return False
        now = time.monotonic()
        if p.sig != sig:
            p.sig, p.sig_time, p.last_event = sig, now, now
            return False
        if now - p.sig_time < self.stability:
            return False
        try:
            with open(p.path, "rb") as fh:
                fh.read(1)
        except OSError:
            p.attempts += 1
            p.last_event = now
            return p.attempts > 20  # give up after repeated lock failures (recorded below)
        return True

    def _handle(self, p: Pending) -> bool:
        f = self.ctx.db.one("SELECT * FROM registered_folders WHERE id=?", (p.folder_id,))
        if f is None:
            return True
        if p.kind == "deleted":
            if os.path.exists(p.path):  # deleted then recreated quickly
                p.kind = "modified"
                return False
            self._mark_deleted(p.path, f)
            return True
        if not os.path.isfile(p.path):
            if p.kind == "moved" and p.old_path:
                self._mark_deleted(p.old_path, f)
            return True  # transient (temp file vanished)
        if not self._stable(p):
            return False
        if p.attempts > 20:
            record_exception(self.ctx.db, "monitor", f"File remained locked; not processed: {os.path.basename(p.path)}",
                             p.path, severity="review")
            return True
        self.process_path(Path(p.path), f, moved_from=p.old_path if p.kind == "moved" else None)
        return True

    def _health_loop(self) -> None:
        while not self._stop.is_set():
            interval = float(self.ctx.settings.get("health_check_seconds") or 10)
            if self._stop.wait(interval):
                break
            if self.state != "running":
                continue
            try:
                for f in self.folders():
                    ok = os.path.isdir(f["path"])
                    was = self.available.get(f["id"])
                    if was and not ok:
                        self.available[f["id"]] = False
                        self._unschedule(f["id"])
                        self.ctx.db.execute("UPDATE registered_folders SET status='disconnected' WHERE id=?", (f["id"],))
                        self.record("folder_unavailable", f["id"], f["path"],
                                    details="Folder became unavailable (disconnected drive or network interruption)")
                        record_exception(self.ctx.db, "monitor", f"Monitored folder unavailable: {f['name']}", f["path"],
                                         severity="review")
                    elif ok and (was is False or f["id"] not in self.watches):
                        if self._schedule(f):
                            if was is False:
                                self.record("folder_available", f["id"], f["path"], details="Reconnected; reconciling")
                            self.tasks.put(("reconcile", f["id"], "reconnection reconciliation"))
                    elif ok:
                        mins = max(1, int(f["reconcile_minutes"] or self.ctx.settings.get("reconcile_minutes") or 30))
                        if time.monotonic() - self.last_reconcile.get(f["id"], time.monotonic()) > mins * 60:
                            self.tasks.put(("reconcile", f["id"], "periodic reconciliation"))
                            self.last_reconcile[f["id"]] = time.monotonic()
            except Exception as exc:
                self.errors += 1
                record_exception(self.ctx.db, "monitor", f"Folder health check failed: {exc}", "", repr(exc))

    # ------------------------------------------------------------------ core handlers
    def _popts(self) -> ProcessOptions:
        return ProcessOptions(index_text=bool(self.ctx.settings.get("store_extracted_text")))

    def _mark_deleted(self, path: str, f) -> None:
        db = self.ctx.db
        doc = db.one("SELECT * FROM documents WHERE current_path=? AND status='active'", (path,))
        if not doc:
            return
        with db.transaction():
            db.execute("UPDATE documents SET status='deleted', last_seen=? WHERE id=?", (now_iso(), doc["id"]))
            db.execute("INSERT INTO document_versions(document_id, sha256, size, path, event, detected_at) VALUES (?,?,?,?,?,?)",
                       (doc["id"], doc["sha256"], doc["size"], path, "deleted", now_iso()))
        self.record("deleted", f["id"], path, document_id=doc["id"], prev_sha=doc["sha256"],
                    details="Deletion observed; historical metadata preserved. Not classified as unauthorised.")
        if doc["sha256"]:
            refresh_duplicate_groups(db, {doc["sha256"]})
        self.processed += 1

    def process_path(self, path: Path, f, moved_from: str | None = None, quiet: bool = False) -> str | None:
        """Handle a created/modified/moved file. Returns the event type recorded (or None)."""
        db = self.ctx.db
        root = Path(f["path"])
        try:
            sha = sha256_checked(path)
        except FileChangedDuringProcessing:
            return None
        except OSError as exc:
            record_exception(db, "monitor", f"Cannot read {path.name}: {exc}", str(path), severity="review")
            return None
        existing = db.one("SELECT * FROM documents WHERE current_path=? AND status='active'", (str(path),))
        event, prev_sha, doc_id, old_path, details = None, None, None, None, ""
        if existing:
            if existing["sha256"] == sha:
                db.execute("UPDATE documents SET last_seen=?, mtime_ns=? WHERE id=?",
                           (now_iso(), os.stat(path).st_mtime_ns, existing["id"]))
                return None  # duplicate/no-op event (content unchanged)
            prev_sha = existing["sha256"]
            out = process_file(self.ctx, scanned_from_path(path, root), self._popts(), matcher=self.ctx.client_matcher())
            event, doc_id = "modified", out.document_id
            details = "Content hash changed relative to the recorded baseline (previous hash preserved in version history)."
        else:
            src_doc = None
            if moved_from:
                src_doc = db.one("SELECT * FROM documents WHERE current_path=? AND status IN ('active','missing','deleted')",
                                 (moved_from,))
            if src_doc is None:  # identity match by hash among documents whose recorded path no longer exists
                for cand in db.query("SELECT * FROM documents WHERE sha256=? AND status IN ('active','missing','deleted') "
                                     "ORDER BY last_seen DESC", (sha,)):
                    if not os.path.exists(cand["current_path"]):
                        src_doc = cand
                        break
            if src_doc is not None and (src_doc["sha256"] == sha or moved_from):
                old_path = src_doc["current_path"]
                same_path = norm(old_path) == norm(str(path))
                same_dir = norm(os.path.dirname(old_path)) == norm(str(path.parent))
                event = "reappeared" if same_path else ("renamed" if same_dir else "moved")
                st = os.stat(path)
                with db.transaction():
                    db.execute("UPDATE documents SET current_path=?, filename=?, root_folder=?, relative_path=?, status='active',"
                               " last_seen=?, mtime_ns=?, fs_modified=? WHERE id=?",
                               (str(path), path.name, str(root), os.path.relpath(path, root), now_iso(), st.st_mtime_ns,
                                ts_to_iso(st.st_mtime), src_doc["id"]))
                    db.execute("INSERT INTO document_versions(document_id, sha256, size, path, event, detected_at) "
                               "VALUES (?,?,?,?,?,?)", (src_doc["id"], sha, st.st_size, str(path), event, now_iso()))
                doc_id = src_doc["id"]
                details = "Document identity preserved by SHA-256 match."
                if src_doc["sha256"] != sha:
                    prev_sha = src_doc["sha256"]
                    process_file(self.ctx, scanned_from_path(path, root), self._popts(), matcher=self.ctx.client_matcher())
                    details = "Moved and content changed."
            else:
                out = process_file(self.ctx, scanned_from_path(path, root), self._popts(), matcher=self.ctx.client_matcher())
                event, doc_id = "new_file", out.document_id
                details = f"Registered; category: {out.category}"
        self.processed += 1
        if quiet:
            return event
        self.record(event, f["id"], str(path), old_path, doc_id, sha, prev_sha, details)
        groups = refresh_duplicate_groups(db, {sha})
        if event == "new_file" and sha in groups:
            others = [d["current_path"] for d in groups[sha] if d["id"] != doc_id]
            self.record("duplicate_added", f["id"], str(path), document_id=doc_id, sha=sha,
                        details=f"Identical content already registered at: {others[0] if others else '?'}")
        if event == "new_file":
            self._apply_rules(doc_id, f)
        return event

    def _apply_rules(self, doc_id: str, f) -> None:
        db = self.ctx.db
        doc = db.one("SELECT * FROM documents WHERE id=?", (doc_id,))
        if f["mode"] != "auto_organise" or not f["destination"]:
            if doc and doc["review_status"] == "pending":
                self.record("sent_to_review", f["id"], doc["current_path"], document_id=doc_id,
                            details="Classification requires manual review")
            return
        if doc["review_status"] == "pending" or not doc["client_name"] or doc["duplicate_group_id"]:
            self.record("sent_to_review", f["id"], doc["current_path"], document_id=doc_id,
                        details="Not auto-organised: classification/client needs review or file is a duplicate")
            return
        from .organiser import approve_plan, build_plan, execute_plan
        s = self.ctx.settings
        try:
            pid = build_plan(self.ctx, f["destination"], document_ids=[doc_id], hierarchy=s.get("hierarchy"),
                             custom_hierarchy=s.get("custom_hierarchy"), naming_template=s.get("naming_template"),
                             mode="copy", duplicate_policy="leave", origin=f"auto_rule:folder {f['id']}")
            approve_plan(self.ctx, pid)
            res = execute_plan(self.ctx, pid)
            final = db.scalar("SELECT final_path FROM organisation_operations WHERE plan_id=? AND status='completed'", (pid,))
            self.record("auto_organised", f["id"], doc["current_path"], document_id=doc_id,
                        details=f"Copy mode under pre-approved folder rule (plan {pid}): {final or res}")
        except Exception as exc:
            record_exception(db, "monitor", f"Automatic organisation failed: {exc}", doc["current_path"])

    # ------------------------------------------------------------------ reconciliation
    def reconcile(self, folder_id: int, reason: str = "manual") -> dict:
        db = self.ctx.db
        f = db.one("SELECT * FROM registered_folders WHERE id=?", (folder_id,))
        if f is None:
            return {}
        self.last_reconcile[folder_id] = time.monotonic()
        root = Path(f["path"])
        if not root.is_dir():
            return {"unavailable": True}
        extra = [Path(p) for p in self._excluded_roots(f)]
        opts = options_from_settings(self.ctx.settings, recursive=bool(f["recursive"]), extra_excluded=extra)
        scan = scan_folder(root, opts, self._stop)
        baseline = not f["baseline_established"]
        on_disk = {norm(sf.path): sf for sf in scan.files}
        db_docs = [d for d in db.query("SELECT * FROM documents WHERE status='active'")
                   if is_within(d["current_path"], root)]
        counts = {"new_file": 0, "modified": 0, "deleted": 0, "moved": 0, "renamed": 0, "reappeared": 0, "unchanged": 0}
        known = {norm(d["current_path"]): d for d in db_docs}
        # files whose recorded path disappeared: hold back for move matching first
        for key, sf in on_disk.items():
            if self._stop.is_set():
                break
            d = known.get(key)
            if d and d["size"] == sf.size and d["mtime_ns"] == sf.mtime_ns and d["sha256"]:
                counts["unchanged"] += 1
                continue
            if self.is_excluded(str(sf.path), f):
                continue
            if baseline:
                process_file(self.ctx, sf, self._popts(), matcher=self.ctx.client_matcher())
                counts["new_file"] += 1
                continue
            ev = self.process_path(sf.path, f)
            if ev in counts:
                counts[ev] += 1
            elif d:
                counts["unchanged"] += 1
        if not scan.cancelled:
            for key, d in known.items():
                if key not in on_disk and not os.path.exists(d["current_path"]):
                    still = db.one("SELECT status, current_path FROM documents WHERE id=?", (d["id"],))
                    if still and still["status"] == "active" and norm(still["current_path"]) == key:
                        if baseline:
                            db.execute("UPDATE documents SET status='missing' WHERE id=?", (d["id"],))
                        else:
                            self._mark_deleted(d["current_path"], f)
                            counts["deleted"] += 1
        if baseline:
            refresh_duplicate_groups(db)
            db.execute("UPDATE registered_folders SET baseline_established=1 WHERE id=?", (folder_id,))
            self.record("baseline_established", folder_id, f["path"],
                        details=f"{len(scan.files)} files hashed and registered as the integrity baseline")
        db.execute("UPDATE registered_folders SET last_reconciled_at=? WHERE id=?", (now_iso(), folder_id))
        changed = {k: v for k, v in counts.items() if v and k != "unchanged"}
        self.record("reconciliation", folder_id, f["path"],
                    details=f"{reason}: {len(scan.files)} files checked; changes: {changed or 'none'}")
        return counts


def register_folder(ctx, path: str, name: str = "", recursive: bool = True, mode: str = "audit_only",
                    destination: str | None = None, excluded: list[str] | None = None, reconcile_minutes: int = 30,
                    notify: bool = True) -> int:
    from .pathsafe import validate_destination, validate_source_folder
    p = validate_source_folder(path, ctx.paths.root, ctx.protected_paths(), sandbox=ctx.paths.samples)
    if mode not in ("audit_only", "auto_organise"):
        raise ValueError("mode must be audit_only or auto_organise")
    if mode == "auto_organise":
        if not destination:
            raise ValueError("Automatic organisation requires a destination folder.")
        destination = str(validate_destination(destination, [p], ctx.paths.root, sandbox=ctx.paths.samples))
    if ctx.db.one("SELECT id FROM registered_folders WHERE path=?", (str(p),)):
        raise ValueError("This folder is already registered.")
    cur = ctx.db.execute(
        "INSERT INTO registered_folders(name, path, recursive, mode, destination, excluded_paths, notify, reconcile_minutes,"
        " created_at) VALUES (?,?,?,?,?,?,?,?,?)",
        (name or p.name, str(p), int(recursive), mode, destination, json.dumps(excluded or []), int(notify),
         reconcile_minutes, now_iso()))
    log_event(ctx.db, "folder_registered", str(p), None, {"mode": mode, "recursive": recursive, "destination": destination})
    return cur.lastrowid
