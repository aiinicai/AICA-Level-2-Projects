"""Crash recovery and undo. Never overwrites files."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from core.file_mover import claim_no_overwrite, keep_aside
from core.filename_generator import variant
from core.errors import ST_UNDONE
from database.database_manager import Database, now_iso
from utils.security_utils import sha256_file

TERMINAL = ("COMPLETED", "FAILED", "RECOVERED", "UNDONE")


@dataclass
class RecoveryReport:
    examined: int = 0
    completed: int = 0
    rolled_back: int = 0
    needs_attention: list[str] = field(default_factory=list)


@dataclass
class UndoResult:
    ok: bool
    journal_id: int
    restored_to: str = ""
    reason: str = ""


class RecoveryEngine:
    def __init__(self, db: Database):
        self.db = db

    def _set(self, jid: int, state: str, detail: str) -> None:
        self.db.execute("UPDATE journal SET state=?, updated_at=?, detail=? WHERE id=?", (state, now_iso(), detail, jid))

    def pending(self) -> list:
        return self.db.query(f"SELECT * FROM journal WHERE state NOT IN ({','.join('?' * len(TERMINAL))}) ORDER BY id", TERMINAL)

    def recover(self) -> RecoveryReport:
        """Resolve every journal entry left unfinished by a crash, based on what is on disk."""
        rep = RecoveryReport()
        for j in self.pending():
            rep.examined += 1
            src, dst = Path(j["src_path"]), Path(j["dest_path"])
            tmp = Path(j["tmp_path"]) if j["tmp_path"] else None
            h = j["sha256"]
            src_ok = src.exists()
            dst_ok = dst.exists() and _hash(dst) == h
            tmp_ok = bool(tmp and tmp.exists())
            if dst_ok and src_ok:
                if _hash(src) == h:
                    keep_aside(src)   # destination verified identical -> finish the move, original kept
                    self._set(j["id"], "COMPLETED", "Recovered: destination verified, original kept aside")
                    rep.completed += 1
                else:
                    self._set(j["id"], "RECOVERED", "Source changed since the move began; both files kept")
                    rep.needs_attention.append(str(src))
                if tmp_ok:
                    keep_aside(tmp)
            elif dst_ok and not src_ok:
                if tmp_ok:
                    keep_aside(tmp)
                self._set(j["id"], "COMPLETED", "Recovered: move had finished")
                rep.completed += 1
            elif src_ok:
                if tmp_ok:
                    keep_aside(tmp)
                self._set(j["id"], "RECOVERED", "Rolled back: original left in place")
                rep.rolled_back += 1
            else:
                # neither source nor verified destination - maybe only the temp copy survived
                if tmp_ok and _hash(tmp) == h:
                    try:
                        claim_no_overwrite(tmp, src)
                        self._set(j["id"], "RECOVERED", "Restored original from verified temporary copy")
                        rep.rolled_back += 1
                        continue
                    except OSError:
                        pass
                self._set(j["id"], "FAILED", "File not found at source or destination")
                rep.needs_attention.append(str(src))
        if rep.examined:
            self.db.audit("recovery", "journal", "", new=rep.__dict__)
        return rep

    # ---- undo ------------------------------------------------------------
    def undo(self, journal_id: int, reason: str = "user request") -> UndoResult:
        j = self.db.one("SELECT * FROM journal WHERE id=?", (journal_id,))
        if j is None:
            return UndoResult(False, journal_id, reason="Journal entry not found")
        if j["state"] != "COMPLETED":
            return UndoResult(False, journal_id, reason=f"Cannot undo an operation in state {j['state']}")
        dst, src = Path(j["dest_path"]), Path(j["src_path"])
        if not dst.exists():
            return UndoResult(False, journal_id, reason="Filed document no longer exists at its destination")
        if _hash(dst) != j["sha256"]:
            return UndoResult(False, journal_id, reason="Filed document was modified or replaced after filing; not undone")
        src.parent.mkdir(parents=True, exist_ok=True)
        target = src
        n = 1
        while True:
            try:
                claim_no_overwrite(dst, target) if _same_drive(dst, target) else _copy_back(dst, target, j["sha256"])
                break
            except FileExistsError:
                n += 1
                if n > 99:
                    return UndoResult(False, journal_id, reason="Original location is occupied")
                target = src.parent / variant(src.name, n) if n > 2 else src.parent / f"{src.stem}_restored{src.suffix}"
        self._set(journal_id, "UNDONE", f"Undone ({reason}); restored to {target}")
        if j["file_record_id"]:
            self.db.execute("UPDATE file_records SET status=?, remarks=COALESCE(remarks,'')||? WHERE id=?",
                            (ST_UNDONE, f" | Undone {now_iso()}", j["file_record_id"]))
        self.db.audit("undo", "journal", journal_id, old=str(dst), new=str(target), detail=reason)
        return UndoResult(True, journal_id, str(target))

    def undo_record(self, file_record_id: int) -> list[UndoResult]:
        """Undo every completed step of one file (move, then the rename before it), newest first, so the file
        returns to the download folder under its original name. Stops at the first step that cannot be undone."""
        rows = self.db.query("SELECT id FROM journal WHERE file_record_id=? AND state='COMPLETED' ORDER BY id DESC",
                             (file_record_id,))
        out = []
        for r in rows:
            u = self.undo(r["id"], f"file record {file_record_id} undo")
            out.append(u)
            if not u.ok:
                break
        return out

    def undo_batch(self, batch_id: str) -> list[UndoResult]:
        rows = self.db.query("SELECT id FROM journal WHERE batch_id=? AND state='COMPLETED' ORDER BY id DESC", (batch_id,))
        return [self.undo(r["id"], f"batch {batch_id} undo") for r in rows]

    def last_batch_id(self) -> str | None:
        r = self.db.one("SELECT batch_id FROM journal WHERE state='COMPLETED' AND batch_id!='' ORDER BY id DESC LIMIT 1")
        return r["batch_id"] if r else None


def _hash(p: Path) -> str | None:
    try:
        return sha256_file(p)
    except OSError:
        return None


def _same_drive(a: Path, b: Path) -> bool:
    from utils.security_utils import same_volume
    return same_volume(a, b.parent)


def _copy_back(src: Path, dst: Path, h: str) -> None:
    import shutil
    import uuid
    tmp = dst.parent / f".tjc_restore_{uuid.uuid4().hex[:10]}{dst.suffix}"
    with open(src, "rb") as fi, open(tmp, "xb") as fo:
        shutil.copyfileobj(fi, fo)
        fo.flush()
        os.fsync(fo.fileno())
    if sha256_file(tmp) != h:
        keep_aside(tmp)
        raise OSError("Integrity check failed while restoring")
    try:
        claim_no_overwrite(tmp, dst)
    except FileExistsError:
        keep_aside(tmp)
        raise
    keep_aside(src)
