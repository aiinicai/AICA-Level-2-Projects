"""Discover client folders and reconcile them with the Client Master.

Rules (from the specification):
 * a client record is NEVER deleted because its folder is missing;
 * a new folder and a missing folder are NOT assumed to be the same client - the pair is only reported
   as a "possible rename" for the user to confirm;
 * previously verified information is preserved.
"""
from __future__ import annotations

import os
import uuid
from dataclasses import dataclass, field
from pathlib import Path

from database.database_manager import Database, now_iso
from core.client_master import ClientMaster
from utils.security_utils import is_reparse_point
from utils.validation_utils import canonical_name

ST_OK = "OK"
ST_NEW = "New folder"
ST_MISSING = "Folder missing"
ST_PATH_CHANGED = "Path changed"
ST_POSSIBLE_RENAME = "Possible rename"
ST_DUPLICATE = "Duplicate record"
ST_UNVERIFIED = "Unverified"
ST_INACCESSIBLE = "Inaccessible path"


@dataclass
class ReconItem:
    client_id: int | None
    client_name: str
    previous_path: str
    current_path: str
    status: str
    discrepancy: str = ""
    action_taken: str = ""
    pending_action: str = ""


@dataclass
class ReconResult:
    run_id: str
    items: list[ReconItem] = field(default_factory=list)
    total_clients: int = 0
    root_available: bool = True

    def count(self, status: str) -> int:
        return sum(1 for i in self.items if i.status == status)

    @property
    def discrepancies(self) -> int:
        return sum(1 for i in self.items if i.status not in (ST_OK, ST_UNVERIFIED))


def discover_folders(root: Path, level: int = 1, excluded: list[str] | None = None) -> list[Path]:
    """Folders `level` levels below root (level 1 = immediate subfolders). Junctions/symlinks are skipped."""
    excluded_l = {e.lower() for e in (excluded or [])}
    result: list[Path] = []

    def walk(base: Path, depth: int):
        try:
            entries = sorted(os.scandir(base), key=lambda e: e.name.lower())
        except OSError:
            return
        for e in entries:
            try:
                if not e.is_dir(follow_symlinks=False):
                    continue
            except OSError:
                continue
            p = Path(e.path)
            if e.name.startswith((".", "$")) or e.name.lower() in excluded_l or is_reparse_point(p):
                continue
            if depth == level:
                result.append(p)
            else:
                walk(p, depth + 1)
    if root.exists():
        walk(root, 1)
    return result


class ClientIndex:
    def __init__(self, db: Database, master: ClientMaster | None = None):
        self.db = db
        self.master = master or ClientMaster(db)

    def reconcile(self, root: Path | str, level: int = 1, excluded: list[str] | None = None,
                  apply: bool = True) -> ReconResult:
        """Compare disk with the master. With apply=True: adds new folders as Unverified clients, marks
        missing/inaccessible paths, and updates a path only when the same folder name moved (unambiguous)."""
        run_id = uuid.uuid4().hex[:8]
        res = ReconResult(run_id=run_id)
        root = Path(root) if root else None
        clients = self.db.query("SELECT * FROM clients ORDER BY id")
        res.total_clients = len([c for c in clients if c["status"] == "Active"])

        if not root or not root.exists():
            res.root_available = False
            for c in clients:
                if c["status"] == "Active":
                    res.items.append(ReconItem(c["id"], c["folder_name"], c["folder_path"] or "", c["folder_path"] or "",
                                               ST_INACCESSIBLE, "Client master directory is not reachable",
                                               "No changes made", "Check the drive/network connection"))
                    if apply:
                        self.db.execute("UPDATE clients SET path_status='INACCESSIBLE' WHERE id=?", (c["id"],))
            self._log(res)
            return res

        folders = discover_folders(root, level, excluded)
        disk = {os.path.normcase(str(p)): p for p in folders}
        by_path = {os.path.normcase(c["folder_path"]): c for c in clients if c["folder_path"]}
        matched_ids: set[int] = set()
        new_folders: list[Path] = []

        for key, p in disk.items():
            c = by_path.get(key)
            if c is not None:
                matched_ids.add(c["id"])
                if apply and (c["path_status"] != "OK" or c["folder_name"] != p.name):
                    self.db.execute("UPDATE clients SET path_status='OK', folder_name=? WHERE id=?", (p.name, c["id"]))
                continue
            new_folders.append(p)

        # unmatched clients: path no longer exists (or never had one)
        missing = [c for c in clients if c["id"] not in matched_ids and c["status"] == "Active"]

        # unambiguous move: same folder name, exactly one candidate on each side
        for p in list(new_folders):
            same = [c for c in missing if canonical_name(c["folder_name"]) == canonical_name(p.name)]
            if len(same) == 1 and not Path(same[0]["folder_path"] or "?").exists():
                c = same[0]
                res.items.append(ReconItem(c["id"], c["folder_name"], c["folder_path"] or "", str(p), ST_PATH_CHANGED,
                                           "Folder with the same name found at a different path",
                                           "Path updated" if apply else "Would update path"))
                if apply:
                    self.master.update(c["id"], folder_path=str(p), path_status="OK")
                    self.db.audit("client_path_changed", "client", c["id"], old=c["folder_path"], new=str(p))
                matched_ids.add(c["id"])
                new_folders.remove(p)
                missing.remove(c)

        # remaining missing vs remaining new: report possible renames only (no automatic link)
        for c in missing:
            gone = c["folder_path"] and not Path(c["folder_path"]).exists()
            parent_ok = c["folder_path"] and Path(c["folder_path"]).parent.exists()
            if c["folder_path"] and not gone:
                # exists but is outside current discovery scope / excluded
                res.items.append(ReconItem(c["id"], c["folder_name"], c["folder_path"], c["folder_path"], ST_OK,
                                           "Outside the configured client root or discovery level", "None", ""))
                continue
            status = ST_MISSING if (parent_ok or not c["folder_path"]) else ST_INACCESSIBLE
            cands = [p.name for p in new_folders]
            pending = "Confirm whether this client was renamed" if cands else "Restore the folder or deactivate the client"
            disc = "Folder not found on disk"
            if cands:
                disc += f"; new folders found: {', '.join(cands[:5])}"
                status = ST_POSSIBLE_RENAME if len(cands) else status
            res.items.append(ReconItem(c["id"], c["folder_name"], c["folder_path"] or "", "", status, disc,
                                       "Record kept (never deleted)", pending))
            if apply:
                self.db.execute("UPDATE clients SET path_status='MISSING' WHERE id=?", (c["id"],))

        for p in new_folders:
            if apply:
                cid = self.master.add_client(p.name, str(p))
                self.db.audit("client_discovered", "client", cid, new=str(p))
            else:
                cid = None
            res.items.append(ReconItem(cid, p.name, "", str(p), ST_NEW, "New client folder discovered",
                                       "Added as Unverified client" if apply else "Would add as Unverified client",
                                       "Verify the client and add GSTIN/PAN"))

        # duplicates and unverified
        for a, b, why in self.master.find_duplicates():
            ca, cb = self.master.get(a), self.master.get(b)
            res.items.append(ReconItem(b, cb["folder_name"], ca["folder_path"] or "", cb["folder_path"] or "",
                                       ST_DUPLICATE, f"{why}: same as {ca['folder_name']} ({ca['client_code']})",
                                       "None", "Merge or deactivate one record"))
        reported = {i.client_id for i in res.items}
        for c in self.db.query("SELECT * FROM clients WHERE status='Active' AND verification_status!='Verified'"):
            if c["id"] in reported:
                continue
            res.items.append(ReconItem(c["id"], c["folder_name"], c["folder_path"] or "", c["folder_path"] or "",
                                       ST_UNVERIFIED, "Client not verified", "None", "Verify the client"))
        for c in clients:
            if c["id"] in matched_ids and c["status"] == "Active" and not any(
                    i.client_id == c["id"] for i in res.items):
                res.items.append(ReconItem(c["id"], c["folder_name"], c["folder_path"] or "", c["folder_path"] or "",
                                           ST_OK, "", "None", ""))
        if apply:
            ts = now_iso()
            self.db.execute("UPDATE clients SET last_reconciled=? WHERE status='Active'", (ts,))
            res.total_clients = int(self.db.one("SELECT COUNT(*) c FROM clients WHERE status='Active'")["c"])
        self._log(res)
        return res

    def confirm_rename(self, client_id: int, new_path: Path | str) -> None:
        """User-confirmed link between a missing client and a newly discovered folder.
        The auto-created 'new' client record for that folder (if it has no data) is deactivated."""
        new_path = str(new_path)
        dup = self.db.one("SELECT * FROM clients WHERE folder_path=? AND id!=?", (new_path, client_id))
        if dup is not None:
            self.master.update(dup["id"], status="Inactive", notes=(dup["notes"] or "") + " Merged into " + str(client_id))
            self.db.execute("UPDATE clients SET folder_path=NULL WHERE id=?", (dup["id"],))
        self.master.update(client_id, folder_path=new_path, folder_name=Path(new_path).name, path_status="OK")
        self.db.audit("client_rename_confirmed", "client", client_id, new=new_path)

    def _log(self, res: ReconResult) -> None:
        ts = now_iso()
        for i in res.items:
            if i.status in (ST_OK,) and not i.discrepancy:
                continue
            self.db.execute(
                "INSERT INTO reconciliation_log(run_id,client_id,client_name,previous_path,current_path,status,discrepancy,"
                "action_taken,pending_action,created_at) VALUES(?,?,?,?,?,?,?,?,?,?)",
                (res.run_id, i.client_id, i.client_name, i.previous_path, i.current_path, i.status, i.discrepancy,
                 i.action_taken, i.pending_action, ts))
