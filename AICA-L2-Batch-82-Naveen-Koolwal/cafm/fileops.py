"""All file mutations: move, quarantine, restore, purge, undo. Journalled, validated, never overwrites."""
from __future__ import annotations
import os, shutil, uuid, datetime, logging, re
from pathlib import Path
from . import cloud
from .classifier import sanitize_component
from .db import tx, audit, now, jload
from .hashing import full_sha256

log = logging.getLogger("cafm.ops")
_FORBIDDEN = [r"c:\windows", r"c:\program files", r"c:\program files (x86)", r"c:\programdata"]


class OpError(Exception):
    pass


class Skipped(OpError):
    """File temporarily unavailable (locked / syncing); queued for retry."""


def new_batch(prefix="op") -> str:
    return f"{prefix}-{datetime.datetime.now():%Y%m%d-%H%M%S}-{uuid.uuid4().hex[:6]}"


def validate_dest_dir(dest: str | Path, cfg) -> Path:
    d = Path(os.path.abspath(str(dest)))
    low = os.path.normcase(str(d))
    if any(low == f or low.startswith(f + os.sep) for f in _FORBIDDEN):
        raise OpError(f"Destination is a protected system folder: {d}")
    if not d.drive and os.name == "nt":
        raise OpError(f"Destination has no drive: {d}")
    if d.drive and not Path(d.drive + os.sep).exists():
        raise OpError(f"Drive not available: {d.drive}")
    if len(str(d)) > 230:
        raise OpError(f"Destination path too long ({len(str(d))} chars): {d}")
    if re.search(r'[<>"|?*]', str(d)[2:]):
        raise OpError(f"Destination contains illegal characters: {d}")
    if os.path.exists(d) and not d.is_dir():
        raise OpError(f"Destination exists and is a file: {d}")
    return d


def unique_path(dest_dir: Path, name: str) -> Path:
    stem, ext = os.path.splitext(name)
    stem = sanitize_component(stem) if stem else "file"
    cand = dest_dir / f"{stem}{ext}"
    i = 1
    while cand.exists():
        cand = dest_dir / f"{stem} ({i}){ext}"
        i += 1
        if i > 9999:
            raise OpError("Too many name conflicts")
    return cand


def _move_no_overwrite(src: str, dst: Path):
    """Rename when possible (fails if dst exists on Windows); across volumes copy+verify then remove source."""
    if dst.exists():
        raise OpError(f"Refusing to overwrite existing file: {dst}")
    try:
        os.rename(src, dst)
        return
    except FileExistsError:
        raise OpError(f"Refusing to overwrite existing file: {dst}")
    except PermissionError as e:
        raise Skipped(f"locked or access denied: {e}")
    except OSError:
        pass  # different volume: fall through to verified copy
    tmp = dst.with_name(dst.name + ".cafm-part")
    try:
        shutil.copy2(src, tmp)
        if os.path.getsize(tmp) != os.path.getsize(src):
            raise OpError("copy verification failed (size mismatch)")
        if dst.exists():
            raise OpError(f"Refusing to overwrite existing file: {dst}")
        os.rename(tmp, dst)
    finally:
        if tmp.exists():
            try: tmp.unlink()
            except OSError: pass
    os.remove(src)   # source removed only after a verified copy: this *is* the move


class FileOps:
    def __init__(self, conn, cfg):
        self.conn, self.cfg = conn, cfg
        self.sync_roots = cloud.detect_sync_roots(cfg["cloud"].get("extra_sync_roots"))

    # -- journal -------------------------------------------------------------
    def _log(self, batch, op, src, dst, status, file_id=None, error=None, undo_of=None, note=None) -> int:
        return self.conn.execute("INSERT INTO ops_log(batch_id,op_type,src,dst,status,error,file_id,undo_of,note) VALUES(?,?,?,?,?,?,?,?,?)",
                                 (batch, op, src, dst, status, error, file_id, undo_of, note)).lastrowid

    def _finish(self, op_id, status, error=None):
        self.conn.execute("UPDATE ops_log SET status=?, error=? WHERE id=?", (status, error, op_id))

    def _queue_retry(self, op, src, dst, reason, file_id):
        mins = self.cfg["cloud"]["retry_minutes"]
        nxt = (datetime.datetime.now() + datetime.timedelta(minutes=mins)).strftime("%Y-%m-%d %H:%M:%S")
        self.conn.execute("INSERT INTO retry_queue(op_type,src,dst,reason,file_id,next_try) VALUES(?,?,?,?,?,?)",
                          (op, src, dst, reason, file_id, nxt))

    def _file(self, file_id):
        r = self.conn.execute("SELECT * FROM files WHERE id=?", (file_id,)).fetchone()
        if not r:
            raise OpError(f"File id {file_id} not in index")
        return r

    # -- move ----------------------------------------------------------------
    def move(self, file_id: int, dest_dir, batch: str | None = None, op_type="move", status_after="organised",
             check_busy=True, note=None, rename: bool = True) -> str:
        f = self._file(file_id)
        src = f["path"]
        batch = batch or new_batch()
        if not os.path.exists(src):
            raise OpError(f"Source missing: {src}")
        d = validate_dest_dir(dest_dir, self.cfg)
        if os.path.normcase(str(d)) == os.path.normcase(os.path.dirname(src)):
            raise OpError("Source already in destination folder")
        if check_busy:
            why = cloud.busy_reason(src, self.cfg, self.sync_roots)
            if why:
                self._queue_retry(op_type, src, str(d), why, file_id)
                self._log(batch, op_type, src, str(d), "skipped", file_id, error=why)
                raise Skipped(why)
        d.mkdir(parents=True, exist_ok=True)
        new_name = f["name"]
        if rename and self.cfg.get("rename", {}).get("enabled") and f["client_id"]:
            from .classifier import build_filename
            cl = self.conn.execute("SELECT * FROM clients WHERE id=?", (f["client_id"],)).fetchone()
            new_name = build_filename(self.cfg, dict(cl) if cl else None, f["fy"], f["doc_type"], f["name"], f["pan"])
        dst = unique_path(d, new_name)
        op = self._log(batch, op_type, src, str(dst), "pending", file_id, note=note if new_name == f["name"] else f"renamed from {f['name']}")
        try:
            _move_no_overwrite(src, dst)
        except Skipped as e:
            self._finish(op, "skipped", str(e)); self._queue_retry(op_type, src, str(d), str(e), file_id)
            raise
        except Exception as e:  # noqa: BLE001
            self._finish(op, "failed", str(e))
            raise OpError(str(e)) from e
        with tx(self.conn):
            self.conn.execute("UPDATE files SET path=?, dir=?, name=?, status=?, mtime=? WHERE id=?",
                              (str(dst), str(d), dst.name, status_after, os.stat(dst).st_mtime, file_id))
            self._finish(op, "done")
            audit(self.conn, op_type, f"{src} -> {dst}")
        return str(dst)

    def move_many(self, file_ids, dest_for, batch=None, progress=None, op_type="organise") -> dict:
        batch = batch or new_batch("org")
        out = {"moved": 0, "skipped": 0, "failed": 0, "batch": batch, "errors": []}
        for i, fid in enumerate(file_ids):
            try:
                self.move(fid, dest_for(fid), batch, op_type=op_type)
                out["moved"] += 1
            except Skipped:
                out["skipped"] += 1
            except Exception as e:  # noqa: BLE001
                out["failed"] += 1
                out["errors"].append(str(e))
            if progress:
                progress("move", i + 1, len(file_ids), f"Moved {out['moved']}/{len(file_ids)}")
        return out

    # -- quarantine -----------------------------------------------------------
    def quarantine(self, file_id: int, reason="duplicate", group_id=None, batch=None) -> int:
        f = self._file(file_id)
        src = f["path"]
        batch = batch or new_batch("q")
        qroot = Path(self.cfg["quarantine_path"])
        day = datetime.date.today().isoformat()
        d = validate_dest_dir(qroot / day, self.cfg)
        why = cloud.busy_reason(src, self.cfg, self.sync_roots)
        if why:
            self._queue_retry("quarantine", src, str(d), why, file_id)
            self._log(batch, "quarantine", src, str(d), "skipped", file_id, error=why)
            raise Skipped(why)
        d.mkdir(parents=True, exist_ok=True)
        dst = unique_path(d, f"{file_id}_{f['name']}")
        op = self._log(batch, "quarantine", src, str(dst), "pending", file_id, note=reason)
        try:
            _move_no_overwrite(src, dst)
        except Exception as e:  # noqa: BLE001
            self._finish(op, "failed", str(e))
            raise OpError(str(e)) from e
        days = self.cfg["quarantine_days"]
        exp = (datetime.date.today() + datetime.timedelta(days=days)).isoformat()
        with tx(self.conn):
            qid = self.conn.execute("INSERT INTO quarantine(file_id,orig_path,q_path,size,sha256,expires,reason,group_id) VALUES(?,?,?,?,?,?,?,?)",
                                    (file_id, src, str(dst), f["size"], f["sha256"], exp, reason, group_id)).lastrowid
            self.conn.execute("UPDATE files SET path=?, dir=?, in_quarantine=1 WHERE id=?", (str(dst), str(d), file_id))
            self._finish(op, "done")
            audit(self.conn, "quarantine", f"{src} -> {dst} ({reason})")
        return qid

    def restore(self, qid: int, batch=None) -> str:
        q = self.conn.execute("SELECT * FROM quarantine WHERE id=? AND status='held'", (qid,)).fetchone()
        if not q:
            raise OpError("Item is not currently held in quarantine")
        if not os.path.exists(q["q_path"]):
            raise OpError(f"Quarantined file missing on disk: {q['q_path']}")
        orig = Path(q["orig_path"])
        d = validate_dest_dir(orig.parent, self.cfg)
        d.mkdir(parents=True, exist_ok=True)
        dst = unique_path(d, orig.name)
        batch = batch or new_batch("restore")
        op = self._log(batch, "restore", q["q_path"], str(dst), "pending", q["file_id"])
        try:
            _move_no_overwrite(q["q_path"], dst)
        except Exception as e:  # noqa: BLE001
            self._finish(op, "failed", str(e)); raise OpError(str(e)) from e
        with tx(self.conn):
            self.conn.execute("UPDATE quarantine SET status='restored' WHERE id=?", (qid,))
            self.conn.execute("UPDATE files SET path=?, dir=?, name=?, in_quarantine=0, deleted=0 WHERE id=?",
                              (str(dst), str(d), dst.name, q["file_id"]))
            self._finish(op, "done")
            audit(self.conn, "restore", f"{q['q_path']} -> {dst}")
        return str(dst)

    def purge(self, qid: int, approved: bool) -> None:
        """Permanent deletion. Requires explicit approval flag from a user-confirmed dialog."""
        if not approved:
            raise OpError("Permanent deletion requires explicit user approval")
        q = self.conn.execute("SELECT * FROM quarantine WHERE id=? AND status='held'", (qid,)).fetchone()
        if not q:
            raise OpError("Item is not currently held in quarantine")
        if os.path.exists(q["q_path"]):
            os.remove(q["q_path"])
        with tx(self.conn):
            self.conn.execute("UPDATE quarantine SET status='purged' WHERE id=?", (qid,))
            self.conn.execute("UPDATE files SET deleted=1 WHERE id=?", (q["file_id"],))
            self._log(new_batch("purge"), "purge", q["q_path"], None, "done", q["file_id"], note="user approved")
            audit(self.conn, "purge", f"{q['q_path']} (orig {q['orig_path']}) permanently deleted with user approval")

    def expired(self) -> list[dict]:
        today = datetime.date.today().isoformat()
        return [dict(r) for r in self.conn.execute("SELECT * FROM quarantine WHERE status='held' AND expires<=?", (today,))]

    # -- undo -----------------------------------------------------------------
    def undo_op(self, op_id: int, batch=None) -> str:
        o = self.conn.execute("SELECT * FROM ops_log WHERE id=?", (op_id,)).fetchone()
        if not o or o["status"] != "done" or o["undone"]:
            raise OpError("Operation cannot be undone (not completed, or already undone)")
        if o["op_type"] == "purge":
            raise OpError("Permanent deletions cannot be undone")
        cur, orig = o["dst"], o["src"]
        if not cur or not os.path.exists(cur):
            raise OpError(f"File no longer at {cur}")
        d = validate_dest_dir(Path(orig).parent, self.cfg)
        d.mkdir(parents=True, exist_ok=True)
        dst = unique_path(d, Path(orig).name)
        batch = batch or new_batch("undo")
        nid = self._log(batch, "undo", cur, str(dst), "pending", o["file_id"], undo_of=op_id)
        try:
            _move_no_overwrite(cur, dst)
        except Exception as e:  # noqa: BLE001
            self._finish(nid, "failed", str(e)); raise OpError(str(e)) from e
        with tx(self.conn):
            self.conn.execute("UPDATE ops_log SET undone=1 WHERE id=?", (op_id,))
            self.conn.execute("UPDATE files SET path=?, dir=?, name=?, in_quarantine=0, status=CASE WHEN status='organised' THEN 'ready' ELSE status END WHERE id=?",
                              (str(dst), str(d), dst.name, o["file_id"]))
            if o["op_type"] == "quarantine":
                self.conn.execute("UPDATE quarantine SET status='restored' WHERE q_path=? AND status='held'", (cur,))
            self._finish(nid, "done")
            audit(self.conn, "undo", f"op {op_id}: {cur} -> {dst}")
        return str(dst)

    def undo_batch(self, batch_id: str) -> dict:
        ops = self.conn.execute("SELECT id FROM ops_log WHERE batch_id=? AND status='done' AND undone=0 AND op_type IN "
                                "('move','organise','quarantine','restore','watcher-move','review-move') ORDER BY id DESC", (batch_id,)).fetchall()
        out = {"undone": 0, "failed": 0, "errors": []}
        nb = new_batch("undo")
        for r in ops:
            try:
                self.undo_op(r["id"], nb)
                out["undone"] += 1
            except Exception as e:  # noqa: BLE001
                out["failed"] += 1
                out["errors"].append(str(e))
        return out

    # -- retry / recovery -----------------------------------------------------
    def process_retries(self) -> dict:
        out = {"done": 0, "still_busy": 0, "failed": 0}
        rows = self.conn.execute("SELECT * FROM retry_queue WHERE status='pending'").fetchall()
        for r in rows:
            try:
                if r["op_type"] == "quarantine":
                    self.quarantine(r["file_id"], reason="retry")
                else:
                    self.move(r["file_id"], r["dst"], op_type=r["op_type"])
                self.conn.execute("UPDATE retry_queue SET status='done' WHERE id=?", (r["id"],)); out["done"] += 1
            except Skipped:
                self.conn.execute("UPDATE retry_queue SET attempts=attempts+1 WHERE id=?", (r["id"],)); out["still_busy"] += 1
            except Exception as e:  # noqa: BLE001
                self.conn.execute("UPDATE retry_queue SET status='failed', reason=? WHERE id=?", (str(e), r["id"])); out["failed"] += 1
        return out


def recover_pending(conn) -> int:
    """Reconcile operations interrupted by a crash/power loss: decide from the disk what really happened."""
    n = 0
    for o in conn.execute("SELECT * FROM ops_log WHERE status='pending'").fetchall():
        src_ok, dst_ok = os.path.exists(o["src"] or ""), os.path.exists(o["dst"] or "")
        if dst_ok and not src_ok:
            conn.execute("UPDATE ops_log SET status='done', note=COALESCE(note,'')||' [recovered]' WHERE id=?", (o["id"],))
            if o["file_id"]:
                conn.execute("UPDATE files SET path=?, dir=?, name=? WHERE id=?",
                             (o["dst"], os.path.dirname(o["dst"]), os.path.basename(o["dst"]), o["file_id"]))
        else:
            conn.execute("UPDATE ops_log SET status='failed', error='interrupted before completion' WHERE id=?", (o["id"],))
        n += 1
    return n
