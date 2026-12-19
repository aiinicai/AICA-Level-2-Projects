"""Applying classification results: auto-organise, review queue resolution, single-file pipeline (watcher)."""
from __future__ import annotations
import os, time, logging
from pathlib import Path
from . import hashing
from .classifier import Classifier, destination_dir, learn_from_correction
from .db import connect, tx, audit, jdump
from .extract import extract_file
from .fileops import FileOps, OpError, Skipped, new_batch
from .scanner import decide_status

log = logging.getLogger("cafm.route")


def organise_ready(conn, cfg, progress=None, ids=None) -> dict:
    ops = FileOps(conn, cfg)
    q = "SELECT id, suggested_dest FROM files WHERE status='ready' AND dup_status<>'duplicate' AND deleted=0 AND in_quarantine=0 AND suggested_dest IS NOT NULL"
    rows = conn.execute(q).fetchall()
    if ids is not None:
        s = set(ids); rows = [r for r in rows if r["id"] in s]
    dest = {r["id"]: r["suggested_dest"] for r in rows}
    res = ops.move_many(list(dest), lambda i: dest[i], progress=progress, op_type="organise")
    audit(conn, "organise", f"batch {res['batch']}: {res['moved']} moved, {res['skipped']} deferred, {res['failed']} failed")
    return res


def resolve_review(conn, cfg, review_id: int, client_id: int | None, fy: str | None, doc_type: str | None,
                   move: bool = True, learn: bool = True) -> str | None:
    """User correction: update file, learn rule, optionally move to the computed destination."""
    r = conn.execute("SELECT * FROM review_queue WHERE id=?", (review_id,)).fetchone()
    if not r:
        raise OpError("Review item not found")
    f = conn.execute("SELECT * FROM files WHERE id=?", (r["file_id"],)).fetchone()
    cl = conn.execute("SELECT * FROM clients WHERE id=?", (client_id,)).fetchone() if client_id else None
    dest = None
    if cl and doc_type:
        d = destination_dir(cfg, dict(cl), fy, doc_type)
        dest = str(d) if d else None
    with tx(conn):
        conn.execute("UPDATE files SET client_id=?, fy=?, doc_type=?, status='manual', classified_by='user', "
                     "suggested_dest=?, confidence=1.0, reason='' WHERE id=?", (client_id, fy, doc_type, dest, f["id"]))
        conn.execute("UPDATE review_queue SET status='resolved', resolved_at=CURRENT_TIMESTAMP, suggested_client_id=?, fy=?, doc_type=?, dest=? WHERE id=?",
                     (client_id, fy, doc_type, dest, review_id))
        audit(conn, "review_resolved", f"{f['path']} -> client={client_id} fy={fy} doc={doc_type}")
    if learn and (client_id or doc_type):
        learn_from_correction(conn, f["name"], client_id, doc_type, fy)
    if move and dest:
        ops = FileOps(conn, cfg)
        try:
            new = ops.move(f["id"], dest, op_type="review-move", status_after="organised")
            return new
        except Skipped:
            return None
    return None


def skip_review(conn, review_id: int):
    conn.execute("UPDATE review_queue SET status='skipped', resolved_at=CURRENT_TIMESTAMP WHERE id=?", (review_id,))


def find_exact_duplicate(conn, file_row) -> dict | None:
    """Return another live file with identical bytes (computes full hashes only for same-size/partial candidates)."""
    cands = conn.execute("SELECT * FROM files WHERE id<>? AND size=? AND partial_hash=? AND deleted=0 AND in_quarantine=0",
                         (file_row["id"], file_row["size"], file_row["partial_hash"])).fetchall()
    if not cands:
        return None
    mine = file_row["sha256"] or hashing.full_sha256(file_row["path"])
    conn.execute("UPDATE files SET sha256=? WHERE id=?", (mine, file_row["id"]))
    for c in cands:
        if not os.path.exists(c["path"]):
            continue
        h = c["sha256"] or hashing.full_sha256(c["path"])
        conn.execute("UPDATE files SET sha256=? WHERE id=?", (h, c["id"]))
        if h == mine:
            return dict(c)
    return None


def wait_until_stable(path: str, stable_seconds: float, timeout: float = 600) -> bool:
    """True when size+mtime have been unchanged for stable_seconds and the file can be opened."""
    start, last, since = time.time(), None, time.time()
    while time.time() - start < timeout:
        try:
            st = os.stat(path)
        except OSError:
            return False
        sig = (st.st_size, st.st_mtime)
        if sig != last:
            last, since = sig, time.time()
        elif time.time() - since >= stable_seconds:
            try:
                with open(path, "rb"):
                    return True
            except OSError:
                since = time.time()
        time.sleep(0.5)
    return False


def process_new_file(cfg, path: str, conn=None, clf: Classifier | None = None) -> dict:
    """Downloads-watcher pipeline for one file: index -> extract -> classify -> dup check -> route."""
    own = conn is None
    conn = conn or connect(cfg["database_path"])
    out = {"path": path, "action": "", "detail": ""}
    try:
        st = os.stat(path)
        name = os.path.basename(path)
        ext = os.path.splitext(name)[1].lower()
        pre = conn.execute("SELECT id FROM files WHERE path=?", (path,)).fetchone()
        if pre:
            conn.execute("DELETE FROM files WHERE id=?", (pre[0],))
        fid = conn.execute("INSERT INTO files(path,dir,name,ext,size,mtime,ctime,stage,status,scanned_at) VALUES(?,?,?,?,?,?,?,1,'new',datetime('now'))",
                           (path, os.path.dirname(path), name, ext, st.st_size, st.st_mtime, st.st_ctime)).lastrowid
        ph = hashing.partial_hash(path, st.st_size, cfg["hashing"]["partial_bytes"]) if st.st_size else "empty"
        conn.execute("UPDATE files SET partial_hash=? WHERE id=?", (ph, fid))
        res = extract_file(path, dict(cfg), True)
        clf = clf or Classifier(conn, cfg)
        from .scanner import Scanner
        sc = Scanner.__new__(Scanner)
        sc.cfg, sc.conn = cfg, conn
        row = {"id": fid, "path": path, "name": name, "ext": ext}
        Scanner._apply(sc, clf, row, res)
        f = conn.execute("SELECT * FROM files WHERE id=?", (fid,)).fetchone()
        flags = (f["sec_flags"] or "")
        dup = find_exact_duplicate(conn, f) if st.st_size else None
        reason = None
        if any(x in flags for x in ("double_extension", "executable_in_downloads", "suspicious_extension")):
            reason = f"security warning: {flags}"
        elif dup:
            reason = f"exact duplicate of {dup['path']}"
        if reason:
            conn.execute("UPDATE files SET status='review', reason=? WHERE id=?", (reason, fid))
            conn.execute("INSERT INTO review_queue(file_id,suggested_client_id,fy,doc_type,confidence,dest,reason) VALUES(?,?,?,?,?,?,?) "
                         "ON CONFLICT(file_id) DO UPDATE SET reason=excluded.reason, status='pending'",
                         (fid, f["client_id"], f["fy"], f["doc_type"], f["confidence"], f["suggested_dest"], reason))
            out.update(action="review", detail=reason)
        elif f["status"] == "ready" and cfg["watcher"]["auto_move"]:
            try:
                new = FileOps(conn, cfg).move(fid, f["suggested_dest"], op_type="watcher-move")
                out.update(action="moved", detail=new)
            except Skipped as e:
                out.update(action="deferred", detail=str(e))
            except OpError as e:
                conn.execute("UPDATE files SET status='review', reason=? WHERE id=?", (str(e), fid))
                out.update(action="review", detail=str(e))
        else:
            if f["status"] in ("unclassified", "new"):
                conn.execute("UPDATE files SET status='review', reason=COALESCE(NULLIF(reason,''),'could not classify') WHERE id=?", (fid,))
                conn.execute("INSERT INTO review_queue(file_id,suggested_client_id,fy,doc_type,confidence,dest,reason) VALUES(?,?,?,?,?,?,?) "
                             "ON CONFLICT(file_id) DO UPDATE SET status='pending'",
                             (fid, f["client_id"], f["fy"], f["doc_type"], f["confidence"], f["suggested_dest"], f["reason"] or "could not classify"))
            out.update(action="review", detail=f["reason"] or "needs review")
        out["file_id"] = fid
    except Exception as e:  # noqa: BLE001
        log.exception("process_new_file failed %s", path)
        out.update(action="error", detail=str(e))
    finally:
        if own:
            conn.close()
    return out
