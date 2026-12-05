"""Journaled, collision-safe, integrity-verified file movement.

Journal states: PLANNED -> (COPIED) -> CLAIMED -> COMPLETED, or FAILED / RECOVERED / UNDONE.
 * Same volume: the source is renamed straight onto the final name. On Windows os.rename refuses to
   overwrite; elsewhere a hard link (which also refuses) + unlink is used. So an existing file can never
   be overwritten, even if another process creates it at the same moment.
 * Different volume: copy to a hidden temporary file beside the destination, fsync, verify SHA-256,
   claim the final name without overwrite, verify again, and only then remove the source.
"""
from __future__ import annotations

import os
import shutil
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from core.filename_generator import variant
from database.database_manager import Database, now_iso
from utils.security_utils import has_reparse_in_chain, is_within, same_volume, sha256_file

MAX_VARIANTS = 99
LONG_PATH_LIMIT = 250


class SimulatedCrash(Exception):
    """Raised by tests through the fault hook to emulate a crash at a given stage."""


@dataclass
class MoveResult:
    ok: bool
    dest: Path | None = None
    journal_id: int | None = None
    error_code: str = ""
    detail: str = ""
    renamed_for_conflict: bool = False


def _long(p: Path) -> str:
    s = os.path.abspath(str(p))
    if os.name == "nt" and len(s) >= LONG_PATH_LIMIT and not s.startswith("\\\\?\\"):
        return "\\\\?\\UNC\\" + s[2:] if s.startswith("\\\\") else "\\\\?\\" + s
    return s


def claim_no_overwrite(src: Path, dst: Path) -> None:
    """Atomically give `src` the name `dst`; raise FileExistsError if dst exists."""
    if os.name == "nt":
        os.rename(_long(src), _long(dst))       # never replaces on Windows
    else:
        os.link(src, dst)                       # fails if dst exists
        os.unlink(src)                          # removes only the old name; the data stays under dst


KEPT_DIR = "TJC KEPT FILES"


def keep_aside(p: Path) -> Path | None:
    """TJC SmartFiling never deletes a file. A file that would otherwise have been removed (the original left behind
    after a verified copy to another drive, or an unusable temporary copy) is renamed into a 'TJC KEPT FILES' folder
    next to it - a rename on the same drive, so nothing is lost. Returns the new path (None if it no longer exists)."""
    p = Path(p)
    if not os.path.lexists(_long(p)):
        return None
    folder = p.parent / KEPT_DIR
    os.makedirs(_long(folder), exist_ok=True)
    target = folder / p.name
    n = 1
    while True:
        try:
            claim_no_overwrite(p, target)
            return target
        except FileExistsError:
            n += 1
            if n > MAX_VARIANTS:
                raise
            target = folder / variant(p.name, n)


class FileMover:
    def __init__(self, db: Database, fault: Callable[[str], None] | None = None):
        self.db = db
        self.fault = fault or (lambda stage: None)

    def _j(self, jid: int, state: str, **kw) -> None:
        sets = {"state": state, "updated_at": now_iso(), **kw}
        self.db.update("journal", jid, **sets)

    def move(self, src: Path, dest_dir: Path, filename: str, allowed_root: Path, batch_id: str = "",
             file_record_id: int | None = None, expected_hash: str | None = None,
             force_copy: bool = False) -> MoveResult:
        src, dest_dir = Path(src), Path(dest_dir)
        # ---- safety checks before anything is journaled ----
        if not is_within(dest_dir, allowed_root):
            return MoveResult(False, error_code="E013", detail="Destination outside the approved client directory")
        if not dest_dir.is_dir():
            return MoveResult(False, error_code="E007", detail="Destination folder does not exist")
        if has_reparse_in_chain(dest_dir, allowed_root):
            return MoveResult(False, error_code="E013", detail="Destination passes through a link/junction")
        if not src.is_file():
            return MoveResult(False, error_code="E012", detail="Source file no longer exists")
        try:
            with open(src, "rb+"):
                pass  # verifies we can open for write (not locked by a downloader)
            src_hash = sha256_file(src)
        except PermissionError:
            return MoveResult(False, error_code="E010", detail="Source file is locked or read-only")
        except OSError as e:
            return MoveResult(False, error_code="E010", detail=str(e)[:120])
        if expected_hash and src_hash != expected_hash:
            return MoveResult(False, error_code="E014", detail="File changed after it was analysed")

        # ---- choose a free name (final claim is still atomic) ----
        target = dest_dir / filename
        n = 1
        while target.exists():
            n += 1
            if n > MAX_VARIANTS:
                return MoveResult(False, error_code="E009", detail="No free filename variant")
            target = dest_dir / variant(filename, n)

        now = now_iso()
        jid = self.db.insert("journal", batch_id=batch_id, file_record_id=file_record_id, src_path=str(src),
                             tmp_path=None, dest_path=str(target), sha256=src_hash, state="PLANNED",
                             created_at=now, updated_at=now)
        self.fault("planned")
        try:
            if same_volume(src, dest_dir) and not force_copy:
                for attempt in range(MAX_VARIANTS):
                    try:
                        claim_no_overwrite(src, target)
                        break
                    except FileExistsError:
                        n += 1
                        target = dest_dir / variant(filename, n)
                        self._j(jid, "PLANNED", dest_path=str(target))
                else:
                    self._j(jid, "FAILED", detail="E009 no free filename")
                    return MoveResult(False, journal_id=jid, error_code="E009", detail="No free filename variant")
                self._j(jid, "CLAIMED", dest_path=str(target))
                self.fault("claimed")
                if sha256_file(target) != src_hash:
                    # should be impossible for a rename; put it back
                    claim_no_overwrite(target, src)
                    self._j(jid, "FAILED", detail="E012 integrity mismatch after rename")
                    return MoveResult(False, journal_id=jid, error_code="E012", detail="Integrity check failed")
            else:
                tmp = dest_dir / f".tjc_partial_{uuid.uuid4().hex[:12]}{src.suffix}"
                self._j(jid, "PLANNED", tmp_path=str(tmp))
                with open(src, "rb") as fi, open(_long(tmp), "xb") as fo:
                    shutil.copyfileobj(fi, fo, 1024 * 1024)
                    fo.flush()
                    os.fsync(fo.fileno())
                shutil.copystat(src, _long(tmp))
                self._j(jid, "COPIED")
                self.fault("copied")
                if sha256_file(tmp) != src_hash:
                    keep_aside(tmp)
                    self._j(jid, "FAILED", detail="E012 copy integrity mismatch")
                    return MoveResult(False, journal_id=jid, error_code="E012", detail="Copy integrity check failed")
                for attempt in range(MAX_VARIANTS):
                    try:
                        claim_no_overwrite(tmp, target)
                        break
                    except FileExistsError:
                        n += 1
                        target = dest_dir / variant(filename, n)
                else:
                    keep_aside(tmp)
                    self._j(jid, "FAILED", detail="E009 no free filename")
                    return MoveResult(False, journal_id=jid, error_code="E009", detail="No free filename variant")
                self._j(jid, "CLAIMED", dest_path=str(target))
                self.fault("claimed")
                if sha256_file(target) != src_hash:
                    self._j(jid, "FAILED", detail="E012 destination integrity mismatch; source kept")
                    return MoveResult(False, journal_id=jid, error_code="E012", detail="Destination integrity check failed")
                kept = keep_aside(src)    # verified copy is in place; the original is kept, never deleted
                self._j(jid, "CLAIMED", detail=f"Original kept at {kept}")
            self._j(jid, "COMPLETED")
            self.fault("completed")
            return MoveResult(True, target, jid, renamed_for_conflict=(n > 1))
        except SimulatedCrash:
            raise
        except PermissionError as e:
            self._j(jid, "FAILED", detail=f"E010 {e.__class__.__name__}")
            return MoveResult(False, journal_id=jid, error_code="E010", detail="Permission denied during move")
        except OSError as e:
            self._j(jid, "FAILED", detail=f"E012 {str(e)[:150]}")
            return MoveResult(False, journal_id=jid, error_code="E012", detail=str(e)[:150])
