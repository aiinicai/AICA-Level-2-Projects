"""Incremental, resumable, cancellable scanner: walk -> partial hash -> extract+classify."""
from __future__ import annotations
import os, fnmatch, time, logging, threading
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor, wait, FIRST_COMPLETED
from . import hashing, cloud
from .db import connect, tx, jdump, jload, now
from .extract import extract_file
from .classifier import Classifier

log = logging.getLogger("cafm.scan")


def _work(path: str, cfg: dict, extract: bool) -> dict:
    return extract_file(path, cfg, extract)


def is_excluded(cfg, root_path: str, name: str, is_dir: bool) -> bool:
    ex = cfg["exclusions"]
    if is_dir:
        if any(name.lower() == d.lower() for d in ex["dir_names"]):
            return True
        q = os.path.normcase(os.path.abspath(cfg["quarantine_path"]))
        if os.path.normcase(os.path.abspath(root_path)) == q:
            return True
    else:
        if any(fnmatch.fnmatch(name.lower(), g.lower()) for g in ex["file_globs"]):
            return True
    low = root_path.lower()
    return any(s.lower() in low for s in ex["path_contains"] if s)


def walk(cfg, root: str, cancel: threading.Event | None = None):
    stack = [root]
    while stack:
        if cancel is not None and cancel.is_set():
            return
        d = stack.pop()
        try:
            it = os.scandir(d)
        except OSError as e:
            log.warning("cannot read %s: %s", d, e)
            continue
        with it:
            for e in it:
                try:
                    if e.is_dir(follow_symlinks=False):
                        if not is_excluded(cfg, e.path, e.name, True):
                            stack.append(e.path)
                    elif e.is_file(follow_symlinks=False):
                        if is_excluded(cfg, e.path, e.name, False):
                            continue
                        st = e.stat()
                        yield (e.path, e.name, st.st_size, st.st_mtime, st.st_ctime, getattr(st, "st_file_attributes", 0))
                except OSError as ex:
                    log.warning("skip %s: %s", e.path, ex)


def decide_status(cfg, res, path: str) -> str:
    thr = cfg["classification"]["auto_move_threshold"]
    if res.client_id and res.doc_type and res.suggested_dest and res.confidence >= thr:
        try:
            if os.path.normcase(os.path.abspath(os.path.dirname(path))) == os.path.normcase(os.path.abspath(res.suggested_dest)):
                return "organised"
        except Exception:
            pass
        return "ready"
    if res.client_id or res.doc_type:
        return "review"
    return "unclassified"


class Scanner:
    def __init__(self, cfg, progress=None, cancel: threading.Event | None = None):
        self.cfg = cfg
        self.progress = progress or (lambda *a, **k: None)
        self.cancel = cancel or threading.Event()
        self.conn = connect(cfg["database_path"])

    # ---- public ----------------------------------------------------------
    def run(self, roots: list[str], extract: bool | None = None) -> dict:
        extract = self.cfg["scan"]["extract_content"] if extract is None else extract
        stats = {"new": 0, "changed": 0, "removed": 0, "seen": 0, "processed": 0, "errors": 0, "cancelled": False}
        scan_id = self.conn.execute("INSERT INTO scans(root,started,status) VALUES(?,?, 'running')",
                                    ("; ".join(roots), now())).lastrowid
        try:
            for r in roots:
                if self.cancel.is_set():
                    break
                self._ingest(r, stats)
            if not self.cancel.is_set():
                self._hash_stage(stats)
            if not self.cancel.is_set():
                self._process_stage(stats, extract)
        except Exception as e:  # noqa: BLE001
            log.exception("scan failed")
            stats["error"] = str(e)
        stats["cancelled"] = self.cancel.is_set()
        status = "cancelled" if stats["cancelled"] else ("failed" if stats.get("error") else "complete")
        self.conn.execute("UPDATE scans SET finished=?, status=?, total=?, processed=?, new_count=?, changed=?, removed=?, note=? WHERE id=?",
                          (now(), status, stats["seen"], stats["processed"], stats["new"], stats["changed"],
                           stats["removed"], stats.get("error"), scan_id))
        from .db import audit
        audit(self.conn, "scan", f"{status}: {stats['seen']} files, {stats['new']} new, {stats['changed']} changed, {stats['removed']} removed, {stats['processed']} analysed")
        self.progress("done", 1, 1, f"Scan {status}")
        return stats

    # ---- stage 0: discover ----------------------------------------------
    def _ingest(self, root: str, stats: dict):
        root = os.path.abspath(root)
        c = self.conn
        self.progress("walk", 0, 0, f"Indexing {root}")
        existing = {}
        for r in c.execute("SELECT id,path,size,mtime,stage,deleted FROM files WHERE substr(path,1,?)=? AND in_quarantine=0",
                           (len(root), root)):
            existing[r["path"]] = (r["id"], r["size"], r["mtime"], r["stage"], r["deleted"])
        seen = set()
        batch = []
        completed = True

        def flush():
            if not batch:
                return
            with tx(c):
                for kind, args in batch:
                    if kind == "ins":
                        c.execute("INSERT OR IGNORE INTO files(path,dir,name,ext,size,mtime,ctime,cloud_only,stage,status,scanned_at) "
                                  "VALUES(?,?,?,?,?,?,?,?,?, 'new', ?)", args)
                    elif kind == "upd":
                        c.execute("UPDATE files SET size=?,mtime=?,ctime=?,cloud_only=?,stage=?,deleted=0,status='new',"
                                  "partial_hash=NULL,sha256=NULL,phash=NULL,simhash=NULL,text_hash=NULL,text_len=0,"
                                  "dup_status='',error=NULL,scanned_at=? WHERE id=?", args)
                    elif kind == "undel":
                        c.execute("UPDATE files SET deleted=0 WHERE id=?", args)
            batch.clear()
        for path, name, size, mtime, ctime, attrs in walk(self.cfg, root, self.cancel):
            seen.add(path)
            stats["seen"] += 1
            cloud_only = 1 if cloud.is_cloud_placeholder(attrs) else 0
            ex = existing.get(path)
            if ex is None:
                stats["new"] += 1
                ext = os.path.splitext(name)[1].lower()
                batch.append(("ins", (path, os.path.dirname(path), name, ext, size, mtime, ctime, cloud_only,
                                      0, now())))
            elif ex[1] != size or abs((ex[2] or 0) - mtime) > 0.01:
                stats["changed"] += 1
                batch.append(("upd", (size, mtime, ctime, cloud_only, 0, now(), ex[0])))
            elif ex[4]:
                batch.append(("undel", (ex[0],)))
            if len(batch) >= 1000:
                flush()
                self.progress("walk", stats["seen"], 0, f"{stats['seen']:,} files found")
        if self.cancel.is_set():
            completed = False
        flush()
        if completed:
            gone = [v[0] for p, v in existing.items() if p not in seen and not v[4]]
            if gone:
                with tx(c):
                    c.executemany("UPDATE files SET deleted=1 WHERE id=?", [(i,) for i in gone])
                stats["removed"] += len(gone)

    # ---- stage 1: partial hashes ---------------------------------------
    def _hash_stage(self, stats):
        c = self.conn
        rows = c.execute("SELECT id,path,size,cloud_only FROM files WHERE stage=0 AND deleted=0 AND in_quarantine=0").fetchall()
        total = len(rows)
        n = self.cfg["hashing"]["partial_bytes"]
        done = 0
        todo = [r for r in rows if not r["cloud_only"]]
        cloud_ids = [(r["id"],) for r in rows if r["cloud_only"]]
        results = []

        def fn(r):
            return hashing.partial_hash(r["path"], r["size"], n) if r["size"] > 0 else "empty"

        def flush():
            if results:
                with tx(c):
                    c.executemany("UPDATE files SET partial_hash=?, stage=1 WHERE id=?", results)
                results.clear()

        def on(r, h, err):
            nonlocal done
            done += 1
            if err:
                results.append((None, r["id"]))
                c.execute("UPDATE files SET error=? WHERE id=?", (f"hash: {err}", r["id"]))
            else:
                results.append((h, r["id"]))
            if len(results) >= 500:
                flush()
            if done % 200 == 0:
                self.progress("hash", done, total, f"Hashing {done:,}/{total:,}")
        hashing.parallel_map(fn, todo, self.cfg["hashing"]["workers"], self.cancel, on)
        flush()
        if cloud_ids:
            with tx(c):
                c.executemany("UPDATE files SET stage=1 WHERE id=?", cloud_ids)
        self.progress("hash", total, total, "Hashing complete")

    # ---- stage 2: extract + classify -----------------------------------
    def _process_stage(self, stats, extract: bool):
        c = self.conn
        rows = c.execute("SELECT id,path,name,ext,cloud_only FROM files WHERE stage=1 AND deleted=0 AND in_quarantine=0").fetchall()
        total = len(rows)
        if not total:
            return
        clf = Classifier(c, self.cfg)
        plain = dict(self.cfg)
        workers = hashing.cpu_workers(self.cfg["scan"]["workers"])
        use_proc = self.cfg["scan"]["use_processes"]
        done = 0
        pending = {}
        it = iter(rows)
        ex = None
        try:
            ex = ProcessPoolExecutor(max_workers=workers) if use_proc else ThreadPoolExecutor(max_workers=workers)
        except Exception:  # noqa: BLE001
            ex = ThreadPoolExecutor(max_workers=workers)
        commit_every = self.cfg["scan"]["batch_size"]
        c.execute("BEGIN IMMEDIATE")
        try:
            def submit():
                while len(pending) < workers * 3 and not self.cancel.is_set():
                    try:
                        r = next(it)
                    except StopIteration:
                        return
                    do_extract = extract and not r["cloud_only"]
                    try:
                        pending[ex.submit(_work, r["path"], plain, do_extract)] = r
                    except Exception:  # noqa: BLE001  (pool broke) -> fall back to inline
                        pending[_done_future(_work(r["path"], plain, do_extract))] = r
            submit()
            while pending:
                finished, _ = wait(list(pending), timeout=1.0, return_when=FIRST_COMPLETED)
                for fut in finished:
                    r = pending.pop(fut)
                    try:
                        res = fut.result()
                    except Exception as e:  # noqa: BLE001
                        res = {"text": "", "meta": {}, "flags": [], "pwd": 0, "is_scanned": 0, "ocr_conf": None,
                               "error": f"worker: {e}", "text_hash": None, "simhash": None, "phash": None}
                    try:
                        self._apply(clf, r, res)
                    except Exception as e:  # noqa: BLE001
                        log.exception("apply failed for %s", r["path"])
                        c.execute("UPDATE files SET stage=2, error=? WHERE id=?", (f"apply: {e}", r["id"]))
                        stats["errors"] += 1
                    done += 1
                    stats["processed"] += 1
                    if done % commit_every == 0:
                        c.execute("COMMIT"); c.execute("BEGIN IMMEDIATE")
                    if done % 25 == 0 or done == total:
                        self.progress("classify", done, total, f"Analysing {done:,}/{total:,}")
                if self.cancel.is_set():
                    for f in list(pending):
                        f.cancel()
                    if all(f.done() or f.cancel() for f in list(pending)):
                        pending.clear()
                    break
                submit()
        finally:
            c.execute("COMMIT")
            ex.shutdown(wait=False, cancel_futures=True)

    def _apply(self, clf: Classifier, r, res: dict):
        c, cfg = self.conn, self.cfg
        cr = clf.classify(r["path"], res["text"], res["meta"], res["ocr_conf"], bool(res["is_scanned"]), bool(res["pwd"]))
        status = decide_status(cfg, cr, r["path"])
        if any(f in ("double_extension", "executable_in_downloads", "suspicious_extension") for f in res["flags"]):
            status = "unclassified"
        meta = dict(res["meta"])
        from .tally import tally_info
        ti = tally_info(r["path"], r["name"], r["ext"], cfg, meta)
        if ti:
            meta["tally"] = ti
            status = "unclassified"      # Tally backups are managed in the Duplicate Finder, not the review queue
            cr.reasons.append("Tally backup (see Duplicate Finder)")
        c.execute(
            "UPDATE files SET stage=2, client_id=?, fy=?, ay=?, doc_type=?, confidence=?, conf_detail=?, pan=?, gstin=?, cin=?, "
            "ocr_conf=?, is_scanned=?, pwd=?, sec_flags=?, meta=?, status=?, classified_by=?, suggested_dest=?, reason=?, "
            "text_hash=?, simhash=?, phash=?, text_len=?, error=?, scanned_at=? WHERE id=?",
            (cr.client_id, cr.fy, cr.ay, cr.doc_type, cr.confidence,
             jdump({"client": cr.client_why, "client_conf": cr.client_conf, "doc_conf": cr.doc_conf, "fy_conf": cr.fy_conf}),
             cr.pan, cr.gstin, cr.cin, res["ocr_conf"], res["is_scanned"], res["pwd"], ",".join(res["flags"]),
             jdump(meta), status, cr.by, cr.suggested_dest, cr.uncertainty, res["text_hash"], res["simhash"],
             res["phash"], len(res["text"] or ""), res["error"], now(), r["id"]))
        _store_text(c, r["id"], res["text"])
        if status == "review":
            c.execute("INSERT INTO review_queue(file_id,suggested_client_id,fy,doc_type,confidence,dest,reason) VALUES(?,?,?,?,?,?,?) "
                      "ON CONFLICT(file_id) DO UPDATE SET suggested_client_id=excluded.suggested_client_id, fy=excluded.fy,"
                      "doc_type=excluded.doc_type, confidence=excluded.confidence, dest=excluded.dest, reason=excluded.reason, status='pending'",
                      (r["id"], cr.client_id, cr.fy, cr.doc_type, cr.confidence, cr.suggested_dest, cr.uncertainty))
        else:
            c.execute("DELETE FROM review_queue WHERE file_id=? AND status='pending'", (r["id"],))


def _done_future(v):
    from concurrent.futures import Future
    f = Future()
    f.set_result(v)
    return f


def _store_text(c, file_id: int, text: str | None) -> None:
    """Keep everything the classifier saw (already limited to scan.text_chars), so re-classifying gives the same answer."""
    if text:
        c.execute("INSERT OR REPLACE INTO file_text(file_id,text) VALUES(?,?)", (file_id, text))
    else:
        c.execute("DELETE FROM file_text WHERE file_id=?", (file_id,))


def _reread_incomplete(c, cfg, rows, progress, cancel) -> tuple[dict, set]:
    """Older versions did not store short texts and cut long ones. Read those files once more.
    Returns ({file_id: text}, {file ids that could not be read: their classification must be left alone})."""
    todo = [r for r in rows if len(r["body"] or "") < (r["text_len"] or 0)]
    fresh, skip = {}, {r["id"] for r in todo}
    for i, r in enumerate(todo):
        if cancel is not None and cancel.is_set():
            break
        if progress:
            progress("classify", i, len(todo), f"Reading text again {i + 1:,}/{len(todo):,}")
        if r["cloud_only"] or not os.path.exists(r["path"]):
            continue
        res = extract_file(r["path"], dict(cfg), True)
        if not res["text"]:
            continue
        with tx(c):
            _store_text(c, r["id"], res["text"])
            c.execute("UPDATE files SET text_len=? WHERE id=?", (len(res["text"]), r["id"]))
        fresh[r["id"]] = res["text"]
        skip.discard(r["id"])
    return fresh, skip


def reclassify_all(cfg, progress=None, cancel=None, only_unlocked=True) -> int:
    """Re-run classification from stored text (files are re-read only if their stored text is incomplete). Honors manual corrections."""
    conn = connect(cfg["database_path"])
    clf = Classifier(conn, cfg)
    q = "SELECT f.*, t.text AS body FROM files f LEFT JOIN file_text t ON t.file_id=f.id WHERE f.deleted=0 AND f.stage=2 AND f.in_quarantine=0"
    if only_unlocked:
        q += " AND f.status NOT IN ('manual','organised')"
    rows = conn.execute(q).fetchall()
    n = 0
    c = conn
    fresh, skip = _reread_incomplete(c, cfg, rows, progress, cancel)
    c.execute("BEGIN IMMEDIATE")
    for i, r in enumerate(rows):
        if cancel is not None and cancel.is_set():
            break
        if r["id"] in skip:
            continue
        meta = jload(r["meta"])
        cr = clf.classify(r["path"], fresh.get(r["id"], r["body"]) or "", meta, r["ocr_conf"], bool(r["is_scanned"]), bool(r["pwd"]))
        status = decide_status(cfg, cr, r["path"])
        if r["sec_flags"] and any(f in r["sec_flags"] for f in ("double_extension", "executable_in_downloads", "suspicious_extension")):
            status = "unclassified"
        if meta.get("tally"):
            status = "unclassified"      # same rule as during a scan
            cr.reasons.append("Tally backup (see Duplicate Finder)")
        c.execute("UPDATE files SET client_id=?,fy=?,ay=?,doc_type=?,confidence=?,pan=?,gstin=?,cin=?,status=?,classified_by=?,"
                  "suggested_dest=?,reason=? WHERE id=?",
                  (cr.client_id, cr.fy, cr.ay, cr.doc_type, cr.confidence, cr.pan, cr.gstin, cr.cin, status, cr.by,
                   cr.suggested_dest, cr.uncertainty, r["id"]))
        if status == "review":
            c.execute("INSERT INTO review_queue(file_id,suggested_client_id,fy,doc_type,confidence,dest,reason) VALUES(?,?,?,?,?,?,?) "
                      "ON CONFLICT(file_id) DO UPDATE SET suggested_client_id=excluded.suggested_client_id, fy=excluded.fy,"
                      "doc_type=excluded.doc_type, confidence=excluded.confidence, dest=excluded.dest, reason=excluded.reason "
                      "WHERE review_queue.status='pending'",
                      (r["id"], cr.client_id, cr.fy, cr.doc_type, cr.confidence, cr.suggested_dest, cr.uncertainty))
        else:
            c.execute("DELETE FROM review_queue WHERE file_id=? AND status='pending'", (r["id"],))
        n += 1
        if n % 500 == 0:
            c.execute("COMMIT"); c.execute("BEGIN IMMEDIATE")
            if progress:
                progress("classify", n, len(rows), f"Re-classifying {n:,}/{len(rows):,}")
    c.execute("COMMIT")
    conn.close()
    return n
