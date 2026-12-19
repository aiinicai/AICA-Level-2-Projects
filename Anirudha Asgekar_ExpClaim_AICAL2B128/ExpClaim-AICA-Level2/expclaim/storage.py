"""Local file store, backup and retention flags.

Files are kept byte-for-byte unchanged, copied to files/<yyyy>/<mm>/<sha256><ext>.
The SHA-256 name means the same file uploaded twice is caught as a duplicate.
"""
import hashlib
import mimetypes
import shutil
import sqlite3
from datetime import date, datetime
from pathlib import Path

from .config import RETENTION_YEARS
from .util import now_iso


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def store_file(con, files_dir: Path, data: bytes, original_name: str, kind: str,
               doc_date: str | None = None) -> tuple[int, bool]:
    """Store a file once. Returns (attachment_id, is_duplicate)."""
    digest = sha256_bytes(data)
    row = con.execute("SELECT id FROM attachments WHERE sha256=?", (digest,)).fetchone()
    if row:
        return row["id"], True
    when = date.fromisoformat(doc_date) if doc_date else date.today()
    ext = Path(original_name or "").suffix.lower()[:10]
    rel = Path(f"{when.year:04d}") / f"{when.month:02d}" / f"{digest}{ext}"
    target = files_dir / rel
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)
    mime = mimetypes.guess_type(original_name or "")[0] or "application/octet-stream"
    cur = con.execute(
        "INSERT INTO attachments (sha256, stored_path, original_name, mime, kind, size, doc_date, uploaded_at) "
        "VALUES (?,?,?,?,?,?,?,?)",
        (digest, rel.as_posix(), original_name, mime, kind, len(data), doc_date, now_iso()))
    con.commit()
    return cur.lastrowid, False


def backup(db_path: Path, data_root: Path, dest_parent: Path) -> Path:
    """Copy the data folder to dest_parent/ExpClaim-backup-<timestamp>.

    The database is copied with SQLite's online backup API so the copy is consistent.
    """
    dest_parent = Path(dest_parent).expanduser()
    if not dest_parent.is_dir():
        raise ValueError(f"Backup folder does not exist: {dest_parent}")
    if dest_parent.resolve().is_relative_to(data_root.resolve()):
        raise ValueError("Backup folder must be outside the data folder.")
    dest = dest_parent / f"ExpClaim-backup-{datetime.now():%Y%m%d-%H%M%S}"
    shutil.copytree(data_root, dest, ignore=shutil.ignore_patterns(db_path.name, db_path.name + "-*", ".session_key"))
    src = sqlite3.connect(db_path)
    dst = sqlite3.connect(dest / db_path.name)
    with dst:
        src.backup(dst)
    src.close()
    dst.close()
    return dest


def retention_cutoff(today: date | None = None) -> str:
    t = today or date.today()
    try:
        return t.replace(year=t.year - RETENTION_YEARS).isoformat()
    except ValueError:                       # 29 Feb
        return t.replace(year=t.year - RETENTION_YEARS, day=28).isoformat()


def retention_review(con, today: date | None = None) -> dict:
    """Items older than the retention period. Flagged for review only; nothing is deleted."""
    cutoff = retention_cutoff(today)
    txns = con.execute("SELECT id, txn_date, narration, amount FROM transactions WHERE txn_date < ? "
                       "ORDER BY txn_date", (cutoff,)).fetchall()
    files = con.execute("SELECT id, original_name, kind, COALESCE(doc_date, substr(uploaded_at,1,10)) AS d "
                        "FROM attachments WHERE COALESCE(doc_date, substr(uploaded_at,1,10)) < ? ORDER BY d",
                        (cutoff,)).fetchall()
    return {"cutoff": cutoff, "transactions": txns, "files": files}
