"""OECD Pillar Two library: curated catalogue, SHA-256 change detection, local SQLite index.

New guidance NEVER changes the computation rules automatically. Rules live in rules.py only.
The catalogue URLs point at the OECD global minimum tax hub; edit an item's URL (or import a
file by hand) if the OECD site blocks automated downloads or moves a document.
"""
from __future__ import annotations

import datetime
import hashlib
import os
import shutil
import sqlite3

HUB = "https://www.oecd.org/en/topics/sub-issues/global-minimum-tax.html"

CATALOGUE = [
    # (key, title, category, published, url)
    ("model-rules", "Global Anti-Base Erosion Model Rules (Pillar Two)", "Model Rules", "2021-12", HUB),
    ("commentary", "Commentary to the Global Anti-Base Erosion Model Rules (Pillar Two)", "Commentary", "2022-03", HUB),
    ("examples", "Illustrative Examples on the GloBE Model Rules", "Examples", "2022-03", HUB),
    ("ag-2023-02", "Administrative Guidance on the GloBE Model Rules (February 2023)", "Administrative Guidance", "2023-02", HUB),
    ("ag-2023-07", "Administrative Guidance on the GloBE Model Rules (July 2023)", "Administrative Guidance", "2023-07", HUB),
    ("ag-2023-12", "Administrative Guidance (December 2023) - safe harbours and penalty relief", "Administrative Guidance", "2023-12", HUB),
    ("ag-2024-06", "Administrative Guidance on the GloBE Model Rules (June 2024)", "Administrative Guidance", "2024-06", HUB),
    ("ag-2025-01", "Administrative Guidance on the GloBE Model Rules (January 2025)", "Administrative Guidance", "2025-01", HUB),
    ("gir", "GloBE Information Return (GIR)", "GIR", "2023-07", HUB),
    ("gir-xml", "GIR XML Schema and User Guide", "GIR", "2024", HUB),
    ("sh-transitional", "Transitional CbCR Safe Harbour (Dec 2022 and later guidance)", "Safe harbours", "2022-12", HUB),
    ("sh-qdmtt", "Qualified Domestic Minimum Top-up Tax Safe Harbour", "Safe harbours", "2023-12", HUB),
    ("tax-certainty", "Tax Certainty for the GloBE Rules", "Other", "2023", HUB),
]


def default_root():
    return os.path.join(os.path.expanduser("~"), ".sss_dmtt", "oecd_library")


class Library:
    def __init__(self, root: str | None = None):
        self.root = root or default_root()
        self.files = os.path.join(self.root, "files")
        os.makedirs(self.files, exist_ok=True)
        self.db = os.path.join(self.root, "library.db")
        self._init()

    def _con(self):
        con = sqlite3.connect(self.db)
        con.row_factory = sqlite3.Row
        return con

    def _init(self):
        with self._con() as c:
            c.execute("""CREATE TABLE IF NOT EXISTS items(
                key TEXT PRIMARY KEY, title TEXT, category TEXT, published TEXT, url TEXT,
                sha256 TEXT, local_path TEXT, status TEXT DEFAULT 'Not downloaded', reviewed INTEGER DEFAULT 0,
                last_checked TEXT, message TEXT DEFAULT '')""")
            for key, title, cat, pub, url in CATALOGUE:
                c.execute("INSERT OR IGNORE INTO items(key,title,category,published,url) VALUES(?,?,?,?,?)", (key, title, cat, pub, url))

    # ---- queries
    def items(self, search: str = "", category: str = "", status: str = ""):
        q, a = "SELECT * FROM items WHERE 1=1", []
        if search:
            q += " AND (title LIKE ? OR category LIKE ? OR message LIKE ?)"
            a += [f"%{search}%"] * 3
        if category and category != "All":
            q += " AND category=?"
            a.append(category)
        if status and status != "All":
            q += " AND status=?"
            a.append(status)
        with self._con() as c:
            return [dict(r) for r in c.execute(q + " ORDER BY published DESC, title", a)]

    def categories(self):
        return sorted({c for _, _, c, _, _ in CATALOGUE})

    # ---- actions
    def mark_reviewed(self, key, value=True):
        with self._con() as c:
            c.execute("UPDATE items SET reviewed=? WHERE key=?", (1 if value else 0, key))

    def set_url(self, key, url):
        with self._con() as c:
            c.execute("UPDATE items SET url=? WHERE key=?", (url, key))

    def _store(self, key, data: bytes, ext: str):
        sha = hashlib.sha256(data).hexdigest()
        with self._con() as c:
            row = c.execute("SELECT sha256 FROM items WHERE key=?", (key,)).fetchone()
            old = row["sha256"] if row else None
            status = "New" if not old else ("Updated" if old != sha else "Unchanged")
            path = os.path.join(self.files, f"{key}{ext}")
            if status != "Unchanged":
                with open(path, "wb") as f:
                    f.write(data)
                c.execute("UPDATE items SET sha256=?, local_path=?, reviewed=0 WHERE key=?", (sha, path, key))
            c.execute("UPDATE items SET status=?, last_checked=?, message='' WHERE key=?",
                      (status, datetime.datetime.now().isoformat(timespec="seconds"), key))
        return status

    def check_for_updates(self, progress=None, timeout=25):
        """Download each item; return a list of (key, status, message). One failure never stops the rest."""
        import requests
        out = []
        for it in self.items():
            try:
                r = requests.get(it["url"], timeout=timeout, headers={"User-Agent": "Mozilla/5.0 DMTT-Suite"})
                if r.status_code != 200:
                    raise RuntimeError(f"HTTP {r.status_code} - site may block automated downloads; use manual import")
                ct = r.headers.get("content-type", "")
                ext = ".pdf" if "pdf" in ct else ".html"
                status = self._store(it["key"], r.content, ext)
                out.append((it["key"], status, ""))
            except Exception as ex:  # noqa: BLE001
                msg = str(ex)[:200]
                with self._con() as c:
                    c.execute("UPDATE items SET status='Failed', message=?, last_checked=? WHERE key=?",
                              (msg, datetime.datetime.now().isoformat(timespec="seconds"), it["key"]))
                out.append((it["key"], "Failed", msg))
            if progress:
                progress(it["title"], out[-1][1])
        return out

    def manual_import(self, key, src_path):
        ext = os.path.splitext(src_path)[1] or ".pdf"
        with open(src_path, "rb") as f:
            data = f.read()
        return self._store(key, data, ext)

    def open_path(self, key):
        with self._con() as c:
            row = c.execute("SELECT local_path FROM items WHERE key=?", (key,)).fetchone()
        return row["local_path"] if row and row["local_path"] and os.path.exists(row["local_path"]) else None
