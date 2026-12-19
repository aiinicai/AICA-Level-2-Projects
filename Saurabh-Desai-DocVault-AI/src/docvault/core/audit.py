"""Module A – read-only Document Audit.

No source file or folder is created, modified, renamed or deleted in Audit Mode. Files are
opened for reading only; all results are written to the local database.
"""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path

from ..util import current_user, now_iso
from .audit_log import log_event, record_exception
from .categories import UNCLASSIFIED
from .hashing import OperationCancelled
from .pathsafe import validate_source_folder
from .pipeline import FINDING_LABELS, ProcessOptions, process_file, refresh_duplicate_groups
from .scanner import options_from_settings, scan_folder


@dataclass
class AuditOptions:
    include_subfolders: bool = True
    extract_content: bool = True
    ocr: bool = True
    duplicates: bool = True
    classify: bool = True
    detect_fy: bool = True
    identify_client: bool = True
    full_text_index: bool = False
    checklist: bool = True


def add_finding(db, session_id, finding_type, details="", document_id=None, path=None) -> None:
    sev = FINDING_LABELS.get(finding_type, ("", "review"))[1]
    db.execute("INSERT INTO audit_findings(session_id, document_id, path, finding_type, severity, details, created_at) "
               "VALUES (?,?,?,?,?,?,?)", (session_id, document_id, path, finding_type, sev, details, now_iso()))


def run_audit(ctx, source: str | Path, options: AuditOptions | None = None, cancel=None, progress=None) -> dict:
    options = options or AuditOptions()
    db = ctx.db
    src = validate_source_folder(source, ctx.paths.root, ctx.protected_paths(), sandbox=ctx.paths.samples)
    started = now_iso()
    cur = db.execute("INSERT INTO audit_sessions(source_folder, options, started_at, status, user) VALUES (?,?,?,?,?)",
                     (str(src), json.dumps(asdict(options)), started, "running", current_user()))
    sid = cur.lastrowid
    log_event(db, "audit_started", f"session {sid}", None, str(src), details=json.dumps(asdict(options)))

    def prog(i, n, msg):
        if progress:
            progress(i, n, msg)

    status = "completed"
    stats = {"session_id": sid, "source": str(src), "files": 0, "total_size": 0, "duplicates": 0, "findings": 0,
             "new": 0, "modified": 0, "missing": 0, "classified": 0, "unclassified": 0, "review": 0}
    try:
        prog(0, 0, "Scanning folder structure (read-only)…")
        scan_opts = options_from_settings(ctx.settings, recursive=options.include_subfolders)
        # never scan application-managed folders (the demo sample sandbox is the only exception)
        managed = [d for d in ctx.paths.managed_dirs() if d not in (ctx.paths.root, ctx.paths.samples)]
        scan_opts.excluded_paths += managed + ctx.protected_paths()
        scan = scan_folder(src, scan_opts, cancel, progress)
        if scan.cancelled:
            raise OperationCancelled()
        for path, msg in scan.errors:
            add_finding(db, sid, "folder_inaccessible", msg, path=path)
        for path in scan.empty_folders:
            add_finding(db, sid, "empty_folder", "Folder contains no files or sub-folders", path=path)
        for path in scan.links_skipped:
            add_finding(db, sid, "link_skipped", "Symbolic links, junctions and shortcuts are not followed", path=path)
        popts = ProcessOptions(extract_content=options.extract_content, ocr=options.ocr, classify=options.classify,
                               detect_fy=options.detect_fy, identify_client=options.identify_client,
                               index_text=options.full_text_index and bool(options.extract_content))
        matcher = ctx.client_matcher()
        n = len(scan.files)
        seen_ids = set()
        for i, sf in enumerate(scan.files, 1):
            if cancel is not None and cancel.is_set():
                raise OperationCancelled()
            prog(i - 1, n, f"Processing {sf.relative_path}")
            try:
                out = process_file(ctx, sf, popts, sid, cancel, matcher)
            except OperationCancelled:
                raise
            except Exception as exc:  # isolate per-file failures
                add_finding(db, sid, "unreadable_file", f"Unexpected processing error: {type(exc).__name__}: {exc}",
                            path=str(sf.path))
                record_exception(db, "audit", f"Processing failed for {sf.name}", str(sf.path), repr(exc))
                continue
            seen_ids.add(out.document_id)
            stats["new"] += out.is_new
            stats["modified"] += out.modified
            for ftype, details in out.findings:
                add_finding(db, sid, ftype, details, out.document_id, str(sf.path))
        stats["files"] = n
        stats["total_size"] = scan.total_size
        # previously indexed files under this root that were not found now
        for r in db.query("SELECT id, current_path FROM documents WHERE status='active' AND root_folder=?", (str(src),)):
            if r["id"] not in seen_ids and not Path(r["current_path"]).exists():
                db.execute("UPDATE documents SET status='missing' WHERE id=?", (r["id"],))
                db.execute("INSERT INTO document_versions(document_id, path, event, detected_at) VALUES (?,?,?,?)",
                           (r["id"], r["current_path"], "not_found", now_iso()))
                add_finding(db, sid, "missing_since_last_audit",
                            "File was indexed earlier but is no longer present (not necessarily unauthorised)",
                            r["id"], r["current_path"])
                stats["missing"] += 1
        prog(n, n, "Detecting duplicates…")
        if options.duplicates:
            shas = {r[0] for r in db.query(
                "SELECT sha256 FROM documents WHERE last_audit_session=? AND sha256 IS NOT NULL AND size>0", (sid,))}
            groups = refresh_duplicate_groups(db, shas)
            for sha, docs in groups.items():
                session_docs = [d for d in docs if d["id"] in seen_ids]
                canonical = docs[0]
                for d in session_docs:
                    if d["id"] == canonical["id"]:
                        continue
                    add_finding(db, sid, "duplicate",
                                f"Identical content to {canonical['current_path']} ({len(docs)} copies, SHA-256 {sha[:16]}…)",
                                d["id"], d["current_path"])
                    stats["duplicates"] += 1
        if options.checklist:
            prog(n, n, "Verifying expected-document checklist…")
            stats["checklist_missing"] = verify_checklist(db, sid)
        status = "completed"
    except OperationCancelled:
        status = "cancelled"
    except Exception as exc:
        status = "failed"
        record_exception(db, "audit", f"Audit failed: {exc}", str(src), repr(exc))
        stats["error"] = str(exc)
    finally:
        cats = db.query("SELECT category, review_status FROM documents WHERE last_audit_session=?", (sid,))
        stats["classified"] = sum(1 for c in cats if c["category"] != UNCLASSIFIED)
        stats["unclassified"] = sum(1 for c in cats if c["category"] == UNCLASSIFIED)
        stats["review"] = sum(1 for c in cats if c["review_status"] == "pending")
        stats["findings"] = db.scalar("SELECT COUNT(*) FROM audit_findings WHERE session_id=?", (sid,), 0)
        db.execute("UPDATE audit_sessions SET completed_at=?, status=?, files_scanned=?, total_size=?, duplicates=?, "
                   "findings=? WHERE id=?", (now_iso(), status, stats["files"], stats["total_size"],
                                             stats["duplicates"], stats["findings"], sid))
        log_event(db, "audit_" + status, f"session {sid}", None,
                  {k: stats[k] for k in ("files", "duplicates", "findings", "new", "modified")},
                  result="success" if status == "completed" else status)
    stats["status"] = status
    return stats


def verify_checklist(db, session_id: int) -> int:
    """Compare documents found against the user-configured expected document checklist.

    A missing item indicates only that the expected document was not found in the scanned
    folder; it is NOT a conclusion of statutory non-compliance.
    """
    items = db.query("SELECT c.*, cl.name AS client_name FROM checklist_items c LEFT JOIN clients cl ON cl.id=c.client_id "
                     "WHERE c.active=1")
    if not items:
        return 0
    docs = db.query("SELECT client_id, client_name, financial_year, category FROM documents WHERE last_audit_session=? "
                    "AND client_id IS NOT NULL", (session_id,))
    by_client: dict[int, dict] = {}
    for d in docs:
        e = by_client.setdefault(d["client_id"], {"name": d["client_name"], "fys": set(), "have": set()})
        if d["financial_year"]:
            e["fys"].add(d["financial_year"])
        e["have"].add((d["financial_year"], d["category"]))
        e["have"].add((None, d["category"]))
    missing = 0
    for it in items:
        clients = [it["client_id"]] if it["client_id"] else list(by_client)
        for cid in clients:
            e = by_client.get(cid, {"name": it["client_name"], "fys": set(), "have": set()})
            fys = [it["financial_year"]] if it["financial_year"] else sorted(e["fys"]) or [None]
            for fy in fys:
                if (fy, it["category"]) not in e["have"]:
                    add_finding(db, session_id, "missing_expected_document",
                                f"Client: {e['name'] or cid}; FY: {fy or 'any'}; expected: {it['category']}"
                                f"{' – ' + it['description'] if it['description'] else ''}. "
                                "Not found in scanned folder (not a conclusion of non-compliance).")
                    missing += 1
    return missing
