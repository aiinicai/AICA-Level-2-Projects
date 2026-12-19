"""Multi-stage duplicate detection: exact -> versions -> content -> image -> Tally backups."""
from __future__ import annotations
import os, re, logging, itertools, threading
from collections import defaultdict
from . import hashing, patterns as P
from .db import connect, tx, jload, jdump

log = logging.getLogger("cafm.dup")
TEXT_EXT = {".pdf", ".docx", ".xlsx", ".xlsm", ".txt", ".csv", ".eml"}
OFFICE_EXT = {".docx", ".doc", ".xlsx", ".xlsm", ".xls"}
IMAGE_EXT = {".jpg", ".jpeg", ".png", ".bmp", ".tif", ".tiff", ".webp"}


def _noop(*a, **k): pass


# ---------------------------------------------------------------------------
def keep_score(row, dest_root: str) -> tuple:
    """Higher tuple = better file to keep. Prefer organised location, not Downloads/Temp, clean name, older."""
    p = os.path.normcase(row["path"])
    in_dest = 1 if p.startswith(os.path.normcase(os.path.abspath(dest_root))) else 0
    bad_loc = 1 if re.search(r"\\(downloads|temp|tmp|desktop)\\", p) else 0
    copyish = 1 if re.search(r"(copy|\(\d+\)|duplicate)", row["name"].lower()) else 0
    return (in_dest, -bad_loc, -copyish, -len(row["path"]), -(row["mtime"] or 0))


def _write_group(c, kind, members, score, note, keep_id=None):
    """members: list of (file_id, role, score)"""
    gid = c.execute("INSERT INTO dup_groups(kind,score,keep_file_id,note) VALUES(?,?,?,?)", (kind, score, keep_id, note)).lastrowid
    c.executemany("INSERT OR IGNORE INTO dup_members(group_id,file_id,role,score) VALUES(?,?,?,?)",
                  [(gid, f, r, s) for f, r, s in members])
    return gid


def _buckets(items, bits: int, t: int, max_bucket: int):
    """Pigeonhole LSH: hashes within hamming<=t share at least one of (t+1) exact chunks."""
    chunks = t + 1
    width = bits // chunks
    tables = [defaultdict(list) for _ in range(chunks)]
    for fid, h in items:
        for k in range(chunks):
            tables[k][(h >> (k * width)) & ((1 << width) - 1)].append((fid, h))
    seen = set()
    for tb in tables:
        for key, lst in tb.items():
            if len(lst) < 2 or len(lst) > max_bucket:
                continue
            for (a, ha), (b, hb) in itertools.combinations(lst, 2):
                if a == b or (a, b) in seen or (b, a) in seen:
                    continue
                seen.add((a, b))
                d = bin(ha ^ hb).count("1")
                if d <= t:
                    yield a, b, d


class _UF:
    def __init__(self): self.p = {}
    def find(self, x):
        self.p.setdefault(x, x)
        while self.p[x] != x:
            self.p[x] = self.p[self.p[x]]
            x = self.p[x]
        return x
    def union(self, a, b): self.p[self.find(a)] = self.find(b)
    def groups(self):
        g = defaultdict(list)
        for x in list(self.p):
            g[self.find(x)].append(x)
        return [v for v in g.values() if len(v) > 1]


def jaccard(a: str, b: str) -> float:
    def sh(t):
        w = re.findall(r"[a-z0-9]+", t.lower())[:5000]
        return {hash(tuple(w[i:i + 3])) for i in range(max(1, len(w) - 2))}
    A, B = sh(a), sh(b)
    return len(A & B) / len(A | B) if A and B else 0.0


# ---------------------------------------------------------------------------
class DuplicateEngine:
    def __init__(self, cfg, progress=None, cancel: threading.Event | None = None):
        self.cfg, self.progress = cfg, progress or _noop
        self.cancel = cancel or threading.Event()
        self.conn = connect(cfg["database_path"])
        self.dest = cfg["destination_root"]

    def run_all(self) -> dict:
        out = {}
        c = self.conn
        with tx(c):
            c.execute("DELETE FROM dup_groups")
            c.execute("UPDATE files SET dup_status=''")
        for name, fn in (("exact", self.exact), ("versions", self.versions), ("content", self.content),
                         ("images", self.images), ("tally", self.tally)):
            if self.cancel.is_set():
                break
            self.progress("dup", 0, 0, f"Detecting {name} duplicates")
            out[name] = fn()
        out["summary"] = summary(c)
        from .db import audit
        audit(c, "duplicate_scan", f"{out['summary']['duplicate_files']} duplicate files in {out['summary']['groups']} groups")
        return out

    # -- A. binary ---------------------------------------------------------
    def exact(self) -> int:
        c, cfg = self.conn, self.cfg
        cand = c.execute("""SELECT id,path,name,size,mtime,partial_hash,sha256 FROM files
            WHERE deleted=0 AND in_quarantine=0 AND size>0 AND partial_hash IS NOT NULL AND cloud_only=0 AND (size,partial_hash) IN
              (SELECT size,partial_hash FROM files WHERE deleted=0 AND in_quarantine=0 AND size>0 AND partial_hash IS NOT NULL
               GROUP BY size,partial_hash HAVING COUNT(*)>1)""").fetchall()
        need = [r for r in cand if not r["sha256"]]
        done = 0

        def fn(r):
            return hashing.full_sha256(r["path"])
        res = []

        def on(r, h, err):
            nonlocal done
            done += 1
            if h:
                res.append((h, r["id"]))
            if done % 50 == 0:
                self.progress("dup", done, len(need), f"Full hashing {done}/{len(need)}")
        hashing.parallel_map(fn, need, cfg["hashing"]["workers"], self.cancel, on)
        with tx(c):
            c.executemany("UPDATE files SET sha256=? WHERE id=?", res)
        rows = c.execute("""SELECT id,path,name,size,mtime,sha256 FROM files WHERE deleted=0 AND in_quarantine=0
                            AND sha256 IS NOT NULL AND size>0 AND sha256 IN
                            (SELECT sha256 FROM files WHERE sha256 IS NOT NULL AND deleted=0 AND in_quarantine=0
                             GROUP BY sha256 HAVING COUNT(*)>1)""").fetchall()
        groups = defaultdict(list)
        for r in rows:
            groups[r["sha256"]].append(r)
        n = 0
        with tx(c):
            for sha, lst in groups.items():
                keep = max(lst, key=lambda r: keep_score(r, self.dest))
                mem = [(r["id"], "keep" if r["id"] == keep["id"] else "duplicate", 1.0) for r in lst]
                _write_group(c, "exact", mem, 1.0, f"Identical SHA-256 ({lst[0]['size']:,} bytes)", keep["id"])
                n += 1
            c.execute("UPDATE files SET dup_status='original' WHERE id IN (SELECT file_id FROM dup_members WHERE role='keep')")
            c.execute("UPDATE files SET dup_status='duplicate' WHERE id IN (SELECT file_id FROM dup_members WHERE role='duplicate')")
        return n

    # -- C. Excel/Word versions -------------------------------------------
    def versions(self) -> int:
        c, cfg = self.conn, self.cfg
        rows = c.execute("""SELECT f.id,f.path,f.dir,f.name,f.ext,f.mtime,f.sha256,f.size FROM files f
            WHERE f.deleted=0 AND f.in_quarantine=0 AND f.ext IN ('.docx','.doc','.xlsx','.xlsm','.xls')
            AND f.id NOT IN (SELECT file_id FROM dup_members m JOIN dup_groups g ON g.id=m.group_id WHERE g.kind='exact' AND m.role='duplicate')""").fetchall()
        key = defaultdict(list)
        for r in rows:
            key[(r["dir"].lower(), os.path.splitext(r["ext"])[0] if r["ext"] != ".xlsm" else ".xlsx", P.name_key(r["name"]))].append(r)
        thr = cfg["duplicates"]["version_similarity"]
        n = 0
        with tx(c):
            for (d, ext, k), lst in key.items():
                if len(lst) < 2 or len(k) < 3:
                    continue
                latest = max(lst, key=lambda r: r["mtime"] or 0)
                ltxt = (c.execute("SELECT text FROM file_text WHERE file_id=?", (latest["id"],)).fetchone() or [None])[0]
                mem, scores = [], []
                for r in lst:
                    if r["id"] == latest["id"]:
                        mem.append((r["id"], "keep", 1.0)); continue
                    t = (c.execute("SELECT text FROM file_text WHERE file_id=?", (r["id"],)).fetchone() or [None])[0]
                    s = jaccard(ltxt, t) if (ltxt and t) else None
                    if s is not None and s < thr:
                        continue          # same name pattern but genuinely different content
                    mem.append((r["id"], "older", s if s is not None else 0.0))
                    scores.append(s)
                if len(mem) < 2:
                    continue
                known = [s for s in scores if s is not None]
                note = "Version family: latest by modified date recommended" + ("" if known else " (name-based; content not comparable)")
                _write_group(c, "version", mem, min(known) if known else 0.0, note, latest["id"])
                n += 1
        return n

    # -- B. content --------------------------------------------------------
    def content(self) -> int:
        c, cfg = self.conn, self.cfg
        d = cfg["duplicates"]
        in_ver = {r[0] for r in c.execute("SELECT file_id FROM dup_members m JOIN dup_groups g ON g.id=m.group_id WHERE g.kind IN ('version')")}
        in_exact_dup = {r[0] for r in c.execute("SELECT file_id FROM dup_members WHERE role='duplicate'")}
        rows = c.execute("SELECT id,path,name,size,mtime,sha256,text_hash,simhash FROM files WHERE deleted=0 AND in_quarantine=0 AND text_hash IS NOT NULL").fetchall()
        rows = [r for r in rows if r["id"] not in in_ver and r["id"] not in in_exact_dup]
        by_id = {r["id"]: r for r in rows}
        uf, pair_score = _UF(), {}
        by_text = defaultdict(list)
        for r in rows:
            by_text[r["text_hash"]].append(r["id"])
        for ids in by_text.values():
            ids = list({by_id[i]["sha256"] or i: i for i in ids}.values()) if len(ids) > 1 else ids
            for a, b in zip(ids, ids[1:]):
                if (by_id[a]["sha256"] or a) != (by_id[b]["sha256"] or b):
                    uf.union(a, b); pair_score[(a, b)] = 1.0
        t = max(0, min(16, int(round((1 - d["content_similarity"]) * 64))))
        items = [(r["id"], int(r["simhash"], 16)) for r in rows if r["simhash"]]
        cache = {}

        def txt(i):
            if i not in cache:
                cache[i] = (c.execute("SELECT text FROM file_text WHERE file_id=?", (i,)).fetchone() or [""])[0]
            return cache[i]
        for a, b, dist in _buckets(items, 64, t, d["max_bucket"]):
            if self.cancel.is_set():
                break
            if (by_id[a]["sha256"] and by_id[a]["sha256"] == by_id[b]["sha256"]):
                continue
            s = jaccard(txt(a), txt(b))
            if s >= d["content_similarity"] - 0.05:
                uf.union(a, b); pair_score[(a, b)] = s
        n = 0
        with tx(c):
            for ids in uf.groups():
                lst = [by_id[i] for i in ids]
                keep = max(lst, key=lambda r: keep_score(r, self.dest))
                sc = [s for (a, b), s in pair_score.items() if a in ids and b in ids]
                score = min(sc) if sc else 1.0
                mem = [(r["id"], "keep" if r["id"] == keep["id"] else "duplicate", score) for r in lst]
                _write_group(c, "content", mem, score, "Same text content, different file bytes (re-saved/compressed/metadata)", keep["id"])
                n += 1
            c.execute("UPDATE files SET dup_status='original' WHERE dup_status='' AND id IN (SELECT file_id FROM dup_members m JOIN dup_groups g ON g.id=m.group_id WHERE g.kind='content' AND m.role='keep')")
            c.execute("UPDATE files SET dup_status='duplicate' WHERE dup_status='' AND id IN (SELECT file_id FROM dup_members m JOIN dup_groups g ON g.id=m.group_id WHERE g.kind='content' AND m.role='duplicate')")
        return n

    # -- D. images ---------------------------------------------------------
    def images(self) -> int:
        c, cfg = self.conn, self.cfg
        d = cfg["duplicates"]
        rows = c.execute("SELECT id,path,name,size,mtime,sha256,phash FROM files WHERE deleted=0 AND in_quarantine=0 AND phash IS NOT NULL").fetchall()
        by_id = {r["id"]: r for r in rows}
        uf, best = _UF(), {}
        items = [(r["id"], int(r["phash"], 16)) for r in rows]
        for a, b, dist in _buckets(items, 64, d["image_hamming"], d["max_bucket"]):
            if by_id[a]["sha256"] and by_id[a]["sha256"] == by_id[b]["sha256"]:
                continue   # already an exact duplicate
            uf.union(a, b)
            best[(a, b)] = 1 - dist / 64
        n = 0
        with tx(c):
            for ids in uf.groups():
                lst = [by_id[i] for i in ids]
                keep = max(lst, key=lambda r: (keep_score(r, self.dest)[0], r["size"]))   # prefer organised, then highest quality
                sc = [s for (a, b), s in best.items() if a in ids and b in ids]
                score = min(sc) if sc else 1.0
                mem = [(r["id"], "keep" if r["id"] == keep["id"] else "duplicate", score) for r in lst]
                _write_group(c, "image", mem, score, "Visually similar (perceptual hash): resized/compressed/re-saved", keep["id"])
                n += 1
        return n

    # -- E. Tally ----------------------------------------------------------
    def tally(self) -> int:
        c = self.conn
        rows = c.execute("SELECT id,path,name,mtime,meta FROM files WHERE deleted=0 AND in_quarantine=0 AND meta LIKE '%\"tally\"%'").fetchall()
        groups = defaultdict(list)
        for r in rows:
            t = jload(r["meta"]).get("tally")
            if t:
                groups[(t["company"], t["fy"] or "unknown")].append((r, t))
        n = 0
        with tx(c):
            for (company, fy), lst in groups.items():
                valid = [x for x in lst if x[1]["valid"]]
                pool = valid or lst
                latest = max(pool, key=lambda x: (x[1]["date"] or "", x[0]["mtime"] or 0))
                mem = []
                for r, t in lst:
                    role = "keep" if r["id"] == latest[0]["id"] else ("invalid" if not t["valid"] else "older")
                    mem.append((r["id"], role, 1.0 if t["valid"] else 0.0))
                _write_group(c, "tally", mem, 1.0, f"Tally backups: {company} | FY {fy} | retain latest valid ({latest[1]['date']})",
                             latest[0]["id"])
                n += 1
        return n


def summary(conn) -> dict:
    r = conn.execute("SELECT COUNT(DISTINCT g.id), COUNT(*), COALESCE(SUM(f.size),0) FROM dup_groups g JOIN dup_members m ON m.group_id=g.id "
                     "JOIN files f ON f.id=m.file_id WHERE g.kind IN ('exact','content','image') AND m.role='duplicate'").fetchone()
    return {"groups": r[0], "duplicate_files": r[1], "recoverable_bytes": r[2]}
