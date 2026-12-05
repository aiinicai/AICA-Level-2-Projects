"""Build the client index automatically from the client master directory - no manual steps.

1. Reconcile: every client folder becomes a client record (existing records are never deleted).
2. If no sample folder structure was given, the best organised client folder is picked and the office folder
   structure is learned from it.
3. For every client not scanned before (or all, with rescan=True), read the client's own identity documents and
   record GSTIN / PAN / bank accounts that are reliably the client's (see identity_scanner).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from core.client_index import ClientIndex
from core.client_master import ClientMaster
from core.document_reader import DocumentReader
from core.identity_scanner import scan_client_folder
from database.database_manager import Database


@dataclass
class BuildResult:
    clients: int = 0
    new_clients: int = 0
    scanned: int = 0
    identifiers_accepted: int = 0
    suggestions: int = 0
    verified_clients: int = 0
    template_folder: str = ""       # set when the folder structure was learned automatically in this run
    template_result: dict | None = None
    template_dropped: str = ""      # a structure learned from program-made folders that was forgotten
    discrepancies: list[str] = field(default_factory=list)


def build_index(db: Database, settings: dict, reader: DocumentReader, progress=None, rescan: bool = False,
                cancel=None) -> BuildResult:
    progress = progress or (lambda i, n, m: None)
    res = BuildResult()
    root = settings.get("client_root") or ""
    if not root or not Path(root).is_dir():
        res.discrepancies.append("Client master directory is not set or not reachable")
        return res
    progress(0, 0, "Reading client folders…")
    master = ClientMaster(db)
    recon = ClientIndex(db, master).reconcile(root, int(settings.get("client_discovery_level", 1)),
                                              settings.get("excluded_folders"), apply=True)
    res.new_clients = recon.count("New folder")
    res.discrepancies = [f"{i.client_name}: {i.status}" for i in recon.items
                         if i.status in ("Possible rename", "Folder missing", "Inaccessible path", "Duplicate record")]
    from core.structure_learning import app_made_dirs, learn_and_apply, learn_structure, pick_template_folder
    from core.structure_learning import structure_quality
    made = app_made_dirs(db)
    tpl = settings.get("structure_template") or ""
    from utils.security_utils import is_within
    if tpl and Path(tpl).is_dir() and is_within(Path(tpl), Path(root)):
        # The structure was learned from a client folder. If that folder's structure turns out to be only folders
        # the program created itself (e.g. by an earlier run), it is not the office's structure: forget it.
        if structure_quality(learn_structure(Path(tpl), ignore=made))[1] == 0:
            from database.database_manager import reset_user_rules
            reset_user_rules("folder_rules.json")
            for k in ("structure_template", "structure_learned"):
                db.set_setting(k, "" if k == "structure_template" else False)
            settings = dict(settings, structure_template="", structure_learned=False)
            res.discrepancies.append(f"Folder structure learned from {Path(tpl).name} was dropped: its folders were "
                                     "created by TJC SmartFiling itself")
            res.template_dropped = tpl
    if not settings.get("structure_template") and not settings.get("structure_learned"):
        progress(0, 0, "Finding the best organised client folder to learn the folder structure from…")
        folders = [r["folder_path"] for r in db.query(
            "SELECT folder_path FROM clients WHERE status='Active' AND path_status='OK' AND folder_path IS NOT NULL "
            "ORDER BY folder_name COLLATE NOCASE")]
        best, _ = pick_template_folder(folders, ignore=made)
        if best is not None:
            learned = learn_and_apply(db, best)
            if learned["suggested_templates"]:
                db.set_setting("structure_learned", True)
                res.template_folder, res.template_result = str(best), learned
    sql = "SELECT id, folder_name FROM clients WHERE status='Active' AND path_status='OK'"
    if not rescan:
        sql += " AND identity_scanned_at IS NULL"
    todo = db.query(sql + " ORDER BY folder_name COLLATE NOCASE")
    for n, c in enumerate(todo, start=1):
        if cancel is not None and cancel.is_set():
            break
        progress(n, len(todo), f"Learning client {n}/{len(todo)}: {c['folder_name']}")
        r = scan_client_folder(master, c["id"], reader)
        res.scanned += 1
        res.identifiers_accepted += r["accepted"]
        res.suggestions += r["suggested"]
    res.clients = master.count()
    res.verified_clients = int(db.one("SELECT COUNT(*) c FROM clients WHERE status='Active' AND verification_status='Verified'")["c"])
    db.audit("index_built", "clients", "", new={k: v for k, v in res.__dict__.items() if k != "template_result"})
    return res
